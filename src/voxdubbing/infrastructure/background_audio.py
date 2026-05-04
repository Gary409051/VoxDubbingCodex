from __future__ import annotations

import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
import wave

import numpy as np

from voxdubbing.infrastructure.rendering import FFmpegMediaComposer, RenderArtifact
from voxdubbing.infrastructure.settings import Settings
from voxdubbing.infrastructure.storage import LocalObjectStorage


@dataclass(frozen=True)
class BackgroundAudioResult:
    uri: str
    provider: str
    metadata: dict[str, str | float | int | bool]


class BackgroundAudioProvider:
    def extract_background_audio(
        self,
        *,
        job_id: str,
        input_video_uri: str,
        source_audio_uri: str,
        speech_attenuation_db: float,
    ) -> BackgroundAudioResult:
        raise NotImplementedError


class FFmpegBackgroundAudioProvider(BackgroundAudioProvider):
    def __init__(
        self,
        settings: Settings,
        storage: LocalObjectStorage,
        media_composer: FFmpegMediaComposer,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._media_composer = media_composer

    def extract_background_audio(
        self,
        *,
        job_id: str,
        input_video_uri: str,
        source_audio_uri: str,
        speech_attenuation_db: float,
    ) -> BackgroundAudioResult:
        artifact = self._media_composer.extract_background_bed(
            job_id=job_id,
            source_audio_uri=input_video_uri,
            speech_attenuation_db=speech_attenuation_db,
        )
        return BackgroundAudioResult(
            uri=artifact.uri,
            provider="ffmpeg",
            metadata={
                "mode": "ffmpeg-background-bed",
                "input_kind": "INPUT_VIDEO",
                "speech_attenuation_db": speech_attenuation_db,
            },
        )


class DemucsBackgroundAudioProvider(BackgroundAudioProvider):
    def __init__(
        self,
        settings: Settings,
        storage: LocalObjectStorage,
        media_composer: FFmpegMediaComposer,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._media_composer = media_composer

    def extract_background_audio(
        self,
        *,
        job_id: str,
        input_video_uri: str,
        source_audio_uri: str,
        speech_attenuation_db: float,
    ) -> BackgroundAudioResult:
        del source_audio_uri
        input_video_path = self._storage.uri_to_path(input_video_uri)
        workdir = self._storage.build_job_path(job_id, "artifacts/background_separation/demucs_work")
        workdir.mkdir(parents=True, exist_ok=True)
        source_program_path = workdir / "source_program.wav"
        separated_background_path = workdir / "no_vocals.wav"

        self._extract_program_audio(input_video_path, source_program_path)
        self._run_demucs(source_program_path, separated_background_path)
        artifact = self._finalize_demucs_background(job_id=job_id, separated_path=separated_background_path)
        return BackgroundAudioResult(
            uri=artifact.uri,
            provider="demucs",
            metadata={
                "mode": "demucs-background-bed",
                "input_kind": "INPUT_VIDEO",
                "model_name": self._settings.demucs_model,
                "speech_attenuation_db": speech_attenuation_db,
                "work_dir": str(workdir),
                "separated_source": str(separated_background_path),
            },
        )

    def _extract_program_audio(self, input_video_path: Path, source_program_path: Path) -> None:
        command = [
            self._settings.ffmpeg_path,
            "-y",
            "-i",
            str(input_video_path),
            "-vn",
            "-ac",
            "2",
            "-ar",
            "44100",
            "-c:a",
            "pcm_s16le",
            str(source_program_path),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)

    def _run_demucs(self, source_program_path: Path, separated_background_path: Path) -> None:
        try:
            import torch
            from demucs.apply import apply_model
            from demucs.audio import AudioFile
            from demucs.pretrained import get_model

            model = get_model(self._settings.demucs_model)
            model.cpu()
            model.eval()

            wav = AudioFile(source_program_path).read(
                streams=0,
                samplerate=model.samplerate,
                channels=model.audio_channels,
            )
            ref = wav.mean(0)
            wav = wav - ref.mean()
            wav = wav / ref.std()
            device = self._settings.demucs_device or ("cuda" if torch.cuda.is_available() else "cpu")
            sources = apply_model(
                model,
                wav[None],
                device=device,
                shifts=self._settings.demucs_shifts,
                split=True,
                overlap=0.25,
                progress=False,
                num_workers=0,
            )[0]
            sources = sources * ref.std()
            sources = sources + ref.mean()

            try:
                vocal_index = model.sources.index("vocals")
            except ValueError as exc:
                raise RuntimeError(
                    f"Demucs model {self._settings.demucs_model} does not expose a 'vocals' stem."
                ) from exc
            background = torch.zeros_like(sources[0])
            for index, stem in enumerate(sources):
                if index == vocal_index:
                    continue
                background += stem
            _write_tensor_wav(separated_background_path, background, model.samplerate)
        except Exception as exc:  # pragma: no cover - manual runtime path
            detail = str(exc).strip()
            raise RuntimeError(f"Demucs background separation failed: {detail}") from exc

    def _finalize_demucs_background(self, *, job_id: str, separated_path: Path) -> RenderArtifact:
        output_path = self._storage.build_job_path(job_id, "artifacts/background_audio.wav")
        command = [
            self._settings.ffmpeg_path,
            "-y",
            "-i",
            str(separated_path),
            "-filter:a",
            ",".join(
                [
                    "highpass=f=80",
                    "lowpass=f=7600",
                    "afftdn=nf=-24",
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


def build_background_audio_provider(
    settings: Settings,
    storage: LocalObjectStorage,
    media_composer: FFmpegMediaComposer,
) -> BackgroundAudioProvider:
    provider = (settings.background_provider or "ffmpeg").strip().lower()
    if provider == "demucs":
        return DemucsBackgroundAudioProvider(settings, storage, media_composer)
    return FFmpegBackgroundAudioProvider(settings, storage, media_composer)


def _resolve_demucs_background_path(*, demucs_output_root: Path, model_name: str, input_stem: str) -> Path:
    candidate_dir = demucs_output_root / model_name / input_stem
    candidates = (
        candidate_dir / "no_vocals.wav",
        candidate_dir / "instrumental.wav",
        candidate_dir / "other.wav",
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise RuntimeError(
        f"Demucs background output not found under {candidate_dir}. "
        "Expected one of: no_vocals.wav, instrumental.wav, other.wav"
    )


def _resolve_demucs_command(command_text: str) -> list[str]:
    command = shlex.split(command_text)
    if not command:
        raise RuntimeError("VOXDUBBING_DEMUCS_COMMAND is empty.")
    if command[0] == "python":
        command[0] = sys.executable
    return command


def _write_tensor_wav(path: Path, audio_tensor, sample_rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    waveform = audio_tensor.detach().cpu().numpy()
    waveform = np.clip(waveform, -1.0, 1.0)
    if waveform.ndim != 2:
        raise RuntimeError(f"Expected Demucs waveform shape [channels, time], got {waveform.shape}")
    pcm = (waveform * 32767.0).astype(np.int16)
    interleaved = pcm.T.reshape(-1)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(pcm.shape[0])
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(interleaved.tobytes())
