import { describe, expect, it } from "vitest";

import {
  addSpeakerDraft,
  buildStepOneDraft,
  mergeSpeakerBackward,
  mergeSpeakerForward,
  moveSegmentBoundary,
  reassignSegmentSpeaker,
  removeSpeakerAndReassignSegments,
} from "./studioStepOne";
import type { DiarizationPreview } from "../types";

const preview: DiarizationPreview = {
  job_id: "job-1",
  origin: "pipeline",
  source_audio_uri: "/audio.wav",
  duration_seconds: 30,
  waveform: {
    bucket_count: 4,
    duration_seconds: 30,
    points: [0.2, 0.5, 0.4, 0.3],
  },
  speakers: [
    {
      speaker_id: "spk-1",
      label: "Speaker 1",
      color: "#ff6b6b",
      segment_count: 1,
      total_duration_seconds: 8,
      metadata: {},
    },
    {
      speaker_id: "spk-2",
      label: "Speaker 2",
      color: "#4dabf7",
      segment_count: 1,
      total_duration_seconds: 7,
      metadata: {},
    },
  ],
  segments: [
    {
      segment_id: "seg-1",
      speaker_id: "spk-1",
      speaker_label: "Speaker 1",
      start_seconds: 0,
      end_seconds: 8,
      duration_seconds: 8,
      overlap: false,
      color: "#ff6b6b",
      metadata: {},
    },
    {
      segment_id: "seg-2",
      speaker_id: "spk-2",
      speaker_label: "Speaker 2",
      start_seconds: 8,
      end_seconds: 15,
      duration_seconds: 7,
      overlap: false,
      color: "#4dabf7",
      metadata: {},
    },
  ],
  review: {
    expected_speaker_count: 2,
    user_confirmed: false,
    speaker_hints: [],
    boundary_hints: [],
    optional_tags: {},
    notes: "",
  },
  summary: {
    speaker_count: 2,
    segment_count: 2,
    overlap_segment_count: 0,
  },
};

describe("studioStepOne helpers", () => {
  it("builds a draft from the diarization preview", () => {
    const draft = buildStepOneDraft(preview);

    expect(draft.speakers).toHaveLength(2);
    expect(draft.segments[1].start_seconds).toBe(8);
  });

  it("moves a segment boundary and keeps durations coherent", () => {
    const draft = buildStepOneDraft(preview);
    const next = moveSegmentBoundary(draft, "seg-1", "end", 9.5);

    expect(next.segments[0].end_seconds).toBe(9.5);
    expect(next.segments[1].start_seconds).toBe(9.5);
    expect(next.segments[0].duration_seconds).toBe(9.5);
    expect(next.segments[1].duration_seconds).toBe(5.5);
  });

  it("allows dragging the outer segment edges against clip bounds", () => {
    const draft = buildStepOneDraft(preview);
    const movedStart = moveSegmentBoundary(draft, "seg-1", "start", 1.25);
    const movedEnd = moveSegmentBoundary(draft, "seg-2", "end", 18.5);

    expect(movedStart.segments[0].start_seconds).toBe(1.25);
    expect(movedStart.segments[0].duration_seconds).toBe(6.75);
    expect(movedEnd.segments[1].end_seconds).toBe(18.5);
    expect(movedEnd.segments[1].duration_seconds).toBe(10.5);
  });

  it("merges a speaker forward and reassigns downstream segments", () => {
    const draft = buildStepOneDraft(preview);
    const next = mergeSpeakerForward(draft, "spk-1");

    expect(next.speakers).toHaveLength(1);
    expect(next.segments.every((segment) => segment.speaker_id === "spk-2")).toBe(true);
  });

  it("merges a speaker backward and reassigns its segments to the previous speaker", () => {
    const draft = buildStepOneDraft(preview);
    const next = mergeSpeakerBackward(draft, "spk-2");

    expect(next.speakers).toHaveLength(1);
    expect(next.speakers[0].speaker_id).toBe("spk-1");
    expect(next.segments.every((segment) => segment.speaker_id === "spk-1")).toBe(true);
  });

  it("removes a speaker and reassigns segments to the previous speaker when available", () => {
    const draft = buildStepOneDraft(preview);
    const next = removeSpeakerAndReassignSegments(draft, "spk-2");

    expect(next.speakers.map((speaker) => speaker.speaker_id)).toEqual(["spk-1"]);
    expect(next.segments[1].speaker_id).toBe("spk-1");
  });

  it("adds a new speaker draft and updates the expected speaker count", () => {
    const draft = buildStepOneDraft(preview);
    const next = addSpeakerDraft(draft, {
      speaker_id: "spk-3",
      label: "Speaker 3",
      color: "#94d82d",
      segment_count: 0,
      total_duration_seconds: 0,
      metadata: {},
    });

    expect(next.speakers.map((speaker) => speaker.speaker_id)).toEqual(["spk-1", "spk-2", "spk-3"]);
    expect(next.expectedSpeakerCount).toBe(3);
    expect(next.isDirty).toBe(true);
  });

  it("reassigns a selected segment to a different speaker and refreshes speaker stats", () => {
    const draft = buildStepOneDraft(preview);
    const next = reassignSegmentSpeaker(draft, "seg-2", "spk-1");

    expect(next.segments[1].speaker_id).toBe("spk-1");
    expect(next.segments[1].speaker_label).toBe("Speaker 1");
    expect(next.speakers.find((speaker) => speaker.speaker_id === "spk-1")?.segment_count).toBe(2);
    expect(next.speakers.find((speaker) => speaker.speaker_id === "spk-2")?.segment_count).toBe(0);
    expect(next.isDirty).toBe(true);
  });
});
