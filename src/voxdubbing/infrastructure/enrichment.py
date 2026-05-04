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
    enriched_speakers = _add_relative_speaker_hints(enriched_speakers)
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
    pitch_ranges = [
        float(row["pitch_range_hz"])
        for row in expression_rows
        if row.get("pitch_range_hz") is not None
    ]
    speaking_rates = [
        float(row["speaking_rate_wps"])
        for row in expression_rows
        if row.get("speaking_rate_wps") is not None
    ]
    avg_rms_values = [
        float(row["avg_rms"])
        for row in expression_rows
        if row.get("avg_rms") is not None
    ]
    peak_rms_values = [
        float(row["peak_rms"])
        for row in expression_rows
        if row.get("peak_rms") is not None
    ]
    voiced_ratios = [
        float(row["voiced_ratio"])
        for row in expression_rows
        if row.get("voiced_ratio") is not None
    ]
    energy_variabilities = [
        float(row["energy_variability"])
        for row in expression_rows
        if row.get("energy_variability") is not None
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
    median_pitch_range = round(statistics.median(pitch_ranges), 1) if pitch_ranges else None
    average_rate = round(statistics.mean(speaking_rates), 3) if speaking_rates else None
    average_rms = round(statistics.mean(avg_rms_values), 4) if avg_rms_values else None
    average_peak_rms = round(statistics.mean(peak_rms_values), 4) if peak_rms_values else None
    average_voiced_ratio = round(statistics.mean(voiced_ratios), 4) if voiced_ratios else None
    average_energy_variability = round(statistics.mean(energy_variabilities), 4) if energy_variabilities else None
    voice_family_hint = _voice_family_hint(median_pitch)
    acoustic_profile = dict(speaker.acoustic_profile)
    acoustic_profile.update(
        {
            "pitch_median_hz": median_pitch,
            "pitch_range_hz": median_pitch_range,
            "speaking_rate_wps": average_rate,
            "avg_rms": average_rms,
            "peak_rms": average_peak_rms,
            "voiced_ratio": average_voiced_ratio,
            "energy_variability": average_energy_variability,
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
    if average_rate is not None:
        demographic_hints["pace_hint"] = _pace_hint(average_rate)
    if dominant_intensity is not None:
        demographic_hints["energy_hint"] = dominant_intensity
    elif average_rms is not None and average_peak_rms is not None:
        demographic_hints["energy_hint"] = _energy_hint(average_rms, average_peak_rms)
    if median_pitch is not None:
        demographic_hints["resonance_hint"] = _resonance_hint(median_pitch)
    if median_pitch_range is not None or average_energy_variability is not None:
        demographic_hints["expressiveness_hint"] = _expressiveness_hint(
            median_pitch_range,
            average_energy_variability,
        )
    diagnostics = dict(speaker.diagnostics)
    diagnostics["aggregate_expression"] = {
        "dominant_emotion_hint": dominant_emotion,
        "dominant_intensity_hint": dominant_intensity,
        "pitch_observation_count": len(pitch_values),
        "pitch_range_observation_count": len(pitch_ranges),
        "speaking_rate_observation_count": len(speaking_rates),
        "energy_observation_count": len(avg_rms_values),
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
            "tone_hint": segment.expression_summary.get("tone_hint"),
            "audio_effect_hint": segment.expression_summary.get("audio_effect_hint"),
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
            for key in (
                "emotion_hint",
                "fish_emotion_hint",
                "tone_hint",
                "audio_effect_hint",
                "intensity_hint",
                "speaking_rate_wps",
                "pause_leading_ms",
                "pause_trailing_ms",
            ):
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


def _pace_hint(speaking_rate_wps: float) -> str:
    if speaking_rate_wps < 2.2:
        return "measured"
    if speaking_rate_wps > 3.35:
        return "quick"
    return "balanced"


def _energy_hint(avg_rms: float, peak_rms: float) -> str:
    if peak_rms > 0.18 or avg_rms > 0.08:
        return "strong"
    if peak_rms < 0.03 and avg_rms < 0.015:
        return "quiet"
    return "medium"


def _resonance_hint(median_pitch_hz: float) -> str:
    if median_pitch_hz < 145:
        return "deep"
    if median_pitch_hz > 235:
        return "bright"
    return "neutral"


def _expressiveness_hint(pitch_range_hz: float | None, energy_variability: float | None) -> str:
    if (pitch_range_hz or 0.0) >= 85 or (energy_variability or 0.0) >= 0.06:
        return "dynamic"
    if (pitch_range_hz or 0.0) <= 35 and (energy_variability or 0.0) <= 0.025:
        return "steady"
    return "moderate"


def _add_relative_speaker_hints(speakers: list[CanonicalSpeaker]) -> list[CanonicalSpeaker]:
    grouped: dict[str, list[CanonicalSpeaker]] = defaultdict(list)
    for speaker in speakers:
        family = str(speaker.demographic_hints.get("voice_family_hint") or "unknown")
        grouped[family].append(speaker)

    updated_by_id: dict[str, CanonicalSpeaker] = {speaker.speaker_id: speaker for speaker in speakers}
    for family_speakers in grouped.values():
        if len(family_speakers) < 2:
            continue
        _apply_relative_hint(
            updated_by_id,
            family_speakers,
            metric_key="pitch_median_hz",
            low_hint=("relative_pitch_hint", "deepest"),
            high_hint=("relative_pitch_hint", "brightest"),
        )
        _apply_relative_hint(
            updated_by_id,
            family_speakers,
            metric_key="speaking_rate_wps",
            low_hint=("relative_pace_hint", "most_measured"),
            high_hint=("relative_pace_hint", "quickest"),
        )
        _apply_relative_hint(
            updated_by_id,
            family_speakers,
            metric_key="avg_rms",
            low_hint=("relative_energy_hint", "softest"),
            high_hint=("relative_energy_hint", "strongest"),
        )
    return [updated_by_id[speaker.speaker_id] for speaker in speakers]


def _apply_relative_hint(
    updated_by_id: dict[str, CanonicalSpeaker],
    speakers: list[CanonicalSpeaker],
    *,
    metric_key: str,
    low_hint: tuple[str, str],
    high_hint: tuple[str, str],
) -> None:
    measured = [
        speaker
        for speaker in speakers
        if isinstance(speaker.acoustic_profile.get(metric_key), (int, float))
    ]
    if len(measured) < 2:
        return
    ordered = sorted(measured, key=lambda speaker: float(speaker.acoustic_profile[metric_key]))
    low_value = float(ordered[0].acoustic_profile[metric_key])
    high_value = float(ordered[-1].acoustic_profile[metric_key])
    if abs(high_value - low_value) < 1e-6:
        return
    low_speaker = ordered[0]
    high_speaker = ordered[-1]
    for speaker, hint in ((low_speaker, low_hint), (high_speaker, high_hint)):
        current = updated_by_id[speaker.speaker_id]
        demographic_hints = dict(current.demographic_hints)
        demographic_hints[hint[0]] = hint[1]
        updated_by_id[speaker.speaker_id] = current.model_copy(update={"demographic_hints": demographic_hints})
