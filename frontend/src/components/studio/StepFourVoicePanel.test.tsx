import { useState } from "react";

import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StepFourVoicePanel, type StepFourSavedVoiceOption, type StepFourSelectedSpeakerCard, type StepFourSpeakerOption } from "./StepFourVoicePanel";

const speakerOptions: StepFourSpeakerOption[] = [
  {
    speakerId: "spk-1",
    label: "Speaker 1",
    color: "#ff6b6b",
    segmentCount: 2,
    totalDurationLabel: "00:08",
    currentVoiceId: "voice-1",
    currentVoiceSource: "Catalog voice",
    currentVoiceRetention: "Catalog voice",
    currentVoiceNote: "Using the current recommended voice.",
    recommendedVoiceId: "voice-1",
    recommendedVoiceSource: "Catalog voice",
    recommendationSource: "Auto-cast from speaker profile",
    recommendationReason: "Closest catalog match",
    isUsingRecommended: true,
  },
];

const selectedSpeaker: StepFourSelectedSpeakerCard = {
  ...speakerOptions[0],
  uploadLabel: "Speaker 1 sample",
  uploadPreviewText: "Hello there",
  uploadFileName: null,
  isRecording: false,
  canResetRecommended: false,
  canSaveToAccount: true,
  selectedSavedVoiceId: "saved-1",
  sourceFilter: "all",
  languageFilter: "all",
  availableVoiceLanguages: ["fr"],
  filteredSavedVoices: [
    {
      savedVoiceId: "saved-1",
      label: "French lead",
      sourceLabel: "Uploaded sample",
      preferredLanguage: "fr",
      tags: ["warm"],
      previewText: "Bonjour",
      referenceAudioUri: null,
      isSelected: true,
      isBestMatch: true,
    } satisfies StepFourSavedVoiceOption,
  ],
};

describe("StepFourVoicePanel", () => {
  it("switches the selected segment row and shows expression inputs", async () => {
    const user = userEvent.setup();
    const rows = [
      {
        segmentId: "seg-1",
        speakerId: "spk-1",
        startSeconds: 0,
        endSeconds: 4,
        sourceText: "Hello there",
        translatedText: "Bonjour",
        recommendedEmotion: "warm",
        recommendedTone: "steady",
        reviewStatus: "unreviewed" as const,
        ttsAudioUri: "/tts/seg-1.wav",
      },
      {
        segmentId: "seg-2",
        speakerId: "spk-1",
        startSeconds: 4,
        endSeconds: 8,
        sourceText: "How are you",
        translatedText: "Comment ca va",
        recommendedEmotion: "bright",
        recommendedTone: "light",
        reviewStatus: "approved" as const,
        ttsAudioUri: null,
      },
    ];

    function Harness() {
      const [selectedSegmentId, setSelectedSegmentId] = useState(rows[0].segmentId);

      return (
        <StepFourVoicePanel
          speakers={speakerOptions}
          selectedSpeakerId="spk-1"
          selectedSpeaker={selectedSpeaker}
          onSelectSpeaker={() => {}}
          onUseSourceSpeaker={() => {}}
          onResetRecommendedVoice={() => {}}
          onSaveSpeakerVoice={() => {}}
          onSavedVoiceSelect={() => {}}
          onSavedVoiceSourceFilterChange={() => {}}
          onSavedVoiceLanguageFilterChange={() => {}}
          onApplySavedVoice={() => {}}
          onUploadLabelChange={() => {}}
          onUploadPreviewTextChange={() => {}}
          onUploadFileChange={() => {}}
          onUploadAndApplySample={() => {}}
          onStartRecording={() => {}}
          onStopRecording={() => {}}
          onClearRecording={() => {}}
          rows={rows}
          selectedSegmentId={selectedSegmentId}
          emotionHint="warm"
          toneHint="steady"
          onSelectSegment={setSelectedSegmentId}
          onEmotionHintChange={() => {}}
          onToneHintChange={() => {}}
        />
      );
    }

    renderWithProviders(<Harness />);

    expect(screen.getByRole("heading", { name: /voices and tts/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /voice assignment/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /saved voice library/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /sample source/i })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: /current expression line/i })).toHaveTextContent("Bonjour");
    await user.click(screen.getByRole("button", { name: /comment ca va/i }));

    expect(screen.getByRole("group", { name: /current expression line/i })).toHaveTextContent("Comment ca va");
    expect(screen.getByRole("textbox", { name: /emotion hint/i })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /tone hint/i })).toBeInTheDocument();
  });
});
