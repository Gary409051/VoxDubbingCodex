from __future__ import annotations

import hashlib
import json
import wave
from pathlib import Path
from typing import Any

from voxdubbing.infrastructure.models import MediaAsset, Segment, Speaker
from voxdubbing.infrastructure.storage import LocalObjectStorage


_SPEAKER_COLORS = (
    "#2563eb",
    "#dc2626",
    "#059669",
    "#7c3aed",
    "#ea580c",
    "#0891b2",
    "#ca8a04",
    "#db2777",
)


def default_diarization_review_payload() -> dict[str, Any]:
    return {
        "expected_speaker_count": None,
        "user_confirmed": False,
        "speaker_hints": [],
        "boundary_hints": [],
        "optional_tags": {},
        "notes": "",
    }


def load_latest_json_asset(
    storage: LocalObjectStorage,
    assets: list[MediaAsset],
) -> dict[str, Any] | None:
    if not assets:
        return None
    latest_asset = sorted(assets, key=lambda item: item.created_at)[-1]
    return json.loads(storage.uri_to_path(latest_asset.uri).read_text(encoding="utf-8"))


def build_diarization_preview_payload(
    *,
    job_id: str,
    source_audio_uri: str | None,
    source_audio_path: Path | None,
    source_duration_seconds: float,
    speakers: list[Speaker],
    segments: list[Segment],
    origin: str,
    review_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    review_payload = review_payload or default_diarization_review_payload()
    speaker_labels = {
        speaker.speaker_id: (
            str(speaker.metadata_json.get("display_label") or speaker.label or speaker.speaker_id)
        )
        for speaker in speakers
    }
    speaker_entries: list[dict[str, Any]] = []
    segments_by_speaker: dict[str, list[Segment]] = {}
    for segment in segments:
        if segment.speaker_id:
            segments_by_speaker.setdefault(segment.speaker_id, []).append(segment)

    for speaker in sorted(speakers, key=lambda item: speaker_labels.get(item.speaker_id, item.label)):
        speaker_segments = segments_by_speaker.get(speaker.speaker_id, [])
        total_duration_seconds = sum(max(segment.end_seconds - segment.start_seconds, 0.0) for segment in speaker_segments)
        speaker_entries.append(
            {
                "speaker_id": speaker.speaker_id,
                "label": speaker_labels.get(speaker.speaker_id, speaker.label),
                "color": speaker_color_token(speaker.speaker_id, speaker.label),
                "segment_count": len(speaker_segments),
                "total_duration_seconds": round(total_duration_seconds, 3),
                "metadata": {
                    "mode": speaker.metadata_json.get("mode"),
                    "voice_profile": speaker.metadata_json.get("voice_profile"),
                    "user_review": speaker.metadata_json.get("user_review"),
                },
            }
        )

    segment_entries = []
    for segment in sorted(segments, key=lambda item: (item.start_seconds, item.end_seconds)):
        label = speaker_labels.get(segment.speaker_id or "", "unknown")
        segment_entries.append(
            {
                "segment_id": segment.segment_id,
                "speaker_id": segment.speaker_id,
                "speaker_label": label,
                "start_seconds": round(segment.start_seconds, 3),
                "end_seconds": round(segment.end_seconds, 3),
                "duration_seconds": round(max(segment.end_seconds - segment.start_seconds, 0.0), 3),
                "overlap": segment.overlap,
                "color": speaker_color_token(segment.speaker_id, label),
                "metadata": {
                    "speaker_label": segment.metadata_json.get("speaker_label"),
                    "speaker_refinement": segment.metadata_json.get("speaker_refinement"),
                    "user_review": segment.metadata_json.get("user_review"),
                },
            }
        )

    return {
        "job_id": job_id,
        "origin": origin,
        "source_audio_uri": source_audio_uri,
        "duration_seconds": round(source_duration_seconds, 3),
        "waveform": build_waveform_preview(source_audio_path, duration_seconds=source_duration_seconds),
        "speakers": speaker_entries,
        "segments": segment_entries,
        "review": review_payload,
        "summary": {
            "speaker_count": len(speakers),
            "segment_count": len(segments),
            "overlap_segment_count": sum(1 for segment in segments if segment.overlap),
        },
    }


def build_waveform_preview(
    audio_path: Path | None,
    *,
    duration_seconds: float,
    bucket_count: int = 640,
) -> dict[str, Any]:
    if audio_path is None or not audio_path.exists():
        return {
            "bucket_count": bucket_count,
            "duration_seconds": round(duration_seconds, 3),
            "points": [],
        }

    with wave.open(str(audio_path), "rb") as wav_file:
        frame_count = wav_file.getnframes()
        channels = wav_file.getnchannels()
        sample_width = wav_file.getsampwidth()
        sample_rate = wav_file.getframerate()
        raw = wav_file.readframes(frame_count)

    if sample_width != 2 or frame_count == 0:
        return {
            "bucket_count": bucket_count,
            "duration_seconds": round(duration_seconds, 3),
            "sample_rate_hz": sample_rate if sample_width == 2 else None,
            "points": [],
        }

    sample_count = frame_count * channels
    samples = memoryview(raw).cast("h")
    mono: list[int]
    if channels == 1:
        mono = [abs(int(value)) for value in samples]
    else:
        mono = []
        for index in range(0, sample_count, channels):
            window = samples[index : index + channels]
            mono.append(int(sum(abs(int(value)) for value in window) / len(window)))

    if not mono:
        points: list[float] = []
    else:
        bucket_size = max(len(mono) / bucket_count, 1.0)
        points = []
        for bucket_index in range(bucket_count):
            start = int(bucket_index * bucket_size)
            end = int((bucket_index + 1) * bucket_size)
            if start >= len(mono):
                points.append(0.0)
                continue
            window = mono[start : max(end, start + 1)]
            peak = max(window) if window else 0
            points.append(round(min(peak / 32768.0, 1.0), 4))

    return {
        "bucket_count": bucket_count,
        "duration_seconds": round(duration_seconds, 3),
        "sample_rate_hz": sample_rate,
        "points": points,
    }


def speaker_color_token(speaker_id: str | None, label: str | None) -> str:
    basis = (speaker_id or label or "unknown").encode("utf-8")
    digest = hashlib.sha256(basis).digest()
    return _SPEAKER_COLORS[digest[0] % len(_SPEAKER_COLORS)]
