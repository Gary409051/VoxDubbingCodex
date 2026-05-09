import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import type { StepFourExpressionRow } from "../../lib/studioStepFour";
import type { StepFourSpeakerOption } from "./StepFourVoicePanel";
import { StepFourContextRail } from "./StepFourContextRail";

const speakers: StepFourSpeakerOption[] = [
  {
    speakerId: "spk-1",
    label: "Speaker 1",
    color: "#ff6b6b",
    segmentCount: 2,
    totalDurationLabel: "00:08",
    currentVoiceId: "voice-override",
    currentVoiceSource: "Saved voice",
    currentVoiceRetention: "Saved reusable voice",
    currentVoiceNote: null,
    recommendedVoiceId: "voice-recommended",
    recommendedVoiceSource: "Catalog voice",
    recommendationSource: "Auto-cast from speaker profile",
    recommendationReason: "Closest catalog match",
    isUsingRecommended: false,
  },
];

const rows: StepFourExpressionRow[] = [
  {
    segmentId: "seg-1",
    speakerId: "spk-1",
    startSeconds: 0,
    endSeconds: 2.4,
    sourceText: "Hello there",
    translatedText: "Bonjour",
    recommendedEmotion: "warm",
    recommendedTone: "steady",
    reviewStatus: "needs_work",
    ttsAudioUri: "/tts/seg-1.wav",
  },
  {
    segmentId: "seg-2",
    speakerId: "spk-1",
    startSeconds: 2.4,
    endSeconds: 4.2,
    sourceText: "We need to tighten this.",
    translatedText: "Il faut resserrer ceci.",
    recommendedEmotion: "urgent",
    recommendedTone: "precise",
    reviewStatus: "unreviewed",
    ttsAudioUri: null,
  },
  {
    segmentId: "seg-3",
    speakerId: "spk-1",
    startSeconds: 4.2,
    endSeconds: 6.1,
    sourceText: "Ready to continue.",
    translatedText: "Pret a continuer.",
    recommendedEmotion: "bright",
    recommendedTone: "steady",
    reviewStatus: "approved",
    ttsAudioUri: null,
  },
];

describe("StepFourContextRail", () => {
  it("shows assignment, queue, and selected line summaries instead of duplicating the full editor", () => {
    renderWithProviders(
      <StepFourContextRail
        speakers={speakers}
        selectedSpeakerId="spk-1"
        rows={rows}
        selectedSegmentId="seg-1"
        ttsReady
      />,
    );

    expect(screen.getByText(/voice assignment summary/i)).toBeInTheDocument();
    expect(screen.getByText(/override active/i)).toBeInTheDocument();
    expect(screen.getByText(/expression queue/i)).toBeInTheDocument();
    expect(screen.getAllByText(/needs work/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/current line status/i)).toBeInTheDocument();
    expect(screen.getByText(/generated preview ready/i)).toBeInTheDocument();
  });
});
