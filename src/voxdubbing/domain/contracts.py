from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from voxdubbing.domain.enums import PipelineStage, ProcessingStatus


class JobCreateRequest(BaseModel):
    source_language: str = Field(min_length=2, max_length=16)
    target_language: str = Field(min_length=2, max_length=16)
    input_uri: str | None = None
    profile: str = "demo"
    auto_start: bool = True


class TaskView(BaseModel):
    task_id: str
    stage: PipelineStage
    status: ProcessingStatus
    segment_id: str | None = None
    attempts: int
    error_message: str | None = None


class AssetView(BaseModel):
    asset_id: str
    kind: str
    uri: str


class SpeakerView(BaseModel):
    speaker_id: str
    label: str
    voice_profile: dict[str, Any] | None = None


class SegmentView(BaseModel):
    segment_id: str
    speaker_id: str | None
    start_seconds: float
    end_seconds: float
    status: ProcessingStatus
    source_text: str | None = None
    source_text_raw: str | None = None
    expression_summary: dict[str, Any] | None = None
    translated_text: str | None = None
    tts_audio_uri: str | None = None
    alignment_summary: dict[str, Any] | None = None


class JobDetail(BaseModel):
    job_id: str
    status: ProcessingStatus
    source_language: str
    target_language: str
    profile: str
    assets: list[AssetView]
    speakers: list[SpeakerView]
    segments: list[SegmentView]
    tasks: list[TaskView]


class EventEnvelope(BaseModel):
    event_id: str
    event_type: str
    job_id: str
    segment_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class DiarizationTimeRange(BaseModel):
    start_seconds: float
    end_seconds: float


class DiarizationSpeakerHint(BaseModel):
    speaker_ref: str = Field(min_length=1, max_length=64)
    label: str | None = None
    voice_type_hint: str | None = None
    sample_region: DiarizationTimeRange


class DiarizationBoundaryHint(BaseModel):
    time_seconds: float
    speaker_ref: str | None = None
    note: str | None = None


class DiarizationReviewUpdate(BaseModel):
    expected_speaker_count: int | None = None
    user_confirmed: bool = False
    speaker_hints: list[DiarizationSpeakerHint] = Field(default_factory=list)
    boundary_hints: list[DiarizationBoundaryHint] = Field(default_factory=list)
    optional_tags: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""


class DiarizationPreview(BaseModel):
    job_id: str
    origin: str
    source_audio_uri: str | None = None
    duration_seconds: float
    waveform: dict[str, Any] = Field(default_factory=dict)
    speakers: list[dict[str, Any]] = Field(default_factory=list)
    segments: list[dict[str, Any]] = Field(default_factory=list)
    review: dict[str, Any] = Field(default_factory=dict)
    summary: dict[str, Any] = Field(default_factory=dict)


class DiarizationRefineResponse(BaseModel):
    job_id: str
    run_id: str
    task_id: str
    status: str
