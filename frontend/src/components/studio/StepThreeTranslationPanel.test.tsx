import { useState } from "react";

import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StepThreeTranslationPanel } from "./StepThreeTranslationPanel";

const rows = [
  {
    segmentId: "seg-1",
    speakerId: "spk-1",
    startSeconds: 0,
    endSeconds: 4,
    sourceText: "Hello there",
    displayText: "Bonjour",
    reviewStatus: "unreviewed" as const,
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
];

function Harness() {
  const [selectedSegmentId, setSelectedSegmentId] = useState(rows[0].segmentId);
  const [editorText, setEditorText] = useState(rows[0].displayText);

  return (
    <StepThreeTranslationPanel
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

describe("StepThreeTranslationPanel", () => {
  it("switches the selected translation row when a reading entry is clicked", async () => {
    const user = userEvent.setup();

    renderWithProviders(<Harness />);

    expect(screen.getByRole("heading", { name: /reading pass/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /current line edit/i })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: /current translation line/i })).toHaveTextContent("Bonjour");

    await user.click(screen.getByRole("button", { name: /comment ca va/i }));

    expect(screen.getByRole("group", { name: /current translation line/i })).toHaveTextContent("Comment ca va");
    expect(screen.getByRole("textbox", { name: /translation text/i })).toBeInTheDocument();
  });
});
