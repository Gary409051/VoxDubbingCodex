from __future__ import annotations

import math
import re
import statistics
import wave
from array import array
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ExpressionAnalysisResult:
    features: dict[str, Any]
    model_name: str


class LocalExpressionAnalyzer:
    def analyze(
        self,
        audio_path: Path,
        *,
        words: list[dict[str, Any]] | None = None,
        transcript_text: str = "",
        sentiment_hint: dict[str, Any] | None = None,
    ) -> ExpressionAnalysisResult:
        waveform, sample_rate = _load_pcm_mono(audio_path)
        features = _compute_expression_features(
            waveform,
            sample_rate=sample_rate,
            words=words or [],
            transcript_text=transcript_text,
            sentiment_hint=sentiment_hint,
        )
        return ExpressionAnalysisResult(features=features, model_name="local-expression-analyzer:v1")


def _load_pcm_mono(audio_path: Path) -> tuple[list[float], int]:
    with wave.open(str(audio_path), "rb") as wav_file:
        sample_rate = wav_file.getframerate()
        channels = wav_file.getnchannels()
        sample_width = wav_file.getsampwidth()
        frames = wav_file.readframes(wav_file.getnframes())

    if sample_width != 2:
        raise RuntimeError(f"Unsupported WAV sample width {sample_width * 8} bits for expression analysis: {audio_path}")

    samples = array("h")
    samples.frombytes(frames)
    if channels == 1:
        mono = [sample / 32768.0 for sample in samples]
    else:
        mono = []
        for index in range(0, len(samples), channels):
            mono.append(sum(samples[index : index + channels]) / (channels * 32768.0))
    return mono, sample_rate


def _compute_expression_features(
    waveform: list[float],
    *,
    sample_rate: int,
    words: list[dict[str, Any]],
    transcript_text: str,
    sentiment_hint: dict[str, Any] | None,
) -> dict[str, Any]:
    duration_seconds = len(waveform) / sample_rate if sample_rate > 0 else 0.0
    if not waveform or duration_seconds <= 0:
        return {
            "duration_seconds": round(duration_seconds, 3),
            "avg_rms": 0.0,
            "peak_rms": 0.0,
            "pitch_median_hz": None,
            "pitch_range_hz": None,
            "speaking_rate_wps": 0.0,
            "pause_leading_ms": 0,
            "pause_trailing_ms": 0,
            "voiced_ratio": 0.0,
            "energy_variability": 0.0,
            "intensity_hint": "quiet",
            "emotion_hint": _emotion_hint(sentiment_hint=sentiment_hint, intensity_hint="quiet"),
            "fish_emotion_hint": "calm",
            "tone_hint": "soft tone",
            "audio_effect_hint": None,
        }

    frame_size = max(1, int(sample_rate * 0.02))
    frames = [waveform[index : index + frame_size] for index in range(0, len(waveform), frame_size)]
    frame_rms = [_rms(frame) for frame in frames if frame]
    peak_rms = max(frame_rms) if frame_rms else 0.0
    avg_rms = sum(frame_rms) / len(frame_rms) if frame_rms else 0.0
    voice_threshold = max(0.015, peak_rms * 0.2)
    active_mask = [value >= voice_threshold for value in frame_rms]
    voiced_ratio = (sum(1 for active in active_mask if active) / len(active_mask)) if active_mask else 0.0

    leading_pause_frames = 0
    for active in active_mask:
        if active:
            break
        leading_pause_frames += 1

    trailing_pause_frames = 0
    for active in reversed(active_mask):
        if active:
            break
        trailing_pause_frames += 1

    pitch_values = [
        pitch
        for pitch in (
            _estimate_pitch(frame, sample_rate)
            for frame, active in zip(frames, active_mask, strict=False)
            if active and frame
        )
        if pitch is not None
    ]
    pitch_median = round(statistics.median(pitch_values), 1) if pitch_values else None
    pitch_range = round(max(pitch_values) - min(pitch_values), 1) if len(pitch_values) >= 2 else None

    word_count = sum(1 for word in words if str(word.get("text", "")).strip()) or len(transcript_text.split())
    active_duration = max(duration_seconds - ((leading_pause_frames + trailing_pause_frames) * frame_size / sample_rate), 0.05)
    speaking_rate_wps = round(word_count / active_duration, 3) if word_count else 0.0

    intensity_hint = _classify_intensity(avg_rms=avg_rms, peak_rms=peak_rms)
    emotion_hint = _emotion_hint(sentiment_hint=sentiment_hint, intensity_hint=intensity_hint)
    tone_hint = _tone_hint(
        avg_rms=avg_rms,
        peak_rms=peak_rms,
        intensity_hint=intensity_hint,
        speaking_rate_wps=speaking_rate_wps,
        voiced_ratio=voiced_ratio,
    )
    features = {
        "duration_seconds": round(duration_seconds, 3),
        "avg_rms": round(avg_rms, 4),
        "peak_rms": round(peak_rms, 4),
        "pitch_median_hz": pitch_median,
        "pitch_range_hz": pitch_range,
        "speaking_rate_wps": speaking_rate_wps,
        "pause_leading_ms": int(round(leading_pause_frames * frame_size * 1000 / sample_rate)),
        "pause_trailing_ms": int(round(trailing_pause_frames * frame_size * 1000 / sample_rate)),
        "voiced_ratio": round(voiced_ratio, 3),
        "energy_variability": round(statistics.pstdev(frame_rms) if len(frame_rms) >= 2 else 0.0, 4),
        "intensity_hint": intensity_hint,
        "emotion_hint": emotion_hint,
        "fish_emotion_hint": _fish_emotion_hint(
            emotion_hint=emotion_hint,
            intensity_hint=intensity_hint,
            sentiment_hint=sentiment_hint,
        ),
        "tone_hint": tone_hint,
        "audio_effect_hint": _audio_effect_hint(transcript_text),
    }
    if sentiment_hint:
        features["sentiment_hint"] = sentiment_hint
    return features


def _rms(samples: list[float]) -> float:
    if not samples:
        return 0.0
    return math.sqrt(sum(sample * sample for sample in samples) / len(samples))


def _estimate_pitch(samples: list[float], sample_rate: int) -> float | None:
    if len(samples) < 2:
        return None
    zero_crossings = 0
    previous = samples[0]
    for sample in samples[1:]:
        if (previous <= 0 < sample) or (previous >= 0 > sample):
            zero_crossings += 1
        previous = sample
    if zero_crossings < 2:
        return None
    pitch = sample_rate * zero_crossings / (2 * len(samples))
    if 60.0 <= pitch <= 400.0:
        return pitch
    return None


def _classify_intensity(*, avg_rms: float, peak_rms: float) -> str:
    if peak_rms < 0.03 and avg_rms < 0.015:
        return "quiet"
    if peak_rms > 0.18 or avg_rms > 0.08:
        return "strong"
    return "medium"


def _emotion_hint(*, sentiment_hint: dict[str, Any] | None, intensity_hint: str) -> str:
    sentiment_label = str((sentiment_hint or {}).get("label") or "").upper()
    if sentiment_label == "POSITIVE":
        return "excited" if intensity_hint == "strong" else "warm"
    if sentiment_label == "NEGATIVE":
        return "tense" if intensity_hint != "quiet" else "somber"
    if intensity_hint == "strong":
        return "emphatic"
    if intensity_hint == "quiet":
        return "calm"
    return "neutral"


def _fish_emotion_hint(
    *,
    emotion_hint: str,
    intensity_hint: str,
    sentiment_hint: dict[str, Any] | None,
) -> str | None:
    normalized_emotion = str(emotion_hint or "").strip().lower()
    sentiment_label = str((sentiment_hint or {}).get("label") or "").upper()
    if normalized_emotion == "excited":
        return "excited"
    if normalized_emotion == "warm":
        return "empathetic" if sentiment_label == "NEGATIVE" else "relaxed"
    if normalized_emotion == "tense":
        return "frustrated" if intensity_hint == "strong" else "anxious"
    if normalized_emotion == "somber":
        return "sad"
    if normalized_emotion == "calm":
        return "calm"
    if normalized_emotion == "emphatic":
        return "determined" if sentiment_label == "NEGATIVE" else "confident"
    if sentiment_label == "POSITIVE":
        return "confident" if intensity_hint != "quiet" else "relaxed"
    if sentiment_label == "NEGATIVE":
        return "frustrated" if intensity_hint == "strong" else "worried"
    return None


def _tone_hint(
    *,
    avg_rms: float,
    peak_rms: float,
    intensity_hint: str,
    speaking_rate_wps: float,
    voiced_ratio: float,
) -> str | None:
    if peak_rms < 0.035 and avg_rms < 0.012 and voiced_ratio <= 0.55:
        return "whispering"
    if peak_rms > 0.24 or avg_rms > 0.1:
        return "shouting"
    if speaking_rate_wps >= 3.7:
        return "in a hurry tone"
    if intensity_hint == "quiet":
        return "soft tone"
    return None


def _audio_effect_hint(transcript_text: str) -> str | None:
    normalized = str(transcript_text or "").strip().lower()
    if not normalized:
        return None

    patterns = [
        ("laughing", r"(?:\bha(?:\s|-)?ha\b|\bhaha+\b|哈\s*哈|哈哈+)"),
        ("chuckling", r"(?:\bheh(?:\s|-)?heh\b|\bhehe+\b)"),
        ("sighing", r"(?:\bsigh(?:ing)?\b|唉|哎)"),
        ("groaning", r"(?:\bugh\b|\bgroan(?:ing)?\b)"),
        ("panting", r"(?:\bhuff\b|\bpuff\b|\bpant(?:ing)?\b)"),
        ("gasping", r"(?:\bgasp(?:ing)?\b)"),
        ("yawning", r"(?:\byawn(?:ing)?\b)"),
    ]
    for effect, pattern in patterns:
        if re.search(pattern, normalized):
            return effect
    return None
