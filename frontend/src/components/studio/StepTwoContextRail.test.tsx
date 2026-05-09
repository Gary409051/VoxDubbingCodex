import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StepTwoContextRail } from "./StepTwoContextRail";

const rows = [
  {
    segmentId: "seg-1",
    speakerId: "spk-1",
    startSeconds: 0,
    endSeconds: 4,
    displayText: "Hello there",
    reviewStatus: "needs_work" as const,
  },
  {
    segmentId: "seg-2",
    speakerId: "spk-2",
    startSeconds: 4,
    endSeconds: 8,
    displayText: "How are you",
    reviewStatus: "approved" as const,
  },
  {
    segmentId: "seg-3",
    speakerId: "spk-1",
    startSeconds: 8,
    endSeconds: 10,
    displayText: "Next checkpoint",
    reviewStatus: "unreviewed" as const,
  },
];

describe("StepTwoContextRail", () => {
  it("shows transcript queue and current line status summaries", () => {
    renderWithProviders(<StepTwoContextRail rows={rows} selectedSegmentId="seg-1" />);

    expect(screen.getByText(/transcript pass/i)).toBeInTheDocument();
    expect(screen.getAllByText(/needs work/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/unreviewed/i)).toBeInTheDocument();
    expect(screen.getByText(/approved/i)).toBeInTheDocument();
    expect(screen.getByText(/current line status/i)).toBeInTheDocument();
    expect(screen.getByText(/selected line/i)).toBeInTheDocument();
    expect(screen.getAllByText(/speaker/i).length).toBeGreaterThan(0);
  });
});
