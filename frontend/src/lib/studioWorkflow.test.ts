import { describe, expect, it } from "vitest";

import { deriveStudioCurrentStep } from "./studioWorkflow";
import type { WorkspaceJobView } from "../types";

function buildJob(overrides: Partial<WorkspaceJobView> = {}): WorkspaceJobView {
  return {
    job_id: "job-1",
    status: "PROCESSING",
    job_alias: null,
    source_language: "en",
    target_language: "fr",
    profile: "default",
    mode: "studio",
    ui_locale: "en",
    is_anonymous: true,
    account_key: null,
    access_token: null,
    expires_at: null,
    created_at: "2026-05-07T00:00:00Z",
    updated_at: "2026-05-07T00:00:00Z",
    speaker_count: 2,
    segment_count: 8,
    original_video_duration_seconds: null,
    estimated_dubbed_duration_seconds: 42,
    progress: {
      current_stage: "DIARIZE",
      current_status: "PROCESSING",
      current_action: "Working",
      completed_stages: [],
      pending_stage: null,
      requires_review: false,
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
      dubbed_duration_seconds: 42,
      cloned_speaker_count: 0,
      available_credits: 0,
      dubbing_charge: 0,
      cloning_charge: 0,
      credits_applied: 0,
      total_charge: 0,
      amount_due: 0,
    },
    ...overrides,
  };
}

describe("deriveStudioCurrentStep", () => {
  it("maps SPEAKER_REFINE to diarization review", () => {
    const job = buildJob({
      progress: {
        current_stage: "SPEAKER_REFINE",
        current_status: "PROCESSING",
        current_action: "Refining speakers",
        completed_stages: ["DIARIZE"],
        pending_stage: "ASR",
        requires_review: true,
      },
    });

    expect(deriveStudioCurrentStep(job)).toBe("diarization");
  });

  it("maps ASR to transcription", () => {
    const job = buildJob({
      progress: {
        current_stage: "ASR",
        current_status: "PROCESSING",
        current_action: "Recognizing speech",
        completed_stages: ["DIARIZE"],
        pending_stage: "TRANSLATE",
        requires_review: false,
      },
    });

    expect(deriveStudioCurrentStep(job)).toBe("transcription");
  });

  it("maps TRANSCRIPT_CORRECT to transcription", () => {
    const job = buildJob({
      progress: {
        current_stage: "TRANSCRIPT_CORRECT",
        current_status: "PROCESSING",
        current_action: "Correcting transcript",
        completed_stages: ["DIARIZE", "ASR"],
        pending_stage: "TRANSLATE",
        requires_review: true,
      },
    });

    expect(deriveStudioCurrentStep(job)).toBe("transcription");
  });

  it("maps TRANSLATE to translation", () => {
    const job = buildJob({
      progress: {
        current_stage: "TRANSLATE",
        current_status: "PROCESSING",
        current_action: "Translating",
        completed_stages: ["DIARIZE", "ASR", "TRANSLATE"],
        pending_stage: "VOICE_ONBOARD",
        requires_review: false,
      },
    });

    expect(deriveStudioCurrentStep(job)).toBe("translation");
  });

  it("maps VOICE_ONBOARD to voices", () => {
    const job = buildJob({
      progress: {
        current_stage: "VOICE_ONBOARD",
        current_status: "PROCESSING",
        current_action: "Preparing voices",
        completed_stages: ["DIARIZE", "ASR", "TRANSLATE"],
        pending_stage: "TTS",
        requires_review: false,
      },
    });

    expect(deriveStudioCurrentStep(job)).toBe("voices");
  });

  it("maps TTS to voices", () => {
    const job = buildJob({
      progress: {
        current_stage: "TTS",
        current_status: "PROCESSING",
        current_action: "Rendering voices",
        completed_stages: ["DIARIZE", "ASR", "TRANSLATE", "VOICE_ONBOARD"],
        pending_stage: "PREVIEW",
        requires_review: false,
      },
    });

    expect(deriveStudioCurrentStep(job)).toBe("voices");
  });

  it("does not jump to review when preview is ready without a playable URI", () => {
    const job = buildJob({
      progress: {
        current_stage: "TTS",
        current_status: "PROCESSING",
        current_action: "Rendering voices",
        completed_stages: ["DIARIZE", "ASR", "TRANSLATE", "VOICE_ONBOARD"],
        pending_stage: "PREVIEW",
        requires_review: false,
      },
      preview: {
        status: "READY",
        uri: null,
        is_watermarked: true,
      },
    });

    expect(deriveStudioCurrentStep(job)).toBe("voices");
  });

  it("advances to review only when the preview is ready and playable", () => {
    const job = buildJob({
      progress: {
        current_stage: "PREVIEW",
        current_status: "DONE",
        current_action: "Preview ready",
        completed_stages: ["DIARIZE", "ASR", "TRANSLATE", "VOICE_ONBOARD", "TTS"],
        pending_stage: null,
        requires_review: true,
      },
      preview: {
        status: "READY",
        uri: "https://example.com/preview.mp3",
        is_watermarked: true,
      },
    });

    expect(deriveStudioCurrentStep(job)).toBe("review");
  });

  it("keeps the active checkpoint when review is still required even if a preview URI exists", () => {
    const job = buildJob({
      progress: {
        current_stage: "TRANSCRIPT_CORRECT",
        current_status: "PENDING",
        current_action: "Review transcription",
        completed_stages: ["DIARIZE", "ASR"],
        pending_stage: "TRANSLATE",
        requires_review: true,
      },
      preview: {
        status: "READY",
        uri: "https://example.com/stale-preview.mp3",
        is_watermarked: true,
      },
    });

    expect(deriveStudioCurrentStep(job)).toBe("transcription");
  });
});
