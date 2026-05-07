import type { StepOneDraft } from "../../lib/studioStepOne";

type Props = {
  draft: StepOneDraft;
  selectedSpeakerId: string | null;
  selectedSegmentId: string | null;
};

export function StepOneContextRail({ draft, selectedSpeakerId, selectedSegmentId }: Props) {
  const speaker = draft.speakers.find((item) => item.speaker_id === selectedSpeakerId) ?? null;
  const segment = draft.segments.find((item) => item.segment_id === selectedSegmentId) ?? null;

  return (
    <div className="panel stack compact">
      <p className="eyebrow">Step 1 context</p>
      {speaker ? (
        <div className="stack compact">
          <strong>{speaker.label}</strong>
          <span>{speaker.segment_count} segments</span>
          <span>{speaker.total_duration_seconds.toFixed(1)}s total</span>
        </div>
      ) : (
        <span>Select a speaker to inspect the current lane.</span>
      )}

      {segment ? (
        <div className="stack compact">
          <strong>{segment.speaker_label}</strong>
          <span>
            {segment.start_seconds.toFixed(1)}s - {segment.end_seconds.toFixed(1)}s
          </span>
          <span>{segment.overlap ? "Overlap detected" : "No overlap detected"}</span>
        </div>
      ) : (
        <span>Select a segment to inspect its range.</span>
      )}
    </div>
  );
}
