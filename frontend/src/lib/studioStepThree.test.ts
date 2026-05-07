import { describe, expect, it } from "vitest";

import { buildStepThreeDraft, selectTranslationSegment } from "./studioStepThree";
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
    expression_summary: null,
    translated_text: "Bonjour",
    tts_audio_uri: null,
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
    expression_summary: null,
    translated_text: "Comment ca va",
    tts_audio_uri: null,
    alignment_summary: null,
  },
];

describe("studioStepThree helpers", () => {
  it("builds translation reading rows from job detail segments", () => {
    const draft = buildStepThreeDraft(segments);

    expect(draft.rows).toHaveLength(2);
    expect(draft.rows[0].displayText).toBe("Bonjour");
    expect(draft.rows[0].sourceText).toBe("Hello there");
  });

  it("selects the requested translation segment and exposes editor fields", () => {
    const draft = buildStepThreeDraft(segments);
    const selected = selectTranslationSegment(draft, "seg-2");

    expect(selected.selectedSegmentId).toBe("seg-2");
    expect(selected.editorText).toBe("Comment ca va");
  });
});
