import type { SegmentView } from "../types";

export type ReviewResultsFlaggedSegment = {
  segmentId: string;
  speakerId: string | null;
  startSeconds: number;
  endSeconds: number;
  sourceText: string;
  translatedText: string;
  reviewStatus: SegmentView["review_status"];
  ttsAudioUri: string | null;
  reasons: Array<"needs_work" | "missing_tts_audio">;
};

export type ReviewResultsPreviewSegment = {
  segmentId: string;
  startSeconds: number;
  endSeconds: number;
  sourceText: string;
  translatedText: string;
};

export type ReviewResultsDraft = {
  flaggedSegments: ReviewResultsFlaggedSegment[];
  previewSegments: ReviewResultsPreviewSegment[];
  selectedSegmentId: string | null;
};

export function buildReviewResultsDraft(segments: SegmentView[]): ReviewResultsDraft {
  const flaggedSegments = segments.flatMap<ReviewResultsFlaggedSegment>((segment) => {
    const reasons: ReviewResultsFlaggedSegment["reasons"] = [];
    if (segment.review_status === "needs_work") {
      reasons.push("needs_work");
    }
    if (!segment.tts_audio_uri) {
      reasons.push("missing_tts_audio");
    }
    if (reasons.length === 0) {
      return [];
    }

    return [
      {
        segmentId: segment.segment_id,
        speakerId: segment.speaker_id,
        startSeconds: segment.start_seconds,
        endSeconds: segment.end_seconds,
        sourceText: segment.source_text ?? segment.source_text_raw ?? "",
        translatedText: segment.translated_text ?? "",
        reviewStatus: segment.review_status,
        ttsAudioUri: segment.tts_audio_uri,
        reasons,
      },
    ];
  });

  const previewSegments = segments.map((segment) => ({
    segmentId: segment.segment_id,
    startSeconds: segment.start_seconds,
    endSeconds: segment.end_seconds,
    sourceText: segment.source_text ?? segment.source_text_raw ?? "",
    translatedText: segment.translated_text ?? "",
  }));

  return {
    flaggedSegments,
    previewSegments,
    selectedSegmentId: flaggedSegments[0]?.segmentId ?? previewSegments[0]?.segmentId ?? null,
  };
}
