export type JobMode = "instant" | "studio";

export type ProcessingStatus = "PENDING" | "PROCESSING" | "DONE" | "FAILED";

export interface WorkspaceProgressView {
  current_stage: string | null;
  current_status: ProcessingStatus | null;
  current_action: string | null;
  completed_stages: string[];
  pending_stage: string | null;
  requires_review: boolean;
}

export interface WorkspacePreviewView {
  status: "PENDING" | "READY" | "UNAVAILABLE";
  uri: string | null;
  is_watermarked: boolean;
}

export interface WorkspaceUnlockView {
  payment_status: "PENDING" | "PROCESSING" | "PAID" | "FAILED";
  unlock_status: "LOCKED" | "UNLOCKED";
  full_result_locked: boolean;
}

export interface WorkspaceQuoteView {
  currency: string;
  pricing_stage: "estimated" | "refined" | string;
  dubbed_duration_seconds: number;
  cloned_speaker_count: number;
  available_credits: number;
  dubbing_charge: number;
  cloning_charge: number;
  credits_applied: number;
  total_charge: number;
  amount_due: number;
}

export interface WorkspaceCheckoutView {
  job_id: string;
  payment_status: "PENDING" | "PROCESSING" | "PAID" | "FAILED";
  unlock_status: "LOCKED" | "UNLOCKED";
  amount_due: number;
  total_charge: number;
  credits_applied: number;
  currency: string;
  checkout_state: "idle" | "awaiting_payment" | "unlocked" | string;
  settlement_mode: string | null;
  provider: string;
  checkout_reference: string | null;
  checkout_url: string | null;
  message: string;
}

export interface WorkspaceJobView {
  job_id: string;
  status: ProcessingStatus;
  job_alias: string | null;
  source_language: string;
  target_language: string;
  profile: string;
  mode: JobMode;
  ui_locale: string;
  is_anonymous: boolean;
  account_key: string | null;
  access_token: string | null;
  expires_at: string | null;
  created_at: string;
  updated_at: string;
  speaker_count: number;
  segment_count: number;
  original_video_duration_seconds: number | null;
  estimated_dubbed_duration_seconds: number;
  progress: WorkspaceProgressView;
  preview: WorkspacePreviewView;
  unlock: WorkspaceUnlockView;
  quote: WorkspaceQuoteView;
}

export interface WorkspaceJobSummaryUpdate {
  job_alias: string;
}

export interface TaskView {
  task_id: string;
  stage: string;
  status: ProcessingStatus;
  segment_id: string | null;
  attempts: number;
  error_message: string | null;
}

export interface AssetView {
  asset_id: string;
  kind: string;
  uri: string;
}

export interface SpeakerView {
  speaker_id: string;
  label: string;
  voice_profile: Record<string, unknown> | null;
  recommended_voice_profile: Record<string, unknown> | null;
  voice_assignment: Record<string, unknown> | null;
}

export interface SegmentView {
  segment_id: string;
  speaker_id: string | null;
  start_seconds: number;
  end_seconds: number;
  status: ProcessingStatus;
  review_status: "unreviewed" | "approved" | "needs_work";
  source_text: string | null;
  source_text_raw: string | null;
  expression_summary: Record<string, unknown> | null;
  translated_text: string | null;
  tts_audio_uri: string | null;
  alignment_summary: Record<string, unknown> | null;
}

export interface JobDetail {
  job_id: string;
  status: ProcessingStatus;
  source_language: string;
  target_language: string;
  profile: string;
  mode: JobMode;
  ui_locale: string;
  is_anonymous: boolean;
  account_key: string | null;
  access_token: string | null;
  expires_at: string | null;
  preview_status: "PENDING" | "READY" | "UNAVAILABLE";
  preview_asset_id: string | null;
  preview_uri: string | null;
  preview_is_watermarked: boolean;
  payment_status: "PENDING" | "PROCESSING" | "PAID" | "FAILED";
  unlock_status: "LOCKED" | "UNLOCKED";
  full_result_locked: boolean;
  assets: AssetView[];
  speakers: SpeakerView[];
  segments: SegmentView[];
  tasks: TaskView[];
}

export interface DiarizationTimeRange {
  start_seconds: number;
  end_seconds: number;
}

export interface DiarizationSpeakerHint {
  speaker_ref: string;
  label: string | null;
  voice_type_hint: string | null;
  sample_region: DiarizationTimeRange;
}

export interface DiarizationReviewUpdate {
  expected_speaker_count: number | null;
  user_confirmed: boolean;
  speaker_hints: DiarizationSpeakerHint[];
  boundary_hints: Array<Record<string, unknown>>;
  optional_tags: Record<string, unknown>;
  notes: string;
}

export interface DiarizationPreview {
  job_id: string;
  origin: string;
  source_audio_uri: string | null;
  duration_seconds: number;
  waveform: {
    bucket_count: number;
    duration_seconds: number;
    points: number[];
  };
  speakers: Array<{
    speaker_id: string;
    label: string;
    color: string;
    segment_count: number;
    total_duration_seconds: number;
    metadata: Record<string, unknown>;
  }>;
  segments: Array<{
    segment_id: string;
    speaker_id: string | null;
    speaker_label: string;
    start_seconds: number;
    end_seconds: number;
    duration_seconds: number;
    overlap: boolean;
    color: string;
    metadata: Record<string, unknown>;
  }>;
  review: DiarizationReviewUpdate;
  summary: {
    speaker_count: number;
    segment_count: number;
    overlap_segment_count: number;
  };
}

export interface WorkspaceJobSettings {
  dub_scope_mode: "all" | "selected" | string;
  dubbed_segment_ids: string[];
  keep_original_segment_ids: string[];
}

export interface TranscriptReviewLineView {
  segment_id: string;
  speaker_id: string | null;
  speaker_label: string | null;
  start_seconds: number;
  end_seconds: number;
  source_text_raw: string | null;
  corrected_text_current: string | null;
  draft_text: string | null;
}

export interface TranscriptReviewView {
  job_id: string;
  checkpoint: "transcription" | string;
  approved: boolean;
  approved_at: string | null;
  lines: TranscriptReviewLineView[];
}

export interface TranscriptReviewSaveRequest {
  lines: Array<{
    segment_id: string;
    draft_text: string;
  }>;
}

export interface TranscriptReviewApproveResponse {
  job_id: string;
  checkpoint: "transcription" | string;
  approved: boolean;
  approved_at: string;
}

export interface TranslationReviewLineView {
  segment_id: string;
  speaker_id: string | null;
  speaker_label: string | null;
  start_seconds: number;
  end_seconds: number;
  corrected_text_current: string | null;
  translated_text_current: string | null;
  draft_text: string | null;
}

export interface TranslationReviewView {
  job_id: string;
  checkpoint: "translation" | string;
  approved: boolean;
  approved_at: string | null;
  lines: TranslationReviewLineView[];
}

export interface TranslationReviewSaveRequest {
  lines: Array<{
    segment_id: string;
    draft_text: string;
  }>;
}

export interface TranslationReviewApproveResponse {
  job_id: string;
  checkpoint: "translation" | string;
  approved: boolean;
  approved_at: string;
}

export interface VoiceReviewSpeakerView {
  speaker_id: string;
  label: string;
  voice_assignment: Record<string, unknown> | null;
  draft_voice_assignment: Record<string, unknown> | null;
}

export interface VoiceReviewSegmentView {
  segment_id: string;
  speaker_id: string | null;
  speaker_label: string | null;
  start_seconds: number;
  end_seconds: number;
  expression_summary_current: Record<string, unknown> | null;
  draft_expression_summary: Record<string, unknown> | null;
}

export interface VoiceReviewView {
  job_id: string;
  checkpoint: "voice" | string;
  approved: boolean;
  approved_at: string | null;
  speakers: VoiceReviewSpeakerView[];
  segments: VoiceReviewSegmentView[];
}

export interface VoiceReviewSaveRequest {
  speakers: Array<{
    speaker_id: string;
    draft_voice_assignment: Record<string, unknown>;
  }>;
  segments: Array<{
    segment_id: string;
    draft_expression_summary: Record<string, unknown>;
  }>;
}

export interface VoiceReviewApproveResponse {
  job_id: string;
  checkpoint: "voice" | string;
  approved: boolean;
  approved_at: string;
}

export interface SegmentWorkbenchDraft {
  corrected_text: string;
  translated_text: string;
  tts_emotion_hint: string;
  tts_tone_hint: string;
  notes: string;
}

export interface SegmentWorkbenchAudioSlot {
  asset_id: string | null;
  uri: string | null;
}

export interface SegmentWorkbenchHistoryEntry {
  entry_id: string;
  created_at: string;
  action: string;
  label: string;
  draft: SegmentWorkbenchDraft;
  review_status: "unreviewed" | "approved" | "needs_work";
  corrected_text_current: string | null;
  translated_text_current: string | null;
  source_audio: SegmentWorkbenchAudioSlot;
  tts_audio: SegmentWorkbenchAudioSlot;
  aligned_audio: SegmentWorkbenchAudioSlot;
}

export interface SegmentWorkbenchView {
  job_id: string;
  segment_id: string;
  status: ProcessingStatus;
  speaker_id: string | null;
  speaker_label: string | null;
  start_seconds: number;
  end_seconds: number;
  source_text_raw: string | null;
  corrected_text_current: string | null;
  translated_text_current: string | null;
  approved_for_final_mix: boolean;
  review_status: "unreviewed" | "approved" | "needs_work";
  expression_summary: Record<string, unknown> | null;
  draft: SegmentWorkbenchDraft;
  source_audio: SegmentWorkbenchAudioSlot;
  tts_audio: SegmentWorkbenchAudioSlot;
  aligned_audio: SegmentWorkbenchAudioSlot;
  history: SegmentWorkbenchHistoryEntry[];
}

export interface SegmentWorkbenchRegenerateResponse {
  job_id: string;
  segment_id: string;
  run_id: string;
  task_id: string;
  queued_stage: string;
  status: ProcessingStatus;
}

export interface SegmentWorkbenchApplyResponse {
  job_id: string;
  segment_id: string;
  run_id: string;
  queued_stage: string;
  queued_task_count: number;
  status: ProcessingStatus;
  message: string;
}

export interface SegmentReviewStatusUpdate {
  review_status: "unreviewed" | "approved" | "needs_work";
}

export interface SegmentEditResponse {
  job_id: string;
  primary_segment_id: string;
  affected_segment_ids: string[];
  run_id: string;
  queued_stage: string;
  status: ProcessingStatus;
  message: string;
}

export interface CreateWorkspaceJobRequest {
  sourceLanguage: string;
  targetLanguage: string;
  mode: JobMode;
  uiLocale: string;
  accountKey?: string | null;
  file: File;
}

export interface CreditLedgerEntryView {
  entry_id: string;
  entry_type: string;
  amount: number;
  balance_after: number;
  job_id: string | null;
  created_at: string;
  metadata: Record<string, unknown>;
}

export interface CreditWalletView {
  wallet_id: string;
  account_key: string;
  currency: string;
  balance: number;
  ledger_entries: CreditLedgerEntryView[];
}

export interface CreditPackView {
  pack_id: string;
  label: string;
  credit_amount: number;
  price: number;
  currency: string;
  description: string;
}

export interface CreditPackCheckoutView {
  payment_id: string;
  account_key: string;
  pack: CreditPackView;
  payment_status: "PENDING" | "PROCESSING" | "PAID" | "FAILED";
  amount_due: number;
  currency: string;
  provider: string;
  checkout_reference: string | null;
  checkout_url: string | null;
  checkout_state: string;
  message: string;
}

export interface AccountProfileView {
  account_key: string;
  display_name: string;
  preferred_ui_locale: string;
  default_target_language: string;
  default_mode: JobMode;
}

export interface SavedVoiceView {
  saved_voice_id: string;
  account_key: string;
  label: string;
  voice_id: string;
  voice_origin: string;
  source_type: string;
  source_job_id: string | null;
  source_speaker_id: string | null;
  reference_audio_uri: string | null;
  reference_duration_seconds: number | null;
  preview_text: string | null;
  preferred_language: string | null;
  tags: string[];
  notes: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface AccountJobListItem {
  job_id: string;
  target_language: string;
  mode: JobMode;
  is_anonymous: boolean;
  access_token: string | null;
  status: ProcessingStatus;
  payment_status: "PENDING" | "PROCESSING" | "PAID" | "FAILED";
  unlock_status: "LOCKED" | "UNLOCKED";
  created_at: string;
  updated_at: string;
  preview_status: "PENDING" | "READY" | "UNAVAILABLE";
}

export interface AccountWorkspaceView {
  profile: AccountProfileView;
  recent_jobs: AccountJobListItem[];
  saved_voices: SavedVoiceView[];
}

export interface ApplySavedVoiceResponse {
  job_id: string;
  speaker_id: string;
  saved_voice_id: string;
  queued_segment_count: number;
  queued_task_count: number;
  status: ProcessingStatus;
  message: string;
}

export interface ApplySpeakerVoiceResponse {
  job_id: string;
  speaker_id: string;
  saved_voice_id: string | null;
  queued_segment_count: number;
  queued_task_count: number;
  status: ProcessingStatus;
  voice_origin: string;
  message: string;
}
