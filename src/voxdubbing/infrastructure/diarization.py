from __future__ import annotations

import importlib
import logging
import math
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voxdubbing.infrastructure.settings import Settings


LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class DiarizationTurn:
    speaker_label: str
    start_seconds: float
    end_seconds: float


@dataclass(frozen=True)
class DiarizationResult:
    turns: list[DiarizationTurn]
    rttm_text: str
    model_name: str


@dataclass(frozen=True)
class SpeakerRefineCandidate:
    segment_id: str
    speaker_label: str | None
    audio_path: Path
    duration_seconds: float


@dataclass(frozen=True)
class SpeakerRefinementResult:
    speaker_labels_by_segment: dict[str, str | None]
    metadata_by_segment: dict[str, dict[str, Any]]
    refined_speaker_count: int
    applied_splits: int


class PyannoteSpeakerDiarizer:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._pipeline: Any | None = None

    def diarize(self, audio_path: Path) -> DiarizationResult:
        pipeline = self._load_pipeline()
        waveform, sample_rate = self._load_waveform(audio_path)
        output = pipeline(
            {"waveform": waveform, "sample_rate": sample_rate},
            **self._build_diarization_kwargs(),
        )
        annotation = getattr(output, "speaker_diarization", output)

        turns = [
            DiarizationTurn(
                speaker_label=str(speaker),
                start_seconds=float(turn.start),
                end_seconds=float(turn.end),
            )
            for turn, _, speaker in annotation.itertracks(yield_label=True)
        ]
        turns.sort(key=lambda item: (item.start_seconds, item.end_seconds, item.speaker_label))
        rttm_text = _annotation_to_rttm(annotation, audio_path.stem)
        return DiarizationResult(
            turns=turns,
            rttm_text=rttm_text,
            model_name=self._settings.diarization_model,
        )

    def _build_diarization_kwargs(self) -> dict[str, int]:
        kwargs: dict[str, int] = {}
        if self._settings.diarization_speakers_expected is not None:
            kwargs["num_speakers"] = self._settings.diarization_speakers_expected
            return kwargs
        if self._settings.diarization_min_speakers is not None:
            kwargs["min_speakers"] = self._settings.diarization_min_speakers
        if self._settings.diarization_max_speakers is not None:
            kwargs["max_speakers"] = self._settings.diarization_max_speakers
        return kwargs

    def _load_pipeline(self):
        if self._pipeline is not None:
            return self._pipeline

        if not self._settings.huggingface_token:
            raise RuntimeError(
                "Pyannote diarization requires a Hugging Face token. Set "
                "`VOXDUBBING_HUGGINGFACE_TOKEN` (or `HUGGINGFACE_TOKEN`) and accept the model conditions for "
                "`pyannote/speaker-diarization-community-1`."
            )

        try:
            pyannote_audio = importlib.import_module("pyannote.audio")
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "pyannote.audio is not installed in the active environment. Install the repo with the ASR stack first."
            ) from exc

        pipeline_cls = pyannote_audio.Pipeline
        LOGGER.info("Loading pyannote diarization pipeline: %s", self._settings.diarization_model)
        try:
            pipeline = pipeline_cls.from_pretrained(
                self._settings.diarization_model,
                token=self._settings.huggingface_token,
            )
        except TypeError:
            pipeline = pipeline_cls.from_pretrained(
                self._settings.diarization_model,
                use_auth_token=self._settings.huggingface_token,
            )

        if self._settings.diarization_device != "cpu":
            try:
                torch = importlib.import_module("torch")
                pipeline.to(torch.device(self._settings.diarization_device))
            except Exception:
                pass

        self._pipeline = pipeline
        LOGGER.info("Pyannote diarization pipeline ready on device=%s", self._settings.diarization_device)
        return self._pipeline

    def _load_waveform(self, audio_path: Path):
        try:
            torch = importlib.import_module("torch")
        except ModuleNotFoundError as exc:
            raise RuntimeError("torch is not installed in the active environment.") from exc

        with wave.open(str(audio_path), "rb") as wav_file:
            sample_rate = wav_file.getframerate()
            sample_width = wav_file.getsampwidth()
            channels = wav_file.getnchannels()
            frames = wav_file.readframes(wav_file.getnframes())

        if sample_width != 2:
            raise RuntimeError(
                f"Unsupported WAV sample width {sample_width * 8} bits for diarization input: {audio_path}"
            )

        waveform = torch.frombuffer(bytearray(frames), dtype=torch.int16).to(torch.float32) / 32768.0
        waveform = waveform.reshape(-1, channels).transpose(0, 1).contiguous()
        return waveform, sample_rate


class SpeakerRefiner:
    def __init__(self, settings: Settings):
        self._settings = settings

    def refine_segments(
        self,
        candidates: list[SpeakerRefineCandidate],
        *,
        target_speaker_count: int | None = None,
    ) -> SpeakerRefinementResult:
        labels_by_segment = {candidate.segment_id: candidate.speaker_label for candidate in candidates}
        metadata_by_segment = {
            candidate.segment_id: {
                "original_speaker_label": candidate.speaker_label,
                "refinement_applied": False,
            }
            for candidate in candidates
        }
        target_speakers = self._target_speaker_count(target_speaker_count)
        current_labels = {label for label in labels_by_segment.values() if label}
        if (
            not self._settings.speaker_refine_enabled
            or target_speakers is None
            or len(current_labels) >= target_speakers
        ):
            return SpeakerRefinementResult(
                speaker_labels_by_segment=labels_by_segment,
                metadata_by_segment=metadata_by_segment,
                refined_speaker_count=len(current_labels),
                applied_splits=0,
            )

        applied_splits = 0
        existing_labels = set(current_labels)
        while len(existing_labels) < target_speakers:
            split = self._best_split(candidates, labels_by_segment)
            if split is None:
                break
            base_label, segment_ids, score = split
            new_label = self._next_refined_label(base_label, existing_labels)
            existing_labels.add(new_label)
            applied_splits += 1
            for segment_id in segment_ids:
                labels_by_segment[segment_id] = new_label
                metadata_by_segment[segment_id] = {
                    **metadata_by_segment[segment_id],
                    "refinement_applied": True,
                    "refined_from_label": base_label,
                    "refinement_score": round(score, 3),
                    "refined_speaker_label": new_label,
                }

        return SpeakerRefinementResult(
            speaker_labels_by_segment=labels_by_segment,
            metadata_by_segment=metadata_by_segment,
            refined_speaker_count=len({label for label in labels_by_segment.values() if label}),
            applied_splits=applied_splits,
        )

    def _target_speaker_count(self, override: int | None) -> int | None:
        return override or self._settings.diarization_speakers_expected or self._settings.diarization_min_speakers or self._settings.assemblyai_speakers_expected

    def _best_split(
        self,
        candidates: list[SpeakerRefineCandidate],
        labels_by_segment: dict[str, str | None],
    ) -> tuple[str, list[str], float] | None:
        best: tuple[str, list[str], float] | None = None
        grouped: dict[str, list[SpeakerRefineCandidate]] = {}
        for candidate in candidates:
            label = labels_by_segment.get(candidate.segment_id)
            if not label:
                continue
            grouped.setdefault(label, []).append(candidate)

        for label, members in grouped.items():
            valid_members = [
                member
                for member in members
                if member.duration_seconds >= self._settings.speaker_refine_min_duration_seconds
            ]
            if len(valid_members) < self._settings.speaker_refine_min_segment_count:
                continue
            features = []
            segment_ids: list[str] = []
            for member in valid_members:
                vector = self._extract_features(member.audio_path)
                if vector is None:
                    continue
                features.append(vector)
                segment_ids.append(member.segment_id)
            if len(features) < self._settings.speaker_refine_min_segment_count:
                continue
            split_indices, score = self._cluster_features(features)
            if split_indices is None or score < self._settings.speaker_refine_distance_threshold:
                continue
            split_segment_ids = [segment_ids[index] for index in split_indices]
            if not split_segment_ids:
                continue
            if best is None or score > best[2]:
                best = (label, split_segment_ids, score)
        return best

    def _extract_features(self, audio_path: Path) -> tuple[float, float, float, float, float] | None:
        try:
            import numpy as np
        except ModuleNotFoundError:
            return None

        with wave.open(str(audio_path), "rb") as wav_file:
            sample_rate = wav_file.getframerate()
            channels = wav_file.getnchannels()
            sample_width = wav_file.getsampwidth()
            frames = wav_file.readframes(wav_file.getnframes())
        if sample_width != 2:
            return None
        samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32)
        if samples.size == 0:
            return None
        if channels > 1:
            samples = samples.reshape(-1, channels).mean(axis=1)
        samples /= 32768.0

        rms = float(np.sqrt(np.mean(samples * samples) + 1e-9))
        zcr = float(np.mean(samples[:-1] * samples[1:] < 0)) if samples.size > 1 else 0.0

        window = samples
        if window.size > 4096:
            offset = max(0, (window.size - 4096) // 2)
            window = window[offset : offset + 4096]
        spectrum = np.abs(np.fft.rfft(window * np.hanning(window.size)))
        freqs = np.fft.rfftfreq(window.size, d=1.0 / sample_rate)
        spectral_sum = float(np.sum(spectrum))
        if spectral_sum <= 0:
            spectral_centroid = 0.0
            rolloff = 0.0
            dominant_pitch = 0.0
        else:
            spectral_centroid = float(np.sum(freqs * spectrum) / spectral_sum)
            cumulative = np.cumsum(spectrum)
            rolloff_index = int(np.searchsorted(cumulative, cumulative[-1] * 0.85))
            rolloff = float(freqs[min(rolloff_index, len(freqs) - 1)])
            valid_band = (freqs >= 80.0) & (freqs <= 320.0)
            if np.any(valid_band):
                band_spectrum = spectrum[valid_band]
                band_freqs = freqs[valid_band]
                dominant_pitch = float(band_freqs[int(np.argmax(band_spectrum))])
            else:
                dominant_pitch = 0.0

        return (
            math.log10(rms + 1e-6),
            zcr * 10.0,
            spectral_centroid / 1000.0,
            rolloff / 1000.0,
            dominant_pitch / 100.0,
        )

    def _cluster_features(self, features: list[tuple[float, ...]]) -> tuple[list[int] | None, float]:
        try:
            import numpy as np
        except ModuleNotFoundError:
            return None, 0.0

        matrix = np.asarray(features, dtype=np.float32)
        if matrix.shape[0] < 3:
            return None, 0.0
        mean = matrix.mean(axis=0)
        std = matrix.std(axis=0)
        std[std < 1e-5] = 1.0
        normalized = (matrix - mean) / std

        pairwise = np.linalg.norm(normalized[:, None, :] - normalized[None, :, :], axis=2)
        seed_a, seed_b = divmod(int(np.argmax(pairwise)), pairwise.shape[1])
        if seed_a == seed_b:
            return None, 0.0
        centroids = np.vstack([normalized[seed_a], normalized[seed_b]])
        assignments = np.zeros(normalized.shape[0], dtype=np.int32)

        for _ in range(8):
            distances = np.linalg.norm(normalized[:, None, :] - centroids[None, :, :], axis=2)
            new_assignments = np.argmin(distances, axis=1)
            if np.array_equal(assignments, new_assignments):
                break
            assignments = new_assignments
            for cluster_index in (0, 1):
                mask = assignments == cluster_index
                if np.any(mask):
                    centroids[cluster_index] = normalized[mask].mean(axis=0)

        cluster_zero = np.where(assignments == 0)[0]
        cluster_one = np.where(assignments == 1)[0]
        if cluster_zero.size == 0 or cluster_one.size == 0:
            return None, 0.0
        smaller_cluster = cluster_zero if cluster_zero.size <= cluster_one.size else cluster_one
        larger_cluster = cluster_one if smaller_cluster is cluster_zero else cluster_zero
        if smaller_cluster.size == 0 or larger_cluster.size < 2:
            return None, 0.0
        separation = float(np.linalg.norm(centroids[0] - centroids[1]))
        return smaller_cluster.tolist(), separation

    def _next_refined_label(self, base_label: str, existing_labels: set[str]) -> str:
        suffix = 1
        while True:
            candidate = f"{base_label}__refined_{suffix:02d}"
            if candidate not in existing_labels:
                return candidate
            suffix += 1


@dataclass(frozen=True)
class BuiltSegment:
    speaker_label: str | None
    start_seconds: float
    end_seconds: float
    overlap: bool
    metadata: dict[str, Any]


class SpeakerSegmentBuilder:
    def __init__(self, settings: Settings):
        self._settings = settings

    def build_segments(self, turns: list[DiarizationTurn], *, source_duration_seconds: float) -> list[BuiltSegment]:
        if not turns:
            if source_duration_seconds <= 0:
                return []
            return [
                BuiltSegment(
                    speaker_label=None,
                    start_seconds=0.0,
                    end_seconds=round(source_duration_seconds, 3),
                    overlap=False,
                    metadata={"fallback_reason": "no_speech_turns_detected"},
                )
            ]

        turns = sorted(turns, key=lambda item: (item.start_seconds, item.end_seconds))
        segments: list[BuiltSegment] = []

        for turn in turns:
            start = round(max(0.0, turn.start_seconds), 3)
            end = round(max(start, turn.end_seconds), 3)
            if end - start < self._settings.diarization_min_segment_seconds:
                end = round(
                    min(source_duration_seconds, start + self._settings.diarization_min_segment_seconds),
                    3,
                )

            overlap = bool(segments and start < segments[-1].end_seconds)

            if segments and self._can_merge(segments[-1], turn, start, end):
                previous = segments[-1]
                segments[-1] = BuiltSegment(
                    speaker_label=previous.speaker_label,
                    start_seconds=previous.start_seconds,
                    end_seconds=end,
                    overlap=previous.overlap or overlap,
                    metadata={
                        **previous.metadata,
                        "merged_turns": int(previous.metadata.get("merged_turns", 1)) + 1,
                    },
                )
                continue

            segments.append(
                BuiltSegment(
                    speaker_label=turn.speaker_label,
                    start_seconds=start,
                    end_seconds=end,
                    overlap=overlap,
                    metadata={"merged_turns": 1},
                )
            )

        return segments

    def _can_merge(self, previous: BuiltSegment, turn: DiarizationTurn, start: float, end: float) -> bool:
        same_speaker = previous.speaker_label == turn.speaker_label
        gap = max(0.0, start - previous.end_seconds)
        merged_duration = end - previous.start_seconds
        return (
            same_speaker
            and gap <= self._settings.diarization_merge_gap_seconds
            and merged_duration <= self._settings.diarization_max_segment_seconds
        )


def _annotation_to_rttm(annotation, uri: str) -> str:
    lines: list[str] = []
    for turn, _, speaker in annotation.itertracks(yield_label=True):
        duration = max(0.0, float(turn.end) - float(turn.start))
        lines.append(
            "SPEAKER {uri} 1 {start:.3f} {duration:.3f} <NA> <NA> {speaker} <NA> <NA>".format(
                uri=uri,
                start=float(turn.start),
                duration=duration,
                speaker=speaker,
            )
        )
    return "\n".join(lines) + ("\n" if lines else "")
