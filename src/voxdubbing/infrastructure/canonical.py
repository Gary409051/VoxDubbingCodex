from __future__ import annotations

import json
from typing import Any
from pathlib import Path
from urllib.parse import unquote, urlparse

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from voxdubbing.infrastructure.assemblyai import _parse_transcript_payload
from voxdubbing.infrastructure.models import Job, MediaAsset, PipelineRun, Segment, Speaker, Task


class CanonicalMedia(BaseModel):
    input_video_uri: str | None = None
    source_audio_uri: str | None = None
    speech_metadata_uri: str | None = None
    transcript_correction_metadata_uri: str | None = None
    translation_metadata_uri: str | None = None
    reconciliation_metadata_uri: str | None = None
    background_audio_uri: str | None = None
    final_video_uri: str | None = None
    duration_seconds: float | None = None


class CanonicalSpeaker(BaseModel):
    speaker_id: str
    display_label: str
    source_labels: dict[str, str] = Field(default_factory=dict)
    voice_profile: dict[str, Any] | None = None
    acoustic_profile: dict[str, Any] = Field(default_factory=dict)
    demographic_hints: dict[str, Any] = Field(default_factory=dict)
    diagnostics: dict[str, Any] = Field(default_factory=dict)


class CanonicalWord(BaseModel):
    word_id: str
    text: str
    start_seconds: float | None = None
    end_seconds: float | None = None
    confidence: float | None = None
    speaker_id: str | None = None
    utterance_id: str | None = None
    source: str = "unknown"
    diagnostics: dict[str, Any] = Field(default_factory=dict)


class CanonicalUtterance(BaseModel):
    utterance_id: str
    speaker_id: str | None = None
    start_seconds: float
    end_seconds: float
    text: str
    confidence: float | None = None
    word_ids: list[str] = Field(default_factory=list)
    source: str = "unknown"
    sentiment: dict[str, Any] | None = None
    event_tags: list[str] = Field(default_factory=list)
    style_hints: dict[str, Any] = Field(default_factory=dict)
    diagnostics: dict[str, Any] = Field(default_factory=dict)


class CanonicalSegment(BaseModel):
    segment_id: str
    speaker_id: str | None = None
    start_seconds: float
    end_seconds: float
    overlap: bool = False
    utterance_ids: list[str] = Field(default_factory=list)
    word_ids: list[str] = Field(default_factory=list)
    text_raw: str = ""
    text_corrected: str | None = None
    translated_text: str | None = None
    expression_summary: dict[str, Any] | None = None
    tts_plan: dict[str, Any] = Field(default_factory=dict)
    fit_constraints: dict[str, Any] = Field(default_factory=dict)
    diagnostics: dict[str, Any] = Field(default_factory=dict)


class CanonicalJobUnderstanding(BaseModel):
    schema_version: int = 3
    job_id: str
    source_language: str
    target_language: str
    profile: str
    media: CanonicalMedia
    speakers: list[CanonicalSpeaker]
    words: list[CanonicalWord]
    utterances: list[CanonicalUtterance]
    segments: list[CanonicalSegment]
    chapters: list[dict[str, Any]] = Field(default_factory=list)
    paragraphs: list[dict[str, Any]] = Field(default_factory=list)
    conversation_windows: list[dict[str, Any]] = Field(default_factory=list)
    entities: list[dict[str, Any]] = Field(default_factory=list)
    sentiment: list[dict[str, Any]] = Field(default_factory=list)
    diagnostics: dict[str, Any] = Field(default_factory=dict)


def load_job_with_pipeline_context(session: Session, job_id: str) -> Job | None:
    stmt = (
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.assets),
            selectinload(Job.speakers),
            selectinload(Job.segments).selectinload(Segment.asr_result),
            selectinload(Job.segments).selectinload(Segment.expression_result),
            selectinload(Job.segments).selectinload(Segment.transcript_correction_result),
            selectinload(Job.segments).selectinload(Segment.translation_result),
            selectinload(Job.segments).selectinload(Segment.tts_result),
            selectinload(Job.segments).selectinload(Segment.alignment_result),
            selectinload(Job.pipeline_runs).selectinload(PipelineRun.tasks),
        )
    )
    return session.scalar(stmt)


def build_canonical_job_understanding(job: Job) -> CanonicalJobUnderstanding:
    assets_by_kind = _index_assets(job.assets)
    assets_by_id = {asset.asset_id: asset for asset in job.assets}
    latest_run = sorted(job.pipeline_runs, key=lambda run: run.created_at)[-1] if job.pipeline_runs else None
    tasks = sorted((latest_run.tasks if latest_run else []), key=lambda task: task.created_at)
    speech_payload = _load_json_asset(_latest_asset(assets_by_kind, "SPEECH_METADATA"))
    reconciliation_payload = _load_json_asset(_latest_asset(assets_by_kind, "RECONCILIATION_METADATA"))

    speakers = [
        CanonicalSpeaker(
            speaker_id=speaker.speaker_id,
            display_label=speaker.label,
            source_labels=_extract_speaker_source_labels(speaker),
            voice_profile=speaker.metadata_json.get("voice_profile"),
            acoustic_profile=speaker.metadata_json.get("acoustic_profile") or {},
            demographic_hints=speaker.metadata_json.get("demographic_hints") or {},
            diagnostics={
                "mode": speaker.metadata_json.get("mode"),
                "speaker_reconciliation": speaker.metadata_json.get("speaker_reconciliation"),
                "metadata": speaker.metadata_json,
            },
        )
        for speaker in sorted(job.speakers, key=lambda item: item.label)
    ]

    words: list[CanonicalWord] = []
    utterances: list[CanonicalUtterance] = []
    segments: list[CanonicalSegment] = []
    full_transcript_word_ids_by_segment: dict[str, list[str]] = {}
    full_transcript_utterance_ids_by_segment: dict[str, list[str]] = {}

    if speech_payload:
        utterances, words = _build_full_audio_transcript_rows(job.speakers, speech_payload)
        for segment in sorted(job.segments, key=lambda item: item.start_seconds):
            overlapping_utterance_ids = [
                utterance.utterance_id
                for utterance in utterances
                if utterance.end_seconds > segment.start_seconds and utterance.start_seconds < segment.end_seconds
            ]
            overlapping_word_ids = [
                word.word_id
                for word in words
                if word.start_seconds is not None
                and word.end_seconds is not None
                and word.end_seconds > segment.start_seconds
                and word.start_seconds < segment.end_seconds
            ]
            full_transcript_utterance_ids_by_segment[segment.segment_id] = overlapping_utterance_ids
            full_transcript_word_ids_by_segment[segment.segment_id] = overlapping_word_ids

    for segment in sorted(job.segments, key=lambda item: item.start_seconds):
        if speech_payload:
            word_ids = list(full_transcript_word_ids_by_segment.get(segment.segment_id, []))
            utterance_ids = list(full_transcript_utterance_ids_by_segment.get(segment.segment_id, []))
        else:
            word_ids = []
            utterance_ids = [segment.segment_id]
            words_json = segment.asr_result.words_json if segment.asr_result else []
            for index, word in enumerate(words_json):
                word_text = str(word.get("word") or word.get("text") or "").strip()
                word_id = f"{segment.segment_id}:word:{index}"
                word_ids.append(word_id)
                words.append(
                    CanonicalWord(
                        word_id=word_id,
                        text=word_text,
                        start_seconds=_normalize_optional_time(word.get("start_seconds", word.get("start"))),
                        end_seconds=_normalize_optional_time(word.get("end_seconds", word.get("end"))),
                        confidence=_normalize_optional_float(word.get("confidence")),
                        speaker_id=segment.speaker_id,
                        utterance_id=segment.segment_id,
                        source=str(word.get("source") or (segment.asr_result.model_name if segment.asr_result else "unknown")),
                        diagnostics={"raw": word},
                    )
                )

        preferred_text = (
            segment.transcript_correction_result.corrected_text
            if segment.transcript_correction_result
            else (segment.asr_result.source_text if segment.asr_result else "")
        )
        if not speech_payload:
            utterances.append(
                CanonicalUtterance(
                    utterance_id=segment.segment_id,
                    speaker_id=segment.speaker_id,
                    start_seconds=segment.start_seconds,
                    end_seconds=segment.end_seconds,
                    text=preferred_text,
                    confidence=(segment.asr_result.confidence if segment.asr_result else None),
                    word_ids=word_ids,
                    source=(segment.asr_result.model_name if segment.asr_result else "unknown"),
                    sentiment=_extract_segment_sentiment(segment),
                    event_tags=_extract_segment_event_tags(segment),
                    style_hints=_extract_segment_style_hints(segment),
                    diagnostics={"segment_metadata": segment.metadata_json},
                )
            )
        segments.append(
            CanonicalSegment(
                segment_id=segment.segment_id,
                speaker_id=segment.speaker_id,
                start_seconds=segment.start_seconds,
                end_seconds=segment.end_seconds,
                overlap=segment.overlap,
                utterance_ids=utterance_ids,
                word_ids=word_ids,
                text_raw=(segment.asr_result.source_text if segment.asr_result else ""),
                text_corrected=(
                    segment.transcript_correction_result.corrected_text
                    if segment.transcript_correction_result
                    else None
                ),
                translated_text=(segment.translation_result.translated_text if segment.translation_result else None),
                expression_summary=(segment.expression_result.features_json if segment.expression_result else None),
                tts_plan={
                    "voice_profile": (segment.tts_result.voice_profile if segment.tts_result else None),
                    "tts_audio_asset_id": (segment.tts_result.audio_asset_id if segment.tts_result else None),
                    "speaker_voice_profile": (
                        segment.speaker.metadata_json.get("voice_profile")
                        if segment.speaker is not None
                        else None
                    ),
                    "resolved_plan": _extract_tts_plan_metadata(segment, assets_by_id),
                },
                fit_constraints=(
                    dict(segment.alignment_result.metadata_json)
                    if segment.alignment_result
                    else {
                        "target_duration_seconds": round(segment.end_seconds - segment.start_seconds, 3),
                    }
                ),
                diagnostics={
                    "status": segment.status,
                    "segment_metadata": segment.metadata_json,
                    "speaker_refinement": segment.metadata_json.get("speaker_refinement"),
                    "speaker_reconciliation": segment.metadata_json.get("speaker_reconciliation"),
                },
            )
        )

    return CanonicalJobUnderstanding(
        job_id=job.job_id,
        source_language=job.source_language,
        target_language=job.target_language,
        profile=job.profile,
        media=CanonicalMedia(
            input_video_uri=_first_asset_uri(assets_by_kind, "INPUT_VIDEO"),
            source_audio_uri=_first_asset_uri(assets_by_kind, "SOURCE_AUDIO"),
            speech_metadata_uri=_first_asset_uri(assets_by_kind, "SPEECH_METADATA"),
            transcript_correction_metadata_uri=_first_asset_uri(assets_by_kind, "TRANSCRIPT_CORRECTION_METADATA"),
            translation_metadata_uri=_first_asset_uri(assets_by_kind, "TRANSLATION_METADATA"),
            reconciliation_metadata_uri=_first_asset_uri(assets_by_kind, "RECONCILIATION_METADATA"),
            background_audio_uri=_first_asset_uri(assets_by_kind, "BACKGROUND_AUDIO"),
            final_video_uri=_first_asset_uri(assets_by_kind, "FINAL_VIDEO"),
            duration_seconds=_source_duration_seconds(assets_by_kind),
        ),
        speakers=speakers,
        words=words,
        utterances=utterances,
        segments=segments,
        chapters=list(speech_payload.get("chapters") or []) if speech_payload else [],
        entities=list(speech_payload.get("entities") or []) if speech_payload else [],
        sentiment=list(speech_payload.get("sentiment_analysis_results") or []) if speech_payload else [],
        diagnostics={
            "task_summary": [
                {
                    "task_id": task.task_id,
                    "stage": task.stage,
                    "status": task.status,
                    "segment_id": task.segment_id,
                    "attempts": task.attempts,
                    "error_message": task.error_message,
                }
                for task in tasks
            ],
            "asset_kinds": sorted(assets_by_kind),
            "speech_understanding_provider": (
                _latest_asset(assets_by_kind, "SPEECH_METADATA").metadata_json.get("provider")
                if _latest_asset(assets_by_kind, "SPEECH_METADATA")
                else None
            ),
            "reconciliation_summary": (
                reconciliation_payload.get("summary")
                if isinstance(reconciliation_payload, dict)
                else None
            ),
        },
    )


def _index_assets(assets: list[MediaAsset]) -> dict[str, list[MediaAsset]]:
    indexed: dict[str, list[MediaAsset]] = {}
    for asset in sorted(assets, key=lambda item: item.created_at):
        indexed.setdefault(asset.kind, []).append(asset)
    return indexed


def _first_asset_uri(indexed: dict[str, list[MediaAsset]], kind: str) -> str | None:
    assets = indexed.get(kind) or []
    return assets[0].uri if assets else None


def _latest_asset(indexed: dict[str, list[MediaAsset]], kind: str) -> MediaAsset | None:
    assets = indexed.get(kind) or []
    return assets[-1] if assets else None


def _source_duration_seconds(indexed: dict[str, list[MediaAsset]]) -> float | None:
    assets = indexed.get("SOURCE_AUDIO") or []
    if not assets:
        return None
    duration = assets[0].metadata_json.get("duration_seconds")
    return _normalize_optional_float(duration)


def _extract_speaker_source_labels(speaker: Speaker) -> dict[str, str]:
    labels = {"canonical": speaker.label}
    source_labels = speaker.metadata_json.get("source_labels")
    if isinstance(source_labels, dict):
        for key, value in source_labels.items():
            if value:
                labels[str(key)] = str(value)
    refinement = speaker.metadata_json.get("speaker_refinement")
    if isinstance(refinement, dict):
        original = refinement.get("original_speaker_label")
        if original:
            labels["original"] = str(original)
    return labels


def _extract_segment_sentiment(segment: Segment) -> dict[str, Any] | None:
    sentiment = segment.metadata_json.get("sentiment")
    if isinstance(sentiment, dict):
        return sentiment
    features = segment.expression_result.features_json if segment.expression_result else None
    if isinstance(features, dict) and features.get("sentiment_hint") is not None:
        return {"label": features.get("sentiment_hint")}
    return None


def _extract_segment_event_tags(segment: Segment) -> list[str]:
    metadata = segment.metadata_json or {}
    tags = metadata.get("event_tags") or []
    if isinstance(tags, list):
        return [str(tag) for tag in tags]
    return []


def _extract_segment_style_hints(segment: Segment) -> dict[str, Any]:
    features = segment.expression_result.features_json if segment.expression_result else None
    if not isinstance(features, dict):
        return {}
    return {
        key: value
        for key, value in features.items()
        if key in {"emotion_hint", "intensity_hint", "speaking_rate_wps", "pitch_median_hz", "pause_leading_ms", "pause_trailing_ms"}
    }


def _normalize_optional_time(value: Any) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number / 1000.0 if number > 100 else number


def _normalize_optional_float(value: Any) -> float | None:
    if value is None:
        return None
    return float(value)


def _extract_tts_plan_metadata(segment: Segment, assets_by_id: dict[str, MediaAsset]) -> dict[str, Any] | None:
    if segment.tts_result is None:
        return None
    asset = assets_by_id.get(segment.tts_result.audio_asset_id)
    if asset is None:
        return None
    tts_plan = asset.metadata_json.get("tts_plan")
    if isinstance(tts_plan, dict):
        return dict(tts_plan)
    return None


def _build_full_audio_transcript_rows(
    speakers: list[Speaker],
    payload: dict[str, Any],
) -> tuple[list[CanonicalUtterance], list[CanonicalWord]]:
    speech_result = _parse_transcript_payload(payload)
    provider = str(payload.get("provider") or "assemblyai")
    speaker_id_by_label = {speaker.label: speaker.speaker_id for speaker in speakers if speaker.label}
    utterances: list[CanonicalUtterance] = []
    words: list[CanonicalWord] = []
    for utterance_index, utterance in enumerate(speech_result.utterances):
        utterance_id = f"speech:utterance:{utterance_index}"
        speaker_id = speaker_id_by_label.get(utterance.speaker_label or "")
        word_ids: list[str] = []
        for word_index, word in enumerate(utterance.words):
            word_id = f"{utterance_id}:word:{word_index}"
            word_ids.append(word_id)
            words.append(
                CanonicalWord(
                    word_id=word_id,
                    text=str(word.get("text") or word.get("word") or "").strip(),
                    start_seconds=_normalize_optional_time(word.get("start_seconds", word.get("start"))),
                    end_seconds=_normalize_optional_time(word.get("end_seconds", word.get("end"))),
                    confidence=_normalize_optional_float(word.get("confidence")),
                    speaker_id=speaker_id,
                    utterance_id=utterance_id,
                    source=f"{provider}:{speech_result.model_name}",
                    diagnostics={
                        "speaker_label": utterance.speaker_label,
                        "raw": word,
                    },
                )
            )
        utterances.append(
            CanonicalUtterance(
                utterance_id=utterance_id,
                speaker_id=speaker_id,
                start_seconds=utterance.start_seconds,
                end_seconds=utterance.end_seconds,
                text=utterance.text,
                confidence=utterance.confidence,
                word_ids=word_ids,
                source=f"{provider}:{speech_result.model_name}",
                sentiment=utterance.metadata.get("sentiment"),
                event_tags=list(utterance.metadata.get("event_tags") or []),
                style_hints={},
                diagnostics={
                    "speaker_label": utterance.speaker_label,
                    "provider_metadata": utterance.metadata,
                },
            )
        )
    return utterances, words


def _load_json_asset(asset: MediaAsset | None) -> dict[str, Any] | None:
    if asset is None:
        return None
    try:
        return json.loads(_uri_to_path(asset.uri).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _uri_to_path(uri: str) -> Path:
    parsed = urlparse(uri)
    if parsed.scheme in {"", "file"}:
        return Path(unquote(parsed.path if parsed.scheme == "file" else uri)).resolve()
    raise ValueError(f"Unsupported local storage URI for canonical artifact loading: {uri}")
