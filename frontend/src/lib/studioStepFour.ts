import type { SegmentView } from "../types";

export type StepFourExpressionRow = {
  segmentId: string;
  speakerId: string | null;
  startSeconds: number;
  endSeconds: number;
  sourceText: string;
  translatedText: string;
  recommendedEmotion: string;
  recommendedTone: string;
  reviewStatus: SegmentView["review_status"];
  ttsAudioUri: string | null;
};

export type StepFourDraft = {
  rows: StepFourExpressionRow[];
  selectedSegmentId: string | null;
  emotionHint: string;
  toneHint: string;
  isDirty: boolean;
};

export function buildStepFourDraft(segments: SegmentView[]): StepFourDraft {
  const rows = segments.map((segment) => ({
    segmentId: segment.segment_id,
    speakerId: segment.speaker_id,
    startSeconds: segment.start_seconds,
    endSeconds: segment.end_seconds,
    sourceText: segment.source_text ?? segment.source_text_raw ?? "",
    translatedText: segment.translated_text ?? "",
    recommendedEmotion: String(segment.expression_summary?.emotion_hint ?? "").trim(),
    recommendedTone: String(segment.expression_summary?.tone_hint ?? "").trim(),
    reviewStatus: segment.review_status,
    ttsAudioUri: segment.tts_audio_uri,
  }));

  return {
    rows,
    selectedSegmentId: rows[0]?.segmentId ?? null,
    emotionHint: rows[0]?.recommendedEmotion ?? "",
    toneHint: rows[0]?.recommendedTone ?? "",
    isDirty: false,
  };
}

export function selectStepFourSegment(draft: StepFourDraft, segmentId: string): StepFourDraft {
  const row = draft.rows.find((item) => item.segmentId === segmentId);
  if (!row) return draft;

  return {
    ...draft,
    selectedSegmentId: segmentId,
    emotionHint: row.recommendedEmotion,
    toneHint: row.recommendedTone,
    isDirty: false,
  };
}
