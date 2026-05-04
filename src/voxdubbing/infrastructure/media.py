from __future__ import annotations

import io
import json
import math
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path

from voxdubbing.infrastructure.settings import Settings
from voxdubbing.infrastructure.storage import LocalObjectStorage


@dataclass(frozen=True)
class AudioArtifact:
    path: Path
    uri: str
    duration_seconds: float


class FFmpegAudioExtractor:
    def __init__(self, settings: Settings, storage: LocalObjectStorage):
        self._ffmpeg_path = settings.ffmpeg_path
        self._ffprobe_path = settings.ffprobe_path
        self._storage = storage

    def extract_job_audio(self, *, job_id: str, input_uri: str) -> AudioArtifact:
        input_path = self._storage.uri_to_path(input_uri)
        if not input_path.exists():
            raise RuntimeError(f"Input video file does not exist: {input_path}")
        output_path = self._storage.build_job_path(job_id, "artifacts/source_audio.wav")
        self._run_ffmpeg(
            [
                self._ffmpeg_path,
                "-y",
                "-i",
                str(input_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(output_path),
            ]
        )
        duration = self.probe_duration(output_path)
        return AudioArtifact(path=output_path, uri=self._storage.path_to_uri(output_path), duration_seconds=duration)

    def extract_segment_audio(
        self,
        *,
        job_id: str,
        source_audio_uri: str,
        segment_id: str,
        start_seconds: float,
        end_seconds: float,
        padding_seconds: float = 0.0,
    ) -> AudioArtifact:
        source_audio_path = self._storage.uri_to_path(source_audio_uri)
        output_path = self._storage.build_job_path(job_id, f"artifacts/source_segments/{segment_id}.wav")
        start = max(0.0, start_seconds - padding_seconds)
        duration = max(0.05, (end_seconds - start_seconds) + (padding_seconds * 2))
        self._run_ffmpeg(
            [
                self._ffmpeg_path,
                "-y",
                "-ss",
                f"{start:.3f}",
                "-t",
                f"{duration:.3f}",
                "-i",
                str(source_audio_path),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(output_path),
            ]
        )
        actual_duration = self.probe_duration(output_path)
        return AudioArtifact(path=output_path, uri=self._storage.path_to_uri(output_path), duration_seconds=actual_duration)

    def probe_duration(self, path: Path) -> float:
        result = subprocess.run(
            [
                self._ffprobe_path,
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
        return float(payload["format"]["duration"])

    def _run_ffmpeg(self, command: list[str]) -> None:
        try:
            subprocess.run(command, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as exc:
            stderr = (exc.stderr or "").strip()
            stdout = (exc.stdout or "").strip()
            detail_parts = [f"exit status {exc.returncode}"]
            if stderr:
                detail_parts.append(f"stderr: {stderr}")
            if stdout:
                detail_parts.append(f"stdout: {stdout}")
            command_text = " ".join(command)
            raise RuntimeError(f"ffmpeg command failed ({'; '.join(detail_parts)}): {command_text}") from exc


def build_stub_wav_bytes(
    *,
    duration_seconds: float,
    sample_rate_hz: int = 16000,
    frequency_hz: float = 440.0,
    amplitude: float = 0.18,
) -> bytes:
    clamped_duration = max(duration_seconds, 0.05)
    total_frames = max(1, int(sample_rate_hz * clamped_duration))
    frame_data = bytearray()

    for frame_index in range(total_frames):
        sample = amplitude * math.sin((2.0 * math.pi * frequency_hz * frame_index) / sample_rate_hz)
        pcm_value = int(max(-1.0, min(1.0, sample)) * 32767)
        frame_data.extend(pcm_value.to_bytes(2, byteorder="little", signed=True))

    with io.BytesIO() as buffer:
        with wave.open(buffer, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate_hz)
            wav_file.writeframes(bytes(frame_data))
        return buffer.getvalue()
