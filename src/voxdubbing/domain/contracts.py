from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from voxdubbing.domain.enums import (
    JobMode,
    PaymentStatus,
    PipelineStage,
    PreviewStatus,
    ProcessingStatus,
    SegmentReviewStatus,
    UnlockStatus,
)


class JobCreateRequest(BaseModel):
    source_language: str = Field(min_length=2, max_length=16)
    target_language: str = Field(min_length=2, max_length=16)
    input_uri: str | None = None
    profile: str = "demo"
    auto_start: bool = True
    mode: JobMode = JobMode.INSTANT
    ui_locale: str = Field(default="en", min_length=2, max_length=16)
    is_anonymous: bool = True
    account_key: str | None = None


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
    recommended_voice_profile: dict[str, Any] | None = None
    voice_assignment: dict[str, Any] | None = None


class SegmentView(BaseModel):
    segment_id: str
    speaker_id: str | None
    start_seconds: float
    end_seconds: float
    status: ProcessingStatus
    review_status: SegmentReviewStatus = SegmentReviewStatus.UNREVIEWED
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
    mode: JobMode = JobMode.INSTANT
    ui_locale: str = "en"
    is_anonymous: bool = True
    account_key: str | None = None
    access_token: str | None = None
    expires_at: datetime | None = None
    preview_status: PreviewStatus = PreviewStatus.PENDING
    preview_asset_id: str | None = None
    preview_uri: str | None = None
    preview_is_watermarked: bool = False
    payment_status: PaymentStatus = PaymentStatus.PENDING
    unlock_status: UnlockStatus = UnlockStatus.LOCKED
    full_result_locked: bool = True
    assets: list[AssetView]
    speakers: list[SpeakerView]
    segments: list[SegmentView]
    tasks: list[TaskView]


class WorkspaceProgressView(BaseModel):
    current_stage: PipelineStage | None = None
    current_status: ProcessingStatus | None = None
    current_action: str | None = None
    completed_stages: list[PipelineStage] = Field(default_factory=list)
    pending_stage: PipelineStage | None = None
    requires_review: bool = False


class WorkspacePreviewView(BaseModel):
    status: PreviewStatus = PreviewStatus.PENDING
    asset_id: str | None = None
    uri: str | None = None
    is_watermarked: bool = False


class WorkspaceUnlockView(BaseModel):
    payment_status: PaymentStatus = PaymentStatus.PENDING
    unlock_status: UnlockStatus = UnlockStatus.LOCKED
    full_result_locked: bool = True


class WorkspaceQuoteView(BaseModel):
    currency: str = "USD"
    pricing_stage: str = "estimated"
    dubbed_duration_seconds: float = 0.0
    cloned_speaker_count: int = 0
    available_credits: float = 0.0
    dubbing_charge: float = 0.0
    cloning_charge: float = 0.0
    credits_applied: float = 0.0
    total_charge: float = 0.0
    amount_due: float = 0.0


class WorkspaceCheckoutConfirmRequest(BaseModel):
    use_credits: bool = True


class WorkspaceCheckoutView(BaseModel):
    job_id: str
    payment_status: PaymentStatus = PaymentStatus.PENDING
    unlock_status: UnlockStatus = UnlockStatus.LOCKED
    amount_due: float = 0.0
    total_charge: float = 0.0
    credits_applied: float = 0.0
    currency: str = "USD"
    checkout_state: str = "idle"
    settlement_mode: str | None = None
    provider: str = "stripe_checkout"
    checkout_reference: str | None = None
    checkout_url: str | None = None
    message: str = ""


class WorkspaceJobView(BaseModel):
    job_id: str
    status: ProcessingStatus
    job_alias: str | None = None
    source_language: str
    target_language: str
    profile: str
    mode: JobMode = JobMode.INSTANT
    ui_locale: str = "en"
    is_anonymous: bool = True
    account_key: str | None = None
    access_token: str | None = None
    expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    speaker_count: int = 0
    segment_count: int = 0
    original_video_duration_seconds: float | None = None
    estimated_dubbed_duration_seconds: float = 0.0
    progress: WorkspaceProgressView = Field(default_factory=WorkspaceProgressView)
    preview: WorkspacePreviewView = Field(default_factory=WorkspacePreviewView)
    unlock: WorkspaceUnlockView = Field(default_factory=WorkspaceUnlockView)
    quote: WorkspaceQuoteView = Field(default_factory=WorkspaceQuoteView)


class WorkspaceJobSummaryUpdate(BaseModel):
    job_alias: str = ""


class WorkspaceJobSettings(BaseModel):
    dub_scope_mode: str = "all"
    dubbed_segment_ids: list[str] = Field(default_factory=list)
    keep_original_segment_ids: list[str] = Field(default_factory=list)


class AccountProfileView(BaseModel):
    account_key: str
    display_name: str = ""
    preferred_ui_locale: str = "en"
    default_target_language: str = "zh"
    default_mode: JobMode = JobMode.INSTANT


class AccountProfileUpdate(BaseModel):
    display_name: str = ""
    preferred_ui_locale: str = "en"
    default_target_language: str = "zh"
    default_mode: JobMode = JobMode.INSTANT


class AccountJobListItem(BaseModel):
    job_id: str
    target_language: str
    mode: JobMode = JobMode.INSTANT
    is_anonymous: bool = True
    access_token: str | None = None
    status: ProcessingStatus
    payment_status: PaymentStatus = PaymentStatus.PENDING
    unlock_status: UnlockStatus = UnlockStatus.LOCKED
    created_at: datetime
    updated_at: datetime
    preview_status: PreviewStatus = PreviewStatus.PENDING


class SavedVoiceView(BaseModel):
    saved_voice_id: str
    account_key: str
    label: str
    voice_id: str
    voice_origin: str
    source_type: str = "saved_voice"
    source_job_id: str | None = None
    source_speaker_id: str | None = None
    reference_audio_uri: str | None = None
    reference_duration_seconds: float | None = None
    preview_text: str | None = None
    preferred_language: str | None = None
    tags: list[str] = Field(default_factory=list)
    notes: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class SaveSpeakerVoiceRequest(BaseModel):
    label: str = ""


class UpdateSavedVoiceRequest(BaseModel):
    label: str = ""
    preferred_language: str | None = None
    tags: list[str] = Field(default_factory=list)
    notes: str = ""


class ApplySavedVoiceRequest(BaseModel):
    saved_voice_id: str


class ApplySavedVoiceResponse(BaseModel):
    job_id: str
    speaker_id: str
    saved_voice_id: str
    queued_segment_count: int = 0
    queued_task_count: int = 0
    status: ProcessingStatus = ProcessingStatus.PENDING
    message: str = ""


class ApplySpeakerVoiceResponse(BaseModel):
    job_id: str
    speaker_id: str
    saved_voice_id: str | None = None
    queued_segment_count: int = 0
    queued_task_count: int = 0
    status: ProcessingStatus = ProcessingStatus.PENDING
    voice_origin: str = ""
    message: str = ""


class AccountWorkspaceView(BaseModel):
    profile: AccountProfileView
    recent_jobs: list[AccountJobListItem] = Field(default_factory=list)
    saved_voices: list[SavedVoiceView] = Field(default_factory=list)


class CreditLedgerEntryView(BaseModel):
    entry_id: str
    entry_type: str
    amount: float
    balance_after: float
    job_id: str | None = None
    created_at: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)


class CreditWalletView(BaseModel):
    wallet_id: str
    account_key: str
    currency: str = "USD"
    balance: float = 0.0
    ledger_entries: list[CreditLedgerEntryView] = Field(default_factory=list)


class CreditWalletTopUpRequest(BaseModel):
    amount: float = Field(gt=0)
    currency: str = "USD"
    note: str = ""


class CreditPackView(BaseModel):
    pack_id: str
    label: str
    credit_amount: float
    price: float
    currency: str = "USD"
    description: str = ""


class CreditPackCheckoutView(BaseModel):
    payment_id: str
    account_key: str
    pack: CreditPackView
    payment_status: PaymentStatus = PaymentStatus.PENDING
    amount_due: float = 0.0
    currency: str = "USD"
    provider: str = "stripe_checkout"
    checkout_reference: str | None = None
    checkout_url: str | None = None
    checkout_state: str = "idle"
    message: str = ""


class SegmentWorkbenchDraft(BaseModel):
    corrected_text: str = ""
    translated_text: str = ""
    tts_emotion_hint: str = ""
    tts_tone_hint: str = ""
    notes: str = ""


class SegmentWorkbenchAudioSlot(BaseModel):
    asset_id: str | None = None
    uri: str | None = None


class SegmentWorkbenchHistoryEntry(BaseModel):
    entry_id: str
    created_at: datetime
    action: str
    label: str
    draft: SegmentWorkbenchDraft = Field(default_factory=SegmentWorkbenchDraft)
    review_status: SegmentReviewStatus = SegmentReviewStatus.UNREVIEWED
    corrected_text_current: str | None = None
    translated_text_current: str | None = None
    source_audio: SegmentWorkbenchAudioSlot = Field(default_factory=SegmentWorkbenchAudioSlot)
    tts_audio: SegmentWorkbenchAudioSlot = Field(default_factory=SegmentWorkbenchAudioSlot)
    aligned_audio: SegmentWorkbenchAudioSlot = Field(default_factory=SegmentWorkbenchAudioSlot)


class SegmentWorkbenchView(BaseModel):
    job_id: str
    segment_id: str
    status: ProcessingStatus
    speaker_id: str | None = None
    speaker_label: str | None = None
    start_seconds: float
    end_seconds: float
    source_text_raw: str | None = None
    corrected_text_current: str | None = None
    translated_text_current: str | None = None
    approved_for_final_mix: bool = False
    review_status: SegmentReviewStatus = SegmentReviewStatus.UNREVIEWED
    expression_summary: dict[str, Any] | None = None
    draft: SegmentWorkbenchDraft = Field(default_factory=SegmentWorkbenchDraft)
    source_audio: SegmentWorkbenchAudioSlot = Field(default_factory=SegmentWorkbenchAudioSlot)
    tts_audio: SegmentWorkbenchAudioSlot = Field(default_factory=SegmentWorkbenchAudioSlot)
    aligned_audio: SegmentWorkbenchAudioSlot = Field(default_factory=SegmentWorkbenchAudioSlot)
    history: list[SegmentWorkbenchHistoryEntry] = Field(default_factory=list)


class SegmentWorkbenchRegenerateRequest(BaseModel):
    start_stage: str = Field(default="tts", pattern="^(transcript|translation|tts)$")


class SegmentWorkbenchRegenerateResponse(BaseModel):
    job_id: str
    segment_id: str
    run_id: str
    task_id: str
    queued_stage: PipelineStage
    status: ProcessingStatus


class SegmentWorkbenchApplyResponse(BaseModel):
    job_id: str
    segment_id: str
    run_id: str
    queued_stage: PipelineStage
    queued_task_count: int = 1
    status: ProcessingStatus
    message: str = ""


class SegmentReviewStatusUpdate(BaseModel):
    review_status: SegmentReviewStatus


class SegmentSplitRequest(BaseModel):
    boundary_seconds: float


class SegmentMergeRequest(BaseModel):
    direction: str = Field(pattern="^(previous|next)$")


class SegmentEditResponse(BaseModel):
    job_id: str
    primary_segment_id: str
    affected_segment_ids: list[str] = Field(default_factory=list)
    run_id: str
    queued_stage: PipelineStage
    status: ProcessingStatus
    message: str = ""


class TranscriptReviewLineView(BaseModel):
    segment_id: str
    speaker_id: str | None = None
    speaker_label: str | None = None
    start_seconds: float
    end_seconds: float
    source_text_raw: str | None = None
    corrected_text_current: str | None = None
    draft_text: str | None = None


class TranscriptReviewView(BaseModel):
    job_id: str
    checkpoint: str = "transcription"
    approved: bool = False
    approved_at: datetime | None = None
    lines: list[TranscriptReviewLineView] = Field(default_factory=list)


class TranscriptReviewSaveItem(BaseModel):
    segment_id: str
    draft_text: str = ""


class TranscriptReviewSaveRequest(BaseModel):
    lines: list[TranscriptReviewSaveItem] = Field(default_factory=list)


class TranscriptReviewApproveResponse(BaseModel):
    job_id: str
    checkpoint: str = "transcription"
    approved: bool = True
    approved_at: datetime


class TranslationReviewLineView(BaseModel):
    segment_id: str
    speaker_id: str | None = None
    speaker_label: str | None = None
    start_seconds: float
    end_seconds: float
    corrected_text_current: str | None = None
    translated_text_current: str | None = None
    draft_text: str | None = None


class TranslationReviewView(BaseModel):
    job_id: str
    checkpoint: str = "translation"
    approved: bool = False
    approved_at: datetime | None = None
    lines: list[TranslationReviewLineView] = Field(default_factory=list)


class TranslationReviewSaveItem(BaseModel):
    segment_id: str
    draft_text: str = ""


class TranslationReviewSaveRequest(BaseModel):
    lines: list[TranslationReviewSaveItem] = Field(default_factory=list)


class TranslationReviewApproveResponse(BaseModel):
    job_id: str
    checkpoint: str = "translation"
    approved: bool = True
    approved_at: datetime


class VoiceReviewSpeakerView(BaseModel):
    speaker_id: str
    label: str
    voice_assignment: dict[str, Any] | None = None
    draft_voice_assignment: dict[str, Any] | None = None


class VoiceReviewSegmentView(BaseModel):
    segment_id: str
    speaker_id: str | None = None
    speaker_label: str | None = None
    start_seconds: float
    end_seconds: float
    expression_summary_current: dict[str, Any] | None = None
    draft_expression_summary: dict[str, Any] | None = None


class VoiceReviewView(BaseModel):
    job_id: str
    checkpoint: str = "voice"
    approved: bool = False
    approved_at: datetime | None = None
    speakers: list[VoiceReviewSpeakerView] = Field(default_factory=list)
    segments: list[VoiceReviewSegmentView] = Field(default_factory=list)


class VoiceReviewSpeakerSaveItem(BaseModel):
    speaker_id: str
    draft_voice_assignment: dict[str, Any] = Field(default_factory=dict)


class VoiceReviewSegmentSaveItem(BaseModel):
    segment_id: str
    draft_expression_summary: dict[str, Any] = Field(default_factory=dict)


class VoiceReviewSaveRequest(BaseModel):
    speakers: list[VoiceReviewSpeakerSaveItem] = Field(default_factory=list)
    segments: list[VoiceReviewSegmentSaveItem] = Field(default_factory=list)


class VoiceReviewApproveResponse(BaseModel):
    job_id: str
    checkpoint: str = "voice"
    approved: bool = True
    approved_at: datetime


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
