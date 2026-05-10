import { describe, expect, it } from "vitest";

import type { SegmentView } from "../types";
import { buildReviewResultsDraft } from "./studioReviewResults";

const segments: SegmentView[] = [
  {
    segment_id: "seg-1",
    speaker_id: "spk-1",
    start_seconds: 0,
    end_seconds: 4,
    status: "DONE",
    review_status: "approved",
    source_text: "Hello there",
    source_text_raw: "Hello there",
    expression_summary: null,
    translated_text: "Bonjour",
    tts_audio_uri: "/tts/seg-1.wav",
    alignment_summary: null,
  },
  {
    segment_id: "seg-2",
    speaker_id: "spk-1",
    start_seconds: 4,
    end_seconds: 8,
    status: "DONE",
    review_status: "needs_work",
    source_text: "How are you",
    source_text_raw: "How are you",
    expression_summary: null,
    translated_text: "Comment ca va",
    tts_audio_uri: "/tts/seg-2.wav",
    alignment_summary: null,
  },
  {
    segment_id: "seg-3",
    speaker_id: "spk-2",
    start_seconds: 8,
    end_seconds: 12,
    status: "DONE",
    review_status: "approved",
    source_text: "Nice to meet you",
    source_text_raw: "Nice to meet you",
    expression_summary: null,
    translated_text: "Ravi de vous rencontrer",
    tts_audio_uri: null,
    alignment_summary: null,
  },
  {
    segment_id: "seg-4",
    speaker_id: "spk-2",
    start_seconds: 12,
    end_seconds: 16,
    status: "DONE",
    review_status: "unreviewed",
    source_text: "Goodbye",
    source_text_raw: "Goodbye",
    expression_summary: null,
    translated_text: "Au revoir",
    tts_audio_uri: "/tts/seg-4.wav",
    alignment_summary: null,
  },
];

describe("buildReviewResultsDraft", () => {
  it("collects user and system flagged segments and suggests stitched preview coverage", () => {
    const draft = buildReviewResultsDraft(segments);

    expect(draft.flaggedSegments.map((segment) => segment.segmentId)).toEqual(["seg-2", "seg-3"]);
    expect(draft.flaggedSegments[0].reasons).toContain("needs_work");
    expect(draft.flaggedSegments[1].reasons).toContain("missing_tts_audio");
    expect(draft.previewSegments.map((segment) => segment.segmentId)).toEqual(["seg-1", "seg-2", "seg-3", "seg-4"]);
    expect(draft.selectedSegmentId).toBe("seg-1");
  });
});
