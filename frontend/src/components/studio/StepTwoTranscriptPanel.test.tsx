import { useState } from "react";

import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StepTwoTranscriptPanel } from "./StepTwoTranscriptPanel";

const rows = [
  {
    segmentId: "seg-1",
    speakerId: "spk-1",
    startSeconds: 0,
    endSeconds: 4,
    displayText: "Hello there",
    reviewStatus: "unreviewed" as const,
  },
  {
    segmentId: "seg-2",
    speakerId: "spk-2",
    startSeconds: 4,
    endSeconds: 8,
    displayText: "How are you",
    reviewStatus: "approved" as const,
  },
];

function Harness() {
  const [selectedSegmentId, setSelectedSegmentId] = useState(rows[0].segmentId);
  const [editorText, setEditorText] = useState(rows[0].displayText);

  return (
    <StepTwoTranscriptPanel
      rows={rows}
      selectedSegmentId={selectedSegmentId}
      editorText={editorText}
      onSelectSegment={(segmentId) => {
        const nextRow = rows.find((row) => row.segmentId === segmentId);
        setSelectedSegmentId(segmentId);
        setEditorText(nextRow?.displayText ?? "");
      }}
      onEditorTextChange={setEditorText}
    />
  );
}

describe("StepTwoTranscriptPanel", () => {
  it("switches the selected row when a reading entry is clicked and renders the transcript editor", async () => {
    const user = userEvent.setup();

    renderWithProviders(<Harness />);

    expect(screen.getByRole("heading", { name: /reading pass/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /current line edit/i })).toBeInTheDocument();
    const editor = screen.getByRole("textbox", { name: /transcript text/i });
    expect(editor).toHaveValue("Hello there");
    expect(screen.getByRole("group", { name: /current transcript line/i })).toHaveTextContent("Hello there");

    await user.click(screen.getByRole("button", { name: /how are you/i }));

    expect(screen.getByRole("textbox", { name: /transcript text/i })).toHaveValue("How are you");
    expect(screen.getByRole("group", { name: /current transcript line/i })).toHaveTextContent("How are you");
  });
});
