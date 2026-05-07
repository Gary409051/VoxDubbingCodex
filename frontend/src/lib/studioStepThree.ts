import type { SegmentView } from "../types";

export type StepThreeTranslationRow = {
  segmentId: string;
  speakerId: string | null;
  startSeconds: number;
  endSeconds: number;
  sourceText: string;
  displayText: string;
  reviewStatus: SegmentView["review_status"];
};

export type StepThreeDraft = {
  rows: StepThreeTranslationRow[];
  selectedSegmentId: string | null;
  editorText: string;
  isDirty: boolean;
};

export function buildStepThreeDraft(segments: SegmentView[]): StepThreeDraft {
  const rows = segments.map((segment) => ({
    segmentId: segment.segment_id,
    speakerId: segment.speaker_id,
    startSeconds: segment.start_seconds,
    endSeconds: segment.end_seconds,
    sourceText: segment.source_text ?? segment.source_text_raw ?? "",
    displayText: segment.translated_text ?? "",
    reviewStatus: segment.review_status,
  }));

  return {
    rows,
    selectedSegmentId: rows[0]?.segmentId ?? null,
    editorText: rows[0]?.displayText ?? "",
    isDirty: false,
  };
}

export function selectTranslationSegment(draft: StepThreeDraft, segmentId: string): StepThreeDraft {
  const row = draft.rows.find((item) => item.segmentId === segmentId);
  if (!row) return draft;

  return {
    ...draft,
    selectedSegmentId: segmentId,
    editorText: row.displayText,
    isDirty: false,
  };
}
