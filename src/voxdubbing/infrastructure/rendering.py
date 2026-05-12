from __future__ import annotations

import json
import math
import re
import statistics
import shutil
import subprocess
import wave
from array import array
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voxdubbing.infrastructure.settings import Settings
from voxdubbing.infrastructure.storage import LocalObjectStorage

_PREVIEW_WATERMARK_IMAGE = Path(__file__).with_name("assets") / "vox_dubbing_watermark.png"


@dataclass(frozen=True)
class RenderArtifact:
    path: Path
    uri: str


@dataclass(frozen=True)
class SegmentMixInput:
    uri: str
    offset_seconds: float
    gain: float = 1.0
    reference_end_seconds: float | None = None


@dataclass(frozen=True)
class MixCalibrationPlan:
    segment_audio_inputs: list[SegmentMixInput]
    background_gain: float
    diagnostics: dict[str, Any]


@dataclass(frozen=True)
class PhraseTimingChunk:
    text: str
    target_speech_seconds: float
    pause_after_seconds: float


class FFmpegMediaComposer:
    def __init__(self, settings: Settings, storage: LocalObjectStorage):
        self._ffmpeg_path = settings.ffmpeg_path
        self._ffprobe_path = settings.ffprobe_path
        self._storage = storage

    def mix_segment_audio(
        self,
        *,
        job_id: str,
        source_audio_uri: str,
        segment_audio_inputs: list[SegmentMixInput],
        background_gain: float = 0.22,
        tts_gain: float = 1.0,
        ducking_enabled: bool = True,
        ducking_threshold: float = 0.08,
        ducking_ratio: float = 8.0,
        ducking_attack_ms: int = 15,
        ducking_release_ms: int = 180,
    ) -> RenderArtifact:
        source_audio_path = self._storage.uri_to_path(source_audio_uri)
        output_path = self._storage.build_job_path(job_id, "artifacts/mixed_audio.wav")

        command = [self._ffmpeg_path, "-y", "-i", str(source_audio_path)]
        for item in segment_audio_inputs:
            command.extend(["-i", str(self._storage.uri_to_path(item.uri))])

        filter_parts = [f"[0:a]volume={background_gain}[mix0]"]
        mix_inputs = ["[mix0]"]
        if segment_audio_inputs:
            for index, item in enumerate(segment_audio_inputs, start=1):
                delay_ms = max(0, int(round(item.offset_seconds * 1000)))
                gain = round(tts_gain * item.gain, 4)
                filter_parts.append(
                    f"[{index}:a]adelay={delay_ms}:all=1,volume={gain}[mix{index}]"
                )
                mix_inputs.append(f"[mix{index}]")
        filter_parts.append(
            f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:normalize=0,"
            "alimiter=limit=0.97,"
            "aresample=16000,aformat=sample_fmts=s16:sample_rates=16000:channel_layouts=mono[mix]"
        )

        command.extend(
            [
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[mix]",
                "-c:a",
                "pcm_s16le",
                str(output_path),
            ]
        )
        subprocess.run(command, check=True, capture_output=True, text=True)
        return RenderArtifact(path=output_path, uri=self._storage.path_to_uri(output_path))

    def calibrate_mix_levels(
        self,
        *,
        reference_source_audio_uri: str,
        background_audio_uri: str,
        segment_audio_inputs: list[SegmentMixInput],
        background_gain: float,
        tts_gain: float,
    ) -> MixCalibrationPlan:
        reference_source_audio_path = self._storage.uri_to_path(reference_source_audio_uri)
        background_audio_path = self._storage.uri_to_path(background_audio_uri)

        calibrated_inputs: list[SegmentMixInput] = []
        segment_diagnostics: list[dict[str, Any]] = []
        for item in segment_audio_inputs:
            tts_audio_path = self._storage.uri_to_path(item.uri)
            reference_end_seconds = item.reference_end_seconds
            if reference_end_seconds is None or reference_end_seconds <= item.offset_seconds:
                reference_end_seconds = item.offset_seconds + probe_duration_seconds(tts_audio_path)

            source_metrics = _measure_audio_window_metrics(
                reference_source_audio_path,
                start_seconds=item.offset_seconds,
                end_seconds=reference_end_seconds,
            )
            dubbed_metrics = _measure_audio_window_metrics(tts_audio_path)

            target_foreground_rms = source_metrics["active_rms"] or source_metrics["rms"]
            dubbed_foreground_rms = dubbed_metrics["active_rms"] or dubbed_metrics["rms"]
            calibration_multiplier = 1.0
            if target_foreground_rms > 0.0 and dubbed_foreground_rms > 0.0:
                baseline_output_rms = max(dubbed_foreground_rms * max(tts_gain * item.gain, 1e-6), 1e-6)
                calibration_multiplier = _clamp(target_foreground_rms / baseline_output_rms, 0.45, 2.25)

            calibrated_inputs.append(
                SegmentMixInput(
                    uri=item.uri,
                    offset_seconds=item.offset_seconds,
                    gain=round(item.gain * calibration_multiplier, 4),
                    reference_end_seconds=reference_end_seconds,
                )
            )
            segment_diagnostics.append(
                {
                    "uri": item.uri,
                    "start_seconds": round(item.offset_seconds, 3),
                    "end_seconds": round(reference_end_seconds, 3),
                    "source_active_rms": round(source_metrics["active_rms"], 4),
                    "dubbed_active_rms": round(dubbed_metrics["active_rms"], 4),
                    "source_rms": round(source_metrics["rms"], 4),
                    "dubbed_rms": round(dubbed_metrics["rms"], 4),
                    "calibration_multiplier": round(calibration_multiplier, 4),
                    "effective_output_gain": round(tts_gain * item.gain * calibration_multiplier, 4),
                }
            )

        calibrated_background_gain, background_diagnostics = _estimate_background_gain(
            reference_source_audio_path=reference_source_audio_path,
            background_audio_path=background_audio_path,
            segment_audio_inputs=calibrated_inputs,
            fallback_gain=background_gain,
        )
        return MixCalibrationPlan(
            segment_audio_inputs=calibrated_inputs,
            background_gain=calibrated_background_gain,
            diagnostics={
                "segment_count": len(calibrated_inputs),
                "segment_levels": segment_diagnostics,
                "background": background_diagnostics,
            },
        )

    def extract_background_bed(
        self,
        *,
        job_id: str,
        source_audio_uri: str,
        speech_attenuation_db: float,
    ) -> RenderArtifact:
        source_audio_path = self._storage.uri_to_path(source_audio_uri)
        output_path = self._storage.build_job_path(job_id, "artifacts/background_audio.wav")
        channel_count = probe_audio_channel_count(source_audio_path)
        filter_steps: list[str] = []
        if channel_count >= 2:
            # Use stereo difference to suppress center-panned dialog before band attenuation.
            filter_steps.append("pan=mono|c0=0.5*FL-0.5*FR")
        else:
            filter_steps.append("pan=mono|c0=c0")
        command = [
            self._ffmpeg_path,
            "-y",
            "-i",
            str(source_audio_path),
            "-vn",
            "-filter:a",
            ",".join(
                filter_steps
                + [
                    "highpass=f=120",
                    "lowpass=f=7600",
                    f"equalizer=f=300:t=q:w=1.2:g=-{speech_attenuation_db * 0.85:.2f}",
                    f"equalizer=f=900:t=q:w=1.0:g=-{speech_attenuation_db * 1.15:.2f}",
                    f"equalizer=f=1800:t=q:w=1.0:g=-{speech_attenuation_db * 1.35:.2f}",
                    f"equalizer=f=3200:t=q:w=1.0:g=-{speech_attenuation_db * 1.05:.2f}",
                    "afftdn=nf=-28",
                    "dynaudnorm=f=150:g=4",
                    "volume=1.15",
                    "aresample=16000",
                    "aformat=sample_fmts=s16:sample_rates=16000:channel_layouts=mono",
                ]
            ),
            "-c:a",
            "pcm_s16le",
            str(output_path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)
        return RenderArtifact(path=output_path, uri=self._storage.path_to_uri(output_path))

    def align_segment_audio(
        self,
        *,
        job_id: str,
        segment_id: str,
        input_audio_uri: str,
        target_duration_seconds: float,
        leading_pause_ms: int = 0,
        trailing_pause_ms: int = 0,
        translated_text: str = "",
        source_words: list[dict[str, Any]] | None = None,
    ) -> tuple[RenderArtifact, dict[str, float | bool | str]]:
        input_audio_path = self._storage.uri_to_path(input_audio_uri)
        output_path = self._storage.build_job_path(job_id, f"artifacts/aligned_tts/{segment_id}.wav")

        source_duration = max(probe_duration_seconds(input_audio_path), 0.05)
        target_duration = max(target_duration_seconds, 0.05)
        leading_pause_seconds = max(0.0, leading_pause_ms / 1000.0)
        trailing_pause_seconds = max(0.0, trailing_pause_ms / 1000.0)
        speech_target_duration = max(target_duration - leading_pause_seconds - trailing_pause_seconds, 0.05)
        phrase_plan = build_phrase_timing_plan(
            source_words=source_words or [],
            translated_text=translated_text,
            speech_target_duration=speech_target_duration,
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        stretch_ratio = source_duration / target_duration if target_duration > 0 else 1.0
        requires_timing_render = (
            source_duration > target_duration + 0.08
            or leading_pause_seconds > 0.01
            or trailing_pause_seconds > 0.01
        )
        if requires_timing_render:
            chunk_strategy = _align_phrase_chunks(
                ffmpeg_path=self._ffmpeg_path,
                input_audio_path=input_audio_path,
                output_path=output_path,
                phrase_plan=phrase_plan,
                source_duration=source_duration,
                leading_pause_seconds=leading_pause_seconds,
                trailing_pause_seconds=trailing_pause_seconds,
            )
            applied_stretch_ratio = source_duration / max(speech_target_duration, 0.05)
            alignment_strategy = (
                "fit-correct-phrase-plan"
                if len(phrase_plan) > 1 or leading_pause_seconds > 0 or trailing_pause_seconds > 0
                else "fit-correct-overrun"
            )
        else:
            shutil.copyfile(input_audio_path, output_path)
            applied_stretch_ratio = 1.0
            alignment_strategy = "fit-evaluate-preserve-waveform"
            chunk_strategy = "preserve-waveform"
        final_duration = probe_duration_seconds(output_path)
        fit_delta_seconds = final_duration - target_duration
        fit_ratio = final_duration / target_duration if target_duration > 0 else 1.0
        fit_status = _categorize_alignment_fit(fit_delta_seconds=fit_delta_seconds, fit_ratio=fit_ratio)
        metadata = {
            "mode": "preserve-natural-tts" if not requires_timing_render else "timing-fitted-tts",
            "source_duration_seconds": round(source_duration, 3),
            "target_duration_seconds": round(target_duration, 3),
            "speech_target_duration_seconds": round(speech_target_duration, 3),
            "aligned_duration_seconds": round(final_duration, 3),
            "stretch_ratio": round(stretch_ratio, 4),
            "applied_stretch_ratio": round(applied_stretch_ratio, 4),
            "tempo_adjusted": requires_timing_render and abs(applied_stretch_ratio - 1.0) > 0.02,
            "leading_pause_seconds": round(leading_pause_seconds, 3),
            "trailing_pause_seconds": round(trailing_pause_seconds, 3),
            "phrase_count": len(phrase_plan),
            "phrase_mode": "multi" if len(phrase_plan) > 1 else "single",
            "phrase_chunk_strategy": chunk_strategy,
            "duration_delta_seconds": round(fit_delta_seconds, 3),
            "duration_fit_ratio": round(fit_ratio, 4),
            "fit_status": fit_status,
            "alignment_strategy": alignment_strategy,
            "content_preserved": not requires_timing_render,
        }
        return RenderArtifact(path=output_path, uri=self._storage.path_to_uri(output_path)), metadata

    def render_video_with_audio(self, *, job_id: str, input_video_uri: str, mixed_audio_uri: str) -> RenderArtifact:
        input_video_path = self._storage.uri_to_path(input_video_uri)
        mixed_audio_path = self._storage.uri_to_path(mixed_audio_uri)
        output_path = self._storage.build_job_path(job_id, "artifacts/final_video.mp4")

        command = [
            self._ffmpeg_path,
            "-y",
            "-i",
            str(input_video_path),
            "-i",
            str(mixed_audio_path),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-shortest",
            str(output_path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)
        return RenderArtifact(path=output_path, uri=self._storage.path_to_uri(output_path))

    def render_preview_video_with_audio(
        self,
        *,
        job_id: str,
        input_video_uri: str,
        mixed_audio_uri: str,
        max_duration_seconds: float = 60.0,
    ) -> RenderArtifact:
        input_video_path = self._storage.uri_to_path(input_video_uri)
        mixed_audio_path = self._storage.uri_to_path(mixed_audio_uri)
        output_path = self._storage.build_job_path(job_id, "artifacts/preview_video.mp4")

        source_duration = probe_duration_seconds(input_video_path, ffprobe_path=self._ffprobe_path)
        preview_duration = max(8.0, min(max_duration_seconds, source_duration * 0.15 if source_duration > 0 else 30.0))
        watermark_path = _PREVIEW_WATERMARK_IMAGE

        command = [
            self._ffmpeg_path,
            "-y",
            "-ss",
            "0",
            "-t",
            f"{preview_duration:.3f}",
            "-i",
            str(input_video_path),
            "-t",
            f"{preview_duration:.3f}",
            "-i",
            str(mixed_audio_path),
            "-i",
            str(watermark_path),
            "-filter_complex",
            "[2:v][0:v]scale2ref=w=main_w*0.52:h=ow/mdar[wm][base];[base][wm]overlay=(W-w)/2:H-h-18:format=auto[v]",
            "-map",
            "[v]",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            "-shortest",
            str(output_path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)
        return RenderArtifact(path=output_path, uri=self._storage.path_to_uri(output_path))


def probe_stream_types(path: Path, ffprobe_path: str = "ffprobe") -> set[str]:
    result = subprocess.run(
        [
            ffprobe_path,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)
    return {str(stream.get("codec_type")) for stream in payload.get("streams", [])}


def probe_audio_channel_count(path: Path, ffprobe_path: str = "ffprobe") -> int:
    result = subprocess.run(
        [
            ffprobe_path,
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=channels",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)
    streams = payload.get("streams") or []
    if not streams:
        return 1
    return int(streams[0].get("channels") or 1)


def probe_duration_seconds(path: Path, ffprobe_path: str = "ffprobe") -> float:
    result = subprocess.run(
        [
            ffprobe_path,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)
    format_info = payload.get("format") or {}
    duration = format_info.get("duration")
    if duration is not None:
        return float(duration)
    return _probe_wav_duration_seconds(path)


def _build_atempo_filters(target_factor: float) -> list[str]:
    factor = max(target_factor, 0.01)
    filters: list[str] = []
    while factor > 2.0:
        filters.append("atempo=2.0")
        factor /= 2.0
    while factor < 0.5:
        filters.append("atempo=0.5")
        factor /= 0.5
    filters.append(f"atempo={factor:.6f}")
    return filters


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def _categorize_alignment_fit(*, fit_delta_seconds: float, fit_ratio: float) -> str:
    abs_delta = abs(fit_delta_seconds)
    abs_ratio_delta = abs(fit_ratio - 1.0)
    if abs_delta <= 0.12 or abs_ratio_delta <= 0.08:
        return "good"
    if abs_delta <= 0.3 or abs_ratio_delta <= 0.18:
        return "acceptable"
    return "review"


def build_phrase_timing_plan(
    *,
    source_words: list[dict[str, Any]],
    translated_text: str,
    speech_target_duration: float,
) -> list[PhraseTimingChunk]:
    translated_phrases = _split_translated_phrases(translated_text)
    source_spans = _build_source_phrase_spans(source_words)

    if not translated_phrases:
        translated_phrases = [translated_text.strip()] if translated_text.strip() else [""]
    if not source_spans:
        source_spans = [(speech_target_duration, 0.0)]

    desired_count = max(1, min(len(translated_phrases), len(source_spans)))
    translated_groups = _rebalance_text_groups(translated_phrases, desired_count)
    source_groups = _rebalance_source_spans(source_spans, desired_count)

    total_source = sum(duration + pause for duration, pause in source_groups) or float(desired_count)
    raw_chunks: list[PhraseTimingChunk] = []
    for text, (source_duration, source_pause) in zip(translated_groups, source_groups, strict=False):
        proportion = (source_duration + source_pause) / total_source if total_source > 0 else 1 / desired_count
        allocation = speech_target_duration * proportion
        pause_weight = source_pause / (source_duration + source_pause) if (source_duration + source_pause) > 0 else 0.0
        pause_after = allocation * pause_weight if text != translated_groups[-1] else 0.0
        speech_duration = max(0.05, allocation - pause_after)
        raw_chunks.append(
            PhraseTimingChunk(
                text=text,
                target_speech_seconds=speech_duration,
                pause_after_seconds=max(0.0, pause_after),
            )
        )

    total_allocated = sum(chunk.target_speech_seconds + chunk.pause_after_seconds for chunk in raw_chunks)
    if total_allocated <= 0:
        return [PhraseTimingChunk(text=translated_text.strip(), target_speech_seconds=speech_target_duration, pause_after_seconds=0.0)]
    scale = speech_target_duration / total_allocated
    scaled_chunks: list[PhraseTimingChunk] = []
    for index, chunk in enumerate(raw_chunks):
        pause_after = chunk.pause_after_seconds * scale if index < len(raw_chunks) - 1 else 0.0
        speech_duration = max(0.05, chunk.target_speech_seconds * scale)
        scaled_chunks.append(
            PhraseTimingChunk(
                text=chunk.text,
                target_speech_seconds=speech_duration,
                pause_after_seconds=pause_after,
            )
        )

    total_speech = sum(chunk.target_speech_seconds + chunk.pause_after_seconds for chunk in scaled_chunks)
    adjust = speech_target_duration - total_speech
    if scaled_chunks:
        last = scaled_chunks[-1]
        scaled_chunks[-1] = PhraseTimingChunk(
            text=last.text,
            target_speech_seconds=max(0.05, last.target_speech_seconds + adjust),
            pause_after_seconds=last.pause_after_seconds,
        )
    return scaled_chunks


def _split_translated_phrases(text: str) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    parts = re.split(r"(?<=[,.;:!?，。！？；：])\s*", cleaned)
    return [part.strip() for part in parts if part.strip()]


def _build_source_phrase_spans(source_words: list[dict[str, Any]]) -> list[tuple[float, float]]:
    normalized_words: list[tuple[str, float, float]] = []
    for word in source_words:
        text = str(word.get("word") or word.get("text") or "").strip()
        start = word.get("start_seconds", word.get("start"))
        end = word.get("end_seconds", word.get("end"))
        if start is None or end is None:
            continue
        start_seconds = float(start) / 1000.0 if float(start) > 100 else float(start)
        end_seconds = float(end) / 1000.0 if float(end) > 100 else float(end)
        normalized_words.append((text, start_seconds, end_seconds))
    if not normalized_words:
        return []

    spans: list[tuple[float, float]] = []
    phrase_start = normalized_words[0][1]
    previous_end = normalized_words[0][2]
    for index, (text, start, end) in enumerate(normalized_words):
        if index == 0:
            previous_end = end
            continue
        gap = max(0.0, start - previous_end)
        previous_text = normalized_words[index - 1][0]
        boundary = gap >= 0.32 or previous_text.endswith((".", ",", "!", "?", ";", ":", "。", "，", "！", "？", "；", "："))
        if boundary:
            speech_duration = max(0.05, previous_end - phrase_start)
            spans.append((speech_duration, gap))
            phrase_start = start
        previous_end = end
    spans.append((max(0.05, previous_end - phrase_start), 0.0))
    return spans


def _rebalance_text_groups(parts: list[str], desired_count: int) -> list[str]:
    if desired_count <= 1:
        return [" ".join(part for part in parts if part)]
    if len(parts) == desired_count:
        return parts
    groups: list[list[str]] = [[] for _ in range(desired_count)]
    for index, part in enumerate(parts):
        target_index = min(desired_count - 1, math.floor(index * desired_count / len(parts)))
        groups[target_index].append(part)
    return [" ".join(group).strip() for group in groups if " ".join(group).strip()]


def _rebalance_source_spans(spans: list[tuple[float, float]], desired_count: int) -> list[tuple[float, float]]:
    if desired_count <= 1:
        total_duration = sum(duration for duration, _ in spans)
        total_pause = sum(pause for _, pause in spans[:-1]) if len(spans) > 1 else 0.0
        return [(total_duration, total_pause)]
    if len(spans) == desired_count:
        return spans
    groups: list[list[tuple[float, float]]] = [[] for _ in range(desired_count)]
    for index, span in enumerate(spans):
        target_index = min(desired_count - 1, math.floor(index * desired_count / len(spans)))
        groups[target_index].append(span)
    result: list[tuple[float, float]] = []
    for group_index, group in enumerate(groups):
        if not group:
            continue
        duration = sum(item[0] for item in group)
        pause = sum(item[1] for item in group[:-1]) if len(group) > 1 else 0.0
        if group_index < len(groups) - 1:
            pause += group[-1][1]
        result.append((duration, pause))
    if result:
        last_duration, _ = result[-1]
        result[-1] = (last_duration, 0.0)
    return result


def _align_phrase_chunks(
    *,
    ffmpeg_path: str,
    input_audio_path: Path,
    output_path: Path,
    phrase_plan: list[PhraseTimingChunk],
    source_duration: float,
    leading_pause_seconds: float,
    trailing_pause_seconds: float,
) -> str:
    parent = output_path.parent
    boundaries, chunk_strategy = _build_tts_chunk_boundaries(
        input_audio_path=input_audio_path,
        phrase_plan=phrase_plan,
        source_duration=source_duration,
    )

    chunks_pcm: list[tuple[array, int]] = []
    for index, (chunk, (start_seconds, duration_seconds)) in enumerate(zip(phrase_plan, boundaries, strict=False)):
        raw_chunk_path = parent / f"{output_path.stem}.raw_chunk_{index}.wav"
        aligned_chunk_path = parent / f"{output_path.stem}.aligned_chunk_{index}.wav"
        subprocess.run(
            [
                ffmpeg_path,
                "-y",
                "-i",
                str(input_audio_path),
                "-ss",
                f"{start_seconds:.6f}",
                "-t",
                f"{duration_seconds:.6f}",
                "-c:a",
                "pcm_s16le",
                str(raw_chunk_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        chunk_source_duration = max(_safe_probe_chunk_duration(raw_chunk_path), 0.01)
        stretch_ratio = chunk_source_duration / max(chunk.target_speech_seconds, 0.05)
        filters = _build_atempo_filters(stretch_ratio) if abs(stretch_ratio - 1.0) > 0.02 else []
        filters.extend(
            [
                f"apad=whole_dur={chunk.target_speech_seconds:.6f}",
                f"atrim=end={chunk.target_speech_seconds:.6f}",
                "aresample=16000",
                "aformat=sample_fmts=s16:sample_rates=16000:channel_layouts=mono",
            ]
        )
        subprocess.run(
            [
                ffmpeg_path,
                "-y",
                "-i",
                str(raw_chunk_path),
                "-filter:a",
                ",".join(filters),
                "-c:a",
                "pcm_s16le",
                str(aligned_chunk_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        chunks_pcm.append(_load_pcm_mono(aligned_chunk_path))
        raw_chunk_path.unlink(missing_ok=True)
        aligned_chunk_path.unlink(missing_ok=True)

    sample_rate = chunks_pcm[0][1] if chunks_pcm else 16000
    combined = array("h")
    if leading_pause_seconds > 0:
        combined.extend(array("h", [0] * int(round(leading_pause_seconds * sample_rate))))
    for index, (samples, sr) in enumerate(chunks_pcm):
        if sr != sample_rate:
            raise RuntimeError("Phrase-aligned chunk sample rates did not match.")
        combined.extend(samples)
        pause_after = phrase_plan[index].pause_after_seconds
        if pause_after > 0:
            combined.extend(array("h", [0] * int(round(pause_after * sample_rate))))
    if trailing_pause_seconds > 0:
        combined.extend(array("h", [0] * int(round(trailing_pause_seconds * sample_rate))))

    _write_pcm_mono(output_path, combined, sample_rate)
    return chunk_strategy


def _build_tts_chunk_boundaries(
    *,
    input_audio_path: Path,
    phrase_plan: list[PhraseTimingChunk],
    source_duration: float,
) -> tuple[list[tuple[float, float]], str]:
    silence_spans = _detect_tts_speech_spans(input_audio_path)
    if silence_spans:
        matched, chunk_strategy = _match_detected_spans_to_phrase_plan(
            silence_spans,
            phrase_plan=phrase_plan,
        )
        if matched:
            return matched, chunk_strategy
    return _build_proportional_chunk_boundaries(phrase_plan=phrase_plan, source_duration=source_duration), "proportional-fallback"


def _build_proportional_chunk_boundaries(
    *,
    phrase_plan: list[PhraseTimingChunk],
    source_duration: float,
) -> list[tuple[float, float]]:
    total_weight = sum(max(len(re.sub(r"\s+", "", chunk.text)), 1) for chunk in phrase_plan) or len(phrase_plan)
    boundaries: list[tuple[float, float]] = []
    cursor = 0.0
    for index, chunk in enumerate(phrase_plan):
        weight = max(len(re.sub(r"\s+", "", chunk.text)), 1)
        remaining = max(source_duration - cursor, 0.0)
        if index == len(phrase_plan) - 1:
            chunk_source_duration = remaining
        else:
            chunk_source_duration = source_duration * (weight / total_weight)
            chunk_source_duration = min(chunk_source_duration, remaining)
        boundaries.append((cursor, max(chunk_source_duration, 0.01)))
        cursor += chunk_source_duration
        total_weight -= weight
    return boundaries


def _detect_tts_speech_spans(input_audio_path: Path) -> list[tuple[float, float]]:
    samples, sample_rate = _load_pcm_mono(input_audio_path)
    if not samples:
        return []
    frame_size = max(1, int(round(sample_rate * 0.02)))
    silence_min_frames = max(2, int(round(0.08 / 0.02)))
    rms_values: list[float] = []
    for start in range(0, len(samples), frame_size):
        frame = samples[start : start + frame_size]
        if not frame:
            continue
        rms = math.sqrt(sum(sample * sample for sample in frame) / len(frame))
        rms_values.append(rms)
    if not rms_values:
        return []
    peak_rms = max(rms_values)
    dynamic_threshold = max(180.0, peak_rms * 0.12)
    active_frames = [rms >= dynamic_threshold for rms in rms_values]
    spans: list[tuple[int, int]] = []
    start_frame: int | None = None
    for index, is_active in enumerate(active_frames):
        if is_active and start_frame is None:
            start_frame = index
        elif not is_active and start_frame is not None:
            spans.append((start_frame, index))
            start_frame = None
    if start_frame is not None:
        spans.append((start_frame, len(active_frames)))
    if not spans:
        return [(0.0, len(samples) / sample_rate)]

    merged_spans: list[tuple[int, int]] = [spans[0]]
    for start, end in spans[1:]:
        previous_start, previous_end = merged_spans[-1]
        if start - previous_end < silence_min_frames:
            merged_spans[-1] = (previous_start, end)
            continue
        merged_spans.append((start, end))
    return [
        (round(start * frame_size / sample_rate, 6), round(min(len(samples), end * frame_size) / sample_rate, 6))
        for start, end in merged_spans
    ]


def _rebalance_detected_spans(
    spans: list[tuple[float, float]],
    *,
    desired_count: int,
) -> list[tuple[float, float]]:
    if not spans:
        return []
    if desired_count <= 1:
        return [(spans[0][0], spans[-1][1] - spans[0][0])]
    if len(spans) == desired_count:
        return [(start, max(0.01, end - start)) for start, end in spans]

    groups: list[list[tuple[float, float]]] = [[] for _ in range(desired_count)]
    for index, span in enumerate(spans):
        target_index = min(desired_count - 1, math.floor(index * desired_count / len(spans)))
        groups[target_index].append(span)

    rebalanced: list[tuple[float, float]] = []
    for group in groups:
        if not group:
            continue
        start = group[0][0]
        end = group[-1][1]
        rebalanced.append((start, max(0.01, end - start)))
    return rebalanced


def _match_detected_spans_to_phrase_plan(
    spans: list[tuple[float, float]],
    *,
    phrase_plan: list[PhraseTimingChunk],
) -> tuple[list[tuple[float, float]], str]:
    desired_count = max(1, len(phrase_plan))
    if not spans:
        return [], "proportional-fallback"
    if len(spans) == desired_count:
        return [(start, max(0.01, end - start)) for start, end in spans], "tts-silence-detected-exact"
    if len(spans) > desired_count:
        merged = _merge_detected_spans_by_phrase_targets(spans, phrase_plan=phrase_plan)
        if merged:
            return merged, "tts-silence-detected-merged"
    envelope_start = spans[0][0]
    envelope_end = spans[-1][1]
    envelope_duration = max(0.01, envelope_end - envelope_start)
    split = _build_detected_envelope_boundaries(
        phrase_plan=phrase_plan,
        start_seconds=envelope_start,
        duration_seconds=envelope_duration,
    )
    if split:
        return split, "tts-detected-envelope-split"
    return _rebalance_detected_spans(spans, desired_count=desired_count), "tts-silence-detected-rebalanced"


def _merge_detected_spans_by_phrase_targets(
    spans: list[tuple[float, float]],
    *,
    phrase_plan: list[PhraseTimingChunk],
) -> list[tuple[float, float]]:
    desired_count = max(1, len(phrase_plan))
    if len(spans) <= desired_count:
        return [(start, max(0.01, end - start)) for start, end in spans]

    span_durations = [max(0.01, end - start) for start, end in spans]
    total_detected = sum(span_durations) or float(len(span_durations))
    target_weights = [max(0.05, chunk.target_speech_seconds) for chunk in phrase_plan]
    total_target = sum(target_weights) or float(desired_count)

    cumulative_detected = 0.0
    cumulative_target = 0.0
    current_span_index = 0
    merged: list[tuple[float, float]] = []
    for group_index in range(desired_count - 1):
        cumulative_target += target_weights[group_index]
        desired_detected = total_detected * (cumulative_target / total_target)
        remaining_groups = desired_count - group_index - 1
        minimum_split = current_span_index + 1
        maximum_split = len(spans) - remaining_groups
        best_split = minimum_split
        running_duration = cumulative_detected
        best_error = float("inf")
        for split in range(minimum_split, maximum_split + 1):
            running_duration += span_durations[split - 1]
            error = abs(running_duration - desired_detected)
            if error < best_error:
                best_error = error
                best_split = split
        start = spans[current_span_index][0]
        end = spans[best_split - 1][1]
        merged.append((start, max(0.01, end - start)))
        cumulative_detected = sum(span_durations[:best_split])
        current_span_index = best_split

    start = spans[current_span_index][0]
    end = spans[-1][1]
    merged.append((start, max(0.01, end - start)))
    return merged


def _build_detected_envelope_boundaries(
    *,
    phrase_plan: list[PhraseTimingChunk],
    start_seconds: float,
    duration_seconds: float,
) -> list[tuple[float, float]]:
    total_weight = sum(max(chunk.target_speech_seconds, 0.05) for chunk in phrase_plan) or float(len(phrase_plan))
    boundaries: list[tuple[float, float]] = []
    cursor = start_seconds
    remaining_duration = max(0.01, duration_seconds)
    remaining_weight = total_weight
    for index, chunk in enumerate(phrase_plan):
        weight = max(chunk.target_speech_seconds, 0.05)
        if index == len(phrase_plan) - 1:
            chunk_duration = remaining_duration
        else:
            chunk_duration = duration_seconds * (weight / remaining_weight)
            chunk_duration = min(max(0.01, chunk_duration), remaining_duration)
        boundaries.append((cursor, max(0.01, chunk_duration)))
        cursor += chunk_duration
        remaining_duration = max(0.01, (start_seconds + duration_seconds) - cursor)
        remaining_weight -= weight
    return boundaries


def _load_pcm_mono(path: Path) -> tuple[array, int]:
    with wave.open(str(path), "rb") as handle:
        sample_rate = handle.getframerate()
        sample_width = handle.getsampwidth()
        channels = handle.getnchannels()
        if sample_width != 2:
            raise RuntimeError(f"Expected 16-bit PCM WAV for phrase alignment, got sample width {sample_width}.")
        frames = handle.readframes(handle.getnframes())

    samples = array("h")
    samples.frombytes(frames)
    if channels == 2:
        mono = array("h")
        for index in range(0, len(samples), 2):
            left = samples[index]
            right = samples[index + 1] if index + 1 < len(samples) else left
            mono.append(int((left + right) / 2))
        samples = mono
    elif channels != 1:
        raise RuntimeError(f"Unsupported WAV channel count for phrase alignment: {channels}")
    return samples, sample_rate


def _probe_wav_duration_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as handle:
        frame_rate = handle.getframerate()
        if frame_rate <= 0:
            return 0.0
        return handle.getnframes() / frame_rate


def _safe_probe_chunk_duration(path: Path) -> float:
    try:
        return probe_duration_seconds(path)
    except (KeyError, ValueError, subprocess.CalledProcessError, wave.Error):
        return _probe_wav_duration_seconds(path)


def _write_pcm_mono(path: Path, samples: array, sample_rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(samples.tobytes())


def _measure_audio_window_metrics(
    path: Path,
    *,
    start_seconds: float = 0.0,
    end_seconds: float | None = None,
) -> dict[str, float]:
    samples, sample_rate = _load_pcm_mono(path)
    if not samples:
        return {"duration_seconds": 0.0, "rms": 0.0, "active_rms": 0.0, "peak_rms": 0.0}

    start_index = max(0, int(round(start_seconds * sample_rate)))
    end_index = len(samples) if end_seconds is None else min(len(samples), int(round(end_seconds * sample_rate)))
    if end_index <= start_index:
        return {"duration_seconds": 0.0, "rms": 0.0, "active_rms": 0.0, "peak_rms": 0.0}

    window = samples[start_index:end_index]
    normalized = [sample / 32768.0 for sample in window]
    if not normalized:
        return {"duration_seconds": 0.0, "rms": 0.0, "active_rms": 0.0, "peak_rms": 0.0}

    rms = math.sqrt(sum(sample * sample for sample in normalized) / len(normalized))
    peak_rms = max(abs(sample) for sample in normalized)

    frame_size = max(1, int(round(sample_rate * 0.02)))
    frame_rms: list[float] = []
    for frame_start in range(0, len(normalized), frame_size):
        frame = normalized[frame_start : frame_start + frame_size]
        if not frame:
            continue
        frame_rms.append(math.sqrt(sum(sample * sample for sample in frame) / len(frame)))
    if not frame_rms:
        active_rms = rms
    else:
        threshold = max(0.01, max(frame_rms) * 0.2)
        active_frames = [value for value in frame_rms if value >= threshold]
        active_rms = statistics.mean(active_frames) if active_frames else rms

    return {
        "duration_seconds": (end_index - start_index) / sample_rate,
        "rms": rms,
        "active_rms": active_rms,
        "peak_rms": peak_rms,
    }


def _merge_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged = [ordered[0]]
    for start, end in ordered[1:]:
        previous_start, previous_end = merged[-1]
        if start <= previous_end:
            merged[-1] = (previous_start, max(previous_end, end))
            continue
        merged.append((start, end))
    return merged


def _estimate_background_gain(
    *,
    reference_source_audio_path: Path,
    background_audio_path: Path,
    segment_audio_inputs: list[SegmentMixInput],
    fallback_gain: float,
) -> tuple[float, dict[str, Any]]:
    source_duration = probe_duration_seconds(reference_source_audio_path)
    speech_intervals = _merge_intervals(
        [
            (
                max(0.0, item.offset_seconds),
                max(item.offset_seconds, item.reference_end_seconds or item.offset_seconds),
            )
            for item in segment_audio_inputs
        ]
    )
    non_speech_windows: list[tuple[float, float]] = []
    cursor = 0.0
    for start, end in speech_intervals:
        if start - cursor >= 0.35:
            non_speech_windows.append((cursor, start))
        cursor = max(cursor, end)
    if source_duration - cursor >= 0.35:
        non_speech_windows.append((cursor, source_duration))

    candidate_ratios: list[float] = []
    for start, end in non_speech_windows:
        source_metrics = _measure_audio_window_metrics(
            reference_source_audio_path,
            start_seconds=start,
            end_seconds=end,
        )
        background_metrics = _measure_audio_window_metrics(
            background_audio_path,
            start_seconds=start,
            end_seconds=end,
        )
        if source_metrics["rms"] <= 0.0 or background_metrics["rms"] <= 0.0:
            continue
        ratio = source_metrics["rms"] / background_metrics["rms"]
        candidate_ratios.append(_clamp(ratio, 0.1, 2.5))

    if not candidate_ratios:
        return fallback_gain, {
            "mode": "fallback",
            "window_count": 0,
            "applied_gain": round(fallback_gain, 4),
        }

    estimated_gain = _clamp(statistics.median(candidate_ratios), 0.1, 2.5)
    return estimated_gain, {
        "mode": "measured-nonspeech",
        "window_count": len(candidate_ratios),
        "candidate_ratios": [round(value, 4) for value in candidate_ratios],
        "applied_gain": round(estimated_gain, 4),
    }


def build_overlap_aware_mix_inputs(
    segments: list[tuple[str, float, float]],
    *,
    overlap_gain_reduction: float,
) -> list[SegmentMixInput]:
    inputs: list[SegmentMixInput] = []
    for index, (uri, start_seconds, end_seconds) in enumerate(segments):
        overlap_count = 0
        for other_index, (_, other_start, other_end) in enumerate(segments):
            if index == other_index:
                continue
            if start_seconds < other_end and end_seconds > other_start:
                overlap_count += 1
        gain = max(0.4, 1.0 - (overlap_gain_reduction * overlap_count))
        inputs.append(
            SegmentMixInput(
                uri=uri,
                offset_seconds=start_seconds,
                gain=round(gain, 4),
                reference_end_seconds=end_seconds,
            )
        )
    return inputs
