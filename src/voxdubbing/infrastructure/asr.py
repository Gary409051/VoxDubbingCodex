from __future__ import annotations

import importlib
import wave
from array import array
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voxdubbing.infrastructure.settings import Settings


@dataclass(frozen=True)
class ASRResult:
    source_text: str
    language: str | None
    confidence: float
    words: list[dict[str, Any]]
    raw_segments: list[dict[str, Any]]
    model_name: str


class WhisperXTranscriber:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._whisperx_module = None
        self._models: dict[str | None, Any] = {}
        self._aligners: dict[str, tuple[Any, dict[str, Any]]] = {}

    def transcribe(self, audio_path: Path, *, language: str | None = None) -> ASRResult:
        if _wav_is_effectively_silent(audio_path):
            return ASRResult(
                source_text="",
                language=language,
                confidence=0.0,
                words=[],
                raw_segments=[],
                model_name=f"whisperx:{self._settings.whisperx_model}:silence-skip",
            )
        whisperx = self._load_whisperx()
        model = self._get_model(language)

        audio = whisperx.load_audio(str(audio_path))
        result = model.transcribe(audio, batch_size=self._settings.whisperx_batch_size)
        result_language = result.get("language") or language
        aligned = self._align_if_possible(whisperx, result, audio, result_language)

        segments = aligned.get("segments", result.get("segments", []))
        words = aligned.get("word_segments") or _flatten_words_from_segments(segments)
        source_text = " ".join(
            segment.get("text", "").strip() for segment in segments if segment.get("text", "").strip()
        ).strip()
        confidence = _average_confidence(segments)

        return ASRResult(
            source_text=source_text,
            language=result_language,
            confidence=confidence,
            words=words,
            raw_segments=segments,
            model_name=f"whisperx:{self._settings.whisperx_model}",
        )

    def _load_whisperx(self):
        if self._whisperx_module is None:
            try:
                self._whisperx_module = importlib.import_module("whisperx")
            except ModuleNotFoundError as exc:
                raise RuntimeError(
                    "WhisperX is not installed. Install it with `pip install -e .[asr]` before running the ASR stage."
                ) from exc
        return self._whisperx_module

    def _get_model(self, language: str | None):
        if language not in self._models:
            whisperx = self._load_whisperx()
            self._models[language] = whisperx.load_model(
                self._settings.whisperx_model,
                self._settings.whisperx_device,
                compute_type=self._settings.whisperx_compute_type,
                language=language,
            )
        return self._models[language]

    def _align_if_possible(self, whisperx, result: dict[str, Any], audio, language: str | None) -> dict[str, Any]:
        if not result.get("segments") or not language:
            return result
        try:
            align_model, metadata = self._get_aligner(language)
        except Exception:
            return result
        try:
            return whisperx.align(
                result["segments"],
                align_model,
                metadata,
                audio,
                self._settings.whisperx_device,
                return_char_alignments=False,
            )
        except Exception:
            return result

    def _get_aligner(self, language: str):
        if language not in self._aligners:
            whisperx = self._load_whisperx()
            self._aligners[language] = whisperx.load_align_model(
                language_code=language,
                device=self._settings.whisperx_device,
            )
        return self._aligners[language]


def _flatten_words_from_segments(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for segment in segments:
        words.extend(segment.get("words", []))
    return words


def _average_confidence(segments: list[dict[str, Any]]) -> float:
    scores = [float(segment["avg_logprob"]) for segment in segments if segment.get("avg_logprob") is not None]
    if not scores:
        return 0.0
    return sum(scores) / len(scores)


def _wav_is_effectively_silent(audio_path: Path) -> bool:
    with wave.open(str(audio_path), "rb") as wav_file:
        sample_width = wav_file.getsampwidth()
        frame_count = wav_file.getnframes()
        if frame_count == 0:
            return True
        if sample_width != 2:
            return False
        frames = wav_file.readframes(frame_count)

    samples = array("h")
    samples.frombytes(frames)
    if not samples:
        return True

    peak = max(abs(sample) for sample in samples) / 32768.0
    rms = (sum((sample / 32768.0) ** 2 for sample in samples) / len(samples)) ** 0.5
    return peak < 0.003 and rms < 0.0008
