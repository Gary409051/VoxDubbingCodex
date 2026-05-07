import type { SegmentView } from "../types";

export type StepTwoTranscriptRow = {
  segmentId: string;
  speakerId: string | null;
  startSeconds: number;
  endSeconds: number;
  displayText: string;
  reviewStatus: SegmentView["review_status"];
};

export type StepTwoDraft = {
  rows: StepTwoTranscriptRow[];
  selectedSegmentId: string | null;
  editorText: string;
  isDirty: boolean;
};

export function buildStepTwoDraft(segments: SegmentView[]): StepTwoDraft {
  const rows = segments.map((segment) => ({
    segmentId: segment.segment_id,
    speakerId: segment.speaker_id,
    startSeconds: segment.start_seconds,
    endSeconds: segment.end_seconds,
    displayText: segment.source_text ?? segment.source_text_raw ?? "",
    reviewStatus: segment.review_status,
  }));

  return {
    rows,
    selectedSegmentId: rows[0]?.segmentId ?? null,
    editorText: rows[0]?.displayText ?? "",
    isDirty: false,
  };
}

export function selectTranscriptSegment(draft: StepTwoDraft, segmentId: string): StepTwoDraft {
  const row = draft.rows.find((item) => item.segmentId === segmentId);
  if (!row) return draft;

  return {
    ...draft,
    selectedSegmentId: segmentId,
    editorText: row.displayText,
    isDirty: false,
  };
}
