from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib import error, request

from voxdubbing.infrastructure.asr import ASRResult, _wav_is_effectively_silent
from voxdubbing.infrastructure.settings import Settings


@dataclass(frozen=True)
class AssemblyAIUtterance:
    speaker_label: str | None
    start_seconds: float
    end_seconds: float
    text: str
    confidence: float
    words: list[dict[str, Any]]
    metadata: dict[str, Any]


@dataclass(frozen=True)
class AssemblyAISpeechResult:
    transcript_id: str
    model_name: str
    utterances: list[AssemblyAIUtterance]
    raw_response: dict[str, Any]


class AssemblyAISpeechAnalyzer:
    def __init__(self, settings: Settings):
        api_key = settings.assemblyai_api_key
        if not api_key:
            raise RuntimeError(
                "AssemblyAI speech analysis is configured, but no API key was found. "
                "Set `VOXDUBBING_ASSEMBLYAI_API_KEY` or `ASSEMBLYAI_API_KEY`."
            )
        self._api_key = api_key
        self._base_url = settings.assemblyai_api_base_url.rstrip("/")
        self._speech_models = settings.assemblyai_speech_models
        self._language_detection = settings.assemblyai_language_detection
        self._enable_sentiment_analysis = settings.assemblyai_enable_sentiment_analysis
        self._poll_interval_seconds = settings.assemblyai_poll_interval_seconds
        self._speakers_expected = settings.assemblyai_speakers_expected
        self._prompt = settings.assemblyai_prompt
        self._timeout_seconds = settings.translation_timeout_seconds

    def analyze(self, audio_path: Path, *, language_code: str | None = None) -> AssemblyAISpeechResult:
        upload_url = self._upload(audio_path)
        transcript_id = self._submit_transcript(upload_url, language_code=language_code)
        payload = self._poll_until_complete(transcript_id)
        return _parse_transcript_payload(payload)

    def _upload(self, audio_path: Path) -> str:
        req = request.Request(
            f"{self._base_url}/v2/upload",
            data=audio_path.read_bytes(),
            headers={"Authorization": self._api_key},
            method="POST",
        )
        body = self._request_json(req)
        try:
            return str(body["upload_url"])
        except KeyError as exc:
            raise RuntimeError(f"AssemblyAI upload response did not contain upload_url: {body}") from exc

    def _submit_transcript(self, upload_url: str, *, language_code: str | None) -> str:
        payload: dict[str, Any] = {
            "audio_url": upload_url,
            "speech_models": list(self._speech_models),
            "speaker_labels": True,
            "sentiment_analysis": self._enable_sentiment_analysis,
        }
        if self._speakers_expected is not None:
            payload["speakers_expected"] = self._speakers_expected
        if self._prompt:
            payload["prompt"] = self._prompt
        if self._language_detection:
            payload["language_detection"] = True
        elif language_code:
            payload["language_code"] = language_code

        body = self._submit_with_fallbacks(payload)

        try:
            return str(body["id"])
        except KeyError as exc:
            raise RuntimeError(f"AssemblyAI transcript submission response did not contain id: {body}") from exc

    def _submit_with_fallbacks(self, payload: dict[str, Any]) -> dict[str, Any]:
        attempts = [dict(payload)]

        if "universal-3-pro" in [str(model).lower() for model in payload.get("speech_models") or []]:
            universal_2_payload = dict(payload)
            universal_2_payload["speech_models"] = ["universal-2"]
            attempts.append(universal_2_payload)

        seen_signatures: set[str] = set()
        last_exc: RuntimeError | None = None
        while attempts:
            current_payload = attempts.pop(0)
            signature = json.dumps(current_payload, sort_keys=True)
            if signature in seen_signatures:
                continue
            seen_signatures.add(signature)
            try:
                return self._submit_transcript_payload(current_payload)
            except RuntimeError as exc:
                last_exc = exc
                if _should_retry_without_sentiment(exc, current_payload):
                    without_sentiment = dict(current_payload)
                    without_sentiment["sentiment_analysis"] = False
                    attempts.insert(0, without_sentiment)
                elif _should_retry_with_universal_2(exc, current_payload):
                    fallback_payload = dict(current_payload)
                    fallback_payload["speech_models"] = ["universal-2"]
                    attempts.insert(0, fallback_payload)

        assert last_exc is not None
        raise last_exc

    def _submit_transcript_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        req = request.Request(
            f"{self._base_url}/v2/transcript",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": self._api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        return self._request_json(req)

    def _poll_until_complete(self, transcript_id: str) -> dict[str, Any]:
        while True:
            req = request.Request(
                f"{self._base_url}/v2/transcript/{transcript_id}",
                headers={"Authorization": self._api_key},
                method="GET",
            )
            body = self._request_json(req)
            status = str(body.get("status", "")).lower()
            if status == "completed":
                return body
            if status == "error":
                raise RuntimeError(f"AssemblyAI transcription failed: {body.get('error', body)}")
            time.sleep(self._poll_interval_seconds)

    def _request_json(self, req: request.Request) -> dict[str, Any]:
        try:
            with request.urlopen(req, timeout=self._timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"AssemblyAI request failed: HTTP {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"AssemblyAI request failed: {exc.reason}") from exc


class AssemblyAITranscriber:
    def __init__(self, settings: Settings):
        api_key = settings.assemblyai_api_key
        if not api_key:
            raise RuntimeError(
                "AssemblyAI ASR is configured, but no API key was found. "
                "Set `VOXDUBBING_ASSEMBLYAI_API_KEY` or `ASSEMBLYAI_API_KEY`."
            )
        self._api_key = api_key
        self._base_url = settings.assemblyai_api_base_url.rstrip("/")
        self._speech_models = settings.assemblyai_speech_models
        self._language_detection = settings.assemblyai_language_detection
        self._prompt = settings.assemblyai_prompt
        self._poll_interval_seconds = settings.assemblyai_poll_interval_seconds
        self._timeout_seconds = settings.translation_timeout_seconds

    def transcribe(self, audio_path: Path, *, language: str | None = None) -> ASRResult:
        if _wav_is_effectively_silent(audio_path):
            return ASRResult(
                source_text="",
                language=language,
                confidence=0.0,
                words=[],
                raw_segments=[],
                model_name="assemblyai:silence-skip",
            )

        upload_url = self._upload(audio_path)
        transcript_id = self._submit_transcript(upload_url, language_code=language)
        payload = self._poll_until_complete(transcript_id)
        words = [_normalize_word(word) for word in payload.get("words") or []]
        text = str(payload.get("text", "")).strip()
        confidence = float(payload.get("confidence") or 0.0)
        model_name = str(payload.get("speech_model_used") or ",".join(payload.get("speech_models") or []))
        return ASRResult(
            source_text=text,
            language=str(payload.get("language_code") or language) if (payload.get("language_code") or language) else None,
            confidence=confidence,
            words=words,
            raw_segments=payload.get("utterances") or payload.get("chapters") or [],
            model_name=f"assemblyai:{model_name}",
        )

    def _upload(self, audio_path: Path) -> str:
        req = request.Request(
            f"{self._base_url}/v2/upload",
            data=audio_path.read_bytes(),
            headers={"Authorization": self._api_key},
            method="POST",
        )
        body = self._request_json(req)
        try:
            return str(body["upload_url"])
        except KeyError as exc:
            raise RuntimeError(f"AssemblyAI upload response did not contain upload_url: {body}") from exc

    def _submit_transcript(self, upload_url: str, *, language_code: str | None) -> str:
        payload: dict[str, Any] = {
            "audio_url": upload_url,
            "speech_models": list(self._speech_models),
            "speaker_labels": False,
            "sentiment_analysis": False,
        }
        if self._prompt:
            payload["prompt"] = self._prompt
        if self._language_detection:
            payload["language_detection"] = True
        elif language_code:
            payload["language_code"] = language_code
        body = self._submit_transcript_payload(payload)
        try:
            return str(body["id"])
        except KeyError as exc:
            raise RuntimeError(f"AssemblyAI transcript submission response did not contain id: {body}") from exc

    def _submit_transcript_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        req = request.Request(
            f"{self._base_url}/v2/transcript",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": self._api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        return self._request_json(req)

    def _poll_until_complete(self, transcript_id: str) -> dict[str, Any]:
        while True:
            req = request.Request(
                f"{self._base_url}/v2/transcript/{transcript_id}",
                headers={"Authorization": self._api_key},
                method="GET",
            )
            body = self._request_json(req)
            status = str(body.get("status", "")).lower()
            if status == "completed":
                return body
            if status == "error":
                raise RuntimeError(f"AssemblyAI transcription failed: {body.get('error', body)}")
            time.sleep(self._poll_interval_seconds)

    def _request_json(self, req: request.Request) -> dict[str, Any]:
        try:
            with request.urlopen(req, timeout=self._timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"AssemblyAI request failed: HTTP {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"AssemblyAI request failed: {exc.reason}") from exc


def _parse_transcript_payload(payload: dict[str, Any]) -> AssemblyAISpeechResult:
    sentiments = payload.get("sentiment_analysis_results") or []
    utterances: list[AssemblyAIUtterance] = []
    for utterance in payload.get("utterances") or []:
        start_ms = int(utterance.get("start", 0))
        end_ms = int(utterance.get("end", start_ms))
        words = [_normalize_word(word) for word in utterance.get("words") or []]
        metadata = {
            "provider": "assemblyai",
            "speaker": utterance.get("speaker"),
            "sentiment": _match_sentiment(sentiments, start_ms, end_ms),
            "event_tags": list(utterance.get("event_tags") or utterance.get("paralanguage_events") or utterance.get("paralinguistic_events") or []),
        }
        for key in ("emotion", "emotion_label", "emotion_tags", "style", "delivery"):
            if utterance.get(key) is not None:
                metadata[key] = utterance.get(key)
        utterances.append(
            AssemblyAIUtterance(
                speaker_label=str(utterance["speaker"]) if utterance.get("speaker") is not None else None,
                start_seconds=round(start_ms / 1000.0, 3),
                end_seconds=round(end_ms / 1000.0, 3),
                text=str(utterance.get("text", "")).strip(),
                confidence=float(utterance.get("confidence", payload.get("confidence", 0.0)) or 0.0),
                words=words,
                metadata=metadata,
            )
        )

    return AssemblyAISpeechResult(
        transcript_id=str(payload.get("id", "")),
        model_name=str(payload.get("speech_model_used") or ",".join(payload.get("speech_models") or [])),
        utterances=utterances,
        raw_response=payload,
    )


def project_speech_result_to_segment_asr(
    speech_result: AssemblyAISpeechResult,
    *,
    segment_start_seconds: float,
    segment_end_seconds: float,
) -> ASRResult:
    overlapping_utterances = [
        utterance
        for utterance in speech_result.utterances
        if utterance.end_seconds > segment_start_seconds and utterance.start_seconds < segment_end_seconds
    ]
    overlapping_words: list[dict[str, Any]] = []
    for utterance in overlapping_utterances:
        for word in utterance.words:
            if word.get("start_seconds") is not None and word.get("end_seconds") is not None:
                start_seconds = float(word["start_seconds"])
                end_seconds = float(word["end_seconds"])
            else:
                start = word.get("start")
                end = word.get("end")
                if start is None or end is None:
                    continue
                start_seconds = float(start) / 1000.0 if float(start) > 100 else float(start)
                end_seconds = float(end) / 1000.0 if float(end) > 100 else float(end)
            if end_seconds <= segment_start_seconds or start_seconds >= segment_end_seconds:
                continue
            normalized = dict(word)
            normalized["start_seconds"] = round(max(start_seconds - segment_start_seconds, 0.0), 3)
            normalized["end_seconds"] = round(max(end_seconds - segment_start_seconds, 0.0), 3)
            overlapping_words.append(normalized)

    if overlapping_words:
        text = " ".join(
            str(word.get("text") or word.get("word") or "").strip()
            for word in overlapping_words
            if str(word.get("text") or word.get("word") or "").strip()
        ).strip()
    else:
        text = " ".join(utterance.text for utterance in overlapping_utterances if utterance.text).strip()

    if not text:
        text = ""

    confidences = [
        float(word.get("confidence"))
        for word in overlapping_words
        if word.get("confidence") is not None
    ]
    if not confidences:
        confidences = [utterance.confidence for utterance in overlapping_utterances if utterance.confidence is not None]
    confidence = round(sum(confidences) / len(confidences), 4) if confidences else 0.0

    return ASRResult(
        source_text=text,
        language=str(speech_result.raw_response.get("language_code") or "") or None,
        confidence=confidence,
        words=overlapping_words,
        raw_segments=[utterance.metadata for utterance in overlapping_utterances],
        model_name=f"assemblyai:{speech_result.model_name}",
    )


def _normalize_word(word: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(word)
    if "start" in normalized:
        normalized["start_seconds"] = round(float(normalized["start"]) / 1000.0, 3)
    if "end" in normalized:
        normalized["end_seconds"] = round(float(normalized["end"]) / 1000.0, 3)
    return normalized


def _match_sentiment(sentiments: list[dict[str, Any]], start_ms: int, end_ms: int) -> dict[str, Any] | None:
    best_match: dict[str, Any] | None = None
    best_overlap = -1
    for item in sentiments:
        item_start = int(item.get("start", 0))
        item_end = int(item.get("end", item_start))
        overlap = min(end_ms, item_end) - max(start_ms, item_start)
        if overlap > best_overlap and overlap > 0:
            best_overlap = overlap
            best_match = {
                "label": item.get("sentiment"),
                "confidence": item.get("confidence"),
                "speaker": item.get("speaker"),
                "text": item.get("text"),
            }
    return best_match


def _should_retry_with_universal_2(exc: RuntimeError, payload: dict[str, Any]) -> bool:
    message = str(exc)
    speech_models = [str(model).lower() for model in payload.get("speech_models") or []]
    has_universal_3_pro = "universal-3-pro" in speech_models
    already_universal_2_only = speech_models == ["universal-2"]
    sentiment_error = "sentiment_analysis" in message.lower()
    return has_universal_3_pro and not already_universal_2_only and sentiment_error


def _should_retry_without_sentiment(exc: RuntimeError, payload: dict[str, Any]) -> bool:
    message = str(exc).lower()
    sentiment_enabled = bool(payload.get("sentiment_analysis"))
    sentiment_error = "sentiment_analysis" in message
    return sentiment_enabled and sentiment_error
