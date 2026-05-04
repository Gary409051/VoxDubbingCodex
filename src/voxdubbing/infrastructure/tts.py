from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from voxdubbing.infrastructure.canonical import CanonicalJobUnderstanding
from voxdubbing.infrastructure.fish_audio_models import FishAudioModelSummary
from voxdubbing.infrastructure.settings import Settings
from voxdubbing.infrastructure.voice_engines import (
    TTSResult,
    VoiceEngine,
    StubVoiceEngine,
    _build_voice_setting,
    build_fish_expression_prefix,
    build_voice_engine,
    resolve_tts_engine_name,
)


@dataclass(frozen=True)
class TTSPlanningResult:
    speaker_profile: dict[str, Any]
    expression_features: dict[str, Any]
    plan_notes: dict[str, Any]


@dataclass(frozen=True)
class SpeakerVoiceAssignment:
    speaker_id: str
    speaker_profile: dict[str, Any]
    assignment_notes: dict[str, Any]


@dataclass(frozen=True)
class DialogueTTSBatch:
    window_id: str
    anchor_segment_id: str
    segment_ids: list[str]
    start_seconds: float
    end_seconds: float
    text: str
    speaker_reference_ids: list[str]
    speaker_map: list[dict[str, Any]]
    metadata: dict[str, Any]


class TTSProvider:
    def synthesize(
        self,
        *,
        text: str,
        target_language: str,
        expression_features: dict[str, Any] | None,
        speaker_profile: dict[str, Any] | None,
        segment_duration_seconds: float,
        context_package: dict[str, Any] | None = None,
    ) -> TTSResult:
        raise NotImplementedError

    def synthesize_dialogue(
        self,
        *,
        text: str,
        target_language: str,
        speaker_reference_ids: list[str],
        speaker_map: list[dict[str, Any]],
        duration_seconds: float,
        metadata: dict[str, Any] | None = None,
    ) -> TTSResult:
        raise RuntimeError("This TTS provider does not support dialogue synthesis.")


class EngineBackedTTSProvider(TTSProvider):
    def __init__(self, engine: VoiceEngine):
        self._engine = engine

    def synthesize(
        self,
        *,
        text: str,
        target_language: str,
        expression_features: dict[str, Any] | None,
        speaker_profile: dict[str, Any] | None,
        segment_duration_seconds: float,
        context_package: dict[str, Any] | None = None,
    ) -> TTSResult:
        plan = build_tts_plan(
            text=text,
            target_language=target_language,
            expression_features=expression_features or {},
            speaker_profile=speaker_profile or {},
            context_package=context_package,
            settings=getattr(self._engine, "_settings", None),
        )
        result = self._engine.synthesize(
            text=text,
            target_language=target_language,
            expression_features=plan.expression_features,
            speaker_profile=plan.speaker_profile,
            segment_duration_seconds=segment_duration_seconds,
        )
        return TTSResult(
            audio_bytes=result.audio_bytes,
            file_extension=result.file_extension,
            voice_profile=result.voice_profile,
            metadata={
                **result.metadata,
                "tts_plan": plan.plan_notes,
                "context_used": bool(context_package),
            },
        )

    def synthesize_dialogue(
        self,
        *,
        text: str,
        target_language: str,
        speaker_reference_ids: list[str],
        speaker_map: list[dict[str, Any]],
        duration_seconds: float,
        metadata: dict[str, Any] | None = None,
    ) -> TTSResult:
        if not hasattr(self._engine, "synthesize_dialogue"):
            raise RuntimeError("Configured TTS engine does not support dialogue synthesis.")
        result = self._engine.synthesize_dialogue(
            text=text,
            target_language=target_language,
            speaker_reference_ids=speaker_reference_ids,
            speaker_map=speaker_map,
            duration_seconds=duration_seconds,
            metadata=metadata or {},
        )
        return TTSResult(
            audio_bytes=result.audio_bytes,
            file_extension=result.file_extension,
            voice_profile=result.voice_profile,
            metadata={
                **result.metadata,
                "tts_mode": "dialogue",
            },
        )


class StubTTSProvider(EngineBackedTTSProvider):
    def __init__(self):
        super().__init__(StubVoiceEngine())


def build_tts_provider(settings: Settings) -> TTSProvider:
    engine = build_voice_engine(settings, resolve_tts_engine_name(settings))
    return EngineBackedTTSProvider(engine)


def build_tts_context_package(
    canonical: CanonicalJobUnderstanding,
    *,
    segment_id: str,
) -> dict[str, Any]:
    target_segment = next((segment for segment in canonical.segments if segment.segment_id == segment_id), None)
    if target_segment is None:
        return {}
    speaker_lookup = {speaker.speaker_id: speaker for speaker in canonical.speakers}
    target_speaker = speaker_lookup.get(target_segment.speaker_id or "")
    target_window = next(
        (
            window
            for window in canonical.conversation_windows
            if any(
                paragraph.get("paragraph_id") in window.get("paragraph_ids", [])
                for paragraph in canonical.paragraphs
                if any(utterance_id in set(paragraph.get("utterance_ids", [])) for utterance_id in target_segment.utterance_ids)
            )
        ),
        None,
    )
    segment_index = next(index for index, segment in enumerate(canonical.segments) if segment.segment_id == segment_id)
    nearby_segments = canonical.segments[max(0, segment_index - 1) : min(len(canonical.segments), segment_index + 2)]
    return {
        "scene": {
            "speaker_count": len(canonical.speakers),
            "conversation_window_count": len(canonical.conversation_windows),
        },
        "target_segment": {
            "segment_id": target_segment.segment_id,
            "review_reasons": target_segment.diagnostics.get("review_reasons", []),
            "expression_summary": target_segment.expression_summary or {},
        },
        "target_speaker": (
            {
                "speaker_id": target_speaker.speaker_id,
                "display_label": target_speaker.display_label,
                "voice_family_hint": target_speaker.demographic_hints.get("voice_family_hint"),
                "delivery_hint": target_speaker.demographic_hints.get("delivery_hint"),
                "pitch_band_hint": target_speaker.demographic_hints.get("pitch_band_hint"),
            }
            if target_speaker
            else None
        ),
        "nearby_segments": [
            {
                "segment_id": segment.segment_id,
                "speaker_id": segment.speaker_id,
                "expression_summary": segment.expression_summary or {},
                "translated_text": segment.translated_text,
            }
            for segment in nearby_segments
        ],
        "conversation_window": target_window or {},
    }


def assign_speaker_voice_profiles(
    canonical: CanonicalJobUnderstanding,
    *,
    settings: Settings,
    existing_profiles: dict[str, dict[str, Any]] | None = None,
    fish_model_catalog: list[FishAudioModelSummary] | None = None,
) -> dict[str, SpeakerVoiceAssignment]:
    existing_profiles = existing_profiles or {}
    family_state: dict[str, int] = {"male": 0, "female": 0, "unknown": 0}
    assignments: dict[str, SpeakerVoiceAssignment] = {}
    fish_reference_ids = settings.fish_audio_reference_ids if resolve_tts_engine_name(settings) == "fish_audio" else ()
    used_fish_model_ids: set[str] = set()
    for speaker_index, speaker in enumerate(canonical.speakers):
        current_profile = dict(existing_profiles.get(speaker.speaker_id) or speaker.voice_profile or {})
        voice_family_hint = str(speaker.demographic_hints.get("voice_family_hint") or "")
        family = _normalize_voice_family_hint(voice_family_hint) or "unknown"
        family_index = family_state[family]
        if fish_reference_ids:
            candidate_voice_id = fish_reference_ids[speaker_index % len(fish_reference_ids)]
            assignment_strategy = "fish-reference-catalog"
            voice_origin = "fish_audio_manual_reference"
            onboarding_status = "catalog-ready"
            assignment_notes_extra: dict[str, Any] = {}
        elif fish_model_catalog and resolve_tts_engine_name(settings) == "fish_audio":
            selected_model = _select_fish_catalog_model_for_speaker(
                fish_model_catalog,
                speaker=speaker,
                family=family,
                target_language=canonical.target_language,
                used_model_ids=used_fish_model_ids,
            )
            if selected_model is not None:
                candidate_voice_id = selected_model.model_id
                assignment_strategy = "fish-model-casting"
                voice_origin = "fish_audio_catalog"
                onboarding_status = "catalog-ready"
                used_fish_model_ids.add(selected_model.model_id)
                assignment_notes_extra = {
                    "fish_model_title": selected_model.title,
                    "fish_model_tags": list(selected_model.tags),
                    "fish_model_languages": list(selected_model.languages),
                }
            else:
                candidate_voice_id = _select_catalog_voice_for_family(
                    settings,
                    current_voice_id=str(current_profile.get("voice_id") or settings.tts_voice_id),
                    family=family,
                    family_index=family_index,
                )
                assignment_strategy = "canonical-speaker-hints"
                voice_origin = current_profile.get("voice_origin", "catalog")
                onboarding_status = current_profile.get("onboarding_status", "catalog-ready")
                assignment_notes_extra = {}
        else:
            candidate_voice_id = _select_catalog_voice_for_family(
                settings,
                current_voice_id=str(current_profile.get("voice_id") or settings.tts_voice_id),
                family=family,
                family_index=family_index,
            )
            assignment_strategy = "canonical-speaker-hints"
            voice_origin = current_profile.get("voice_origin", "catalog")
            onboarding_status = current_profile.get("onboarding_status", "catalog-ready")
            assignment_notes_extra = {}
        family_state[family] += 1
        pitch_bias, speed_bias, volume_bias = _speaker_bias_pattern(settings, family_index)
        assignment_notes = {
            "voice_family_hint": voice_family_hint or None,
            "delivery_hint": speaker.demographic_hints.get("delivery_hint"),
            "pitch_band_hint": speaker.demographic_hints.get("pitch_band_hint"),
            "catalog_family": family,
            "assignment_strategy": assignment_strategy,
            "resolved_voice_id": candidate_voice_id,
            "speaker_index": speaker_index + 1,
            **assignment_notes_extra,
        }
        assignments[speaker.speaker_id] = SpeakerVoiceAssignment(
            speaker_id=speaker.speaker_id,
            speaker_profile={
                **current_profile,
                "voice_id": candidate_voice_id,
                "voice_index": speaker_index + 1,
                "voice_origin": voice_origin,
                "onboarding_status": onboarding_status,
                "pitch_bias": int(current_profile.get("pitch_bias", pitch_bias)),
                "speed_bias": round(float(current_profile.get("speed_bias", speed_bias)), 3),
                "volume_bias": round(float(current_profile.get("volume_bias", volume_bias)), 3),
                "assignment_notes": assignment_notes,
            },
            assignment_notes=assignment_notes,
        )
    return assignments


def build_dialogue_tts_batches(
    canonical: CanonicalJobUnderstanding,
    *,
    settings: Settings,
) -> list[DialogueTTSBatch]:
    if not canonical.conversation_windows:
        return []

    segments_by_id = {segment.segment_id: segment for segment in canonical.segments}
    speakers_by_id = {speaker.speaker_id: speaker for speaker in canonical.speakers}
    paragraphs_by_id = {paragraph["paragraph_id"]: paragraph for paragraph in canonical.paragraphs}
    batches: list[DialogueTTSBatch] = []

    for window in canonical.conversation_windows:
        utterance_ids: set[str] = set()
        for paragraph_id in window.get("paragraph_ids", []):
            paragraph = paragraphs_by_id.get(paragraph_id)
            if paragraph:
                utterance_ids.update(paragraph.get("utterance_ids", []))
        window_segments = [
            segment
            for segment in canonical.segments
            if segment.translated_text.strip()
            and (
                any(utterance_id in utterance_ids for utterance_id in segment.utterance_ids)
                or (
                    segment.start_seconds < float(window.get("end_seconds", 0.0))
                    and segment.end_seconds > float(window.get("start_seconds", 0.0))
                )
            )
        ]
        window_segments.sort(key=lambda segment: segment.start_seconds)
        batches.extend(_split_dialogue_window_into_batches(window, window_segments, speakers_by_id, settings))

    covered_segment_ids = {
        segment_id
        for batch in batches
        for segment_id in batch.segment_ids
    }
    orphan_segments = [
        segment
        for segment in canonical.segments
        if segment.translated_text.strip() and segment.segment_id not in covered_segment_ids
    ]
    orphan_segments.sort(key=lambda segment: segment.start_seconds)
    for segment in orphan_segments:
        batches.extend(
            _split_dialogue_window_into_batches(
                {
                    "window_id": f"orphan:{segment.segment_id}",
                    "start_seconds": segment.start_seconds,
                    "end_seconds": segment.end_seconds,
                    "paragraph_ids": [],
                },
                [segment],
                speakers_by_id,
                settings,
            )
        )
    return batches


def build_tts_plan(
    *,
    text: str,
    target_language: str,
    expression_features: dict[str, Any],
    speaker_profile: dict[str, Any],
    context_package: dict[str, Any] | None,
    settings: Settings | None,
) -> TTSPlanningResult:
    planned_speaker_profile = dict(speaker_profile)
    planned_expression = dict(expression_features)
    target_speaker = (context_package or {}).get("target_speaker") or {}
    target_segment = (context_package or {}).get("target_segment") or {}
    voice_family_hint = target_speaker.get("voice_family_hint")
    delivery_hint = target_speaker.get("delivery_hint")
    review_reasons = list(target_segment.get("review_reasons") or [])

    if voice_family_hint and settings is not None:
        resolved_voice_id = _select_voice_id_for_hint(
            settings,
            current_voice_id=str(planned_speaker_profile.get("voice_id") or settings.tts_voice_id),
            voice_family_hint=str(voice_family_hint),
        )
        planned_speaker_profile["voice_id"] = resolved_voice_id

    resolved_emotion_hint = _normalize_style_hint(planned_expression.get("emotion_hint"))
    if delivery_hint and (resolved_emotion_hint is None or resolved_emotion_hint == "neutral"):
        resolved_emotion_hint = _normalize_style_hint(delivery_hint) or resolved_emotion_hint
    if resolved_emotion_hint:
        planned_expression["emotion_hint"] = resolved_emotion_hint

    resolved_intensity_hint = _normalize_intensity_hint(planned_expression.get("intensity_hint"))
    if resolved_intensity_hint:
        planned_expression["intensity_hint"] = resolved_intensity_hint

    if voice_family_hint and not planned_expression.get("voice_family_hint"):
        planned_expression["voice_family_hint"] = voice_family_hint
    if target_speaker.get("pitch_band_hint") and not planned_expression.get("pitch_band_hint"):
        planned_expression["pitch_band_hint"] = target_speaker["pitch_band_hint"]

    style_adjustments = _build_style_adjustments(
        planned_expression,
        delivery_hint=delivery_hint,
        pitch_band_hint=target_speaker.get("pitch_band_hint"),
        review_reasons=review_reasons,
    )
    planned_expression.update(style_adjustments)

    return TTSPlanningResult(
        speaker_profile=planned_speaker_profile,
        expression_features=planned_expression,
        plan_notes={
            "target_language": target_language,
            "text_present": bool(text.strip()),
            "voice_family_hint": voice_family_hint,
            "delivery_hint": delivery_hint,
            "review_reasons": review_reasons,
            "resolved_emotion_hint": planned_expression.get("emotion_hint"),
            "resolved_intensity_hint": planned_expression.get("intensity_hint"),
            "style_adjustments": {
                "speed_delta": planned_expression.get("style_speed_delta", 0.0),
                "volume_delta": planned_expression.get("style_volume_delta", 0.0),
                "pitch_delta": planned_expression.get("style_pitch_delta", 0),
                "sources": planned_expression.get("style_sources", []),
                "guarded": bool(planned_expression.get("style_guarded")),
            },
            "resolved_voice_id": planned_speaker_profile.get("voice_id"),
        },
    )


def merge_speaker_profile_with_tts_plan(
    speaker_profile: dict[str, Any] | None,
    tts_plan: dict[str, Any] | None,
) -> dict[str, Any]:
    merged = dict(speaker_profile or {})
    if not tts_plan:
        return merged
    resolved_voice_id = tts_plan.get("resolved_voice_id")
    if resolved_voice_id:
        merged["voice_id"] = resolved_voice_id
    voice_family_hint = tts_plan.get("voice_family_hint")
    if voice_family_hint:
        merged["resolved_voice_family_hint"] = voice_family_hint
    delivery_hint = tts_plan.get("delivery_hint")
    if delivery_hint:
        merged["resolved_delivery_hint"] = delivery_hint
    merged["planning_source"] = "canonical-tts-plan"
    merged["last_tts_plan"] = dict(tts_plan)
    return merged


def _select_voice_id_for_hint(settings: Settings, *, current_voice_id: str, voice_family_hint: str) -> str:
    target_family = _normalize_voice_family_hint(voice_family_hint)
    if target_family is None:
        return current_voice_id
    return _select_catalog_voice_for_family(
        settings,
        current_voice_id=current_voice_id,
        family=target_family,
        family_index=0,
    )


def _normalize_voice_family_hint(voice_family_hint: str) -> str | None:
    normalized = voice_family_hint.strip().lower()
    if "female" in normalized or "bright_high" == normalized:
        return "female"
    if "male" in normalized:
        return "male"
    return None


def _voice_catalog_family(voice_id: str) -> str | None:
    normalized = voice_id.strip().lower()
    if "female" in normalized or "shaonv" in normalized or "yujie" in normalized:
        return "female"
    if "male" in normalized or "qingse" in normalized or "jingying" in normalized:
        return "male"
    return None


def _select_catalog_voice_for_family(
    settings: Settings,
    *,
    current_voice_id: str,
    family: str,
    family_index: int,
) -> str:
    catalog = settings.tts_voice_catalog or (settings.tts_voice_id,)
    current_family = _voice_catalog_family(current_voice_id)
    matching = [voice_id for voice_id in catalog if _voice_catalog_family(voice_id) == family]
    if current_family == family and current_voice_id in matching:
        return current_voice_id
    if matching:
        return matching[family_index % len(matching)]
    return current_voice_id


def _select_fish_catalog_model_for_speaker(
    models: list[FishAudioModelSummary],
    *,
    speaker: Any,
    family: str,
    target_language: str,
    used_model_ids: set[str],
) -> FishAudioModelSummary | None:
    ranked = sorted(
        models,
        key=lambda model: _fish_model_score(
            model,
            speaker=speaker,
            family=family,
            target_language=target_language,
            used_model_ids=used_model_ids,
        ),
        reverse=True,
    )
    if not ranked:
        return None
    best = ranked[0]
    best_score = _fish_model_score(
        best,
        speaker=speaker,
        family=family,
        target_language=target_language,
        used_model_ids=used_model_ids,
    )
    if best_score <= 0.0:
        return None
    return best


def _fish_model_score(
    model: FishAudioModelSummary,
    *,
    speaker: Any,
    family: str,
    target_language: str,
    used_model_ids: set[str],
) -> float:
    searchable = " ".join(
        [
            model.title.lower(),
            model.description.lower(),
            " ".join(tag.lower() for tag in model.tags),
            " ".join(language.lower() for language in model.languages),
        ]
    )
    score = 0.0
    target_language_normalized = target_language.strip().lower()
    target_language_short = target_language_normalized.split("-")[0]
    model_languages = {language.lower() for language in model.languages}
    if target_language_normalized in model_languages or target_language_short in model_languages:
        score += 4.0
    elif target_language_short and target_language_short in searchable:
        score += 2.0

    model_family = _fish_model_family(model)
    if family != "unknown":
        if model_family == family:
            score += 4.0
        elif model_family is not None:
            score -= 3.0

    for token in _fish_speaker_profile_tokens(speaker):
        if token in searchable:
            score += 1.25

    popularity_bonus = min(float(model.task_count) / 200.0, 1.5) + min(float(model.like_count) / 500.0, 1.0)
    score += popularity_bonus

    if model.visibility == "private":
        score -= 0.5
    if model.state != "trained":
        score -= 0.5
    if model.model_id in used_model_ids:
        score -= 2.5
    return score


def _fish_model_family(model: FishAudioModelSummary) -> str | None:
    searchable = " ".join(
        [
            model.title.lower(),
            model.description.lower(),
            " ".join(tag.lower() for tag in model.tags),
        ]
    )
    female_tokens = ("female", "woman", "girl", "lady", "shaonv", "yujie")
    male_tokens = ("male", "man", "boy", "gentleman", "qingse", "jingying")
    if any(token in searchable for token in female_tokens):
        return "female"
    if any(token in searchable for token in male_tokens):
        return "male"
    return None


def _fish_speaker_profile_tokens(speaker: Any) -> list[str]:
    hints = dict(getattr(speaker, "demographic_hints", {}) or {})
    acoustic = dict(getattr(speaker, "acoustic_profile", {}) or {})
    return _fish_delivery_tokens(
        delivery_hint=str(hints.get("delivery_hint") or ""),
        pitch_band_hint=str(hints.get("pitch_band_hint") or ""),
        voice_family_hint=str(hints.get("voice_family_hint") or ""),
        pace_hint=str(hints.get("pace_hint") or ""),
        energy_hint=str(hints.get("energy_hint") or ""),
        resonance_hint=str(hints.get("resonance_hint") or ""),
        expressiveness_hint=str(hints.get("expressiveness_hint") or ""),
        relative_pitch_hint=str(hints.get("relative_pitch_hint") or ""),
        relative_pace_hint=str(hints.get("relative_pace_hint") or ""),
        relative_energy_hint=str(hints.get("relative_energy_hint") or ""),
        speaking_rate_wps=acoustic.get("speaking_rate_wps"),
        pitch_median_hz=acoustic.get("pitch_median_hz"),
    )


def _fish_delivery_tokens(
    *,
    delivery_hint: str,
    pitch_band_hint: str,
    voice_family_hint: str,
    pace_hint: str,
    energy_hint: str,
    resonance_hint: str,
    expressiveness_hint: str,
    relative_pitch_hint: str,
    relative_pace_hint: str,
    relative_energy_hint: str,
    speaking_rate_wps: Any,
    pitch_median_hz: Any,
) -> list[str]:
    tokens: list[str] = []
    normalized_delivery = delivery_hint.strip().lower()
    normalized_pitch = pitch_band_hint.strip().lower()
    normalized_family_hint = voice_family_hint.strip().lower()
    normalized_pace = pace_hint.strip().lower()
    normalized_energy = energy_hint.strip().lower()
    normalized_resonance = resonance_hint.strip().lower()
    normalized_expressiveness = expressiveness_hint.strip().lower()
    normalized_relative_pitch = relative_pitch_hint.strip().lower()
    normalized_relative_pace = relative_pace_hint.strip().lower()
    normalized_relative_energy = relative_energy_hint.strip().lower()
    mapping = {
        "warm": ["warm", "gentle", "soft"],
        "calm": ["calm", "soft", "relaxed"],
        "emphatic": ["energetic", "confident", "strong"],
        "excited": ["energetic", "bright", "lively"],
        "somber": ["deep", "serious", "calm"],
        "tense": ["serious", "intense"],
    }
    tokens.extend(mapping.get(normalized_delivery, []))
    if normalized_pitch in {"low", "very_low"}:
        tokens.extend(["deep", "low"])
    elif normalized_pitch in {"high", "very_high"}:
        tokens.extend(["bright", "high"])
    if "bright" in normalized_family_hint:
        tokens.append("bright")
    pace_mapping = {
        "measured": ["measured", "calm", "narration"],
        "balanced": ["natural", "conversational"],
        "quick": ["quick", "energetic", "lively"],
    }
    tokens.extend(pace_mapping.get(normalized_pace, []))
    energy_mapping = {
        "quiet": ["soft", "gentle"],
        "medium": ["natural"],
        "strong": ["strong", "powerful", "confident"],
    }
    tokens.extend(energy_mapping.get(normalized_energy, []))
    resonance_mapping = {
        "deep": ["deep", "low", "rich"],
        "neutral": ["natural"],
        "bright": ["bright", "clear"],
    }
    tokens.extend(resonance_mapping.get(normalized_resonance, []))
    expressiveness_mapping = {
        "steady": ["steady", "smooth"],
        "moderate": ["natural"],
        "dynamic": ["dynamic", "expressive", "animated"],
    }
    tokens.extend(expressiveness_mapping.get(normalized_expressiveness, []))
    if normalized_relative_pitch == "deepest":
        tokens.extend(["deep", "low"])
    elif normalized_relative_pitch == "brightest":
        tokens.extend(["bright", "high"])
    if normalized_relative_pace == "most_measured":
        tokens.extend(["measured", "calm"])
    elif normalized_relative_pace == "quickest":
        tokens.extend(["quick", "energetic"])
    if normalized_relative_energy == "softest":
        tokens.extend(["soft", "gentle"])
    elif normalized_relative_energy == "strongest":
        tokens.extend(["strong", "powerful"])
    try:
        if float(speaking_rate_wps or 0.0) >= 3.4:
            tokens.extend(["quick", "energetic"])
        elif 0.0 < float(speaking_rate_wps or 0.0) <= 2.1:
            tokens.extend(["measured", "calm"])
    except (TypeError, ValueError):
        pass
    try:
        if float(pitch_median_hz or 0.0) >= 230:
            tokens.extend(["bright", "clear"])
        elif 0.0 < float(pitch_median_hz or 0.0) <= 145:
            tokens.extend(["deep", "rich"])
    except (TypeError, ValueError):
        pass
    return list(dict.fromkeys(token for token in tokens if token))


def _speaker_bias_pattern(settings: Settings, index: int) -> tuple[int, float, float]:
    pattern = (
        (0, 0.00, 0.00),
        (settings.tts_speaker_pitch_step, settings.tts_speaker_speed_step, settings.tts_speaker_volume_step),
        (-settings.tts_speaker_pitch_step, -settings.tts_speaker_speed_step, -settings.tts_speaker_volume_step),
        (settings.tts_speaker_pitch_step * 2, settings.tts_speaker_speed_step * 0.5, 0.0),
        (-settings.tts_speaker_pitch_step * 2, -settings.tts_speaker_speed_step * 0.5, 0.0),
    )
    pitch_bias, speed_bias, volume_bias = pattern[index % len(pattern)]
    return int(pitch_bias), round(float(speed_bias), 3), round(float(volume_bias), 3)


def _split_dialogue_window_into_batches(
    window: dict[str, Any],
    window_segments: list[Any],
    speakers_by_id: dict[str, Any],
    settings: Settings,
) -> list[DialogueTTSBatch]:
    if not window_segments:
        return []
    batches: list[list[Any]] = []
    current: list[Any] = []
    current_characters = 0
    for segment in window_segments:
        segment_length = len(segment.translated_text.strip())
        if current and (
            len(current) >= settings.tts_dialogue_max_segments
            or current_characters + segment_length > settings.tts_dialogue_max_characters
        ):
            batches.append(current)
            current = []
            current_characters = 0
        current.append(segment)
        current_characters += segment_length
    if current:
        batches.append(current)

    dialogue_batches: list[DialogueTTSBatch] = []
    for batch_index, batch_segments in enumerate(batches):
        speaker_order: list[str] = []
        for segment in batch_segments:
            if segment.speaker_id and segment.speaker_id not in speaker_order:
                speaker_order.append(segment.speaker_id)
        if not speaker_order:
            speaker_order.append("unknown-speaker")
        speaker_map: list[dict[str, Any]] = []
        speaker_index_lookup: dict[str, int] = {}
        for speaker_index, speaker_id in enumerate(speaker_order):
            speaker = speakers_by_id.get(speaker_id)
            voice_profile = dict(getattr(speaker, "voice_profile", {}) or {})
            speaker_index_lookup[speaker_id] = speaker_index
            reference_id = _resolve_dialogue_reference_id(
                settings=settings,
                speaker_index=speaker_index,
                speaker_profile=voice_profile,
            )
            speaker_map.append(
                {
                    "speaker_id": speaker_id,
                    "speaker_index": speaker_index,
                    "label": getattr(speaker, "display_label", speaker_id),
                    "reference_id": reference_id,
                    "voice_profile": voice_profile,
                }
            )

        text_parts: list[str] = []
        for segment in batch_segments:
            speaker_id = segment.speaker_id or ""
            speaker_index = speaker_index_lookup.get(speaker_id, 0)
            segment_text = segment.translated_text.strip()
            cue = _fish_dialogue_style_cue(
                segment.expression_summary or {},
                model=settings.fish_audio_tts_model,
            )
            if cue:
                segment_text = f"{cue} {segment_text}"
            text_parts.append(f"<|speaker:{speaker_index}|>{segment_text}")

        dialogue_batches.append(
            DialogueTTSBatch(
                window_id=f"{window.get('window_id', 'conversation')}:{batch_index}",
                anchor_segment_id=batch_segments[0].segment_id,
                segment_ids=[segment.segment_id for segment in batch_segments],
                start_seconds=batch_segments[0].start_seconds,
                end_seconds=batch_segments[-1].end_seconds,
                text=" ".join(part for part in text_parts if part).strip(),
                speaker_reference_ids=[
                    str(speaker["reference_id"])
                    for speaker in speaker_map
                    if speaker.get("reference_id")
                ],
                speaker_map=speaker_map,
                metadata={
                    "window_id": window.get("window_id"),
                    "batch_index": batch_index,
                    "segment_ids": [segment.segment_id for segment in batch_segments],
                    "speaker_ids": speaker_order,
                },
            )
        )
    return dialogue_batches


def _build_style_adjustments(
    expression_features: dict[str, Any],
    *,
    delivery_hint: Any,
    pitch_band_hint: Any,
    review_reasons: list[str],
) -> dict[str, Any]:
    emotion_hint = _normalize_style_hint(expression_features.get("emotion_hint")) or "neutral"
    intensity_hint = _normalize_intensity_hint(expression_features.get("intensity_hint")) or "medium"
    tone_hint = _normalize_tone_hint(expression_features.get("tone_hint"))
    leading_pause_ms = _coerce_float(expression_features.get("pause_leading_ms"))
    trailing_pause_ms = _coerce_float(expression_features.get("pause_trailing_ms"))
    total_edge_pause_ms = leading_pause_ms + trailing_pause_ms

    speed_delta = 0.0
    volume_delta = 0.0
    pitch_delta = 0
    style_sources: list[str] = []

    emotion_adjustments = {
        "excited": (0.05, 0.06, 1),
        "emphatic": (0.03, 0.04, 1),
        "warm": (-0.01, 0.02, 0),
        "calm": (-0.04, -0.01, -1),
        "somber": (-0.05, -0.03, -1),
        "tense": (0.02, 0.02, 1),
        "neutral": (0.0, 0.0, 0),
    }
    delta = emotion_adjustments.get(emotion_hint)
    if delta:
        speed_delta += delta[0]
        volume_delta += delta[1]
        pitch_delta += delta[2]
        if emotion_hint != "neutral":
            style_sources.append(f"emotion:{emotion_hint}")

    intensity_adjustments = {
        "strong": (0.01, 0.04, 0),
        "quiet": (-0.01, -0.06, 0),
        "medium": (0.0, 0.0, 0),
    }
    delta = intensity_adjustments.get(intensity_hint)
    if delta:
        speed_delta += delta[0]
        volume_delta += delta[1]
        pitch_delta += delta[2]
        if intensity_hint != "medium":
            style_sources.append(f"intensity:{intensity_hint}")

    tone_adjustments = {
        "whispering": (-0.02, -0.12, 0),
        "soft tone": (-0.02, -0.08, 0),
        "in a hurry tone": (0.06, 0.0, 0),
        "shouting": (0.02, 0.08, 1),
    }
    delta = tone_adjustments.get(tone_hint)
    if delta:
        speed_delta += delta[0]
        volume_delta += delta[1]
        pitch_delta += delta[2]
        style_sources.append(f"tone:{tone_hint}")

    normalized_pitch_band = str(pitch_band_hint or "").strip().lower()
    if normalized_pitch_band == "low":
        pitch_delta -= 1
        style_sources.append("pitch_band:low")
    elif normalized_pitch_band == "very_high":
        pitch_delta += 2
        style_sources.append("pitch_band:very_high")
    elif normalized_pitch_band == "high":
        pitch_delta += 1
        style_sources.append("pitch_band:high")

    if total_edge_pause_ms >= 700.0:
        speed_delta -= 0.03
        style_sources.append("pauses:deliberate")
    elif 0.0 < total_edge_pause_ms <= 160.0:
        speed_delta += 0.02
        style_sources.append("pauses:compressed")

    if "fit_too_long" in review_reasons:
        speed_delta += 0.04
        style_sources.append("fit:too_long")
    if "fit_too_short" in review_reasons:
        speed_delta -= 0.04
        style_sources.append("fit:too_short")
    if "segment_overlap" in review_reasons:
        volume_delta -= 0.05
        style_sources.append("scene:overlap")

    style_guarded = any(reason in {"speaker_ambiguous", "speaker_conflicted"} for reason in review_reasons)
    if style_guarded:
        speed_delta = _clamp(speed_delta, -0.04, 0.04)
        volume_delta = _clamp(volume_delta, -0.05, 0.05)
        pitch_delta = int(_clamp(float(pitch_delta), -1.0, 1.0))
        style_sources.append("guard:speaker_uncertain")

    return {
        "delivery_hint": _normalize_style_hint(delivery_hint),
        "style_speed_delta": round(speed_delta, 3),
        "style_volume_delta": round(volume_delta, 3),
        "style_pitch_delta": int(pitch_delta),
        "style_sources": style_sources,
        "style_guarded": style_guarded,
    }


def _normalize_style_hint(value: Any) -> str | None:
    normalized = str(value or "").strip().lower()
    if not normalized:
        return None
    aliases = {
        "sad": "somber",
        "serious": "somber",
        "happy": "excited",
        "gentle": "warm",
    }
    return aliases.get(normalized, normalized)


def _normalize_intensity_hint(value: Any) -> str | None:
    normalized = str(value or "").strip().lower()
    if not normalized:
        return None
    aliases = {
        "low": "quiet",
        "soft": "quiet",
        "high": "strong",
    }
    return aliases.get(normalized, normalized)


def _normalize_tone_hint(value: Any) -> str | None:
    normalized = str(value or "").strip().lower()
    if not normalized:
        return None
    aliases = {
        "softly": "soft tone",
        "hurried": "in a hurry tone",
        "urgent": "in a hurry tone",
        "loud": "shouting",
    }
    return aliases.get(normalized, normalized)


def _coerce_float(value: Any) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _fish_dialogue_style_cue(expression_summary: dict[str, Any], *, model: str) -> str | None:
    prefix = build_fish_expression_prefix(expression_summary, model=model)
    if prefix:
        return prefix
    intensity_hint = _normalize_intensity_hint(expression_summary.get("intensity_hint"))
    if intensity_hint == "quiet":
        return "[soft tone]" if model.strip().lower() != "s1" else "(soft tone)"
    if intensity_hint == "strong":
        return "[confident]" if model.strip().lower() != "s1" else "(confident)"
    return None


def _resolve_dialogue_reference_id(
    *,
    settings: Settings,
    speaker_index: int,
    speaker_profile: dict[str, Any],
) -> str | None:
    if settings.fish_audio_reference_ids:
        return settings.fish_audio_reference_ids[speaker_index % len(settings.fish_audio_reference_ids)]
    voice_origin = str(speaker_profile.get("voice_origin") or "")
    voice_id = str(speaker_profile.get("voice_id") or "").strip()
    if voice_id and voice_origin.startswith("fish_audio"):
        return voice_id
    return None
