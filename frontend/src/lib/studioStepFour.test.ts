import { describe, expect, it } from "vitest";

import { buildStepFourDraft, selectStepFourSegment } from "./studioStepFour";
import type { SegmentView } from "../types";

const segments: SegmentView[] = [
  {
    segment_id: "seg-1",
    speaker_id: "spk-1",
    start_seconds: 0,
    end_seconds: 4,
    status: "DONE",
    review_status: "unreviewed",
    source_text: "Hello there",
    source_text_raw: "Hello there",
    expression_summary: { emotion_hint: "warm", tone_hint: "steady" },
    translated_text: "Bonjour",
    tts_audio_uri: "/tts/seg-1.wav",
    alignment_summary: null,
  },
  {
    segment_id: "seg-2",
    speaker_id: "spk-2",
    start_seconds: 4,
    end_seconds: 8,
    status: "DONE",
    review_status: "approved",
    source_text: "How are you",
    source_text_raw: "How are you",
    expression_summary: { emotion_hint: "bright", tone_hint: "light" },
    translated_text: "Comment ca va",
    tts_audio_uri: null,
    alignment_summary: null,
  },
];

describe("studioStepFour helpers", () => {
  it("builds expression rows from segment detail", () => {
    const draft = buildStepFourDraft(segments);

    expect(draft.rows).toHaveLength(2);
    expect(draft.rows[0].translatedText).toBe("Bonjour");
    expect(draft.rows[0].recommendedEmotion).toBe("warm");
    expect(draft.rows[0].ttsAudioUri).toBe("/tts/seg-1.wav");
  });

  it("selects the requested segment and exposes emotion and tone editor fields", () => {
    const draft = buildStepFourDraft(segments);
    const selected = selectStepFourSegment(draft, "seg-2");

    expect(selected.selectedSegmentId).toBe("seg-2");
    expect(selected.emotionHint).toBe("bright");
    expect(selected.toneHint).toBe("light");
  });
});
