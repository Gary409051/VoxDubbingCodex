import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StudioWaveform } from "./StudioWaveform";

describe("StudioWaveform", () => {
  it("shows the playback range and lets the user adjust it from the waveform controls", async () => {
    const user = userEvent.setup();
    const onRangeChange = vi.fn();

    renderWithProviders(
      <StudioWaveform
        title="Original audio"
        durationSeconds={30}
        points={[0.1, 0.5, 0.3, 0.6]}
        range={{ start: 4, end: 12 }}
        onRangeChange={onRangeChange}
        speakerLanes={[
          { id: "speaker-1", left: 0, width: 55, color: "#6c8dff", label: "Speaker 1" },
        ]}
        segmentLanes={[
          { id: "segment-1", left: 20, width: 25, color: "#4dd4aa", label: "Segment 1", selected: true },
        ]}
      />,
    );

    expect(screen.getByText(/4\.0s\s+to\s+12\.0s/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /segment 1/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /set range start/i }));
    expect(onRangeChange).toHaveBeenLastCalledWith({ start: 3, end: 12 });

    await user.click(screen.getByRole("button", { name: /set range end/i }));
    expect(onRangeChange).toHaveBeenLastCalledWith({ start: 4, end: 13 });

    await user.click(screen.getByRole("button", { name: /segment 1/i }));
    expect(onRangeChange).toHaveBeenLastCalledWith({ start: 6, end: 13.5 });
  });

  it("emits a segment boundary change from the selected lane", async () => {
    const user = userEvent.setup();
    const onBoundaryChange = vi.fn();

    renderWithProviders(
      <StudioWaveform
        title="Original audio"
        durationSeconds={30}
        points={[0.1, 0.5, 0.3, 0.6]}
        range={{ start: 6, end: 13.5 }}
        onRangeChange={vi.fn()}
        onBoundaryChange={onBoundaryChange}
        speakerLanes={[]}
        segmentLanes={[
          { id: "segment-1", left: 20, width: 25, color: "#4dd4aa", label: "Segment 1", selected: true },
        ]}
      />,
    );

    await user.click(screen.getByRole("button", { name: /move segment 1 start earlier/i }));
    expect(onBoundaryChange).toHaveBeenCalledWith("segment-1", "start", 5.5);

    await user.click(screen.getByRole("button", { name: /move segment 1 start later/i }));
    expect(onBoundaryChange).toHaveBeenCalledWith("segment-1", "start", 6.5);

    await user.click(screen.getByRole("button", { name: /move segment 1 end earlier/i }));
    expect(onBoundaryChange).toHaveBeenCalledWith("segment-1", "end", 13);

    await user.click(screen.getByRole("button", { name: /move segment 1 end later/i }));
    expect(onBoundaryChange).toHaveBeenCalledWith("segment-1", "end", 14);
  });
});
