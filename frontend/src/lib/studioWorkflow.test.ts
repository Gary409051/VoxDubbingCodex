import { describe, expect, it } from "vitest";

import { deriveStudioCurrentStep } from "./studioWorkflow";
import type { WorkspaceJobView } from "../types";

function buildJob(overrides: Partial<WorkspaceJobView> = {}): WorkspaceJobView {
  return {
    job_id: "job-1",
    status: "PROCESSING",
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

  it("maps translation-like stages to translation", () => {
    const job = buildJob({
      progress: {
        current_stage: "TRANSLATE_SEGMENTS",
        current_status: "PROCESSING",
        current_action: "Translating",
        completed_stages: ["DIARIZE", "ASR"],
        pending_stage: "TTS_RENDER",
        requires_review: false,
      },
    });

    expect(deriveStudioCurrentStep(job)).toBe("translation");
  });

  it("maps voice and TTS-like stages to voices", () => {
    const job = buildJob({
      progress: {
        current_stage: "TTS_RENDER",
        current_status: "PROCESSING",
        current_action: "Rendering voices",
        completed_stages: ["DIARIZE", "ASR", "TRANSLATE"],
        pending_stage: "PREVIEW",
        requires_review: false,
      },
    });

    expect(deriveStudioCurrentStep(job)).toBe("voices");
  });

  it("does not jump to review when preview is ready without a playable URI", () => {
    const job = buildJob({
      progress: {
        current_stage: "TTS_RENDER",
        current_status: "PROCESSING",
        current_action: "Rendering voices",
        completed_stages: ["DIARIZE", "ASR", "TRANSLATE"],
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
        completed_stages: ["DIARIZE", "ASR", "TRANSLATE", "TTS_RENDER"],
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
});
