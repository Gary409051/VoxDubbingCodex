import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../test/renderWithProviders";
import { JobWorkspacePage } from "./JobWorkspacePage";

const {
  applySavedVoiceToWorkspaceSpeakerMock,
  applySourceVoiceToWorkspaceSpeakerMock,
  applyWorkspaceSegmentToFinalMixMock,
  completeCreditPackCheckoutMock,
  confirmWorkspaceCheckoutMock,
  completeWorkspaceCheckoutMock,
  getAccountWorkspaceMock,
  getCreditWalletMock,
  getWorkspaceDiarizationPreviewMock,
  getWorkspaceDiarizationReviewMock,
  getWorkspaceJobDetailMock,
  getWorkspaceJobMock,
  getWorkspaceJobSettingsMock,
  getWorkspaceTranscriptReviewMock,
  getWorkspaceTranslationReviewMock,
  getWorkspaceVoiceReviewMock,
  getWorkspaceSegmentWorkbenchMock,
  listCreditPacksMock,
  mergeWorkspaceSegmentMock,
  regenerateWorkspaceSegmentMock,
  resetRecommendedVoiceToWorkspaceSpeakerMock,
  saveWorkspaceSpeakerVoiceMock,
  splitWorkspaceSegmentMock,
  startCreditPackCheckoutMock,
  startWorkspaceCheckoutMock,
  approveWorkspaceTranscriptReviewMock,
  approveWorkspaceTranslationReviewMock,
  approveWorkspaceVoiceReviewMock,
  saveWorkspaceTranscriptReviewMock,
  saveWorkspaceTranslationReviewMock,
  saveWorkspaceVoiceReviewMock,
  updateWorkspaceDiarizationReviewMock,
  updateWorkspaceJobSummaryMock,
  updateWorkspaceJobSettingsMock,
  updateWorkspaceSegmentReviewStatusMock,
  updateWorkspaceSegmentWorkbenchMock,
  uploadVoiceSampleToWorkspaceSpeakerMock,
} = vi.hoisted(() => ({
  applySavedVoiceToWorkspaceSpeakerMock: vi.fn(),
  applySourceVoiceToWorkspaceSpeakerMock: vi.fn(),
  applyWorkspaceSegmentToFinalMixMock: vi.fn(),
  completeCreditPackCheckoutMock: vi.fn(),
  confirmWorkspaceCheckoutMock: vi.fn(),
  completeWorkspaceCheckoutMock: vi.fn(),
  getAccountWorkspaceMock: vi.fn(),
  getCreditWalletMock: vi.fn(),
  getWorkspaceDiarizationPreviewMock: vi.fn(),
  getWorkspaceDiarizationReviewMock: vi.fn(),
  getWorkspaceJobDetailMock: vi.fn(),
  getWorkspaceJobMock: vi.fn(),
  getWorkspaceJobSettingsMock: vi.fn(),
  getWorkspaceTranscriptReviewMock: vi.fn(),
  getWorkspaceTranslationReviewMock: vi.fn(),
  getWorkspaceVoiceReviewMock: vi.fn(),
  getWorkspaceSegmentWorkbenchMock: vi.fn(),
  listCreditPacksMock: vi.fn(),
  mergeWorkspaceSegmentMock: vi.fn(),
  regenerateWorkspaceSegmentMock: vi.fn(),
  resetRecommendedVoiceToWorkspaceSpeakerMock: vi.fn(),
  saveWorkspaceSpeakerVoiceMock: vi.fn(),
  splitWorkspaceSegmentMock: vi.fn(),
  startCreditPackCheckoutMock: vi.fn(),
  startWorkspaceCheckoutMock: vi.fn(),
  approveWorkspaceTranscriptReviewMock: vi.fn(),
  approveWorkspaceTranslationReviewMock: vi.fn(),
  approveWorkspaceVoiceReviewMock: vi.fn(),
  saveWorkspaceTranscriptReviewMock: vi.fn(),
  saveWorkspaceTranslationReviewMock: vi.fn(),
  saveWorkspaceVoiceReviewMock: vi.fn(),
  updateWorkspaceDiarizationReviewMock: vi.fn(),
  updateWorkspaceJobSummaryMock: vi.fn(),
  updateWorkspaceJobSettingsMock: vi.fn(),
  updateWorkspaceSegmentReviewStatusMock: vi.fn(),
  updateWorkspaceSegmentWorkbenchMock: vi.fn(),
  uploadVoiceSampleToWorkspaceSpeakerMock: vi.fn(),
}));

vi.mock("../api/client", () => ({
  applySavedVoiceToWorkspaceSpeaker: applySavedVoiceToWorkspaceSpeakerMock,
  applySourceVoiceToWorkspaceSpeaker: applySourceVoiceToWorkspaceSpeakerMock,
  applyWorkspaceSegmentToFinalMix: applyWorkspaceSegmentToFinalMixMock,
  completeCreditPackCheckout: completeCreditPackCheckoutMock,
  confirmWorkspaceCheckout: confirmWorkspaceCheckoutMock,
  completeWorkspaceCheckout: completeWorkspaceCheckoutMock,
  getAccountWorkspace: getAccountWorkspaceMock,
  getCreditWallet: getCreditWalletMock,
  getWorkspaceDiarizationPreview: getWorkspaceDiarizationPreviewMock,
  getWorkspaceDiarizationReview: getWorkspaceDiarizationReviewMock,
  getWorkspaceJob: getWorkspaceJobMock,
  getWorkspaceJobDetail: getWorkspaceJobDetailMock,
  getWorkspaceJobSettings: getWorkspaceJobSettingsMock,
  getWorkspaceTranscriptReview: getWorkspaceTranscriptReviewMock,
  getWorkspaceTranslationReview: getWorkspaceTranslationReviewMock,
  getWorkspaceVoiceReview: getWorkspaceVoiceReviewMock,
  getWorkspaceSegmentWorkbench: getWorkspaceSegmentWorkbenchMock,
  listCreditPacks: listCreditPacksMock,
  mergeWorkspaceSegment: mergeWorkspaceSegmentMock,
  regenerateWorkspaceSegment: regenerateWorkspaceSegmentMock,
  resetRecommendedVoiceToWorkspaceSpeaker: resetRecommendedVoiceToWorkspaceSpeakerMock,
  saveWorkspaceSpeakerVoice: saveWorkspaceSpeakerVoiceMock,
  splitWorkspaceSegment: splitWorkspaceSegmentMock,
  startCreditPackCheckout: startCreditPackCheckoutMock,
  startWorkspaceCheckout: startWorkspaceCheckoutMock,
  approveWorkspaceTranscriptReview: approveWorkspaceTranscriptReviewMock,
  approveWorkspaceTranslationReview: approveWorkspaceTranslationReviewMock,
  approveWorkspaceVoiceReview: approveWorkspaceVoiceReviewMock,
  saveWorkspaceTranscriptReview: saveWorkspaceTranscriptReviewMock,
  saveWorkspaceTranslationReview: saveWorkspaceTranslationReviewMock,
  saveWorkspaceVoiceReview: saveWorkspaceVoiceReviewMock,
  updateWorkspaceDiarizationReview: updateWorkspaceDiarizationReviewMock,
  updateWorkspaceJobSummary: updateWorkspaceJobSummaryMock,
  updateWorkspaceJobSettings: updateWorkspaceJobSettingsMock,
  updateWorkspaceSegmentReviewStatus: updateWorkspaceSegmentReviewStatusMock,
  updateWorkspaceSegmentWorkbench: updateWorkspaceSegmentWorkbenchMock,
  uploadVoiceSampleToWorkspaceSpeaker: uploadVoiceSampleToWorkspaceSpeakerMock,
}));

const baseJob = {
  job_id: "job-1",
  status: "PROCESSING",
  job_alias: "Launch reel",
  source_language: "en",
  target_language: "fr",
  profile: "default",
  mode: "studio",
  ui_locale: "en",
  is_anonymous: true,
  account_key: null,
  access_token: "token",
  expires_at: null,
  created_at: "2026-05-07T00:00:00Z",
  updated_at: "2026-05-07T00:00:00Z",
  speaker_count: 2,
  segment_count: 12,
  original_video_duration_seconds: 125,
  estimated_dubbed_duration_seconds: 95,
  progress: {
    current_stage: "SPEAKER_REFINE",
    current_status: "PROCESSING",
    current_action: "Reviewing speaker ranges",
    completed_stages: ["DIARIZE"],
    pending_stage: "ASR",
    requires_review: true,
  },
  preview: {
    status: "PENDING",
    uri: null,
    is_watermarked: true,
  },
  unlock: {
    payment_status: "PENDING",
    unlock_status: "LOCKED",
    full_result_locked: true,
  },
  quote: {
    currency: "USD",
    pricing_stage: "estimated",
    dubbed_duration_seconds: 95,
    cloned_speaker_count: 0,
    available_credits: 0,
    dubbing_charge: 1.43,
    cloning_charge: 0,
    credits_applied: 0,
    total_charge: 1.43,
    amount_due: 1.43,
  },
};

const baseJobDetail = {
  job_id: "job-1",
  status: "PROCESSING",
  source_language: "en",
  target_language: "fr",
  profile: "default",
  mode: "studio",
  ui_locale: "en",
  is_anonymous: true,
  account_key: null,
  access_token: "token",
  expires_at: null,
  preview_status: "PENDING",
  preview_asset_id: null,
  preview_uri: null,
  preview_is_watermarked: true,
  payment_status: "PENDING",
  unlock_status: "LOCKED",
  full_result_locked: true,
  assets: [],
  speakers: [
    {
      speaker_id: "spk-1",
      label: "Speaker 1",
      voice_profile: { voice_id: "voice-1", voice_origin: "fish_audio_catalog" },
      recommended_voice_profile: { voice_id: "voice-1", voice_origin: "fish_audio_catalog" },
      voice_assignment: { assignment_strategy: "canonical-speaker-hints", fish_model_title: "French lead" },
    },
    {
      speaker_id: "spk-2",
      label: "Speaker 2",
      voice_profile: { voice_id: "voice-2", voice_origin: "fish_audio_catalog" },
      recommended_voice_profile: { voice_id: "voice-2", voice_origin: "fish_audio_catalog" },
      voice_assignment: { assignment_strategy: "canonical-speaker-hints", fish_model_title: "French support" },
    },
  ],
  segments: [
    {
      segment_id: "seg-1",
      speaker_id: "spk-1",
      start_seconds: 0,
      end_seconds: 4,
      status: "DONE",
      review_status: "unreviewed",
      source_text: "Hello there",
      source_text_raw: "Hello there",
      expression_summary: { emotion_hint: "warm", tone_hint: "steady" },
      translated_text: "Bonjour",
      tts_audio_uri: "/tts/seg-1.wav",
      alignment_summary: null,
    },
    {
      segment_id: "seg-2",
      speaker_id: "spk-2",
      start_seconds: 4,
      end_seconds: 8,
      status: "DONE",
      review_status: "unreviewed",
      source_text: "How are you",
      source_text_raw: "How are you",
      expression_summary: { emotion_hint: "bright", tone_hint: "light" },
      translated_text: "Comment ca va",
      tts_audio_uri: null,
      alignment_summary: null,
    },
  ],
  tasks: [],
};

const baseWorkbench = {
  job_id: "job-1",
  segment_id: "seg-1",
  status: "DONE",
  speaker_id: "spk-1",
  speaker_label: "Speaker 1",
  start_seconds: 0,
  end_seconds: 4,
  source_text_raw: "Hello there",
  corrected_text_current: "Hello there",
  translated_text_current: "Bonjour",
  approved_for_final_mix: false,
  review_status: "unreviewed",
  expression_summary: null,
  draft: {
    corrected_text: "",
    translated_text: "",
    tts_emotion_hint: "warm",
    tts_tone_hint: "steady",
    notes: "",
  },
  source_audio: { asset_id: null, uri: null },
  tts_audio: { asset_id: "asset-1", uri: "/tts/seg-1.wav" },
  aligned_audio: { asset_id: null, uri: null },
  history: [],
};

const baseTranscriptReview = {
  job_id: "job-1",
  checkpoint: "transcription",
  approved: false,
  approved_at: null,
  lines: [
    {
      segment_id: "seg-1",
      speaker_id: "spk-1",
      speaker_label: "Speaker 1",
      start_seconds: 0,
      end_seconds: 4,
      source_text_raw: "Hello there",
      corrected_text_current: "Hello there",
      draft_text: "Hello there",
    },
    {
      segment_id: "seg-2",
      speaker_id: "spk-2",
      speaker_label: "Speaker 2",
      start_seconds: 4,
      end_seconds: 8,
      source_text_raw: "How are you",
      corrected_text_current: "How are you",
      draft_text: "How are you",
    },
  ],
};

const baseTranslationReview = {
  job_id: "job-1",
  checkpoint: "translation",
  approved: false,
  approved_at: null,
  lines: [
    {
      segment_id: "seg-1",
      speaker_id: "spk-1",
      speaker_label: "Speaker 1",
      start_seconds: 0,
      end_seconds: 4,
      corrected_text_current: "Hello there",
      translated_text_current: "Bonjour",
      draft_text: "Bonjour",
    },
    {
      segment_id: "seg-2",
      speaker_id: "spk-2",
      speaker_label: "Speaker 2",
      start_seconds: 4,
      end_seconds: 8,
      corrected_text_current: "How are you",
      translated_text_current: "Comment ca va",
      draft_text: "Comment ca va",
    },
  ],
};

const baseVoiceReview = {
  job_id: "job-1",
  checkpoint: "voice",
  approved: false,
  approved_at: null,
  speakers: [
    {
      speaker_id: "spk-1",
      label: "Speaker 1",
      voice_assignment: { assignment_strategy: "canonical-speaker-hints", fish_model_title: "French lead" },
      draft_voice_assignment: { assignment_strategy: "canonical-speaker-hints", fish_model_title: "French lead" },
    },
    {
      speaker_id: "spk-2",
      label: "Speaker 2",
      voice_assignment: { assignment_strategy: "canonical-speaker-hints", fish_model_title: "French support" },
      draft_voice_assignment: { assignment_strategy: "canonical-speaker-hints", fish_model_title: "French support" },
    },
  ],
  segments: [
    {
      segment_id: "seg-1",
      speaker_id: "spk-1",
      speaker_label: "Speaker 1",
      start_seconds: 0,
      end_seconds: 4,
      expression_summary_current: { emotion_hint: "warm", tone_hint: "steady" },
      draft_expression_summary: { emotion_hint: "warm", tone_hint: "steady" },
    },
    {
      segment_id: "seg-2",
      speaker_id: "spk-2",
      speaker_label: "Speaker 2",
      start_seconds: 4,
      end_seconds: 8,
      expression_summary_current: { emotion_hint: "bright", tone_hint: "light" },
      draft_expression_summary: { emotion_hint: "bright", tone_hint: "light" },
    },
  ],
};

const baseDiarizationPreview = {
  job_id: "job-1",
  origin: "pipeline",
  source_audio_uri: "/audio.wav",
  duration_seconds: 30,
  waveform: { bucket_count: 4, duration_seconds: 30, points: [0.1, 0.5, 0.3, 0.4] },
  speakers: [
    { speaker_id: "spk-1", label: "Speaker 1", color: "#ff6b6b", segment_count: 1, total_duration_seconds: 8, metadata: {} },
    { speaker_id: "spk-2", label: "Speaker 2", color: "#4dabf7", segment_count: 1, total_duration_seconds: 7, metadata: {} },
  ],
  segments: [
    {
      segment_id: "seg-1",
      speaker_id: "spk-1",
      speaker_label: "Speaker 1",
      start_seconds: 0,
      end_seconds: 8,
      duration_seconds: 8,
      overlap: false,
      color: "#ff6b6b",
      metadata: {},
    },
    {
      segment_id: "seg-2",
      speaker_id: "spk-2",
      speaker_label: "Speaker 2",
      start_seconds: 8,
      end_seconds: 15,
      duration_seconds: 7,
      overlap: false,
      color: "#4dabf7",
      metadata: {},
    },
  ],
  review: {
    expected_speaker_count: 2,
    user_confirmed: false,
    speaker_hints: [],
    boundary_hints: [],
    optional_tags: {},
    notes: "",
  },
  summary: {
    speaker_count: 2,
    segment_count: 2,
    overlap_segment_count: 0,
  },
};

describe("JobWorkspacePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();

    window.history.pushState({}, "", "/jobs/job-1?access_token=token");

    getWorkspaceJobMock.mockResolvedValue(baseJob);
    getWorkspaceJobDetailMock.mockResolvedValue(baseJobDetail);
    getWorkspaceDiarizationPreviewMock.mockResolvedValue(baseDiarizationPreview);
    getWorkspaceDiarizationReviewMock.mockResolvedValue(baseDiarizationPreview.review);
    getWorkspaceTranscriptReviewMock.mockResolvedValue(baseTranscriptReview);
    getWorkspaceTranslationReviewMock.mockResolvedValue(baseTranslationReview);
    getWorkspaceVoiceReviewMock.mockResolvedValue(baseVoiceReview);
    getWorkspaceSegmentWorkbenchMock.mockResolvedValue(baseWorkbench);
    saveWorkspaceTranscriptReviewMock.mockImplementation(async (_jobId, review) => ({
      ...baseTranscriptReview,
      lines: baseTranscriptReview.lines.map((line) =>
        line.segment_id === review.lines[0]?.segment_id
          ? { ...line, draft_text: review.lines[0]?.draft_text ?? line.draft_text }
          : line,
      ),
    }));
    saveWorkspaceTranslationReviewMock.mockImplementation(async (_jobId, review) => ({
      ...baseTranslationReview,
      lines: baseTranslationReview.lines.map((line) =>
        line.segment_id === review.lines[0]?.segment_id
          ? { ...line, draft_text: review.lines[0]?.draft_text ?? line.draft_text }
          : line,
      ),
    }));
    saveWorkspaceVoiceReviewMock.mockImplementation(async (_jobId, review) => ({
      ...baseVoiceReview,
      segments: baseVoiceReview.segments.map((segment) =>
        segment.segment_id === review.segments[0]?.segment_id
          ? { ...segment, draft_expression_summary: review.segments[0]?.draft_expression_summary ?? segment.draft_expression_summary }
          : segment,
      ),
    }));
    approveWorkspaceTranscriptReviewMock.mockResolvedValue({ job_id: "job-1", checkpoint: "transcription", approved: true, approved_at: "2026-05-07T01:00:00Z" });
    approveWorkspaceTranslationReviewMock.mockResolvedValue({ job_id: "job-1", checkpoint: "translation", approved: true, approved_at: "2026-05-07T01:00:00Z" });
    approveWorkspaceVoiceReviewMock.mockResolvedValue({ job_id: "job-1", checkpoint: "voice", approved: true, approved_at: "2026-05-07T01:00:00Z" });
    updateWorkspaceJobSummaryMock.mockImplementation(async (_jobId, payload) => ({
      ...baseJob,
      job_alias: payload.job_alias.trim() || null,
    }));

    listCreditPacksMock.mockResolvedValue([]);
    getCreditWalletMock.mockResolvedValue(null);
    getAccountWorkspaceMock.mockResolvedValue({
      profile: {
        account_key: "acct-1",
        display_name: "Acceptance Demo",
        default_source_language: "en",
        default_target_language: "fr",
        preferred_ui_locale: "en",
        created_at: "2026-05-07T00:00:00Z",
        updated_at: "2026-05-07T00:00:00Z",
      },
      recent_jobs: [],
      saved_voices: [],
    });
  });

  it("shows the studio step rail and media shell for studio jobs", async () => {
    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    expect(await screen.findByRole("heading", { name: /dubbing studio workspace/i })).toBeInTheDocument();
    expect(screen.getByText(/step 1/i)).toBeInTheDocument();
    expect(screen.getByText(/diarization and segmentation/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/studio media/i)).toBeInTheDocument();
    expect(await screen.findByText(/review speakers first, then tighten segment boundaries/i)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /merge with next speaker/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /workbench/i })).not.toBeInTheDocument();
  });

  it("refreshes the selected playback range when a segment boundary changes", async () => {
    const user = userEvent.setup();

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    const speakerTwoButtons = await screen.findAllByRole("button", { name: /speaker 2/i });
    const reviewPanelSpeakerTwo = speakerTwoButtons.find((button) => button.className.includes("studio-segment-row"));
    expect(reviewPanelSpeakerTwo).toBeDefined();
    await user.click(reviewPanelSpeakerTwo!);

    expect(await screen.findByRole("button", { name: /move speaker 2 start earlier/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /move speaker 2 start earlier/i }));

    expect((await screen.findAllByText(/7\.5s to 15\.0s/i)).length).toBeGreaterThan(0);
  });

  it("shows the transcription checkpoint when the studio workflow is in ASR review", async () => {
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "ASR",
        pending_stage: "TRANSCRIPT_CORRECT",
        requires_review: true,
      },
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    expect(await screen.findByText(/review transcript text before translation/i)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /transcript text/i })).toBeInTheDocument();
  });

  it("keeps the transcription checkpoint visible when a playable preview exists but review is still required", async () => {
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "TRANSCRIPT_CORRECT",
        pending_stage: "TRANSLATE",
        requires_review: true,
      },
      preview: {
        status: "READY",
        uri: "/preview.mp3",
        is_watermarked: true,
      },
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    expect(await screen.findByText(/review transcript text before translation/i)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /transcript text/i })).toBeInTheDocument();
    expect(screen.queryByText(/controlled preview/i)).not.toBeInTheDocument();
  });

  it("shows the translation checkpoint when the studio workflow is in translation review", async () => {
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "TRANSLATE",
        pending_stage: "VOICE_ONBOARD",
        requires_review: true,
      },
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    expect(await screen.findByText(/review translated lines before dubbing/i)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /translation text/i })).toBeInTheDocument();
  });

  it("shows step 1 as processing instead of reviewable after approval has resumed downstream work", async () => {
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "SPEAKER_REFINE",
        current_status: "PENDING",
        current_action: "Applying speaker review",
        pending_stage: "SEGMENT_OPTIMIZE",
        requires_review: false,
      },
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    expect(await screen.findByText(/step 1 approved/i)).toBeInTheDocument();
    expect(screen.getByText(/refreshing segmentation and transcript prep/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /approve and continue/i })).not.toBeInTheDocument();
  });

  it("shows the voice and tts checkpoint when the studio workflow reaches step 4", async () => {
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "VOICE_ONBOARD",
        pending_stage: "TTS",
        requires_review: true,
      },
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    expect(await screen.findByText(/assign one voice per speaker/i)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /emotion hint/i })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /tone hint/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/generated audio/i)).toBeInTheDocument();
  });

  it("shows review results and lets the user refine or jump back when the studio workflow reaches step 5", async () => {
    const user = userEvent.setup();
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "MIX",
        pending_stage: "RENDER",
        requires_review: false,
      },
      preview: {
        status: "READY",
        uri: "/preview.mp4",
        is_watermarked: true,
      },
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    expect(await screen.findByText(/controlled preview/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "seg-1" })).toBeInTheDocument();
    expect(screen.getByLabelText(/generated audio/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /workbench/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /refine seg-2/i }));
    expect((await screen.findAllByRole("button", { name: /return to review results/i })).length).toBeGreaterThan(0);
    expect((await screen.findAllByRole("heading", { name: /refine flagged segments/i })).length).toBeGreaterThan(0);

    window.history.pushState({}, "", "/jobs/job-1?access_token=token");
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "MIX",
        pending_stage: "RENDER",
        requires_review: false,
      },
      preview: {
        status: "READY",
        uri: "/preview.mp4",
        is_watermarked: true,
      },
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    await user.click(await screen.findByRole("button", { name: /revisit translation/i }));
    expect(await screen.findByRole("textbox", { name: /translation text/i })).toBeInTheDocument();
  });

  it("keeps the approved checkpoint visible with a restart banner when a revisit approval requeues downstream studio work", async () => {
    const user = userEvent.setup();
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "MIX",
        pending_stage: "RENDER",
        requires_review: false,
      },
      preview: {
        status: "READY",
        uri: "/preview.mp4",
        is_watermarked: true,
      },
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    await user.click(await screen.findByRole("button", { name: /revisit translation/i }));
    expect(await screen.findByRole("textbox", { name: /translation text/i })).toBeInTheDocument();

    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "VOICE_ONBOARD",
        current_status: "PENDING",
        pending_stage: "TTS",
        requires_review: false,
      },
      preview: {
        status: "PENDING",
        uri: null,
        is_watermarked: true,
      },
    });
    getWorkspaceJobDetailMock.mockResolvedValueOnce(baseJobDetail);

    await user.click(screen.getByRole("button", { name: /approve and continue/i }));

    expect(await screen.findByText(/translation approved/i)).toBeInTheDocument();
    expect(screen.getByText(/rebuilding voice setup and dubbed audio/i)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /translation text/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /approve and continue/i })).not.toBeInTheDocument();
  });

  it("surfaces the latest reopened checkpoint while moving between review results and a revisited studio step", async () => {
    const user = userEvent.setup();
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "MIX",
        pending_stage: "RENDER",
        requires_review: false,
      },
      preview: {
        status: "READY",
        uri: "/preview.mp4",
        is_watermarked: true,
      },
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    await user.click(await screen.findByRole("button", { name: /revisit translation/i }));

    expect(await screen.findByText(/reopened from review results/i)).toBeInTheDocument();
    expect(screen.getByText(/translation review reopened/i)).toBeInTheDocument();
    expect(screen.getByText(/results stay on the previous pass until you approve and rebuild/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /return to review results/i }));

    expect(await screen.findByText(/latest reopened checkpoint/i)).toBeInTheDocument();
    expect(screen.getAllByText(/translation review/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/you reopened this checkpoint from review results most recently/i)).toBeInTheDocument();
    expect(screen.getByText(/recently reopened/i)).toBeInTheDocument();
  });

  it("makes the rebuilt review pass explicitly reflect the latest approved checkpoint once review results reopen", async () => {
    const user = userEvent.setup();
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "MIX",
        pending_stage: "RENDER",
        requires_review: false,
      },
      preview: {
        status: "READY",
        uri: "/preview.mp4",
        is_watermarked: true,
      },
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    await user.click(await screen.findByRole("button", { name: /revisit voices/i }));
    expect(await screen.findByText(/voice and tts review reopened/i)).toBeInTheDocument();

    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "MIX",
        pending_stage: "RENDER",
        requires_review: false,
      },
      preview: {
        status: "READY",
        uri: "/preview-refreshed.mp4",
        is_watermarked: true,
      },
    });
    getWorkspaceJobDetailMock.mockResolvedValueOnce({
      ...baseJobDetail,
      preview_uri: "/preview-refreshed.mp4",
      preview_status: "READY",
    });

    await user.click(screen.getByRole("button", { name: /approve and continue/i }));

    expect((await screen.findAllByText(/latest applied checkpoint/i)).length).toBeGreaterThan(0);
    expect(screen.getByText(/review results refreshed/i)).toBeInTheDocument();
    expect(screen.getAllByText(/voice and tts review/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/this review pass reflects the latest approved changes from/i)).toBeInTheDocument();
    expect(screen.getByText(/reflected in results/i)).toBeInTheDocument();
    expect(screen.getByText(/flags match the latest rebuilt pass/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /refine seg-2/i }));
    expect(await screen.findByText(/this segment matches the latest rebuilt pass/i)).toBeInTheDocument();
  });

  it("treats preview as the unlock step once review is complete for a studio job", async () => {
    getWorkspaceJobMock.mockResolvedValue({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "MIX",
        pending_stage: "RENDER",
        requires_review: false,
      },
      preview: {
        status: "READY",
        uri: "/preview.mp4",
        is_watermarked: true,
      },
    });
    getWorkspaceJobDetailMock.mockResolvedValue({
      ...baseJobDetail,
      segments: baseJobDetail.segments.map((segment) => ({
        ...segment,
        review_status: "approved",
        tts_audio_uri: `/tts/${segment.segment_id}.wav`,
      })),
      preview_status: "READY",
      preview_uri: "/preview.mp4",
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token&tab=preview"],
    });

    expect(await screen.findByText(/payment and unlock is ready/i)).toBeInTheDocument();
    expect(screen.getByText(/review is complete\. continue with checkout to unlock full playback and export/i)).toBeInTheDocument();
    expect(screen.getByText(/unlock summary/i)).toBeInTheDocument();
    expect(screen.getAllByText(/payment status/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/locked until payment/i).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "seg-1" })).toBeInTheDocument();
  });

  it("keeps the unlock context and review waveform visible after payment settles", async () => {
    getWorkspaceJobMock.mockResolvedValue({
      ...baseJob,
      progress: {
        ...baseJob.progress,
        current_stage: "ALIGN",
        pending_stage: null,
        requires_review: false,
      },
      preview: {
        status: "READY",
        uri: "/preview.mp4",
        is_watermarked: true,
      },
      unlock: {
        payment_status: "PAID",
        unlock_status: "UNLOCKED",
        full_result_locked: false,
      },
    });
    getWorkspaceJobDetailMock.mockResolvedValue({
      ...baseJobDetail,
      full_result_locked: false,
      payment_status: "PAID",
      unlock_status: "UNLOCKED",
      segments: baseJobDetail.segments.map((segment) => ({
        ...segment,
        review_status: "approved",
        tts_audio_uri: `/tts/${segment.segment_id}.wav`,
      })),
      preview_status: "READY",
      preview_uri: "/preview.mp4",
      assets: [{ asset_id: "final-video", kind: "FINAL_VIDEO", uri: "/final.mp4" }],
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token&tab=preview"],
    });

    expect(await screen.findByText(/unlock summary/i)).toBeInTheDocument();
    expect(screen.getAllByText(/payment status/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/ready/i).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: /download final video/i }).length).toBeGreaterThan(0);
    expect(screen.queryByRole("link", { name: /open final video/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /open mixed audio/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /download mixed audio/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "seg-1" })).toBeInTheDocument();
  });

  it("keeps non-studio jobs on the legacy workspace frame", async () => {
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      mode: "instant",
      progress: {
        ...baseJob.progress,
        current_stage: "AUDIO_EXTRACT",
        current_action: "Extracting source audio",
        completed_stages: [],
        requires_review: false,
      },
    });
    getWorkspaceJobDetailMock.mockResolvedValueOnce({ ...baseJobDetail, mode: "instant" });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    expect(await screen.findByRole("heading", { name: /job-1/i })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /dubbing studio workspace/i })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/studio steps/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/studio media/i)).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /job summary/i })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /status and delivery/i })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /overview/i })).toBeInTheDocument();
    expect(screen.getAllByText(/pipeline progress/i).length).toBeGreaterThan(0);
    expect(screen.getByRole("progressbar", { name: /pipeline progress/i })).toHaveAttribute("value", "3");
    expect(screen.getAllByText(/extracting source audio/i).length).toBeGreaterThan(0);
    expect(screen.queryByText(/review remaining/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /resume review/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /speakers/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /script/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /workbench/i })).not.toBeInTheDocument();
  });

  it("shows a live processing cue for instant-mode jobs while backend work is still running", async () => {
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      mode: "instant",
      progress: {
        ...baseJob.progress,
        current_stage: "DIARIZE",
        current_status: "PROCESSING",
        current_action: "Separating speakers",
        completed_stages: ["AUDIO_EXTRACT", "SPEECH_ANALYZE"],
        requires_review: false,
      },
    });
    getWorkspaceJobDetailMock.mockResolvedValueOnce({ ...baseJobDetail, mode: "instant" });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token"],
    });

    expect(await screen.findByText(/processing is still running/i)).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: /pipeline progress/i })).toHaveClass("processing");
  });

  it("forces instant-mode jobs back to preview when a studio-style tab is requested", async () => {
    getWorkspaceJobMock.mockResolvedValueOnce({ ...baseJob, mode: "instant" });
    getWorkspaceJobDetailMock.mockResolvedValueOnce({ ...baseJobDetail, mode: "instant" });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token&tab=speakers"],
    });

    expect(await screen.findByRole("heading", { name: /preview/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /speakers/i })).not.toBeInTheDocument();
  });

  it("shows a single pay button for locked instant-mode previews", async () => {
    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      mode: "instant",
      preview: {
        status: "READY",
        uri: "/preview-sample.mp4",
        is_watermarked: true,
      },
      unlock: {
        payment_status: "PENDING",
        unlock_status: "LOCKED",
        full_result_locked: true,
      },
      progress: {
        ...baseJob.progress,
        current_stage: "RENDER",
        current_action: "Rendering preview",
        completed_stages: ["AUDIO_EXTRACT", "SPEECH_ANALYZE", "DIARIZE", "ASR", "TRANSLATE", "TTS", "ALIGN", "MIX"],
        requires_review: false,
      },
    });
    getWorkspaceJobDetailMock.mockResolvedValueOnce({
      ...baseJobDetail,
      mode: "instant",
      preview_status: "READY",
      preview_uri: "/preview-sample.mp4",
      preview_is_watermarked: true,
      full_result_locked: true,
      assets: [{ asset_id: "preview-video", kind: "PREVIEW_VIDEO", uri: "/preview-sample.mp4" }],
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token&tab=preview"],
    });

    expect(await screen.findByRole("button", { name: /pay and unlock/i })).toBeInTheDocument();
    expect(screen.getAllByText(/total charge/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/credits applied/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/amount due/i).length).toBeGreaterThan(0);
    expect(screen.queryByText(/next best action/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /resume review/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /confirm payment/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /open checkout/i })).not.toBeInTheDocument();
  });

  it("shows confirm and unlock when credits fully cover the job", async () => {
    getWorkspaceJobMock.mockResolvedValue({
      ...baseJob,
      mode: "instant",
      is_anonymous: false,
      account_key: "acct-1",
      preview: {
        status: "READY",
        uri: "/preview-sample.mp4",
        is_watermarked: true,
      },
      quote: {
        ...baseJob.quote,
        available_credits: 5,
        credits_applied: 1.43,
        total_charge: 1.43,
        amount_due: 0,
      },
      progress: {
        ...baseJob.progress,
        current_stage: "RENDER",
        completed_stages: ["AUDIO_EXTRACT", "SPEECH_ANALYZE", "DIARIZE", "ASR", "TRANSLATE", "TTS", "ALIGN", "MIX"],
        requires_review: false,
      },
    });
    getWorkspaceJobDetailMock.mockResolvedValue({
      ...baseJobDetail,
      mode: "instant",
      account_key: "acct-1",
      preview_status: "READY",
      preview_uri: "/preview-sample.mp4",
      preview_is_watermarked: true,
      full_result_locked: true,
      assets: [{ asset_id: "preview-video", kind: "PREVIEW_VIDEO", uri: "/preview-sample.mp4" }],
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token&tab=preview"],
    });

    const enoughCreditButtons = await screen.findAllByRole("button");
    expect(enoughCreditButtons.some((button) => button.textContent?.includes("Confirm and unlock"))).toBe(true);
    expect(screen.getAllByText(/credits applied/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/\$0\.00/).length).toBeGreaterThan(0);
  });

  it("shows full breakdown and confirm remainder when credits partially cover the job", async () => {
    getWorkspaceJobMock.mockResolvedValue({
      ...baseJob,
      mode: "instant",
      is_anonymous: false,
      account_key: "acct-1",
      preview: {
        status: "READY",
        uri: "/preview-sample.mp4",
        is_watermarked: true,
      },
      quote: {
        ...baseJob.quote,
        available_credits: 1,
        credits_applied: 1,
        total_charge: 3.5,
        amount_due: 2.5,
        dubbing_charge: 3.5,
      },
      progress: {
        ...baseJob.progress,
        current_stage: "RENDER",
        completed_stages: ["AUDIO_EXTRACT", "SPEECH_ANALYZE", "DIARIZE", "ASR", "TRANSLATE", "TTS", "ALIGN", "MIX"],
        requires_review: false,
      },
    });
    getWorkspaceJobDetailMock.mockResolvedValue({
      ...baseJobDetail,
      mode: "instant",
      account_key: "acct-1",
      preview_status: "READY",
      preview_uri: "/preview-sample.mp4",
      preview_is_watermarked: true,
      full_result_locked: true,
      assets: [{ asset_id: "preview-video", kind: "PREVIEW_VIDEO", uri: "/preview-sample.mp4" }],
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token&tab=preview"],
    });

    const partialCreditButtons = await screen.findAllByRole("button");
    expect(partialCreditButtons.some((button) => button.textContent?.includes("Confirm and pay remainder"))).toBe(true);
    expect(screen.getAllByText(/total charge/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/credits applied/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/amount due/i).length).toBeGreaterThan(0);
  });

  it("renders the expanded summary and saves an edited job alias", async () => {
    const user = userEvent.setup();

    getWorkspaceJobMock.mockResolvedValueOnce({
      ...baseJob,
      mode: "instant",
      preview: {
        status: "READY",
        uri: "/preview-sample.mp4",
        is_watermarked: true,
      },
      unlock: {
        payment_status: "PROCESSING",
        unlock_status: "LOCKED",
        full_result_locked: true,
      },
      quote: {
        ...baseJob.quote,
        credits_applied: 0.7,
        total_charge: 1.2,
        amount_due: 0.5,
      },
    });
    getWorkspaceJobDetailMock.mockResolvedValueOnce({
      ...baseJobDetail,
      mode: "instant",
      preview_status: "READY",
      preview_uri: "/preview-sample.mp4",
      preview_is_watermarked: true,
      full_result_locked: true,
      assets: [{ asset_id: "preview-video", kind: "PREVIEW_VIDEO", uri: "/preview-sample.mp4" }],
    });

    renderWithProviders(<JobWorkspacePage />, {
      initialEntries: ["/jobs/job-1?access_token=token&tab=preview"],
    });

    expect(await screen.findByText("Launch reel")).toBeInTheDocument();
    expect(screen.getByText(/job alias/i)).toBeInTheDocument();
    expect(screen.getByText(/created at/i)).toBeInTheDocument();
    expect(screen.getByText(/source language/i)).toBeInTheDocument();
    expect(screen.getByText(/target language/i)).toBeInTheDocument();
    expect(screen.getByText(/original video duration/i)).toBeInTheDocument();
    expect(screen.getByText(/dubbed voice duration/i)).toBeInTheDocument();
    expect(screen.getAllByText(/credits applied/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/amount due/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/reserved/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/processing/i).length).toBeGreaterThan(0);

    await user.click(screen.getByRole("button", { name: /edit alias/i }));
    const aliasInput = screen.getByLabelText(/job alias/i);
    await user.clear(aliasInput);
    await user.type(aliasInput, "Client cut");
    await user.click(screen.getByRole("button", { name: /save alias/i }));

    expect(updateWorkspaceJobSummaryMock).toHaveBeenCalledWith("job-1", { job_alias: "Client cut" }, "token");
    expect(await screen.findByText("Client cut")).toBeInTheDocument();
  });
});
