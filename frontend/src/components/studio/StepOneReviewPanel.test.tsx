import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StepOneReviewPanel } from "./StepOneReviewPanel";

describe("StepOneReviewPanel", () => {
  it("shows diarization editing controls and supports speaker merge and reassignment", async () => {
    const user = userEvent.setup();
    const onMergeSpeakerPrevious = vi.fn();
    const onMergeSpeakerNext = vi.fn();
    const onReassignSegmentSpeaker = vi.fn();
    const onMoveSegmentBoundary = vi.fn();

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
        onMergeSpeakerPrevious={onMergeSpeakerPrevious}
        onMergeSpeakerNext={onMergeSpeakerNext}
        onReassignSegmentSpeaker={onReassignSegmentSpeaker}
        onMoveSegmentBoundary={onMoveSegmentBoundary}
      />,
    );

    await user.click(screen.getByRole("button", { name: /merge with previous speaker/i }));
    expect(onMergeSpeakerPrevious).toHaveBeenCalledWith("spk-1");

    await user.click(screen.getByRole("button", { name: /merge with next speaker/i }));
    expect(onMergeSpeakerNext).toHaveBeenCalledWith("spk-1");

    const startBoundaryCard = screen.getByText(/start boundary/i).closest(".step-one-boundary-card");
    expect(startBoundaryCard).not.toBeNull();
    await user.click(within(startBoundaryCard as HTMLElement).getByRole("button", { name: /later/i }));
    expect(onMoveSegmentBoundary).toHaveBeenCalledWith("seg-1", "start", "later");

    await user.click(screen.getByRole("button", { name: "Speaker 2" }));
    expect(onReassignSegmentSpeaker).toHaveBeenCalledWith("seg-1", "spk-2");

    expect(screen.getByText(/review speakers first, then tighten segment boundaries/i)).toBeInTheDocument();
    expect(screen.getByText(/these timing and speaker changes will refresh downstream transcript/i)).toBeInTheDocument();
  });
});
