import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StepOneReviewPanel } from "./StepOneReviewPanel";

describe("StepOneReviewPanel", () => {
  it("shows diarization editing controls and supports speaker merge", async () => {
    const user = userEvent.setup();
    const onMergeSpeaker = vi.fn();

    renderWithProviders(
      <StepOneReviewPanel
        selectedSpeakerId="spk-1"
        selectedSegmentId="seg-1"
        draft={{
          speakers: [
            {
              speaker_id: "spk-1",
              label: "Speaker 1",
              color: "#ff6b6b",
              segment_count: 1,
              total_duration_seconds: 8,
              metadata: {},
            },
            {
              speaker_id: "spk-2",
              label: "Speaker 2",
              color: "#4dabf7",
              segment_count: 1,
              total_duration_seconds: 7,
              metadata: {},
            },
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
          ],
          durationSeconds: 30,
          expectedSpeakerCount: 2,
          notes: "",
          isDirty: false,
        }}
        onMergeSpeaker={onMergeSpeaker}
      />,
    );

    await user.click(screen.getByRole("button", { name: /merge with next speaker/i }));
    expect(onMergeSpeaker).toHaveBeenCalledWith("spk-1");
    expect(screen.getByText(/review speakers first, then tighten segment boundaries/i)).toBeInTheDocument();
  });
});
