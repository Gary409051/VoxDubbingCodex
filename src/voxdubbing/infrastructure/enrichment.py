from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from typing import Any

from voxdubbing.infrastructure.canonical import (
    CanonicalJobUnderstanding,
    CanonicalSegment,
    CanonicalSpeaker,
    CanonicalUtterance,
)


def enrich_canonical_job_understanding(canonical: CanonicalJobUnderstanding) -> CanonicalJobUnderstanding:
    segments_by_speaker: dict[str, list[CanonicalSegment]] = defaultdict(list)
    for segment in canonical.segments:
        if segment.speaker_id:
            segments_by_speaker[segment.speaker_id].append(segment)

    enriched_speakers = [
        _enrich_speaker(speaker, segments_by_speaker.get(speaker.speaker_id, []))
        for speaker in canonical.speakers
    ]
    enriched_segments = [_enrich_segment(segment) for segment in canonical.segments]
    enriched_utterances = _enrich_utterances(canonical.utterances, enriched_segments)
    paragraphs = _build_paragraphs(enriched_utterances)
    conversation_windows = _build_conversation_windows(paragraphs)
    diagnostics = dict(canonical.diagnostics)
    diagnostics["enrichment_summary"] = {
        "speaker_count": len(enriched_speakers),
        "paragraph_count": len(paragraphs),
        "conversation_window_count": len(conversation_windows),
        "review_segment_count": sum(
            1 for segment in enriched_segments if segment.diagnostics.get("needs_review") is True
        ),
    }
    return canonical.model_copy(
        update={
            "speakers": enriched_speakers,
            "segments": enriched_segments,
            "utterances": enriched_utterances,
            "paragraphs": paragraphs,
            "conversation_windows": conversation_windows,
            "diagnostics": diagnostics,
        }
    )


def _enrich_speaker(speaker: CanonicalSpeaker, segments: list[CanonicalSegment]) -> CanonicalSpeaker:
    expression_rows = [
        segment.expression_summary
        for segment in segments
        if isinstance(segment.expression_summary, dict)
    ]
    pitch_values = [
        float(row["pitch_median_hz"])
        for row in expression_rows
        if row.get("pitch_median_hz") is not None
    ]
    speaking_rates = [
        float(row["speaking_rate_wps"])
        for row in expression_rows
        if row.get("speaking_rate_wps") is not None
    ]
    emotion_counts = Counter(
        str(row.get("emotion_hint"))
        for row in expression_rows
        if row.get("emotion_hint")
    )
    intensity_counts = Counter(
        str(row.get("intensity_hint"))
        for row in expression_rows
        if row.get("intensity_hint")
    )
    dominant_emotion = emotion_counts.most_common(1)[0][0] if emotion_counts else None
    dominant_intensity = intensity_counts.most_common(1)[0][0] if intensity_counts else None
    median_pitch = round(statistics.median(pitch_values), 1) if pitch_values else None
    average_rate = round(statistics.mean(speaking_rates), 3) if speaking_rates else None
    voice_family_hint = _voice_family_hint(median_pitch)
    acoustic_profile = dict(speaker.acoustic_profile)
    acoustic_profile.update(
        {
            "pitch_median_hz": median_pitch,
            "speaking_rate_wps": average_rate,
            "segment_count": len(segments),
        }
    )
    demographic_hints = dict(speaker.demographic_hints)
    if voice_family_hint is not None:
        demographic_hints["voice_family_hint"] = voice_family_hint
    if median_pitch is not None:
        demographic_hints["pitch_band_hint"] = _pitch_band_hint(median_pitch)
    if dominant_emotion is not None:
        demographic_hints["delivery_hint"] = dominant_emotion
    diagnostics = dict(speaker.diagnostics)
    diagnostics["aggregate_expression"] = {
        "dominant_emotion_hint": dominant_emotion,
        "dominant_intensity_hint": dominant_intensity,
        "pitch_observation_count": len(pitch_values),
        "speaking_rate_observation_count": len(speaking_rates),
    }
    return speaker.model_copy(
        update={
            "acoustic_profile": acoustic_profile,
            "demographic_hints": demographic_hints,
            "diagnostics": diagnostics,
        }
    )


def _enrich_segment(segment: CanonicalSegment) -> CanonicalSegment:
    diagnostics = dict(segment.diagnostics)
    review_reasons: list[str] = []
    reconciliation = diagnostics.get("speaker_reconciliation")
    if isinstance(reconciliation, dict):
        status = reconciliation.get("status")
        if status in {"ambiguous", "conflicted", "unmapped", "no_overlap"}:
            review_reasons.append(f"speaker_{status}")
    if segment.overlap:
        review_reasons.append("segment_overlap")
    if not segment.text_raw.strip():
        review_reasons.append("empty_source_text")
    fit_status = segment.fit_constraints.get("fit_status")
    if fit_status in {"too_long", "too_short"}:
        review_reasons.append(f"fit_{fit_status}")
    if isinstance(segment.expression_summary, dict):
        intensity_hint = segment.expression_summary.get("intensity_hint")
        emotion_hint = segment.expression_summary.get("emotion_hint")
        diagnostics["delivery_hint"] = {
            "intensity_hint": intensity_hint,
            "emotion_hint": emotion_hint,
        }
    diagnostics["review_reasons"] = review_reasons
    diagnostics["needs_review"] = bool(review_reasons)
    return segment.model_copy(update={"diagnostics": diagnostics})


def _enrich_utterances(
    utterances: list[CanonicalUtterance],
    segments: list[CanonicalSegment],
) -> list[CanonicalUtterance]:
    enriched: list[CanonicalUtterance] = []
    for utterance in utterances:
        matching_segments = [
            segment
            for segment in segments
            if segment.end_seconds > utterance.start_seconds and segment.start_seconds < utterance.end_seconds
        ]
        best_segment = max(
            matching_segments,
            key=lambda segment: min(segment.end_seconds, utterance.end_seconds) - max(segment.start_seconds, utterance.start_seconds),
            default=None,
        )
        style_hints = dict(utterance.style_hints)
        diagnostics = dict(utterance.diagnostics)
        if best_segment and isinstance(best_segment.expression_summary, dict):
            for key in ("emotion_hint", "intensity_hint", "speaking_rate_wps", "pause_leading_ms", "pause_trailing_ms"):
                value = best_segment.expression_summary.get(key)
                if value is not None:
                    style_hints[key] = value
        if utterance.sentiment and utterance.sentiment.get("label"):
            style_hints["sentiment_label"] = utterance.sentiment["label"]
        if best_segment:
            diagnostics["related_segment_id"] = best_segment.segment_id
            diagnostics["related_segment_review"] = {
                "needs_review": best_segment.diagnostics.get("needs_review"),
                "review_reasons": best_segment.diagnostics.get("review_reasons", []),
            }
        enriched.append(
            utterance.model_copy(
                update={
                    "style_hints": style_hints,
                    "diagnostics": diagnostics,
                }
            )
        )
    return enriched


def _build_paragraphs(utterances: list[CanonicalUtterance]) -> list[dict[str, Any]]:
    if not utterances:
        return []
    paragraphs: list[dict[str, Any]] = []
    current: list[CanonicalUtterance] = [utterances[0]]
    for utterance in utterances[1:]:
        previous = current[-1]
        gap = utterance.start_seconds - previous.end_seconds
        speaker_changed = utterance.speaker_id != previous.speaker_id
        if gap > 1.2 or (speaker_changed and gap > 0.35):
            paragraphs.append(_build_paragraph_record(len(paragraphs), current))
            current = [utterance]
        else:
            current.append(utterance)
    if current:
        paragraphs.append(_build_paragraph_record(len(paragraphs), current))
    return paragraphs


def _build_paragraph_record(index: int, utterances: list[CanonicalUtterance]) -> dict[str, Any]:
    return {
        "paragraph_id": f"paragraph:{index}",
        "start_seconds": utterances[0].start_seconds,
        "end_seconds": utterances[-1].end_seconds,
        "speaker_ids": [speaker_id for speaker_id in dict.fromkeys(utterance.speaker_id for utterance in utterances if utterance.speaker_id)],
        "utterance_ids": [utterance.utterance_id for utterance in utterances],
        "text": " ".join(utterance.text for utterance in utterances if utterance.text).strip(),
    }


def _build_conversation_windows(paragraphs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not paragraphs:
        return []
    windows: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = [paragraphs[0]]
    for paragraph in paragraphs[1:]:
        previous = current[-1]
        gap = float(paragraph["start_seconds"]) - float(previous["end_seconds"])
        if gap > 3.0 or len(current) >= 6:
            windows.append(_build_conversation_window(len(windows), current))
            current = [paragraph]
        else:
            current.append(paragraph)
    if current:
        windows.append(_build_conversation_window(len(windows), current))
    return windows


def _build_conversation_window(index: int, paragraphs: list[dict[str, Any]]) -> dict[str, Any]:
    speaker_ids = []
    for paragraph in paragraphs:
        for speaker_id in paragraph.get("speaker_ids", []):
            if speaker_id not in speaker_ids:
                speaker_ids.append(speaker_id)
    return {
        "window_id": f"conversation:{index}",
        "start_seconds": paragraphs[0]["start_seconds"],
        "end_seconds": paragraphs[-1]["end_seconds"],
        "paragraph_ids": [paragraph["paragraph_id"] for paragraph in paragraphs],
        "speaker_ids": speaker_ids,
        "paragraph_count": len(paragraphs),
    }


def _voice_family_hint(median_pitch_hz: float | None) -> str | None:
    if median_pitch_hz is None:
        return None
    if median_pitch_hz < 145:
        return "low_male_like"
    if median_pitch_hz < 190:
        return "mid_male_like"
    if median_pitch_hz < 255:
        return "mid_female_like"
    return "bright_high"


def _pitch_band_hint(median_pitch_hz: float) -> str:
    if median_pitch_hz < 145:
        return "low"
    if median_pitch_hz < 190:
        return "mid"
    if median_pitch_hz < 255:
        return "high"
    return "very_high"
