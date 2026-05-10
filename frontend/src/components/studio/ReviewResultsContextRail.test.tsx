import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { ReviewResultsDraft } from "../../lib/studioReviewResults";
import { renderWithProviders } from "../../test/renderWithProviders";
import { ReviewResultsContextRail } from "./ReviewResultsContextRail";

const draft: ReviewResultsDraft = {
  flaggedSegments: [
    {
      segmentId: "seg-2",
      speakerId: "spk-1",
      startSeconds: 4,
      endSeconds: 8,
      sourceText: "How are you",
      translatedText: "Comment ca va",
      reviewStatus: "needs_work",
      ttsAudioUri: null,
      reasons: ["needs_work", "missing_tts_audio"],
    },
  ],
  previewSegments: [
    {
      segmentId: "seg-1",
      startSeconds: 0,
      endSeconds: 4,
      sourceText: "Hello there",
      translatedText: "Bonjour",
    },
  ],
  selectedSegmentId: "seg-1",
};

describe("ReviewResultsContextRail", () => {
  it("surfaces finish-state summary and routes payment handoff", async () => {
    const user = userEvent.setup();
    const onOpenPayment = vi.fn();

    renderWithProviders(
      <ReviewResultsContextRail
        draft={draft}
        previewReady
        paymentReady
        previewWatermarked
        amountDueLabel="$0.18"
        exportReady={false}
        fullResultUnlocked={false}
        onOpenPayment={onOpenPayment}
        selectedSegmentTtsReady
      />,
    );

    expect(screen.getByText(/selected review range/i)).toBeInTheDocument();
    expect(screen.getByText(/generated audio/i)).toBeInTheDocument();
    expect(screen.getByText("$0.18")).toBeInTheDocument();
    expect(screen.getByText(/watermarked sample/i)).toBeInTheDocument();
    expect(screen.getByText(/locked until payment/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /open payment and unlock/i }));
    expect(onOpenPayment).toHaveBeenCalledTimes(1);
  });

  it("shows rebuild lineage when a checkpoint recently drove the current pass", () => {
    renderWithProviders(
      <ReviewResultsContextRail
        draft={draft}
        previewReady
        paymentReady={false}
        previewWatermarked
        amountDueLabel="$0.18"
        exportReady={false}
        fullResultUnlocked={false}
        onOpenPayment={() => {}}
        selectedSegmentTtsReady={false}
        latestCheckpointTrail={{
          label: "Translation review",
          status: "reflected",
        }}
      />,
    );

    expect(screen.getByText(/latest applied checkpoint/i)).toBeInTheDocument();
    expect(screen.getByText(/translation review/i)).toBeInTheDocument();
  });
});
