import type {
  AccountProfileView,
  AccountWorkspaceView,
  ApplySpeakerVoiceResponse,
  ApplySavedVoiceResponse,
  CreditPackCheckoutView,
  CreditPackView,
  CreditWalletView,
  SegmentWorkbenchApplyResponse,
  SegmentEditResponse,
  CreateWorkspaceJobRequest,
  DiarizationPreview,
  DiarizationReviewUpdate,
  JobDetail,
  TranscriptReviewApproveResponse,
  TranscriptReviewSaveRequest,
  TranscriptReviewView,
  TranslationReviewApproveResponse,
  TranslationReviewSaveRequest,
  TranslationReviewView,
  VoiceReviewApproveResponse,
  VoiceReviewSaveRequest,
  VoiceReviewView,
  WorkspaceCheckoutView,
  SegmentWorkbenchDraft,
  SegmentReviewStatusUpdate,
  SegmentWorkbenchRegenerateResponse,
  SegmentWorkbenchView,
  SavedVoiceView,
  WorkspaceJobSettings,
  WorkspaceJobSummaryUpdate,
  WorkspaceJobView,
} from "../types";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

function publicApiUrl(pathOrUrl: string | null): string | null {
  if (!pathOrUrl) return null;
  if (pathOrUrl.startsWith("http://") || pathOrUrl.startsWith("https://")) {
    return pathOrUrl;
  }
  if (pathOrUrl.startsWith("/")) {
    return `${API_BASE_URL}${pathOrUrl}`;
  }
  return pathOrUrl;
}

function workspaceAssetUrl(jobId: string, assetId: string, accessToken?: string | null) {
  const url = new URL(`${API_BASE_URL}/workspace/jobs/${jobId}/assets/${assetId}`);
  if (accessToken) {
    url.searchParams.set("access_token", accessToken);
  }
  return url.toString();
}

function normalizeWorkspaceJob(job: WorkspaceJobView): WorkspaceJobView {
  return {
    ...job,
    preview: {
      ...job.preview,
      uri: publicApiUrl(job.preview.uri),
    },
  };
}

function normalizeJobDetail(detail: JobDetail, accessToken?: string | null): JobDetail {
  return {
    ...detail,
    preview_uri: detail.preview_asset_id ? workspaceAssetUrl(detail.job_id, detail.preview_asset_id, accessToken) : publicApiUrl(detail.preview_uri),
    assets: detail.assets.map((asset) => ({
      ...asset,
      uri: workspaceAssetUrl(detail.job_id, asset.asset_id, accessToken),
    })),
  };
}

function normalizeSavedVoice(voice: SavedVoiceView): SavedVoiceView {
  return {
    ...voice,
    reference_audio_uri: publicApiUrl(voice.reference_audio_uri),
  };
}

export async function createWorkspaceJob(payload: CreateWorkspaceJobRequest): Promise<WorkspaceJobView> {
  const formData = new FormData();
  formData.append("source_language", "auto");
  formData.append("target_language", payload.targetLanguage);
  formData.append("mode", payload.mode);
  formData.append("ui_locale", payload.uiLocale);
  const isAnonymous = !payload.accountKey?.trim();
  formData.append("is_anonymous", isAnonymous ? "true" : "false");
  if (payload.accountKey?.trim()) {
    formData.append("account_key", payload.accountKey.trim());
  }
  formData.append("file", payload.file);

  const response = await fetch(`${API_BASE_URL}/workspace/jobs`, {
    method: "POST",
    body: formData,
  });
  if (!response.ok) {
    throw new Error(`Failed to create job (${response.status})`);
  }
  return normalizeWorkspaceJob(await response.json());
}

export async function getWorkspaceJob(jobId: string, accessToken?: string | null): Promise<WorkspaceJobView> {
  const url = new URL(`${API_BASE_URL}/workspace/jobs/${jobId}`);
  if (accessToken) {
    url.searchParams.set("access_token", accessToken);
  }
  const response = await fetch(url.toString());
  if (!response.ok) {
    throw new Error(`Failed to load workspace job (${response.status})`);
  }
  return normalizeWorkspaceJob(await response.json());
}

function withAccessToken(path: string, accessToken?: string | null) {
  const url = new URL(`${API_BASE_URL}${path}`);
  if (accessToken) {
    url.searchParams.set("access_token", accessToken);
  }
  return url;
}

export async function getWorkspaceJobDetail(jobId: string, accessToken?: string | null): Promise<JobDetail> {
  const response = await fetch(withAccessToken(`/workspace/jobs/${jobId}/detail`, accessToken).toString());
  if (!response.ok) {
    throw new Error(`Failed to load job detail (${response.status})`);
  }
  return normalizeJobDetail(await response.json(), accessToken);
}

export async function getWorkspaceDiarizationPreview(jobId: string, accessToken?: string | null): Promise<DiarizationPreview> {
  const response = await fetch(withAccessToken(`/workspace/jobs/${jobId}/diarization/preview`, accessToken).toString());
  if (!response.ok) {
    throw new Error(`Failed to load diarization preview (${response.status})`);
  }
  return response.json();
}

export async function getWorkspaceDiarizationReview(jobId: string, accessToken?: string | null): Promise<DiarizationReviewUpdate> {
  const response = await fetch(withAccessToken(`/workspace/jobs/${jobId}/diarization/review`, accessToken).toString());
  if (!response.ok) {
    throw new Error(`Failed to load diarization review (${response.status})`);
  }
  return response.json();
}

export async function updateWorkspaceDiarizationReview(
  jobId: string,
  review: DiarizationReviewUpdate,
  accessToken?: string | null,
): Promise<DiarizationReviewUpdate> {
  const response = await fetch(withAccessToken(`/workspace/jobs/${jobId}/diarization/review`, accessToken).toString(), {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(review),
  });
  if (!response.ok) {
    throw new Error(`Failed to update diarization review (${response.status})`);
  }
  return response.json();
}

export async function getWorkspaceJobSettings(jobId: string, accessToken?: string | null): Promise<WorkspaceJobSettings> {
  const response = await fetch(withAccessToken(`/workspace/jobs/${jobId}/settings`, accessToken).toString());
  if (!response.ok) {
    throw new Error(`Failed to load job settings (${response.status})`);
  }
  return response.json();
}

export async function updateWorkspaceJobSettings(
  jobId: string,
  settings: WorkspaceJobSettings,
  accessToken?: string | null,
): Promise<WorkspaceJobSettings> {
  const response = await fetch(withAccessToken(`/workspace/jobs/${jobId}/settings`, accessToken).toString(), {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(settings),
  });
  if (!response.ok) {
    throw new Error(`Failed to update job settings (${response.status})`);
  }
  return response.json();
}

export async function updateWorkspaceJobSummary(
  jobId: string,
  payload: WorkspaceJobSummaryUpdate,
  accessToken?: string | null,
): Promise<WorkspaceJobView> {
  const response = await fetch(withAccessToken(`/workspace/jobs/${jobId}/summary`, accessToken).toString(), {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    throw new Error(`Failed to update job summary (${response.status})`);
  }
  return normalizeWorkspaceJob(await response.json());
}

export async function startWorkspaceCheckout(jobId: string, accessToken?: string | null): Promise<WorkspaceCheckoutView> {
  const response = await fetch(withAccessToken(`/workspace/jobs/${jobId}/checkout`, accessToken).toString(), {
    method: "POST",
  });
  if (!response.ok) {
    throw new Error(`Failed to start checkout (${response.status})`);
  }
  return response.json();
}

export async function confirmWorkspaceCheckout(
  jobId: string,
  payload: { use_credits: boolean },
  accessToken?: string | null,
): Promise<WorkspaceCheckoutView> {
  const response = await fetch(withAccessToken(`/workspace/jobs/${jobId}/checkout/confirm`, accessToken).toString(), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    throw new Error(`Failed to confirm checkout (${response.status})`);
  }
  return response.json();
}

export async function completeWorkspaceCheckout(jobId: string, accessToken?: string | null): Promise<WorkspaceCheckoutView> {
  const response = await fetch(withAccessToken(`/workspace/jobs/${jobId}/checkout/complete`, accessToken).toString(), {
    method: "POST",
  });
  if (!response.ok) {
    throw new Error(`Failed to complete checkout (${response.status})`);
  }
  return response.json();
}

export async function getCreditWallet(accountKey: string, currency = "USD"): Promise<CreditWalletView | null> {
  const url = new URL(`${API_BASE_URL}/workspace/wallets/${encodeURIComponent(accountKey)}`);
  url.searchParams.set("currency", currency);
  const response = await fetch(url.toString());
  if (response.status === 404) {
    return null;
  }
  if (!response.ok) {
    throw new Error(`Failed to load credit wallet (${response.status})`);
  }
  return response.json();
}

export async function topUpCreditWallet(
  accountKey: string,
  amount: number,
  currency = "USD",
  note = "",
): Promise<CreditWalletView> {
  const response = await fetch(`${API_BASE_URL}/workspace/wallets/${encodeURIComponent(accountKey)}/topups`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ amount, currency, note }),
  });
  if (!response.ok) {
    throw new Error(`Failed to top up credit wallet (${response.status})`);
  }
  return response.json();
}

export async function listCreditPacks(): Promise<CreditPackView[]> {
  const response = await fetch(`${API_BASE_URL}/workspace/credit-packs`);
  if (!response.ok) {
    throw new Error(`Failed to load credit packs (${response.status})`);
  }
  return response.json();
}

export async function startCreditPackCheckout(
  accountKey: string,
  packId: string,
): Promise<CreditPackCheckoutView> {
  const response = await fetch(
    `${API_BASE_URL}/workspace/wallets/${encodeURIComponent(accountKey)}/credit-packs/${encodeURIComponent(packId)}/checkout`,
    {
      method: "POST",
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to start credit pack checkout (${response.status})`);
  }
  return response.json();
}

export async function completeCreditPackCheckout(
  accountKey: string,
  paymentId: string,
): Promise<CreditWalletView> {
  const response = await fetch(
    `${API_BASE_URL}/workspace/wallets/${encodeURIComponent(accountKey)}/credit-pack-checkouts/${encodeURIComponent(paymentId)}/complete`,
    {
      method: "POST",
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to complete credit pack checkout (${response.status})`);
  }
  return response.json();
}

export async function getCurrentCreditPackCheckout(accountKey: string): Promise<CreditPackCheckoutView | null> {
  const response = await fetch(
    `${API_BASE_URL}/workspace/wallets/${encodeURIComponent(accountKey)}/credit-pack-checkouts/current`,
  );
  if (response.status === 404) {
    return null;
  }
  if (!response.ok) {
    throw new Error(`Failed to load current credit pack checkout (${response.status})`);
  }
  return response.json();
}

export async function getAccountWorkspace(accountKey: string): Promise<AccountWorkspaceView> {
  const response = await fetch(`${API_BASE_URL}/workspace/accounts/${encodeURIComponent(accountKey)}`);
  if (!response.ok) {
    throw new Error(`Failed to load account workspace (${response.status})`);
  }
  const workspace = await response.json();
  return {
    ...workspace,
    saved_voices: (workspace.saved_voices ?? []).map(normalizeSavedVoice),
  };
}

export async function updateAccountProfile(
  accountKey: string,
  profile: Pick<AccountProfileView, "display_name" | "preferred_ui_locale" | "default_target_language" | "default_mode">,
): Promise<AccountProfileView> {
  const response = await fetch(`${API_BASE_URL}/workspace/accounts/${encodeURIComponent(accountKey)}`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(profile),
  });
  if (!response.ok) {
    throw new Error(`Failed to update account profile (${response.status})`);
  }
  return response.json();
}

export async function deleteSavedVoice(accountKey: string, savedVoiceId: string): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/workspace/accounts/${encodeURIComponent(accountKey)}/saved-voices/${encodeURIComponent(savedVoiceId)}`,
    {
      method: "DELETE",
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to delete saved voice (${response.status})`);
  }
}

export async function updateSavedVoice(
  accountKey: string,
  savedVoiceId: string,
  payload: {
    label: string;
    preferred_language?: string | null;
    tags?: string[];
    notes?: string;
  },
): Promise<SavedVoiceView> {
  const response = await fetch(
    `${API_BASE_URL}/workspace/accounts/${encodeURIComponent(accountKey)}/saved-voices/${encodeURIComponent(savedVoiceId)}`,
    {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to update saved voice (${response.status})`);
  }
  return normalizeSavedVoice(await response.json());
}

export async function uploadSavedVoiceSample(
  accountKey: string,
  file: File,
  label = "",
  previewText = "",
): Promise<SavedVoiceView> {
  const formData = new FormData();
  formData.append("label", label);
  formData.append("preview_text", previewText);
  formData.append("file", file);
  const response = await fetch(
    `${API_BASE_URL}/workspace/accounts/${encodeURIComponent(accountKey)}/saved-voices/upload`,
    {
      method: "POST",
      body: formData,
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to upload saved voice sample (${response.status})`);
  }
  return normalizeSavedVoice(await response.json());
}

export async function saveWorkspaceSpeakerVoice(
  jobId: string,
  speakerId: string,
  label: string,
  accessToken?: string | null,
): Promise<SavedVoiceView> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/speakers/${speakerId}/saved-voice`, accessToken).toString(),
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ label }),
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to save speaker voice (${response.status})`);
  }
  return normalizeSavedVoice(await response.json());
}

export async function applySavedVoiceToWorkspaceSpeaker(
  jobId: string,
  speakerId: string,
  savedVoiceId: string,
  accessToken?: string | null,
): Promise<ApplySavedVoiceResponse> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/speakers/${speakerId}/apply-saved-voice`, accessToken).toString(),
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ saved_voice_id: savedVoiceId }),
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to apply saved voice (${response.status})`);
  }
  return response.json();
}

export async function applySourceVoiceToWorkspaceSpeaker(
  jobId: string,
  speakerId: string,
  accessToken?: string | null,
): Promise<ApplySpeakerVoiceResponse> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/speakers/${speakerId}/use-source-voice`, accessToken).toString(),
    {
      method: "POST",
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to apply source speaker voice (${response.status})`);
  }
  return response.json();
}

export async function uploadVoiceSampleToWorkspaceSpeaker(
  jobId: string,
  speakerId: string,
  file: File,
  label = "",
  previewText = "",
  accessToken?: string | null,
): Promise<ApplySpeakerVoiceResponse> {
  const formData = new FormData();
  formData.append("label", label);
  formData.append("preview_text", previewText);
  formData.append("file", file);
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/speakers/${speakerId}/upload-voice-sample`, accessToken).toString(),
    {
      method: "POST",
      body: formData,
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to upload voice sample for speaker (${response.status})`);
  }
  return response.json();
}

export async function resetRecommendedVoiceToWorkspaceSpeaker(
  jobId: string,
  speakerId: string,
  accessToken?: string | null,
): Promise<ApplySpeakerVoiceResponse> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/speakers/${speakerId}/reset-recommended-voice`, accessToken).toString(),
    {
      method: "POST",
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to reset speaker voice to recommended default (${response.status})`);
  }
  return response.json();
}

export async function getWorkspaceTranscriptReview(
  jobId: string,
  accessToken?: string | null,
): Promise<TranscriptReviewView> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/transcription/review`, accessToken).toString(),
  );
  if (!response.ok) {
    throw new Error(`Failed to load transcript review (${response.status})`);
  }
  return response.json();
}

export async function saveWorkspaceTranscriptReview(
  jobId: string,
  review: TranscriptReviewSaveRequest,
  accessToken?: string | null,
): Promise<TranscriptReviewView> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/transcription/review`, accessToken).toString(),
    {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(review),
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to save transcript review (${response.status})`);
  }
  return response.json();
}

export async function approveWorkspaceTranscriptReview(
  jobId: string,
  accessToken?: string | null,
): Promise<TranscriptReviewApproveResponse> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/transcription/review/approve`, accessToken).toString(),
    {
      method: "POST",
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to approve transcript review (${response.status})`);
  }
  return response.json();
}

export async function getWorkspaceTranslationReview(
  jobId: string,
  accessToken?: string | null,
): Promise<TranslationReviewView> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/translation/review`, accessToken).toString(),
  );
  if (!response.ok) {
    throw new Error(`Failed to load translation review (${response.status})`);
  }
  return response.json();
}

export async function saveWorkspaceTranslationReview(
  jobId: string,
  review: TranslationReviewSaveRequest,
  accessToken?: string | null,
): Promise<TranslationReviewView> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/translation/review`, accessToken).toString(),
    {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(review),
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to save translation review (${response.status})`);
  }
  return response.json();
}

export async function approveWorkspaceTranslationReview(
  jobId: string,
  accessToken?: string | null,
): Promise<TranslationReviewApproveResponse> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/translation/review/approve`, accessToken).toString(),
    {
      method: "POST",
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to approve translation review (${response.status})`);
  }
  return response.json();
}

export async function getWorkspaceVoiceReview(
  jobId: string,
  accessToken?: string | null,
): Promise<VoiceReviewView> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/voice/review`, accessToken).toString(),
  );
  if (!response.ok) {
    throw new Error(`Failed to load voice review (${response.status})`);
  }
  return response.json();
}

export async function saveWorkspaceVoiceReview(
  jobId: string,
  review: VoiceReviewSaveRequest,
  accessToken?: string | null,
): Promise<VoiceReviewView> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/voice/review`, accessToken).toString(),
    {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(review),
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to save voice review (${response.status})`);
  }
  return response.json();
}

export async function approveWorkspaceVoiceReview(
  jobId: string,
  accessToken?: string | null,
): Promise<VoiceReviewApproveResponse> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/voice/review/approve`, accessToken).toString(),
    {
      method: "POST",
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to approve voice review (${response.status})`);
  }
  return response.json();
}

function normalizeWorkbench(workbench: SegmentWorkbenchView): SegmentWorkbenchView {
  return {
    ...workbench,
    source_audio: { ...workbench.source_audio, uri: publicApiUrl(workbench.source_audio.uri) },
    tts_audio: { ...workbench.tts_audio, uri: publicApiUrl(workbench.tts_audio.uri) },
    aligned_audio: { ...workbench.aligned_audio, uri: publicApiUrl(workbench.aligned_audio.uri) },
    history: workbench.history.map((entry) => ({
      ...entry,
      source_audio: { ...entry.source_audio, uri: publicApiUrl(entry.source_audio.uri) },
      tts_audio: { ...entry.tts_audio, uri: publicApiUrl(entry.tts_audio.uri) },
      aligned_audio: { ...entry.aligned_audio, uri: publicApiUrl(entry.aligned_audio.uri) },
    })),
  };
}

export async function getWorkspaceSegmentWorkbench(
  jobId: string,
  segmentId: string,
  accessToken?: string | null,
): Promise<SegmentWorkbenchView> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/segments/${segmentId}/workbench`, accessToken).toString(),
  );
  if (!response.ok) {
    throw new Error(`Failed to load segment workbench (${response.status})`);
  }
  return normalizeWorkbench(await response.json());
}

export async function updateWorkspaceSegmentWorkbench(
  jobId: string,
  segmentId: string,
  draft: SegmentWorkbenchDraft,
  accessToken?: string | null,
): Promise<SegmentWorkbenchView> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/segments/${segmentId}/workbench`, accessToken).toString(),
    {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(draft),
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to update segment workbench (${response.status})`);
  }
  return normalizeWorkbench(await response.json());
}

export async function regenerateWorkspaceSegment(
  jobId: string,
  segmentId: string,
  startStage: "transcript" | "translation" | "tts",
  accessToken?: string | null,
): Promise<SegmentWorkbenchRegenerateResponse> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/segments/${segmentId}/workbench/regenerate`, accessToken).toString(),
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ start_stage: startStage }),
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to regenerate segment workbench (${response.status})`);
  }
  return response.json();
}

export async function applyWorkspaceSegmentToFinalMix(
  jobId: string,
  segmentId: string,
  accessToken?: string | null,
): Promise<SegmentWorkbenchApplyResponse> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/segments/${segmentId}/workbench/apply`, accessToken).toString(),
    {
      method: "POST",
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to apply segment to final mix (${response.status})`);
  }
  return response.json();
}

export async function updateWorkspaceSegmentReviewStatus(
  jobId: string,
  segmentId: string,
  reviewStatus: SegmentReviewStatusUpdate["review_status"],
  accessToken?: string | null,
): Promise<SegmentWorkbenchView> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/segments/${segmentId}/review-status`, accessToken).toString(),
    {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ review_status: reviewStatus }),
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to update segment review status (${response.status})`);
  }
  return normalizeWorkbench(await response.json());
}

export async function splitWorkspaceSegment(
  jobId: string,
  segmentId: string,
  boundarySeconds: number,
  accessToken?: string | null,
): Promise<SegmentEditResponse> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/segments/${segmentId}/split`, accessToken).toString(),
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ boundary_seconds: boundarySeconds }),
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to split segment (${response.status})`);
  }
  return response.json();
}

export async function mergeWorkspaceSegment(
  jobId: string,
  segmentId: string,
  direction: "previous" | "next",
  accessToken?: string | null,
): Promise<SegmentEditResponse> {
  const response = await fetch(
    withAccessToken(`/workspace/jobs/${jobId}/segments/${segmentId}/merge`, accessToken).toString(),
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ direction }),
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to merge segment (${response.status})`);
  }
  return response.json();
}
