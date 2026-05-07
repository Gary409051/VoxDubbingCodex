import { fireEvent } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StudioMediaDeck } from "./StudioMediaDeck";

const translationMap: Record<string, string> = {
  studioMediaAriaLabel: "Studio media",
  studioOriginalAudio: "Original audio",
  studioGeneratedAudio: "Generated audio",
  studioExclusivePlaybackNote: "Playing one source pauses the other",
  studioOriginalAudioPending: "Original audio is still being prepared.",
  studioGeneratedAudioPending: "Generated audio will appear here after this step is ready.",
};

describe("StudioMediaDeck", () => {
  beforeEach(() => {
    Object.defineProperty(HTMLMediaElement.prototype, "pause", {
      configurable: true,
      value: vi.fn(),
    });
  });

  it("pauses the opposite player when switching between original and generated audio", () => {
    const { container } = renderWithProviders(
      <StudioMediaDeck
        showTtsPlayer
        t={(key) => translationMap[key] ?? String(key)}
        originalAudioUri="/audio/source.wav"
        generatedAudioUri="/audio/generated.wav"
      />,
    );

    const originalAudio = container.querySelector('audio[aria-label="Original audio"]');
    const generatedAudio = container.querySelector('audio[aria-label="Generated audio"]');
    expect(originalAudio).not.toBeNull();
    expect(generatedAudio).not.toBeNull();
    const pauseSpy = vi.spyOn(HTMLMediaElement.prototype, "pause");

    fireEvent.play(originalAudio!);
    expect(pauseSpy).toHaveBeenCalledTimes(1);

    fireEvent.play(generatedAudio!);
    expect(pauseSpy).toHaveBeenCalledTimes(2);
  });
});
