from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
import re
from typing import Any

from voxdubbing.infrastructure.minimaxi import MiniMaxiChatClient, parse_json_object_from_text
from voxdubbing.infrastructure.settings import Settings


@dataclass(frozen=True)
class TranscriptCorrectionResult:
    corrected_text: str
    notes: dict[str, Any]
    model_name: str


@dataclass(frozen=True)
class ConversationTranscriptCorrectionResult:
    corrected_segments: list[dict[str, Any]]
    notes: dict[str, Any]
    model_name: str


class TranscriptCorrector:
    def correct(
        self,
        *,
        source_text: str,
        source_language: str,
        segment_duration_seconds: float,
        speaker_label: str | None,
    ) -> TranscriptCorrectionResult:
        raise NotImplementedError

    def correct_conversation(
        self,
        *,
        source_language: str,
        segment_entries: list[dict[str, Any]],
        context_package: dict[str, Any] | None = None,
    ) -> ConversationTranscriptCorrectionResult:
        corrected_segments: list[dict[str, Any]] = []
        for entry in segment_entries:
            result = self.correct(
                source_text=str(entry.get("source_text") or ""),
                source_language=source_language,
                segment_duration_seconds=float(entry.get("duration_seconds") or 0.05),
                speaker_label=entry.get("speaker_label"),
            )
            corrected_segments.append(
                {
                    "segment_id": entry.get("segment_id"),
                    "speaker_id": entry.get("speaker_id"),
                    "speaker_label": entry.get("speaker_label"),
                    "start_seconds": entry.get("start_seconds"),
                    "end_seconds": entry.get("end_seconds"),
                    "source_text": entry.get("source_text", ""),
                    "corrected_text": result.corrected_text,
                    "notes": result.notes,
                }
            )
        return ConversationTranscriptCorrectionResult(
            corrected_segments=corrected_segments,
            notes={
                "mode": "iterative-fallback",
                "provider": "segment-correction-loop",
                "context_used": bool(context_package),
            },
            model_name=(corrected_segments[0]["notes"].get("provider") if corrected_segments else "transcript-correction-loop"),
        )


class StubTranscriptCorrector(TranscriptCorrector):
    def correct(
        self,
        *,
        source_text: str,
        source_language: str,
        segment_duration_seconds: float,
        speaker_label: str | None,
    ) -> TranscriptCorrectionResult:
        if not source_text.strip():
            return TranscriptCorrectionResult(
                corrected_text="",
                notes={
                    "mode": "stub",
                    "skip_reason": "empty_source_text",
                    "source_language": source_language,
                    "segment_duration_seconds": segment_duration_seconds,
                    "speaker_label": speaker_label,
                },
                model_name="stub-transcript-correction",
            )
        return TranscriptCorrectionResult(
            corrected_text=source_text,
            notes={
                "mode": "stub",
                "source_language": source_language,
                "segment_duration_seconds": segment_duration_seconds,
                "speaker_label": speaker_label,
            },
            model_name="stub-transcript-correction",
        )


class MiniMaxiTranscriptCorrector(TranscriptCorrector):
    def __init__(self, settings: Settings):
        api_key = settings.minimaxi_api_key
        if not api_key:
            raise RuntimeError(
                "MiniMaxi transcript correction is configured, but no API key was found. "
                "Set `VOXDUBBING_MINIMAXI_API_KEY` or `MINIMAXI_API_KEY`."
            )
        self._client = MiniMaxiChatClient(
            api_key=api_key,
            api_base_url=settings.minimaxi_api_base_url,
            model=settings.minimaxi_model,
            timeout_seconds=settings.translation_timeout_seconds,
        )
        self._model_name = settings.minimaxi_model
        self._system_prompt = (
            "You are a speech transcription correction engine for multilingual dubbing pipelines.\n\n"
            "Your task is to minimally correct ASR transcripts while preserving the original wording, "
            "structure, and speaker continuity.\n\n"
            "You operate under a STRICT CONSERVATIVE EDIT POLICY:\n\n"
            "GLOBAL RULES (MANDATORY):\n"
            "- Do NOT paraphrase or rephrase.\n"
            "- Do NOT improve fluency, style, or tone.\n"
            "- Do NOT rewrite sentences.\n"
            "- Do NOT add or remove information.\n"
            "- Do NOT normalize spoken language into written language.\n"
            "- Do NOT remove filler words unless they are clear ASR errors.\n"
            "- Preserve original sentence structure and wording as much as possible.\n"
            "- Preserve segment boundaries and speaker continuity exactly.\n\n"
            "ALLOWED CHANGES (ONLY IF HIGH CONFIDENCE):\n"
            "- Fix obvious misrecognized words that break meaning (e.g., wrong homophones in context)\n"
            "- Fix clearly incorrect words using surrounding context (conversation-level reasoning allowed)\n"
            "- Fix broken or split words caused by ASR errors\n"
            "- Fix obvious number, date, or named entity errors ONLY if unambiguous\n"
            "- Apply minimal punctuation/casing corrections ONLY when necessary for meaning\n\n"
            "STRICT DECISION RULE:\n"
            "- If you are NOT highly confident a token is incorrect -> KEEP IT UNCHANGED\n"
            "- Prefer the smallest possible edit (single-word substitution over rewrites)\n"
            "- Minimize edit distance between input and output\n\n"
            "CONTEXT USAGE:\n"
            "- You may use surrounding segments ONLY to resolve obvious recognition errors\n"
            "- Do NOT use context to rewrite or improve phrasing\n\n"
            "OUTPUT CONTRACT:\n"
            "- Return JSON ONLY (no extra text)\n"
            "- Do NOT include explanations outside JSON\n"
            "- Each correction must be minimal and localized\n\n"
            "INTERNAL CHECK (before output):\n"
            "- Verify that no unnecessary changes were made\n"
            "- Verify that original meaning and structure are preserved\n"
            "- Verify that edits are limited to clear ASR errors\n"
            "- Verify that return is JSON with no errors"
        )

    def correct(
        self,
        *,
        source_text: str,
        source_language: str,
        segment_duration_seconds: float,
        speaker_label: str | None,
    ) -> TranscriptCorrectionResult:
        if not source_text.strip():
            return TranscriptCorrectionResult(
                corrected_text="",
                notes={
                    "provider": "minimaxi",
                    "skip_reason": "empty_source_text",
                    "source_language": source_language,
                    "segment_duration_seconds": segment_duration_seconds,
                    "speaker_label": speaker_label,
                },
                model_name=self._model_name,
            )
        content = self._client.complete_text(
            system_prompt=self._system_prompt,
            user_prompt=(
                f"Source language: {source_language}\n"
                f"Speaker label: {speaker_label or 'unknown'}\n"
                f"Segment duration seconds: {segment_duration_seconds:.2f}\n"
                "Task: minimally correct likely ASR mistakes while preserving the original wording and structure.\n"
                "Return a JSON object with keys corrected_text, confidence_note, notes.\n"
                f"Transcript:\n{source_text}"
            ),
        )
        parsed = parse_json_object_from_text(content)
        corrected_text = str(parsed.get("corrected_text", "")).strip()
        if not corrected_text and source_text.strip():
            raise RuntimeError(f"MiniMaxi transcript correction omitted corrected_text: {parsed}")
        corrected_text, validation = _apply_conservative_correction_guard(
            source_text=source_text,
            corrected_text=corrected_text,
            confidence_note=str(parsed.get("confidence_note", "") or ""),
            notes=str(parsed.get("notes", "") or ""),
        )
        return TranscriptCorrectionResult(
            corrected_text=corrected_text,
            notes={
                "provider": "minimaxi",
                "confidence_note": parsed.get("confidence_note", ""),
                "notes": parsed.get("notes", ""),
                "validation": validation,
                "source_language": source_language,
                "segment_duration_seconds": segment_duration_seconds,
                "speaker_label": speaker_label,
            },
            model_name=self._model_name,
        )

    def correct_conversation(
        self,
        *,
        source_language: str,
        segment_entries: list[dict[str, Any]],
        context_package: dict[str, Any] | None = None,
    ) -> ConversationTranscriptCorrectionResult:
        non_empty_entries = [entry for entry in segment_entries if str(entry.get("source_text") or "").strip()]
        if not non_empty_entries:
            return ConversationTranscriptCorrectionResult(
                corrected_segments=[
                    {
                        "segment_id": entry.get("segment_id"),
                        "speaker_id": entry.get("speaker_id"),
                        "speaker_label": entry.get("speaker_label"),
                        "start_seconds": entry.get("start_seconds"),
                        "end_seconds": entry.get("end_seconds"),
                        "source_text": entry.get("source_text", ""),
                        "corrected_text": "",
                        "notes": {"skip_reason": "empty_source_text"},
                    }
                    for entry in segment_entries
                ],
                notes={"provider": "minimaxi", "skip_reason": "empty_source_text"},
                model_name=self._model_name,
            )

        content = self._client.complete_text(
            system_prompt=self._system_prompt,
            user_prompt=(
                f"Source language: {source_language}\n\n"
                "CONTEXT (for disambiguation only — DO NOT rewrite based on this):\n"
                f"{_format_transcript_conversation_context_for_prompt(context_package)}\n\n"
                "TASK:\n"
                "Correct the full conversation with MINIMAL edits, strictly following the system rules.\n\n"
                "CRITICAL REQUIREMENTS:\n"
                "- Preserve segment_id exactly\n"
                "- Preserve speaker continuity exactly\n"
                "- Preserve original wording and structure as much as possible\n"
                "- Only fix clear ASR errors (no paraphrasing or stylistic changes)\n"
                "- Minimize edit distance between original and corrected text\n\n"
                "OUTPUT FORMAT:\n"
                "Return a JSON object with keys:\n"
                "- segment_corrections: array of objects\n"
                "  - segment_id\n"
                "  - corrected_text\n"
                '  - confidence_note (e.g., "high_confidence_change", "no_change", "low_confidence_kept")\n'
                "  - notes (brief justification ONLY if a change is made; otherwise empty string)\n"
                "- conversation_notes: overall notes (keep concise, optional)\n\n"
                "CONSERVATIVE POLICY:\n"
                "- If uncertain -> do not change\n"
                "- Prefer single-word fixes over multi-word edits\n"
                "- Do not fix grammar unless it breaks meaning\n"
                "- Do not add punctuation unless necessary for clarity\n\n"
                f"Conversation segments:\n{_format_transcript_segment_entries_for_prompt(segment_entries)}"
            ),
        )
        parsed = parse_json_object_from_text(content)
        parsed_entries = parsed.get("segment_corrections")
        if not isinstance(parsed_entries, list):
            raise RuntimeError(f"MiniMaxi transcript correction response omitted segment_corrections: {parsed}")
        corrections_by_id: dict[str, dict[str, Any]] = {}
        for item in parsed_entries:
            if not isinstance(item, dict):
                continue
            segment_id = str(item.get("segment_id") or "").strip()
            if not segment_id:
                continue
            corrections_by_id[segment_id] = item

        corrected_segments: list[dict[str, Any]] = []
        missing_segment_ids: list[str] = []
        for entry in segment_entries:
            segment_id = str(entry.get("segment_id") or "")
            parsed_entry = corrections_by_id.get(segment_id) or {}
            corrected_text = str(parsed_entry.get("corrected_text") or "").strip()
            if not corrected_text and str(entry.get("source_text") or "").strip():
                corrected_text = str(entry.get("source_text") or "")
                missing_segment_ids.append(segment_id)
            corrected_text, validation = _apply_conservative_correction_guard(
                source_text=str(entry.get("source_text") or ""),
                corrected_text=corrected_text,
                confidence_note=str(parsed_entry.get("confidence_note", "") or ""),
                notes=str(parsed_entry.get("notes", "") or ""),
            )
            corrected_segments.append(
                {
                    "segment_id": segment_id,
                    "speaker_id": entry.get("speaker_id"),
                    "speaker_label": entry.get("speaker_label"),
                    "start_seconds": entry.get("start_seconds"),
                    "end_seconds": entry.get("end_seconds"),
                    "source_text": entry.get("source_text", ""),
                    "corrected_text": corrected_text,
                    "notes": {
                        "provider": "minimaxi",
                        "confidence_note": parsed_entry.get("confidence_note", ""),
                        "notes": parsed_entry.get("notes", ""),
                        "validation": validation,
                        "source_language": source_language,
                    },
                }
            )

        return ConversationTranscriptCorrectionResult(
            corrected_segments=corrected_segments,
            notes={
                "provider": "minimaxi",
                "conversation_notes": parsed.get("conversation_notes", ""),
                "context_used": bool(context_package),
                "missing_segment_ids": missing_segment_ids,
            },
            model_name=self._model_name,
        )


def _format_transcript_segment_entries_for_prompt(segment_entries: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for entry in segment_entries:
        lines.append(
            "\n".join(
                [
                    f"- segment_id: {entry.get('segment_id')}",
                    f"  speaker_label: {entry.get('speaker_label') or 'unknown'}",
                    f"  start_seconds: {float(entry.get('start_seconds') or 0.0):.2f}",
                    f"  end_seconds: {float(entry.get('end_seconds') or 0.0):.2f}",
                    f"  source_text: {str(entry.get('source_text') or '').strip()}",
                ]
            )
        )
    return "\n".join(lines)


def _format_transcript_conversation_context_for_prompt(context_package: dict[str, Any] | None) -> str:
    if not context_package:
        return "Conversation context: none"
    scene = context_package.get("scene") or {}
    summary = context_package.get("conversation_summary") or {}
    return (
        "Conversation context:\n"
        f"- speaker_count: {scene.get('speaker_count', 0)}\n"
        f"- segment_count: {scene.get('segment_count', 0)}\n"
        f"- paragraph_count: {scene.get('paragraph_count', 0)}\n"
        f"- conversation_window_count: {scene.get('conversation_window_count', 0)}\n"
        f"- summary: {summary.get('text', '')}"
    )


def _apply_conservative_correction_guard(
    *,
    source_text: str,
    corrected_text: str,
    confidence_note: str,
    notes: str,
) -> tuple[str, dict[str, Any]]:
    source = source_text.strip()
    corrected = corrected_text.strip()
    if not source or not corrected or source == corrected:
        return corrected, {"accepted": True, "reason": "unchanged"}

    if _normalize_surface_text(source) == _normalize_surface_text(corrected):
        return corrected, {"accepted": True, "reason": "surface_normalization_only"}

    source_tokens = _tokenize_for_correction_guard(source)
    corrected_tokens = _tokenize_for_correction_guard(corrected)
    if not source_tokens or not corrected_tokens:
        return corrected, {"accepted": True, "reason": "tokenization_unavailable"}

    prefix_len = 0
    while (
        prefix_len < len(source_tokens)
        and prefix_len < len(corrected_tokens)
        and source_tokens[prefix_len] == corrected_tokens[prefix_len]
    ):
        prefix_len += 1

    suffix_len = 0
    max_suffix = min(len(source_tokens) - prefix_len, len(corrected_tokens) - prefix_len)
    while (
        suffix_len < max_suffix
        and source_tokens[len(source_tokens) - 1 - suffix_len]
        == corrected_tokens[len(corrected_tokens) - 1 - suffix_len]
    ):
        suffix_len += 1

    source_changed_tokens = source_tokens[prefix_len : len(source_tokens) - suffix_len if suffix_len else len(source_tokens)]
    corrected_changed_tokens = corrected_tokens[
        prefix_len : len(corrected_tokens) - suffix_len if suffix_len else len(corrected_tokens)
    ]
    if not source_changed_tokens and not corrected_changed_tokens:
        return corrected, {"accepted": True, "reason": "no_effective_change"}

    source_changed_text = "".join(source_changed_tokens)
    corrected_changed_text = "".join(corrected_changed_tokens)
    similarity = SequenceMatcher(None, source_changed_text, corrected_changed_text).ratio()

    if len(source_changed_tokens) <= 1 and len(corrected_changed_tokens) <= 1 and similarity >= 0.45:
        return corrected, {"accepted": True, "reason": "localized_single_token_fix", "similarity": round(similarity, 3)}

    confidence = confidence_note.strip().lower()
    if confidence in {"no_change", "low_confidence_kept"}:
        return source, {
            "accepted": False,
            "reason": "low_confidence_rewrite_reverted",
            "similarity": round(similarity, 3),
        }

    if similarity < 0.5:
        return source, {
            "accepted": False,
            "reason": "low_overlap_rewrite_reverted",
            "similarity": round(similarity, 3),
            "source_changed_text": source_changed_text,
            "corrected_changed_text": corrected_changed_text,
            "model_notes": notes,
        }

    return corrected, {"accepted": True, "reason": "conservative_rewrite_allowed", "similarity": round(similarity, 3)}


def _normalize_surface_text(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", text, flags=re.UNICODE).lower()


def _tokenize_for_correction_guard(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9']+|[\u4e00-\u9fff]+", text.lower())


def build_transcript_corrector(settings: Settings) -> TranscriptCorrector:
    provider = settings.translation_provider
    if provider == "stub":
        return StubTranscriptCorrector()
    if provider == "minimaxi":
        return MiniMaxiTranscriptCorrector(settings)
    if provider == "openai":
        return StubTranscriptCorrector()
    if provider == "google_cloud":
        return StubTranscriptCorrector()
    if provider == "auto":
        if settings.minimaxi_api_key:
            return MiniMaxiTranscriptCorrector(settings)
        return StubTranscriptCorrector()
    raise RuntimeError(f"Unsupported transcript-correction provider: {provider}")
