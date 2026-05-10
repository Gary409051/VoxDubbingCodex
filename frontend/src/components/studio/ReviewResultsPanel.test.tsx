import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import type { ReviewResultsDraft } from "../../lib/studioReviewResults";
import { ReviewResultsPanel } from "./ReviewResultsPanel";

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
      ttsAudioUri: "/tts/seg-2.wav",
      reasons: ["needs_work"],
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
    {
      segmentId: "seg-2",
      startSeconds: 4,
      endSeconds: 8,
      sourceText: "How are you",
      translatedText: "Comment ca va",
    },
  ],
  selectedSegmentId: "seg-2",
};

describe("ReviewResultsPanel", () => {
  it("surfaces flagged segments and routes inspect/refine actions", async () => {
    const user = userEvent.setup();
    const onSelectSegment = vi.fn();
    const onRefineSegment = vi.fn();

    renderWithProviders(
      <ReviewResultsPanel
        draft={draft}
        previewReady
        previewUri="/preview.mp4"
        previewWatermarked
        paymentReady={false}
        onSelectSegment={onSelectSegment}
        onRefineSegment={onRefineSegment}
        onRefineFlaggedSegments={() => onRefineSegment("seg-2")}
        onJumpToStep={() => {}}
        onOpenPayment={() => {}}
      />,
    );

    expect(screen.getByText(/review the stitched preview suggestions/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /refine flagged segments/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /inspect seg-2/i }));
    expect(onSelectSegment).toHaveBeenCalledWith("seg-2");

    await user.click(screen.getByRole("button", { name: /refine flagged segments/i }));
    expect(onRefineSegment).toHaveBeenCalledWith("seg-2");

    await user.click(screen.getByRole("button", { name: /refine seg-2/i }));
    expect(onRefineSegment).toHaveBeenLastCalledWith("seg-2");
  });

  it("explains which rebuilt pass the flagged list belongs to when a checkpoint was recently reflected", () => {
    renderWithProviders(
      <ReviewResultsPanel
        draft={draft}
        previewReady
        previewUri="/preview.mp4"
        previewWatermarked
        paymentReady={false}
        flaggedCheckpointTrail={{
          label: "Translation review",
          status: "reflected",
        }}
        onSelectSegment={() => {}}
        onRefineSegment={() => {}}
        onRefineFlaggedSegments={() => {}}
        onJumpToStep={() => {}}
        onOpenPayment={() => {}}
      />,
    );

    expect(screen.getByText(/flags match the latest rebuilt pass/i)).toBeInTheDocument();
    expect(screen.getByText(/translation review/i)).toBeInTheDocument();
  });
});
