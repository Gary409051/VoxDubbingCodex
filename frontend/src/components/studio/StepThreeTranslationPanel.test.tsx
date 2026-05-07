import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StepThreeTranslationPanel } from "./StepThreeTranslationPanel";

describe("StepThreeTranslationPanel", () => {
  it("switches the selected translation row when a reading entry is clicked", async () => {
    const user = userEvent.setup();
    const onSelectSegment = vi.fn();

    renderWithProviders(
      <StepThreeTranslationPanel
        rows={[
          {
            segmentId: "seg-1",
            speakerId: "spk-1",
            startSeconds: 0,
            endSeconds: 4,
            sourceText: "Hello there",
            displayText: "Bonjour",
            reviewStatus: "unreviewed",
          },
          {
            segmentId: "seg-2",
            speakerId: "spk-2",
            startSeconds: 4,
            endSeconds: 8,
            sourceText: "How are you",
            displayText: "Comment ca va",
            reviewStatus: "approved",
          },
        ]}
        selectedSegmentId="seg-1"
        editorText="Bonjour"
        onSelectSegment={onSelectSegment}
        onEditorTextChange={() => {}}
      />,
    );

    await user.click(screen.getByRole("button", { name: /comment ca va/i }));

    expect(onSelectSegment).toHaveBeenCalledWith("seg-2");
    expect(screen.getByRole("textbox", { name: /translation text/i })).toBeInTheDocument();
  });
});
