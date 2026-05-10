import type { DiarizationPreview } from "../types";

export type StepOneSpeakerDraft = DiarizationPreview["speakers"][number];
export type StepOneSegmentDraft = DiarizationPreview["segments"][number];

export type StepOneDraft = {
  speakers: StepOneSpeakerDraft[];
  segments: StepOneSegmentDraft[];
  durationSeconds: number;
  expectedSpeakerCount: number | null;
  notes: string;
  isDirty: boolean;
};

function cloneSpeaker(speaker: StepOneSpeakerDraft): StepOneSpeakerDraft {
  return {
    ...speaker,
    metadata: { ...speaker.metadata },
  };
}

function cloneSegment(segment: StepOneSegmentDraft): StepOneSegmentDraft {
  return {
    ...segment,
    metadata: { ...segment.metadata },
  };
}

function withSpeakerStats(
  speakers: StepOneSpeakerDraft[],
  segments: StepOneSegmentDraft[],
): StepOneSpeakerDraft[] {
  return speakers.map((speaker) => {
    const ownedSegments = segments.filter((segment) => segment.speaker_id === speaker.speaker_id);
    return {
      ...speaker,
      segment_count: ownedSegments.length,
      total_duration_seconds: ownedSegments.reduce(
        (total, segment) => total + Math.max(0, segment.end_seconds - segment.start_seconds),
        0,
      ),
    };
  });
}

function retimeSegment(segment: StepOneSegmentDraft): StepOneSegmentDraft {
  return {
    ...segment,
    duration_seconds: Math.max(0, segment.end_seconds - segment.start_seconds),
  };
}

export function buildStepOneDraft(preview: DiarizationPreview): StepOneDraft {
  const segments = preview.segments.map((segment) => retimeSegment(cloneSegment(segment)));
  const speakers = withSpeakerStats(preview.speakers.map(cloneSpeaker), segments);

  return {
    speakers,
    segments,
    durationSeconds: preview.duration_seconds,
    expectedSpeakerCount: preview.review.expected_speaker_count,
    notes: preview.review.notes,
    isDirty: false,
  };
}

export function moveSegmentBoundary(
  draft: StepOneDraft,
  segmentId: string,
  edge: "start" | "end",
  nextValue: number,
): StepOneDraft {
  const segments = draft.segments.map(cloneSegment);
  const index = segments.findIndex((segment) => segment.segment_id === segmentId);
  if (index === -1) return draft;

  const current = segments[index];
  const previous = index > 0 ? segments[index - 1] : null;
  const following = index < segments.length - 1 ? segments[index + 1] : null;

  if (edge === "end") {
    const maxEnd = following ? following.end_seconds : draft.durationSeconds;
    const clamped = Math.min(Math.max(current.start_seconds, nextValue), maxEnd);
    current.end_seconds = clamped;
    segments[index] = retimeSegment(current);
    if (following) {
      following.start_seconds = clamped;
      segments[index + 1] = retimeSegment(following);
    }
  } else {
    const minStart = previous ? previous.start_seconds : 0;
    const clamped = Math.max(Math.min(current.end_seconds, nextValue), minStart);
    current.start_seconds = clamped;
    segments[index] = retimeSegment(current);
    if (previous) {
      previous.end_seconds = clamped;
      segments[index - 1] = retimeSegment(previous);
    }
  }

  return {
    ...draft,
    segments,
    speakers: withSpeakerStats(draft.speakers.map(cloneSpeaker), segments),
    isDirty: true,
  };
}

export function mergeSpeakerForward(draft: StepOneDraft, speakerId: string): StepOneDraft {
  const speakerIndex = draft.speakers.findIndex((speaker) => speaker.speaker_id === speakerId);
  if (speakerIndex === -1 || speakerIndex === draft.speakers.length - 1) return draft;

  const targetSpeaker = draft.speakers[speakerIndex + 1];
  const speakers = draft.speakers
    .filter((speaker) => speaker.speaker_id !== speakerId)
    .map(cloneSpeaker);
  const segments = draft.segments.map((segment) => {
    if (segment.speaker_id !== speakerId) {
      return cloneSegment(segment);
    }
    return retimeSegment({
      ...segment,
      speaker_id: targetSpeaker.speaker_id,
      speaker_label: targetSpeaker.label,
      color: targetSpeaker.color,
      metadata: { ...segment.metadata },
    });
  });

  return {
    ...draft,
    speakers: withSpeakerStats(speakers, segments),
    segments,
    expectedSpeakerCount: draft.expectedSpeakerCount === null ? null : Math.max(1, draft.expectedSpeakerCount - 1),
    isDirty: true,
  };
}

export function mergeSpeakerBackward(draft: StepOneDraft, speakerId: string): StepOneDraft {
  const speakerIndex = draft.speakers.findIndex((speaker) => speaker.speaker_id === speakerId);
  if (speakerIndex <= 0) return draft;

  const targetSpeaker = draft.speakers[speakerIndex - 1];
  const speakers = draft.speakers
    .filter((speaker) => speaker.speaker_id !== speakerId)
    .map(cloneSpeaker);
  const segments = draft.segments.map((segment) => {
    if (segment.speaker_id !== speakerId) {
      return cloneSegment(segment);
    }
    return retimeSegment({
      ...segment,
      speaker_id: targetSpeaker.speaker_id,
      speaker_label: targetSpeaker.label,
      color: targetSpeaker.color,
      metadata: { ...segment.metadata },
    });
  });

  return {
    ...draft,
    speakers: withSpeakerStats(speakers, segments),
    segments,
    expectedSpeakerCount: draft.expectedSpeakerCount === null ? null : Math.max(1, draft.expectedSpeakerCount - 1),
    isDirty: true,
  };
}

export function removeSpeakerAndReassignSegments(draft: StepOneDraft, speakerId: string): StepOneDraft {
  const speakerIndex = draft.speakers.findIndex((speaker) => speaker.speaker_id === speakerId);
  if (speakerIndex === -1 || draft.speakers.length === 1) return draft;

  const fallbackSpeaker =
    draft.speakers[speakerIndex - 1] ?? draft.speakers[speakerIndex + 1] ?? null;
  if (!fallbackSpeaker) return draft;

  const speakers = draft.speakers
    .filter((speaker) => speaker.speaker_id !== speakerId)
    .map(cloneSpeaker);
  const segments = draft.segments.map((segment) => {
    if (segment.speaker_id !== speakerId) {
      return cloneSegment(segment);
    }
    return retimeSegment({
      ...segment,
      speaker_id: fallbackSpeaker.speaker_id,
      speaker_label: fallbackSpeaker.label,
      color: fallbackSpeaker.color,
      metadata: { ...segment.metadata },
    });
  });

  return {
    ...draft,
    speakers: withSpeakerStats(speakers, segments),
    segments,
    expectedSpeakerCount: draft.expectedSpeakerCount === null ? null : Math.max(1, draft.expectedSpeakerCount - 1),
    isDirty: true,
  };
}

export function reassignSegmentSpeaker(
  draft: StepOneDraft,
  segmentId: string,
  speakerId: string,
): StepOneDraft {
  const speaker = draft.speakers.find((item) => item.speaker_id === speakerId);
  if (!speaker) return draft;

  let changed = false;
  const segments = draft.segments.map((segment) => {
    if (segment.segment_id !== segmentId) {
      return cloneSegment(segment);
    }
    changed = changed || segment.speaker_id !== speakerId;
    return retimeSegment({
      ...segment,
      speaker_id: speaker.speaker_id,
      speaker_label: speaker.label,
      color: speaker.color,
      metadata: { ...segment.metadata },
    });
  });

  if (!changed) return draft;

  return {
    ...draft,
    speakers: withSpeakerStats(draft.speakers.map(cloneSpeaker), segments),
    segments,
    isDirty: true,
  };
}

export function addSpeakerDraft(
  draft: StepOneDraft,
  speaker: StepOneSpeakerDraft,
): StepOneDraft {
  const speakers = withSpeakerStats([...draft.speakers.map(cloneSpeaker), cloneSpeaker(speaker)], draft.segments);
  return {
    ...draft,
    speakers,
    expectedSpeakerCount:
      draft.expectedSpeakerCount === null ? speakers.length : draft.expectedSpeakerCount + 1,
    isDirty: true,
  };
}
