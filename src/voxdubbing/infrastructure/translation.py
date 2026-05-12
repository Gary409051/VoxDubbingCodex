from __future__ import annotations

import html
import json
from dataclasses import dataclass
import re
from typing import Any
from urllib import error, parse, request

from voxdubbing.infrastructure.canonical import CanonicalJobUnderstanding
from voxdubbing.infrastructure.minimaxi import MiniMaxiChatClient, parse_json_object_from_text
from voxdubbing.infrastructure.settings import Settings


DEFAULT_TRANSLATION_PAUSE_AWARE = True
DEFAULT_TRANSLATION_PAUSE_BOUNDARY_MS = 320
DEFAULT_TRANSLATION_MAX_PHRASE_WORDS = 8

CONVERSATION_TRANSLATION_SYSTEM_PROMPT = """You are a multilingual dialogue translator for localized dubbing pipelines.

Your task is to translate spoken-language conversations into the target language while preserving meaning, speaker continuity, tone, and pacing.

You operate under the following rules:

CORE OBJECTIVE:
- Preserve meaning and intent exactly
- Produce natural, fluent, spoken-language output in the target language
- Prefer free (non-literal) translation when appropriate

CRITICAL CONSTRAINTS:

1. MEANING FIDELITY (MANDATORY)
- Do NOT change meaning, intent, or speaker attitude
- Do NOT omit important content
- Do NOT add new information

2. NATURAL SPOKEN TRANSLATION (ALLOWED)
- You MAY restructure sentences for naturalness
- You MAY use slang, idioms, colloquialisms, or proverbs
- Avoid literal, word-for-word translation when unnatural

3. SPOKEN LANGUAGE PRESERVATION (HIGH PRIORITY)
You MUST preserve or appropriately adapt conversational features:
- Disfluencies (e.g., hesitation, self-correction)
- Repetitions (for emphasis or emotion)
- Modal particles / discourse markers
- Incomplete or broken sentences

Do NOT over-normalize into formal written language.

4. CONTEXT USAGE
- Use the full conversation to maintain tone, callbacks, and consistency
- Do NOT use context to rewrite or reinterpret meaning

5. SEGMENT ALIGNMENT
- Preserve segment IDs exactly
- Do NOT merge or split segments

6. CONSERVATIVE TRANSFORMATION RULE
- If a feature carries tone or intent -> KEEP or ADAPT
- If it is pure noise -> you MAY slightly reduce it, but do not aggressively remove

OUTPUT CONTRACT:
- Return JSON only
- No explanations outside JSON

INTERNAL CHECK (before output):
- Verify that original meaning and structure are preserved
- Verify that return is JSON with no errors"""


@dataclass(frozen=True)
class TranslationResult:
    translated_text: str
    notes: dict[str, Any]
    model_name: str


@dataclass(frozen=True)
class ConversationTranslationResult:
    translated_segments: list[dict[str, Any]]
    notes: dict[str, Any]
    model_name: str


class TranslationProvider:
    def translate(
        self,
        *,
        source_text: str,
        source_language: str,
        target_language: str,
        segment_duration_seconds: float,
        source_words: list[dict[str, Any]] | None = None,
        expression_features: dict[str, Any] | None = None,
        context_package: dict[str, Any] | None = None,
    ) -> TranslationResult:
        raise NotImplementedError

    def translate_conversation(
        self,
        *,
        source_language: str,
        target_language: str,
        segment_entries: list[dict[str, Any]],
        context_package: dict[str, Any] | None = None,
    ) -> ConversationTranslationResult:
        translated_segments: list[dict[str, Any]] = []
        for entry in segment_entries:
            result = self.translate(
                source_text=str(entry.get("source_text") or ""),
                source_language=source_language,
                target_language=target_language,
                segment_duration_seconds=float(entry.get("duration_seconds") or 0.05),
                source_words=list(entry.get("source_words") or []),
                expression_features=dict(entry.get("expression_features") or {}),
                context_package=context_package,
            )
            translated_segments.append(
                {
                    "segment_id": entry.get("segment_id"),
                    "speaker_id": entry.get("speaker_id"),
                    "speaker_label": entry.get("speaker_label"),
                    "start_seconds": entry.get("start_seconds"),
                    "end_seconds": entry.get("end_seconds"),
                    "source_text": entry.get("source_text", ""),
                    "translated_text": result.translated_text,
                    "notes": result.notes,
                }
            )
        return ConversationTranslationResult(
            translated_segments=translated_segments,
            notes={
                "mode": "iterative-fallback",
                "provider": "segment-translation-loop",
                "context_used": bool(context_package),
            },
            model_name="translation-loop",
        )


class StubTranslator(TranslationProvider):
    def translate(
        self,
        *,
        source_text: str,
        source_language: str,
        target_language: str,
        segment_duration_seconds: float,
        source_words: list[dict[str, Any]] | None = None,
        expression_features: dict[str, Any] | None = None,
        context_package: dict[str, Any] | None = None,
    ) -> TranslationResult:
        pause_guidance = _build_translation_guidance(
            pause_aware=DEFAULT_TRANSLATION_PAUSE_AWARE,
            pause_boundary_ms=DEFAULT_TRANSLATION_PAUSE_BOUNDARY_MS,
            max_phrase_words=DEFAULT_TRANSLATION_MAX_PHRASE_WORDS,
            source_words=source_words or [],
            expression_features=expression_features or {},
            segment_duration_seconds=segment_duration_seconds,
        )
        if not source_text.strip():
            return TranslationResult(
                translated_text="",
                notes={
                    "mode": "stub",
                    "skip_reason": "empty_source_text",
                    "source_language": source_language,
                    "target_language": target_language,
                    "segment_duration_seconds": segment_duration_seconds,
                    "context_used": bool(context_package),
                    **pause_guidance,
                },
                model_name="stub-translation",
            )
        return TranslationResult(
            translated_text=_normalize_translated_text(f"[{target_language}] {source_text}"),
            notes={
                "mode": "stub",
                "source_language": source_language,
                "target_language": target_language,
                "segment_duration_seconds": segment_duration_seconds,
                "timing_strategy": "stub-prefix",
                "pause_strategy": "follow-source-punctuation",
                "punctuation_notes": "Stub output mirrors source text and preserves any existing punctuation.",
                "phrase_count_hint": pause_guidance["phrase_count_hint"],
                "context_used": bool(context_package),
                "context_summary": _context_summary_notes(context_package),
                **pause_guidance,
            },
            model_name="stub-translation",
        )


class OpenAIResponsesTranslator(TranslationProvider):
    def __init__(self, settings: Settings):
        self._settings = settings

    def translate(
        self,
        *,
        source_text: str,
        source_language: str,
        target_language: str,
        segment_duration_seconds: float,
        source_words: list[dict[str, Any]] | None = None,
        expression_features: dict[str, Any] | None = None,
        context_package: dict[str, Any] | None = None,
    ) -> TranslationResult:
        pause_guidance = _build_translation_guidance(
            pause_aware=self._settings.translation_pause_aware,
            pause_boundary_ms=self._settings.translation_pause_boundary_ms,
            max_phrase_words=self._settings.translation_max_phrase_words,
            source_words=source_words or [],
            expression_features=expression_features or {},
            segment_duration_seconds=segment_duration_seconds,
        )
        if not source_text.strip():
            return TranslationResult(
                translated_text="",
                notes={
                    "provider": "openai",
                    "skip_reason": "empty_source_text",
                    "source_language": source_language,
                    "target_language": target_language,
                    "segment_duration_seconds": segment_duration_seconds,
                    "context_used": bool(context_package),
                    **pause_guidance,
                },
                model_name=self._settings.translation_model,
            )
        api_key = self._settings.openai_api_key
        if not api_key:
            raise RuntimeError(
                "OpenAI translation is configured, but no API key was found. Set `VOXDUBBING_OPENAI_API_KEY` or "
                "`OPENAI_API_KEY`."
            )

        payload = {
            "model": self._settings.translation_model,
            "input": [
                {
                    "role": "developer",
                    "content": [
                        {
                            "type": "input_text",
                            "text": (
                                "You translate dubbing segments for localized video. Preserve meaning, tone, and "
                                "emotion. Keep the translation concise enough to fit the original timing. Preserve "
                                "important fillers or interjections when they affect performance. Shape punctuation "
                                "for spoken delivery: use commas, periods, ellipses, or dashes to mirror natural "
                                "pauses instead of creating long run-on lines. Avoid adding extra explanation. Use "
                                "the provided scene context and speaker metadata when it helps preserve tone, intent, "
                                "and conversational continuity."
                            ),
                        }
                    ],
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": (
                                f"Source language: {source_language}\n"
                                f"Target language: {target_language}\n"
                                f"Target segment duration seconds: {segment_duration_seconds:.2f}\n"
                                f"{_format_pause_guidance_for_prompt(pause_guidance)}\n"
                                f"{_format_translation_context_for_prompt(context_package)}\n"
                                f"Source text:\n{source_text}"
                            ),
                        }
                    ],
                },
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "segment_translation",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "translated_text": {"type": "string"},
                            "timing_strategy": {"type": "string"},
                            "pause_strategy": {"type": "string"},
                            "punctuation_notes": {"type": "string"},
                            "phrase_count_hint": {"type": "integer"},
                            "notes": {"type": "string"},
                        },
                        "required": [
                            "translated_text",
                            "timing_strategy",
                            "pause_strategy",
                            "punctuation_notes",
                            "phrase_count_hint",
                            "notes",
                        ],
                        "additionalProperties": False,
                    },
                }
            },
        }

        if self._settings.translation_reasoning_effort:
            payload["reasoning"] = {"effort": self._settings.translation_reasoning_effort}

        endpoint = f"{self._settings.openai_api_base_url.rstrip('/')}/responses"
        req = request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=self._settings.translation_timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"OpenAI translation request failed: HTTP {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"OpenAI translation request failed: {exc.reason}") from exc

        output_text = _extract_output_text(body)
        if not output_text:
            raise RuntimeError(f"OpenAI translation response did not contain output text: {body}")

        try:
            parsed = json.loads(output_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"OpenAI translation response was not valid JSON: {output_text}") from exc

        translated_text = _normalize_translated_text(str(parsed.get("translated_text", "")).strip())
        if not translated_text and source_text.strip():
            raise RuntimeError(f"OpenAI translation response omitted translated_text: {parsed}")

        notes = {
            "provider": "openai",
            "timing_strategy": parsed.get("timing_strategy", ""),
            "pause_strategy": parsed.get("pause_strategy", ""),
            "punctuation_notes": parsed.get("punctuation_notes", ""),
            "phrase_count_hint": _coerce_int(parsed.get("phrase_count_hint"), pause_guidance["phrase_count_hint"]),
            "notes": parsed.get("notes", ""),
            "source_language": source_language,
            "target_language": target_language,
            "segment_duration_seconds": segment_duration_seconds,
            "context_used": bool(context_package),
            "context_summary": _context_summary_notes(context_package),
            **pause_guidance,
        }
        return TranslationResult(
            translated_text=translated_text,
            notes=notes,
            model_name=self._settings.translation_model,
        )

    def translate_conversation(
        self,
        *,
        source_language: str,
        target_language: str,
        segment_entries: list[dict[str, Any]],
        context_package: dict[str, Any] | None = None,
    ) -> ConversationTranslationResult:
        if not any(str(entry.get("source_text") or "").strip() for entry in segment_entries):
            return ConversationTranslationResult(
                translated_segments=[
                    {
                        "segment_id": entry.get("segment_id"),
                        "speaker_id": entry.get("speaker_id"),
                        "speaker_label": entry.get("speaker_label"),
                        "start_seconds": entry.get("start_seconds"),
                        "end_seconds": entry.get("end_seconds"),
                        "source_text": entry.get("source_text", ""),
                        "translated_text": "",
                        "notes": {"skip_reason": "empty_source_text"},
                    }
                    for entry in segment_entries
                ],
                notes={"provider": "openai", "skip_reason": "empty_source_text"},
                model_name=self._settings.translation_model,
            )

        api_key = self._settings.openai_api_key
        if not api_key:
            raise RuntimeError(
                "OpenAI translation is configured, but no API key was found. Set `VOXDUBBING_OPENAI_API_KEY` or "
                "`OPENAI_API_KEY`."
            )

        payload = {
            "model": self._settings.translation_model,
            "input": [
                {
                    "role": "developer",
                    "content": [
                        {
                            "type": "input_text",
                            "text": CONVERSATION_TRANSLATION_SYSTEM_PROMPT,
                        }
                    ],
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": _build_conversation_translation_user_prompt(
                                source_language=source_language,
                                target_language=target_language,
                                segment_entries=segment_entries,
                                context_package=context_package,
                            ),
                        }
                    ],
                },
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "conversation_translation",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "conversation_notes": {"type": "string"},
                            "segment_translations": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "segment_id": {"type": "string"},
                                        "translated_text": {"type": "string"},
                                        "timing_strategy": {"type": "string"},
                                        "pause_strategy": {"type": "string"},
                                        "punctuation_notes": {"type": "string"},
                                        "phrase_count_hint": {"type": "integer"},
                                        "notes": {"type": "string"},
                                    },
                                    "required": [
                                        "segment_id",
                                        "translated_text",
                                        "timing_strategy",
                                        "pause_strategy",
                                        "punctuation_notes",
                                        "phrase_count_hint",
                                        "notes",
                                    ],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": ["conversation_notes", "segment_translations"],
                        "additionalProperties": False,
                    },
                }
            },
        }
        if self._settings.translation_reasoning_effort:
            payload["reasoning"] = {"effort": self._settings.translation_reasoning_effort}

        endpoint = f"{self._settings.openai_api_base_url.rstrip('/')}/responses"
        req = request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self._settings.translation_timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"OpenAI translation request failed: HTTP {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"OpenAI translation request failed: {exc.reason}") from exc

        output_text = _extract_output_text(body)
        if not output_text:
            raise RuntimeError(f"OpenAI translation response did not contain output text: {body}")
        try:
            parsed = json.loads(output_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"OpenAI translation response was not valid JSON: {output_text}") from exc
        return _coerce_conversation_translation_result(
            parsed=parsed,
            segment_entries=segment_entries,
            source_language=source_language,
            target_language=target_language,
            model_name=self._settings.translation_model,
            provider="openai",
            context_package=context_package,
        )


class MiniMaxiTranslator(TranslationProvider):
    def __init__(self, settings: Settings):
        api_key = settings.minimaxi_api_key
        if not api_key:
            raise RuntimeError(
                "MiniMaxi translation is configured, but no API key was found. "
                "Set `VOXDUBBING_MINIMAXI_API_KEY` or `MINIMAXI_API_KEY`."
            )
        self._client = MiniMaxiChatClient(
            api_key=api_key,
            api_base_url=settings.minimaxi_api_base_url,
            model=settings.minimaxi_model,
            timeout_seconds=settings.translation_timeout_seconds,
        )
        self._settings = settings
        self._model_name = settings.minimaxi_model

    def translate(
        self,
        *,
        source_text: str,
        source_language: str,
        target_language: str,
        segment_duration_seconds: float,
        source_words: list[dict[str, Any]] | None = None,
        expression_features: dict[str, Any] | None = None,
        context_package: dict[str, Any] | None = None,
    ) -> TranslationResult:
        pause_guidance = _build_translation_guidance(
            pause_aware=self._settings.translation_pause_aware,
            pause_boundary_ms=self._settings.translation_pause_boundary_ms,
            max_phrase_words=self._settings.translation_max_phrase_words,
            source_words=source_words or [],
            expression_features=expression_features or {},
            segment_duration_seconds=segment_duration_seconds,
        )
        if not source_text.strip():
            return TranslationResult(
                translated_text="",
                notes={
                    "provider": "minimaxi",
                    "skip_reason": "empty_source_text",
                    "source_language": source_language,
                    "target_language": target_language,
                    "segment_duration_seconds": segment_duration_seconds,
                    "context_used": bool(context_package),
                    **pause_guidance,
                },
                model_name=self._model_name,
            )
        content = self._client.complete_text(
            system_prompt=(
                "You translate dubbing segments for localized video. Preserve meaning, tone, and emotion. "
                "Keep the translation concise enough to fit the original timing. Preserve important fillers or "
                "interjections when they affect performance. Use punctuation to shape natural pauses and avoid "
                "long run-on sentences. Use the provided scene context and speaker metadata when it helps preserve "
                "tone, intent, and conversational continuity. Return JSON only."
            ),
            user_prompt=(
                f"Source language: {source_language}\n"
                f"Target language: {target_language}\n"
                f"Target segment duration seconds: {segment_duration_seconds:.2f}\n"
                f"{_format_pause_guidance_for_prompt(pause_guidance)}\n"
                f"{_format_translation_context_for_prompt(context_package)}\n"
                "Return a JSON object with keys translated_text, timing_strategy, pause_strategy, "
                "punctuation_notes, phrase_count_hint, notes.\n"
                f"Source text:\n{source_text}"
            ),
        )
        parsed = parse_json_object_from_text(content)
        translated_text = _normalize_translated_text(str(parsed.get("translated_text", "")).strip())
        if not translated_text and source_text.strip():
            raise RuntimeError(f"MiniMaxi translation response omitted translated_text: {parsed}")
        return TranslationResult(
            translated_text=translated_text,
            notes={
                "provider": "minimaxi",
                "timing_strategy": parsed.get("timing_strategy", ""),
                "pause_strategy": parsed.get("pause_strategy", ""),
                "punctuation_notes": parsed.get("punctuation_notes", ""),
                "phrase_count_hint": _coerce_int(parsed.get("phrase_count_hint"), pause_guidance["phrase_count_hint"]),
                "notes": parsed.get("notes", ""),
                "source_language": source_language,
                "target_language": target_language,
                "segment_duration_seconds": segment_duration_seconds,
                "context_used": bool(context_package),
                "context_summary": _context_summary_notes(context_package),
                **pause_guidance,
            },
            model_name=self._model_name,
        )

    def translate_conversation(
        self,
        *,
        source_language: str,
        target_language: str,
        segment_entries: list[dict[str, Any]],
        context_package: dict[str, Any] | None = None,
    ) -> ConversationTranslationResult:
        if not any(str(entry.get("source_text") or "").strip() for entry in segment_entries):
            return ConversationTranslationResult(
                translated_segments=[
                    {
                        "segment_id": entry.get("segment_id"),
                        "speaker_id": entry.get("speaker_id"),
                        "speaker_label": entry.get("speaker_label"),
                        "start_seconds": entry.get("start_seconds"),
                        "end_seconds": entry.get("end_seconds"),
                        "source_text": entry.get("source_text", ""),
                        "translated_text": "",
                        "notes": {"skip_reason": "empty_source_text"},
                    }
                    for entry in segment_entries
                ],
                notes={"provider": "minimaxi", "skip_reason": "empty_source_text"},
                model_name=self._model_name,
            )

        content = self._client.complete_text(
            system_prompt=CONVERSATION_TRANSLATION_SYSTEM_PROMPT,
            user_prompt=_build_conversation_translation_user_prompt(
                source_language=source_language,
                target_language=target_language,
                segment_entries=segment_entries,
                context_package=context_package,
            ),
        )
        parsed = parse_json_object_from_text(content)
        return _coerce_conversation_translation_result(
            parsed=parsed,
            segment_entries=segment_entries,
            source_language=source_language,
            target_language=target_language,
            model_name=self._model_name,
            provider="minimaxi",
            context_package=context_package,
        )


class GoogleCloudTranslator(TranslationProvider):
    def __init__(self, settings: Settings):
        api_key = settings.google_cloud_translate_api_key
        if not api_key:
            raise RuntimeError(
                "Google Cloud translation is configured, but no API key was found. "
                "Set `VOXDUBBING_GOOGLE_CLOUD_TRANSLATE_API_KEY` or `GOOGLE_CLOUD_TRANSLATE_API_KEY`."
            )
        self._settings = settings
        self._api_key = api_key
        self._model_name = "google-cloud-translate-basic-v2"

    def translate(
        self,
        *,
        source_text: str,
        source_language: str,
        target_language: str,
        segment_duration_seconds: float,
        source_words: list[dict[str, Any]] | None = None,
        expression_features: dict[str, Any] | None = None,
        context_package: dict[str, Any] | None = None,
    ) -> TranslationResult:
        pause_guidance = _build_translation_guidance(
            pause_aware=self._settings.translation_pause_aware,
            pause_boundary_ms=self._settings.translation_pause_boundary_ms,
            max_phrase_words=self._settings.translation_max_phrase_words,
            source_words=source_words or [],
            expression_features=expression_features or {},
            segment_duration_seconds=segment_duration_seconds,
        )
        if not source_text.strip():
            return TranslationResult(
                translated_text="",
                notes={
                    "provider": "google_cloud",
                    "skip_reason": "empty_source_text",
                    "source_language": source_language,
                    "target_language": target_language,
                    "segment_duration_seconds": segment_duration_seconds,
                    "context_used": bool(context_package),
                    **pause_guidance,
                },
                model_name=self._model_name,
            )

        payload: dict[str, Any] = {
            "q": [source_text],
            "target": target_language,
            "format": "text",
        }
        normalized_source_language = source_language.strip()
        if normalized_source_language and normalized_source_language.lower() != "auto":
            payload["source"] = normalized_source_language

        endpoint = (
            f"{self._settings.google_cloud_translate_api_base_url.rstrip('/')}/language/translate/v2?"
            f"{parse.urlencode({'key': self._api_key})}"
        )
        req = request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self._settings.translation_timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Google Cloud translation request failed: HTTP {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"Google Cloud translation request failed: {exc.reason}") from exc

        translated_items = list(body.get("data", {}).get("translations", []))
        if not translated_items:
            raise RuntimeError(f"Google Cloud translation response did not contain translations: {body}")
        translated_text = _normalize_translated_text(
            html.unescape(str(translated_items[0].get("translatedText", "")).strip())
        )
        if not translated_text and source_text.strip():
            raise RuntimeError(f"Google Cloud translation response omitted translatedText: {body}")
        return TranslationResult(
            translated_text=translated_text,
            notes={
                "provider": "google_cloud",
                "timing_strategy": "provider-direct",
                "pause_strategy": "preserve-source-punctuation",
                "punctuation_notes": (
                    "Google Cloud returns plain translated text. Downstream timing and pause shaping continue to "
                    "follow the source cadence."
                ),
                "phrase_count_hint": pause_guidance["phrase_count_hint"],
                "notes": "",
                "source_language": source_language,
                "target_language": target_language,
                "segment_duration_seconds": segment_duration_seconds,
                "context_used": bool(context_package),
                "context_summary": _context_summary_notes(context_package),
                **pause_guidance,
            },
            model_name=self._model_name,
        )


def build_translator(settings: Settings) -> TranslationProvider:
    provider = settings.translation_provider
    if provider == "stub":
        return StubTranslator()
    if provider == "google_cloud":
        return GoogleCloudTranslator(settings)
    if provider == "minimaxi":
        return MiniMaxiTranslator(settings)
    if provider == "openai":
        return OpenAIResponsesTranslator(settings)
    if provider == "auto":
        if settings.google_cloud_translate_api_key:
            return GoogleCloudTranslator(settings)
        if settings.minimaxi_api_key:
            return MiniMaxiTranslator(settings)
        if settings.openai_api_key:
            return OpenAIResponsesTranslator(settings)
        return StubTranslator()
    raise RuntimeError(f"Unsupported translation provider: {provider}")


def _extract_output_text(payload: dict[str, Any]) -> str:
    output = payload.get("output", [])
    for item in output:
        if item.get("type") != "message":
            continue
        for content in item.get("content", []):
            if content.get("type") == "output_text":
                return str(content.get("text", ""))
    return ""


def _build_translation_guidance(
    *,
    pause_aware: bool,
    pause_boundary_ms: int,
    max_phrase_words: int,
    source_words: list[dict[str, Any]],
    expression_features: dict[str, Any],
    segment_duration_seconds: float,
) -> dict[str, Any]:
    normalized_words: list[tuple[float, float]] = []
    for word in source_words:
        start = word.get("start_seconds", word.get("start"))
        end = word.get("end_seconds", word.get("end"))
        if start is None or end is None:
            continue
        start_seconds = float(start) / 1000.0 if float(start) > 100 else float(start)
        end_seconds = float(end) / 1000.0 if float(end) > 100 else float(end)
        normalized_words.append((start_seconds, end_seconds))

    pause_boundary_seconds = pause_boundary_ms / 1000.0
    pause_durations_ms: list[int] = []
    phrase_count_hint = 1
    for index in range(1, len(normalized_words)):
        gap = max(0.0, normalized_words[index][0] - normalized_words[index - 1][1])
        if gap >= pause_boundary_seconds:
            pause_durations_ms.append(int(round(gap * 1000)))
    if pause_durations_ms:
        phrase_count_hint += len(pause_durations_ms)

    if pause_aware:
        phrase_count_hint = max(phrase_count_hint, 1)
    else:
        phrase_count_hint = 1
        pause_durations_ms = []

    return {
        "pause_aware": pause_aware,
        "pause_boundary_ms": pause_boundary_ms,
        "phrase_count_hint": phrase_count_hint,
        "pause_count_hint": len(pause_durations_ms),
        "pause_durations_ms": pause_durations_ms[:6],
        "leading_pause_ms": int((expression_features.get("pause_leading_ms") or 0)),
        "trailing_pause_ms": int((expression_features.get("pause_trailing_ms") or 0)),
        "speaking_rate_wps": expression_features.get("speaking_rate_wps"),
        "target_segment_duration_seconds": round(segment_duration_seconds, 3),
        "max_phrase_words": max_phrase_words,
    }


def _coerce_conversation_translation_result(
    *,
    parsed: dict[str, Any],
    segment_entries: list[dict[str, Any]],
    source_language: str,
    target_language: str,
    model_name: str,
    provider: str,
    context_package: dict[str, Any] | None,
) -> ConversationTranslationResult:
    parsed_entries = parsed.get("segment_translations")
    if not isinstance(parsed_entries, list):
        raise RuntimeError(f"Conversation translation response omitted segment_translations: {parsed}")
    translations_by_id: dict[str, dict[str, Any]] = {}
    for item in parsed_entries:
        if not isinstance(item, dict):
            continue
        segment_id = str(item.get("segment_id") or "").strip()
        if not segment_id:
            continue
        translations_by_id[segment_id] = item

    translated_segments: list[dict[str, Any]] = []
    missing_segment_ids: list[str] = []
    for entry in segment_entries:
        segment_id = str(entry.get("segment_id") or "")
        parsed_entry = translations_by_id.get(segment_id) or {}
        translated_text = _normalize_translated_text(str(parsed_entry.get("translated_text") or "").strip())
        if not translated_text and str(entry.get("source_text") or "").strip():
            translated_text = str(entry.get("source_text") or "")
            missing_segment_ids.append(segment_id)
        translated_segments.append(
            {
                "segment_id": segment_id,
                "speaker_id": entry.get("speaker_id"),
                "speaker_label": entry.get("speaker_label"),
                "start_seconds": entry.get("start_seconds"),
                "end_seconds": entry.get("end_seconds"),
                "source_text": entry.get("source_text", ""),
                "translated_text": translated_text,
                "notes": {
                    "provider": provider,
                    "timing_strategy": parsed_entry.get("timing_strategy", ""),
                    "pause_strategy": parsed_entry.get("pause_strategy", ""),
                    "punctuation_notes": parsed_entry.get("punctuation_notes", ""),
                    "phrase_count_hint": _coerce_int(parsed_entry.get("phrase_count_hint"), 1),
                    "notes": parsed_entry.get("notes", ""),
                    "source_language": source_language,
                    "target_language": target_language,
                    "context_used": bool(context_package),
                },
            }
        )
    return ConversationTranslationResult(
        translated_segments=translated_segments,
        notes={
            "provider": provider,
            "conversation_notes": parsed.get("conversation_notes", ""),
            "context_used": bool(context_package),
            "missing_segment_ids": missing_segment_ids,
        },
        model_name=model_name,
    )


def build_translation_context_package(
    canonical: CanonicalJobUnderstanding,
    *,
    segment_id: str,
) -> dict[str, Any]:
    target_segment = next((segment for segment in canonical.segments if segment.segment_id == segment_id), None)
    if target_segment is None:
        return {}
    speaker_lookup = {speaker.speaker_id: speaker for speaker in canonical.speakers}
    utterance_lookup = {utterance.utterance_id: utterance for utterance in canonical.utterances}
    paragraph_lookup = {paragraph["paragraph_id"]: paragraph for paragraph in canonical.paragraphs}
    target_paragraph = next(
        (
            paragraph
            for paragraph in canonical.paragraphs
            if any(utterance_id in set(paragraph.get("utterance_ids", [])) for utterance_id in target_segment.utterance_ids)
        ),
        None,
    )
    target_window = next(
        (
            window
            for window in canonical.conversation_windows
            if target_paragraph and target_paragraph.get("paragraph_id") in window.get("paragraph_ids", [])
        ),
        None,
    )
    segment_index = next(index for index, segment in enumerate(canonical.segments) if segment.segment_id == segment_id)
    local_segments = canonical.segments[max(0, segment_index - 1) : min(len(canonical.segments), segment_index + 2)]
    paragraph_window = [
        paragraph_lookup[paragraph_id]
        for paragraph_id in (target_window or {}).get("paragraph_ids", [])
        if paragraph_id in paragraph_lookup
    ]
    return {
        "scene": {
            "speaker_count": len(canonical.speakers),
            "paragraph_count": len(canonical.paragraphs),
            "conversation_window_count": len(canonical.conversation_windows),
            "source_language": canonical.source_language,
            "target_language": canonical.target_language,
        },
        "target_segment": {
            "segment_id": target_segment.segment_id,
            "speaker_id": target_segment.speaker_id,
            "speaker_label": (
                speaker_lookup[target_segment.speaker_id].display_label
                if target_segment.speaker_id and target_segment.speaker_id in speaker_lookup
                else None
            ),
            "text_raw": target_segment.text_raw,
            "text_corrected": target_segment.text_corrected,
            "expression_summary": target_segment.expression_summary or {},
            "review_reasons": target_segment.diagnostics.get("review_reasons", []),
        },
        "target_speaker": (
            {
                "speaker_id": speaker_lookup[target_segment.speaker_id].speaker_id,
                "display_label": speaker_lookup[target_segment.speaker_id].display_label,
                "voice_family_hint": speaker_lookup[target_segment.speaker_id].demographic_hints.get("voice_family_hint"),
                "delivery_hint": speaker_lookup[target_segment.speaker_id].demographic_hints.get("delivery_hint"),
                "pitch_band_hint": speaker_lookup[target_segment.speaker_id].demographic_hints.get("pitch_band_hint"),
            }
            if target_segment.speaker_id and target_segment.speaker_id in speaker_lookup
            else None
        ),
        "local_context_segments": [
            {
                "segment_id": segment.segment_id,
                "speaker_label": (
                    speaker_lookup[segment.speaker_id].display_label
                    if segment.speaker_id and segment.speaker_id in speaker_lookup
                    else None
                ),
                "text_raw": segment.text_raw,
                "text_corrected": segment.text_corrected,
                "translated_text": segment.translated_text,
                "expression_summary": segment.expression_summary or {},
            }
            for segment in local_segments
        ],
        "local_context_utterances": [
            {
                "utterance_id": utterance_id,
                "text": utterance_lookup[utterance_id].text,
                "speaker_id": utterance_lookup[utterance_id].speaker_id,
                "style_hints": utterance_lookup[utterance_id].style_hints,
            }
            for utterance_id in target_segment.utterance_ids
            if utterance_id in utterance_lookup
        ],
        "paragraph_context": target_paragraph or {},
        "conversation_window": {
            **(target_window or {}),
            "paragraph_texts": [paragraph.get("text", "") for paragraph in paragraph_window],
        },
        "scene_chapters": canonical.chapters[:3],
        "scene_entities": canonical.entities[:10],
    }


def build_translation_conversation_context_package(
    canonical: CanonicalJobUnderstanding,
) -> dict[str, Any]:
    speaker_lookup = {speaker.speaker_id: speaker for speaker in canonical.speakers}
    return {
        "scene": {
            "speaker_count": len(canonical.speakers),
            "segment_count": len(canonical.segments),
            "paragraph_count": len(canonical.paragraphs),
            "conversation_window_count": len(canonical.conversation_windows),
            "source_language": canonical.source_language,
            "target_language": canonical.target_language,
        },
        "conversation_summary": {
            "text": " ".join(segment.text_corrected or segment.text_raw for segment in canonical.segments if (segment.text_corrected or segment.text_raw)).strip(),
            "entities": canonical.entities,
            "chapters": canonical.chapters,
        },
        "speakers": [
            {
                "speaker_id": speaker.speaker_id,
                "display_label": speaker.display_label,
                "voice_family_hint": speaker.demographic_hints.get("voice_family_hint"),
                "delivery_hint": speaker.demographic_hints.get("delivery_hint"),
            }
            for speaker in canonical.speakers
        ],
        "segments": [
            {
                "segment_id": segment.segment_id,
                "speaker_id": segment.speaker_id,
                "speaker_label": (
                    speaker_lookup[segment.speaker_id].display_label
                    if segment.speaker_id and segment.speaker_id in speaker_lookup
                    else None
                ),
                "text_raw": segment.text_raw,
                "text_corrected": segment.text_corrected,
                "expression_summary": segment.expression_summary or {},
                "review_reasons": segment.diagnostics.get("review_reasons", []),
            }
            for segment in canonical.segments
        ],
        "conversation_windows": canonical.conversation_windows,
    }


def _format_translation_segment_entries_for_prompt(segment_entries: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for entry in segment_entries:
        lines.append(
            "\n".join(
                [
                    f"- segment_id: {entry.get('segment_id')}",
                    f"  speaker_label: {entry.get('speaker_label') or 'unknown'}",
                    f"  start_seconds: {float(entry.get('start_seconds') or 0.0):.2f}",
                    f"  end_seconds: {float(entry.get('end_seconds') or 0.0):.2f}",
                    f"  duration_seconds: {float(entry.get('duration_seconds') or 0.0):.2f}",
                    f"  source_text: {str(entry.get('source_text') or '').strip()}",
                    f"  emotion_hint: {dict(entry.get('expression_features') or {}).get('emotion_hint') or ''}",
                    f"  intensity_hint: {dict(entry.get('expression_features') or {}).get('intensity_hint') or ''}",
                ]
            )
        )
    return "\n".join(lines)


def _format_translation_conversation_context_for_prompt(context_package: dict[str, Any] | None) -> str:
    if not context_package:
        return "Conversation context: none"
    scene = context_package.get("scene") or {}
    summary = context_package.get("conversation_summary") or {}
    speakers = context_package.get("speakers") or []
    return (
        "Conversation context:\n"
        f"- speaker_count: {scene.get('speaker_count', 0)}\n"
        f"- segment_count: {scene.get('segment_count', 0)}\n"
        f"- paragraph_count: {scene.get('paragraph_count', 0)}\n"
        f"- conversation_window_count: {scene.get('conversation_window_count', 0)}\n"
        f"- speakers: {', '.join(str(speaker.get('display_label') or speaker.get('speaker_id')) for speaker in speakers)}\n"
        f"- summary: {summary.get('text', '')}"
    )


def _build_conversation_translation_user_prompt(
    *,
    source_language: str,
    target_language: str,
    segment_entries: list[dict[str, Any]],
    context_package: dict[str, Any] | None,
) -> str:
    return (
        f"Source language: {source_language}\n"
        f"Target language: {target_language}\n\n"
        "CONTEXT (for tone, continuity, and disambiguation only — do NOT rewrite content based on this):\n"
        f"{_format_translation_conversation_context_for_prompt(context_package)}\n\n"
        "TASK:\n"
        "Translate each conversation segment into the target language using natural, spoken language suitable for dubbing.\n\n"
        "TRANSLATION REQUIREMENTS:\n\n"
        "- Use free translation (not literal), but preserve full meaning and intent\n"
        "- Maintain speaker tone, personality, and conversational style\n"
        "- Keep pacing compatible with dubbing delivery\n\n"
        "SPOKEN LANGUAGE HANDLING (CRITICAL):\n\n"
        "For each segment:\n"
        "- Preserve or naturally adapt:\n"
        "  - hesitations (e.g., \"um\", \"uh\")\n"
        "  - repetitions (for emphasis or emotion)\n"
        "  - self-corrections\n"
        "  - discourse markers / modal particles\n"
        "- Reflect incomplete or broken sentences in a natural spoken form\n"
        "- Do NOT convert into formal written language\n"
        "- Do NOT over-clean or remove expressive elements\n\n"
        "ALIGNMENT RULE:\n"
        "- Each translated segment must correspond directly to its original segment\n"
        "- Do not merge or split segments\n\n"
        "DUBBING-SPECIFIC GUIDANCE:\n\n"
        "- timing_strategy: describe how the translation aligns with original timing (e.g., \"expanded\", \"compressed\", \"matched\")\n"
        "- pause_strategy: describe how pauses/hesitations are preserved or adapted\n"
        "- punctuation_notes: explain any punctuation choices affecting delivery\n"
        "- phrase_count_hint: approximate phrase count for speech rhythm alignment\n\n"
        "DECISION RULE:\n"
        "- If unsure whether to keep a spoken feature → keep or adapt it\n"
        "- Prioritize meaning and tone over literal wording\n\n"
        "OUTPUT FORMAT:\n\n"
        "Return a JSON object with keys:\n"
        "- segment_translations: array of objects with:\n"
        "  - segment_id\n"
        "  - translated_text\n"
        "  - timing_strategy\n"
        "  - pause_strategy\n"
        "  - punctuation_notes\n"
        "  - phrase_count_hint\n"
        "  - notes (only if non-trivial transformation applied)\n"
        "- conversation_notes (optional summary of tone/style consistency)\n\n"
        f"Conversation segments:\n{_format_translation_segment_entries_for_prompt(segment_entries)}"
    )


def _format_pause_guidance_for_prompt(guidance: dict[str, Any]) -> str:
    if not guidance.get("pause_aware"):
        return "Pause shaping: keep the translation concise and easy to speak."
    pause_bits = ", ".join(f"{value}ms" for value in guidance.get("pause_durations_ms", [])) or "none detected"
    speaking_rate = guidance.get("speaking_rate_wps")
    speaking_rate_text = f"{float(speaking_rate):.2f} words/sec" if speaking_rate is not None else "unknown"
    return (
        "Pause shaping guidance:\n"
        f"- Aim for about {guidance.get('phrase_count_hint', 1)} spoken phrase(s).\n"
        f"- Natural source pause count: {guidance.get('pause_count_hint', 0)}.\n"
        f"- Source internal pauses (ms): {pause_bits}.\n"
        f"- Leading pause budget (ms): {guidance.get('leading_pause_ms', 0)}.\n"
        f"- Trailing pause budget (ms): {guidance.get('trailing_pause_ms', 0)}.\n"
        f"- Prefer punctuation that supports short phrases; target about {guidance.get('max_phrase_words', 8)} words or fewer per phrase when natural.\n"
        f"- Source speaking rate hint: {speaking_rate_text}."
    )


def _format_translation_context_for_prompt(context_package: dict[str, Any] | None) -> str:
    if not context_package:
        return "Scene context: unavailable."
    scene = context_package.get("scene") or {}
    target_speaker = context_package.get("target_speaker") or {}
    target_segment = context_package.get("target_segment") or {}
    local_segments = context_package.get("local_context_segments") or []
    local_dialogue = []
    for item in local_segments:
        speaker_label = item.get("speaker_label") or "unknown"
        text = item.get("text_corrected") or item.get("text_raw") or ""
        if text:
            local_dialogue.append(f"{speaker_label}: {text}")
    chapter_bits = " | ".join(
        str(chapter.get("headline") or chapter.get("summary") or "").strip()
        for chapter in (context_package.get("scene_chapters") or [])
        if str(chapter.get("headline") or chapter.get("summary") or "").strip()
    ) or "none"
    entity_bits = ", ".join(
        str(entity.get("text") or entity.get("entity") or "").strip()
        for entity in (context_package.get("scene_entities") or [])
        if str(entity.get("text") or entity.get("entity") or "").strip()
    ) or "none"
    speaker_hint_bits = ", ".join(
        str(value)
        for value in (
            target_speaker.get("voice_family_hint"),
            target_speaker.get("delivery_hint"),
            target_speaker.get("pitch_band_hint"),
        )
        if value
    ) or "none"
    paragraph_text = str((context_package.get("paragraph_context") or {}).get("text") or "").strip() or "none"
    review_bits = ", ".join(target_segment.get("review_reasons", [])) or "none"
    return (
        "Scene context:\n"
        f"- Scene speaker count: {scene.get('speaker_count', 'unknown')}.\n"
        f"- Target speaker hints: {speaker_hint_bits}.\n"
        f"- Nearby dialogue: {' | '.join(local_dialogue) if local_dialogue else 'none'}.\n"
        f"- Paragraph text: {paragraph_text}.\n"
        f"- Chapter cues: {chapter_bits}.\n"
        f"- Entities: {entity_bits}.\n"
        f"- Review flags: {review_bits}."
    )


def _context_summary_notes(context_package: dict[str, Any] | None) -> dict[str, Any]:
    if not context_package:
        return {"available": False}
    scene = context_package.get("scene") or {}
    target_speaker = context_package.get("target_speaker") or {}
    return {
        "available": True,
        "speaker_count": scene.get("speaker_count"),
        "paragraph_count": scene.get("paragraph_count"),
        "conversation_window_count": scene.get("conversation_window_count"),
        "target_voice_family_hint": target_speaker.get("voice_family_hint"),
        "target_delivery_hint": target_speaker.get("delivery_hint"),
    }


def _normalize_translated_text(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    cleaned = re.sub(r"\s+([,.;:!?，。！？；：])", r"\1", cleaned)
    cleaned = re.sub(r"([(\[{])\s+", r"\1", cleaned)
    cleaned = re.sub(r"\s+([)\]}])", r"\1", cleaned)
    return cleaned


def _coerce_int(value: Any, fallback: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback
