# Studio Control Redesign Phase 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the Studio Control shell into a real Step 1 checkpoint with an interactive original-audio waveform, diarization/segmentation lanes, draft editing, and approve-and-continue behavior.

**Architecture:** Keep Step 1 entirely in the frontend for this slice, using the existing diarization preview/review APIs as the persistence seam. Extract small studio components instead of growing `JobWorkspacePage.tsx`: a reusable media waveform layer, a dedicated Step 1 review panel, and a step-aware action/context system that later steps can reuse.

**Tech Stack:** React 18, TypeScript, React Router, Vitest, Testing Library, existing fetch client, existing global stylesheet

---

## Scope Split

This plan covers only the first real Studio Control checkpoint:

- interactive original-audio waveform/player shell
- playback range selection
- speaker and segment timeline lanes
- Step 1 draft editing for diarization/segmentation review
- adaptive right-rail details for Step 1
- contextual step actions and approve-and-continue wiring

Follow-on plans should handle:

1. Step 2 transcription review internals
2. Step 3 translation review internals
3. Step 4 voice + TTS controls with generated-audio player
4. Review Results controlled-preview experience
5. Segment Workbench repositioning and post-pass refinement flow

## File Structure

### New files in this plan

- `frontend/src/components/studio/StudioWaveform.tsx`
  - Shared waveform canvas/DOM renderer with range handles and overlay lanes
- `frontend/src/components/studio/StepOneReviewPanel.tsx`
  - Main Step 1 center-panel UI for speaker/segment review
- `frontend/src/components/studio/StepOneContextRail.tsx`
  - Step 1 adaptive right-rail content for selected speaker/segment details
- `frontend/src/lib/studioStepOne.ts`
  - Pure helpers for step-one draft editing, merge/delete/add logic, boundary updates, and selection
- `frontend/src/lib/studioStepOne.test.ts`
  - Unit tests for the pure editing helpers
- `frontend/src/components/studio/StudioWaveform.test.tsx`
  - Waveform and playback-range interaction coverage
- `frontend/src/components/studio/StepOneReviewPanel.test.tsx`
  - Step 1 editing and approval smoke coverage

### Existing files modified in this plan

- `frontend/src/components/studio/StudioWorkspaceShell.tsx`
  - Accept step-aware media/context/action props instead of fixed placeholders
- `frontend/src/components/studio/StudioMediaDeck.tsx`
  - Render the original-audio waveform/player and expose range state
- `frontend/src/components/studio/StudioContextRail.tsx`
  - Delegate to Step 1 context content when the current step is diarization
- `frontend/src/components/studio/StudioActionBar.tsx`
  - Support contextual labels, disabled states, and Step 1 approve action
- `frontend/src/lib/studioWorkflow.ts`
  - Add step metadata for action labels and processing banners
- `frontend/src/routes/JobWorkspacePage.tsx`
  - Wire Step 1 draft state, autosave, selection, and approve-and-continue flow into the workspace
- `frontend/src/routes/JobWorkspacePage.test.tsx`
  - Extend route coverage for Step 1 rendering and non-studio regression
- `frontend/src/i18n/translations.ts`
  - Add Step 1 copy, waveform labels, warnings, and action text
- `frontend/src/styles.css`
  - Add waveform, timeline lane, selection, and Step 1 layout styles

## Task 1: Build Pure Step 1 Draft Helpers

**Files:**
- Create: `frontend/src/lib/studioStepOne.ts`
- Create: `frontend/src/lib/studioStepOne.test.ts`

- [ ] **Step 1: Write failing unit tests for draft editing helpers**

Create `frontend/src/lib/studioStepOne.test.ts`:

```ts
import { describe, expect, it } from "vitest";

import {
  buildStepOneDraft,
  mergeSpeakerForward,
  moveSegmentBoundary,
  removeSpeakerAndReassignSegments,
} from "./studioStepOne";

const preview = {
  job_id: "job-1",
  origin: "pipeline",
  source_audio_uri: "/audio.wav",
  duration_seconds: 30,
  waveform: { bucket_count: 4, duration_seconds: 30, points: [0.2, 0.5, 0.4, 0.3] },
  speakers: [
    { speaker_id: "spk-1", label: "Speaker 1", color: "#ff6b6b", segment_count: 1, total_duration_seconds: 8, metadata: {} },
    { speaker_id: "spk-2", label: "Speaker 2", color: "#4dabf7", segment_count: 1, total_duration_seconds: 7, metadata: {} },
  ],
  segments: [
    { segment_id: "seg-1", speaker_id: "spk-1", speaker_label: "Speaker 1", start_seconds: 0, end_seconds: 8, duration_seconds: 8, overlap: false, color: "#ff6b6b", metadata: {} },
    { segment_id: "seg-2", speaker_id: "spk-2", speaker_label: "Speaker 2", start_seconds: 8, end_seconds: 15, duration_seconds: 7, overlap: false, color: "#4dabf7", metadata: {} },
  ],
  review: {
    expected_speaker_count: 2,
    user_confirmed: false,
    speaker_hints: [],
    boundary_hints: [],
    optional_tags: {},
    notes: "",
  },
  summary: { speaker_count: 2, segment_count: 2, overlap_segment_count: 0 },
} as const;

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
  });

  it("merges a speaker forward and reassigns downstream segments", () => {
    const draft = buildStepOneDraft(preview);
    const next = mergeSpeakerForward(draft, "spk-1");
    expect(next.speakers).toHaveLength(1);
    expect(next.segments.every((segment) => segment.speaker_id === "spk-2")).toBe(true);
  });

  it("removes a speaker and reassigns segments to the previous speaker when available", () => {
    const draft = buildStepOneDraft(preview);
    const next = removeSpeakerAndReassignSegments(draft, "spk-2");
    expect(next.speakers.map((speaker) => speaker.speaker_id)).toEqual(["spk-1"]);
    expect(next.segments[1].speaker_id).toBe("spk-1");
  });
});
```

- [ ] **Step 2: Run the helper test to verify the module is missing**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/lib/studioStepOne.test.ts
```

Expected: fail because `studioStepOne.ts` does not exist yet.

- [ ] **Step 3: Implement the pure helper module**

Create `frontend/src/lib/studioStepOne.ts` with focused draft types and pure mutations:

```ts
import type { DiarizationPreview } from "../types";

export type StepOneSpeakerDraft = DiarizationPreview["speakers"][number];
export type StepOneSegmentDraft = DiarizationPreview["segments"][number];

export type StepOneDraft = {
  speakers: StepOneSpeakerDraft[];
  segments: StepOneSegmentDraft[];
  expectedSpeakerCount: number | null;
  notes: string;
  isDirty: boolean;
};

export function buildStepOneDraft(preview: DiarizationPreview): StepOneDraft {
  return {
    speakers: preview.speakers.map((speaker) => ({ ...speaker, metadata: { ...speaker.metadata } })),
    segments: preview.segments.map((segment) => ({ ...segment, metadata: { ...segment.metadata } })),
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
  const segments = draft.segments.map((segment) => ({ ...segment, metadata: { ...segment.metadata } }));
  const index = segments.findIndex((segment) => segment.segment_id === segmentId);
  if (index === -1) return draft;

  const clamped = Math.max(0, nextValue);
  const current = segments[index];

  if (edge === "end" && segments[index + 1]) {
    current.end_seconds = clamped;
    current.duration_seconds = Math.max(0, current.end_seconds - current.start_seconds);
    segments[index + 1].start_seconds = clamped;
    segments[index + 1].duration_seconds = Math.max(0, segments[index + 1].end_seconds - segments[index + 1].start_seconds);
  } else if (edge === "start" && segments[index - 1]) {
    current.start_seconds = clamped;
    current.duration_seconds = Math.max(0, current.end_seconds - current.start_seconds);
    segments[index - 1].end_seconds = clamped;
    segments[index - 1].duration_seconds = Math.max(0, segments[index - 1].end_seconds - segments[index - 1].start_seconds);
  }

  return { ...draft, segments, isDirty: true };
}
```

Also implement `mergeSpeakerForward`, `removeSpeakerAndReassignSegments`, and `addSpeakerDraft` in the same file.

- [ ] **Step 4: Run the helper test to verify it passes**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/lib/studioStepOne.test.ts
```

Expected: pass with 4 tests.

- [ ] **Step 5: Commit the pure helper foundation**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add frontend/src/lib/studioStepOne.ts frontend/src/lib/studioStepOne.test.ts
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: add step one draft helpers"
```

## Task 2: Upgrade the Media Deck into an Interactive Original-Audio Waveform

**Files:**
- Create: `frontend/src/components/studio/StudioWaveform.tsx`
- Create: `frontend/src/components/studio/StudioWaveform.test.tsx`
- Modify: `frontend/src/components/studio/StudioMediaDeck.tsx`
- Modify: `frontend/src/styles.css`
- Modify: `frontend/src/i18n/translations.ts`

- [ ] **Step 1: Write a failing waveform interaction test**

Create `frontend/src/components/studio/StudioWaveform.test.tsx`:

```tsx
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StudioWaveform } from "./StudioWaveform";

describe("StudioWaveform", () => {
  it("lets the user set a playback range from the waveform lanes", async () => {
    const user = userEvent.setup();
    const onRangeChange = vi.fn();

    renderWithProviders(
      <StudioWaveform
        title="Original audio"
        durationSeconds={30}
        points={[0.1, 0.5, 0.3, 0.6]}
        range={{ start: 4, end: 12 }}
        onRangeChange={onRangeChange}
        speakerLanes={[]}
        segmentLanes={[]}
      />,
    );

    await user.click(screen.getByRole("button", { name: /set range start/i }));
    expect(onRangeChange).toHaveBeenCalled();
  });
});
```

- [ ] **Step 2: Run the waveform test to verify the component is missing**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/components/studio/StudioWaveform.test.tsx
```

Expected: fail because `StudioWaveform.tsx` does not exist yet.

- [ ] **Step 3: Implement the waveform component and wire it into the media deck**

Create `frontend/src/components/studio/StudioWaveform.tsx` with:

```tsx
type WaveformRange = { start: number; end: number };

type Props = {
  title: string;
  durationSeconds: number;
  points: number[];
  range: WaveformRange;
  onRangeChange: (next: WaveformRange) => void;
  speakerLanes: Array<{ id: string; left: number; width: number; color: string; label: string }>;
  segmentLanes: Array<{ id: string; left: number; width: number; color: string; label: string; selected: boolean }>;
};

export function StudioWaveform({
  title,
  durationSeconds,
  points,
  range,
  onRangeChange,
  speakerLanes,
  segmentLanes,
}: Props) {
  return (
    <section className="studio-waveform-card panel stack">
      <div className="studio-player-header">
        <strong>{title}</strong>
        <span className="muted">{range.start.toFixed(1)}s - {range.end.toFixed(1)}s</span>
      </div>
      <div className="studio-waveform-bars" aria-label={title}>
        {points.map((point, index) => (
          <span key={index} className="studio-wave-bar" style={{ height: `${Math.max(12, point * 100)}%` }} />
        ))}
      </div>
      <div className="studio-timeline-lane speaker-lane">
        {speakerLanes.map((lane) => (
          <span key={lane.id} className="studio-range-chip speaker" style={{ left: `${lane.left}%`, width: `${lane.width}%`, background: lane.color }}>
            {lane.label}
          </span>
        ))}
      </div>
      <div className="studio-timeline-lane segment-lane">
        {segmentLanes.map((lane) => (
          <button
            key={lane.id}
            type="button"
            className={`studio-range-chip segment ${lane.selected ? "selected" : ""}`}
            style={{ left: `${lane.left}%`, width: `${lane.width}%`, background: lane.color }}
            onClick={() => onRangeChange({ start: range.start, end: range.end })}
          >
            {lane.label}
          </button>
        ))}
      </div>
      <div className="button-row wrap">
        <button type="button" className="button secondary" onClick={() => onRangeChange({ ...range, start: Math.max(0, range.start - 1) })}>
          Set range start
        </button>
        <button type="button" className="button secondary" onClick={() => onRangeChange({ ...range, end: Math.min(durationSeconds, range.end + 1) })}>
          Set range end
        </button>
      </div>
    </section>
  );
}
```

Update `StudioMediaDeck.tsx` so it accepts waveform data/selection props from the shell instead of rendering placeholders.

- [ ] **Step 4: Run the waveform test and the existing shell tests**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/components/studio/StudioWaveform.test.tsx src/routes/JobWorkspacePage.test.tsx
```

Expected: both pass.

- [ ] **Step 5: Commit the waveform foundation**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add frontend/src/components/studio/StudioWaveform.tsx frontend/src/components/studio/StudioWaveform.test.tsx frontend/src/components/studio/StudioMediaDeck.tsx frontend/src/styles.css frontend/src/i18n/translations.ts
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: add studio waveform media deck"
```

## Task 3: Build the Step 1 Review Panel and Adaptive Context Rail

**Files:**
- Create: `frontend/src/components/studio/StepOneReviewPanel.tsx`
- Create: `frontend/src/components/studio/StepOneContextRail.tsx`
- Create: `frontend/src/components/studio/StepOneReviewPanel.test.tsx`
- Modify: `frontend/src/components/studio/StudioContextRail.tsx`
- Modify: `frontend/src/styles.css`
- Modify: `frontend/src/i18n/translations.ts`

- [ ] **Step 1: Write a failing Step 1 panel test**

Create `frontend/src/components/studio/StepOneReviewPanel.test.tsx`:

```tsx
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StepOneReviewPanel } from "./StepOneReviewPanel";

describe("StepOneReviewPanel", () => {
  it("shows diarization editing controls and supports speaker merge", async () => {
    const user = userEvent.setup();
    const onMergeSpeaker = vi.fn();

    renderWithProviders(
      <StepOneReviewPanel
        selectedSpeakerId="spk-1"
        selectedSegmentId="seg-1"
        draft={{
          speakers: [
            { speaker_id: "spk-1", label: "Speaker 1", color: "#ff6b6b", segment_count: 1, total_duration_seconds: 8, metadata: {} },
            { speaker_id: "spk-2", label: "Speaker 2", color: "#4dabf7", segment_count: 1, total_duration_seconds: 7, metadata: {} },
          ],
          segments: [
            { segment_id: "seg-1", speaker_id: "spk-1", speaker_label: "Speaker 1", start_seconds: 0, end_seconds: 8, duration_seconds: 8, overlap: false, color: "#ff6b6b", metadata: {} },
          ],
          expectedSpeakerCount: 2,
          notes: "",
          isDirty: false,
        }}
        onMergeSpeaker={onMergeSpeaker}
      />,
    );

    await user.click(screen.getByRole("button", { name: /merge with next speaker/i }));
    expect(onMergeSpeaker).toHaveBeenCalledWith("spk-1");
  });
});
```

- [ ] **Step 2: Run the Step 1 panel test to verify the component is missing**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/components/studio/StepOneReviewPanel.test.tsx
```

Expected: fail because `StepOneReviewPanel.tsx` does not exist yet.

- [ ] **Step 3: Implement the Step 1 panel and context rail**

Create `frontend/src/components/studio/StepOneReviewPanel.tsx` with:

```tsx
import type { StepOneDraft } from "../../lib/studioStepOne";

type Props = {
  draft: StepOneDraft;
  selectedSpeakerId: string | null;
  selectedSegmentId: string | null;
  onSelectSpeaker: (speakerId: string) => void;
  onSelectSegment: (segmentId: string) => void;
  onAddSpeaker: () => void;
  onDeleteSpeaker: (speakerId: string) => void;
  onMergeSpeaker: (speakerId: string) => void;
  onExpectedSpeakerCountChange: (value: number | null) => void;
  onNotesChange: (value: string) => void;
};

export function StepOneReviewPanel({
  draft,
  selectedSpeakerId,
  selectedSegmentId,
  onSelectSpeaker,
  onSelectSegment,
  onAddSpeaker,
  onDeleteSpeaker,
  onMergeSpeaker,
  onExpectedSpeakerCountChange,
  onNotesChange,
}: Props) {
  return (
    <section className="step-one-layout">
      <div className="step-one-roster panel stack">
        <div className="section-heading">
          <div>
            <h2>Diarization and segmentation</h2>
            <p className="muted">Review speakers first, then tighten segment boundaries.</p>
          </div>
          <button type="button" className="button secondary" onClick={onAddSpeaker}>Add speaker</button>
        </div>
        {draft.speakers.map((speaker) => (
          <button
            key={speaker.speaker_id}
            type="button"
            className={`studio-speaker-row ${selectedSpeakerId === speaker.speaker_id ? "selected" : ""}`}
            onClick={() => onSelectSpeaker(speaker.speaker_id)}
          >
            <span className="speaker-chip" style={{ background: speaker.color }} />
            <span>{speaker.label}</span>
          </button>
        ))}
      </div>
      <div className="step-one-editor panel stack">
        <label className="stack">
          <span>Expected speaker count</span>
          <input
            className="inline-input"
            type="number"
            value={draft.expectedSpeakerCount ?? ""}
            onChange={(event) => onExpectedSpeakerCountChange(event.target.value ? Number(event.target.value) : null)}
          />
        </label>
        <div className="button-row wrap">
          <button type="button" className="button secondary" onClick={() => selectedSpeakerId && onMergeSpeaker(selectedSpeakerId)}>
            Merge with next speaker
          </button>
          <button type="button" className="button secondary" onClick={() => selectedSpeakerId && onDeleteSpeaker(selectedSpeakerId)}>
            Delete speaker
          </button>
        </div>
      </div>
    </section>
  );
}
```

Also create `StepOneContextRail.tsx` for selected speaker/segment details and warnings, then make `StudioContextRail.tsx` render it when `currentStep === "diarization"`.

- [ ] **Step 4: Run the Step 1 panel test and shell test**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/components/studio/StepOneReviewPanel.test.tsx src/routes/JobWorkspacePage.test.tsx
```

Expected: both pass.

- [ ] **Step 5: Commit the Step 1 panel UI**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add frontend/src/components/studio/StepOneReviewPanel.tsx frontend/src/components/studio/StepOneContextRail.tsx frontend/src/components/studio/StepOneReviewPanel.test.tsx frontend/src/components/studio/StudioContextRail.tsx frontend/src/styles.css frontend/src/i18n/translations.ts
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: add studio step one review panel"
```

## Task 4: Wire Step 1 into JobWorkspacePage with Draft Autosave and Approve Flow

**Files:**
- Modify: `frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `frontend/src/components/studio/StudioWorkspaceShell.tsx`
- Modify: `frontend/src/components/studio/StudioActionBar.tsx`
- Modify: `frontend/src/components/studio/StudioMediaDeck.tsx`
- Modify: `frontend/src/routes/JobWorkspacePage.test.tsx`
- Modify: `frontend/src/i18n/translations.ts`

- [ ] **Step 1: Expand the route test with Step 1 content expectations**

Extend `frontend/src/routes/JobWorkspacePage.test.tsx`:

```tsx
it("shows the step one editing surface for studio jobs in speaker review", async () => {
  getWorkspaceDiarizationPreviewMock.mockResolvedValueOnce({
    job_id: "job-1",
    origin: "pipeline",
    source_audio_uri: "/audio.wav",
    duration_seconds: 30,
    waveform: { bucket_count: 4, duration_seconds: 30, points: [0.1, 0.5, 0.3, 0.4] },
    speakers: [
      { speaker_id: "spk-1", label: "Speaker 1", color: "#ff6b6b", segment_count: 1, total_duration_seconds: 8, metadata: {} },
    ],
    segments: [
      { segment_id: "seg-1", speaker_id: "spk-1", speaker_label: "Speaker 1", start_seconds: 0, end_seconds: 8, duration_seconds: 8, overlap: false, color: "#ff6b6b", metadata: {} },
    ],
    review: { expected_speaker_count: 1, user_confirmed: false, speaker_hints: [], boundary_hints: [], optional_tags: {}, notes: "" },
    summary: { speaker_count: 1, segment_count: 1, overlap_segment_count: 0 },
  });

  renderWithProviders(<JobWorkspacePage />, { initialEntries: ["/jobs/job-1?access_token=token"] });

  expect(await screen.findByRole("heading", { name: /dubbing studio workspace/i })).toBeInTheDocument();
  expect(await screen.findByText(/review speakers first, then tighten segment boundaries/i)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /merge with next speaker/i })).toBeInTheDocument();
});
```

- [ ] **Step 2: Run the route test to verify the new Step 1 expectations fail**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected: fail because the route still renders the older speakers tab inside the shell.

- [ ] **Step 3: Implement the route wiring**

Update `JobWorkspacePage.tsx` to:

```tsx
const [stepOneDraft, setStepOneDraft] = useState<StepOneDraft | null>(null);
const [playbackRange, setPlaybackRange] = useState({ start: 0, end: 0 });
const [selectedSpeakerId, setSelectedSpeakerId] = useState<string | null>(null);
const [selectedStepOneSegmentId, setSelectedStepOneSegmentId] = useState<string | null>(null);
const [savingStepOneDraft, setSavingStepOneDraft] = useState(false);

useEffect(() => {
  if (!diarizationPreview || job?.mode !== "studio") return;
  const nextDraft = buildStepOneDraft(diarizationPreview);
  setStepOneDraft(nextDraft);
  setSelectedSpeakerId(nextDraft.speakers[0]?.speaker_id ?? null);
  setSelectedStepOneSegmentId(nextDraft.segments[0]?.segment_id ?? null);
  setPlaybackRange({
    start: nextDraft.segments[0]?.start_seconds ?? 0,
    end: nextDraft.segments[0]?.end_seconds ?? Math.min(15, diarizationPreview.duration_seconds),
  });
}, [diarizationPreview, job?.mode]);
```

Replace the old studio-speakers-tab content with `StepOneReviewPanel` when `showStudioShell` and `deriveStudioCurrentStep(job) === "diarization"`. Pass waveform overlay data down through `StudioWorkspaceShell` into `StudioMediaDeck`.

Add a debounced autosave effect:

```tsx
useEffect(() => {
  if (!job || !stepOneDraft?.isDirty) return;
  const timeoutId = window.setTimeout(async () => {
    setSavingStepOneDraft(true);
    try {
      await updateWorkspaceDiarizationReview(job.job_id, {
        expected_speaker_count: stepOneDraft.expectedSpeakerCount,
        user_confirmed: false,
        speaker_hints: stepOneDraft.speakers.map((speaker) => ({
          speaker_ref: speaker.speaker_id,
          label: speaker.label,
          voice_type_hint: null,
          sample_region: { start_seconds: 0, end_seconds: 0 },
        })),
        boundary_hints: stepOneDraft.segments.map((segment) => ({
          segment_id: segment.segment_id,
          start_seconds: segment.start_seconds,
          end_seconds: segment.end_seconds,
          speaker_id: segment.speaker_id,
        })),
        optional_tags: {},
        notes: stepOneDraft.notes,
      }, job.access_token ?? undefined);
      setStepOneDraft((current) => (current ? { ...current, isDirty: false } : current));
    } finally {
      setSavingStepOneDraft(false);
    }
  }, 500);

  return () => window.clearTimeout(timeoutId);
}, [job, stepOneDraft]);
```

Make `StudioActionBar` accept:
- `backLabel`
- `saveLabel`
- `approveLabel`
- `saveDisabled`
- `approveDisabled`
- `onSave`
- `onApprove`

For this slice, `onApprove` should submit `user_confirmed: true` and then refresh the job state so the next processing stage can show.

- [ ] **Step 4: Run the route tests, focused suite, and build**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/routes/JobWorkspacePage.test.tsx src/lib/studioStepOne.test.ts src/components/studio/StudioWaveform.test.tsx src/components/studio/StepOneReviewPanel.test.tsx
npm run build
```

Expected: all pass.

- [ ] **Step 5: Commit the route integration**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add frontend/src/routes/JobWorkspacePage.tsx frontend/src/components/studio/StudioWorkspaceShell.tsx frontend/src/components/studio/StudioActionBar.tsx frontend/src/components/studio/StudioMediaDeck.tsx frontend/src/routes/JobWorkspacePage.test.tsx frontend/src/i18n/translations.ts
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: wire studio step one checkpoint"
```

## Task 5: Final Verification and Slice Wrap-Up

**Files:**
- Verify the files changed in Tasks 1-4

- [ ] **Step 1: Run the full frontend suite**

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test
```

Expected: all frontend tests pass.

- [ ] **Step 2: Run the frontend production build**

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run build
```

Expected: build succeeds.

- [ ] **Step 3: Run backend regression coverage**

```bash
cd /Users/garychu/Dev/VoxDubbingCodex
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest
```

Expected: backend suite passes unchanged.

- [ ] **Step 4: Commit the verification checkpoint**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex commit --allow-empty -m "chore: verify studio step one redesign slice"
```

- [ ] **Step 5: Summarize remaining gaps for the next phase**

Capture the next follow-on items in the final handoff:

- Step 1 still uses the review API as a draft seam, not a dedicated segmentation-edit endpoint
- Step 2 transcription checkpoint is next
- generated-audio player should remain dormant until Step 4

## Self-Review

- Spec coverage: this plan covers the Step 1 checkpoint, waveform persistence, playback-range selection, adaptive right rail, and approve-and-continue behavior. It intentionally does not implement Steps 2-6.
- Placeholder scan: removed vague “polish later” language from task steps and kept each task tied to specific files and commands.
- Type consistency: the plan uses a dedicated `StepOneDraft` type, a reusable `WaveformRange`, and keeps the step id anchored on the existing `"diarization"` workflow label.

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-05-07-studio-control-redesign-phase-2.md`.

Two execution options:

1. **Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration
2. **Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

The user has already asked me to keep moving, so default to **Subagent-Driven** for this phase unless they redirect.
