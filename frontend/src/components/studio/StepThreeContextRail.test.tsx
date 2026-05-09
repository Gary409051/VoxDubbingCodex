import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StepThreeContextRail } from "./StepThreeContextRail";

const rows = [
  {
    segmentId: "seg-1",
    speakerId: "spk-1",
    startSeconds: 0,
    endSeconds: 4,
    sourceText: "Hello there",
    displayText: "Bonjour",
    reviewStatus: "needs_work" as const,
  },
  {
    segmentId: "seg-2",
    speakerId: "spk-2",
    startSeconds: 4,
    endSeconds: 8,
    sourceText: "How are you",
    displayText: "Comment ca va",
    reviewStatus: "approved" as const,
  },
  {
    segmentId: "seg-3",
    speakerId: "spk-1",
    startSeconds: 8,
    endSeconds: 10,
    sourceText: "Next checkpoint",
    displayText: "Prochaine etape",
    reviewStatus: "unreviewed" as const,
  },
];

describe("StepThreeContextRail", () => {
  it("shows translation queue and current line status summaries", () => {
    renderWithProviders(<StepThreeContextRail rows={rows} selectedSegmentId="seg-1" />);

    expect(screen.getByText(/translation pass/i)).toBeInTheDocument();
    expect(screen.getAllByText(/needs work/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/unreviewed/i)).toBeInTheDocument();
    expect(screen.getByText(/approved/i)).toBeInTheDocument();
    expect(screen.getByText(/current line status/i)).toBeInTheDocument();
    expect(screen.getByText(/source line/i)).toBeInTheDocument();
    expect(screen.getByText(/review status/i)).toBeInTheDocument();
  });
});
