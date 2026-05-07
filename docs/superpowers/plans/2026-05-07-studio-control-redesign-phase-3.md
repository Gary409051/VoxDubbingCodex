# Studio Control Redesign Phase 3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish the Step 1 interaction model with direct timeline boundary editing and add the Step 2 transcription checkpoint with a continuous reading view, selected-segment editor, and approve-and-continue workflow.

**Architecture:** Extend the Phase 2 shell rather than replacing it. Step 1 keeps using the diarization preview/review seam, but the waveform gains direct segment-boundary controls. Step 2 is built as a new checkpoint layer driven by `JobDetail.segments` for the reading surface and the existing segment workbench endpoints for selected-line draft persistence, so we can ship a real transcription review flow without waiting on a new backend transcript-specific contract.

**Tech Stack:** React 18, TypeScript, React Router, Vitest, Testing Library, existing fetch client, existing global stylesheet

---

## Scope Split

This phase covers:

- Step 1 interaction polish
  - direct segment-boundary dragging from the timeline
  - segment selection sync between waveform and panel
  - clearer processing/approval state after Step 1 submit
- Step 2 transcription checkpoint
  - continuous transcript reading view
  - selected-segment editor
  - draft autosave via existing segment workbench persistence
  - approve-and-continue shell behavior

Follow-on plans should handle:

1. Step 3 translation checkpoint
2. Step 4 voice + expression controls with TTS review player
3. Review Results and controlled preview
4. Segment Workbench repositioning after Step 4

## File Structure

### New files in this plan

- `frontend/src/components/studio/StepTwoTranscriptPanel.tsx`
  - Main Step 2 center-panel layout with reading view + selected-segment editor
- `frontend/src/components/studio/StepTwoContextRail.tsx`
  - Step 2 adaptive context rail content
- `frontend/src/components/studio/StepTwoTranscriptPanel.test.tsx`
  - Step 2 UI behavior coverage
- `frontend/src/lib/studioStepTwo.ts`
  - Pure helpers for transcript segment selection, draft derivation, and editor state
- `frontend/src/lib/studioStepTwo.test.ts`
  - Unit coverage for transcript helpers

### Existing files modified in this plan

- `frontend/src/components/studio/StudioWaveform.tsx`
  - Add optional draggable boundary handles / boundary-change callbacks
- `frontend/src/components/studio/StudioWaveform.test.tsx`
  - Cover direct boundary changes from the waveform
- `frontend/src/components/studio/StepOneReviewPanel.tsx`
  - Sync clearer selected-segment state and compact editing hints
- `frontend/src/components/studio/StepOneContextRail.tsx`
  - Show currently selected segment and edit readiness more clearly
- `frontend/src/components/studio/StudioActionBar.tsx`
  - Support processing state / approve label changes for both Step 1 and Step 2
- `frontend/src/components/studio/StudioWorkspaceShell.tsx`
  - Accept processing banner / step-status content for active checkpoints
- `frontend/src/components/studio/StudioContextRail.tsx`
  - Delegate to Step 2 context rail when current step is transcription
- `frontend/src/lib/studioWorkflow.ts`
  - Add helper metadata for Step 2 action labels / processing copy
- `frontend/src/routes/JobWorkspacePage.tsx`
  - Integrate Step 1 direct boundary editing and Step 2 transcript workflow
- `frontend/src/routes/JobWorkspacePage.test.tsx`
  - Extend route coverage for Step 2 checkpoint rendering
- `frontend/src/i18n/translations.ts`
  - Add Step 2 copy and additional Step 1/processing strings
- `frontend/src/styles.css`
  - Add Step 2 reading/editor layout styles and waveform boundary-handle styles

## Task 1: Add Direct Boundary Editing to the Waveform

**Files:**
- Modify: `frontend/src/components/studio/StudioWaveform.tsx`
- Modify: `frontend/src/components/studio/StudioWaveform.test.tsx`
- Modify: `frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `frontend/src/styles.css`

- [ ] **Step 1: Expand the waveform test with direct boundary editing**

Update `frontend/src/components/studio/StudioWaveform.test.tsx` to include:

```tsx
it("emits a segment boundary change from the selected lane", async () => {
  const user = userEvent.setup();
  const onBoundaryChange = vi.fn();

  renderWithProviders(
    <StudioWaveform
      title="Original audio"
      durationSeconds={30}
      points={[0.1, 0.5, 0.3, 0.6]}
      range={{ start: 6, end: 13.5 }}
      onRangeChange={vi.fn()}
      onBoundaryChange={onBoundaryChange}
      speakerLanes={[]}
      segmentLanes={[
        { id: "segment-1", left: 20, width: 25, color: "#4dd4aa", label: "Segment 1", selected: true },
      ]}
    />,
  );

  await user.click(screen.getByRole("button", { name: /move segment 1 start earlier/i }));
  expect(onBoundaryChange).toHaveBeenCalledWith("segment-1", "start", 5.5);
});
```

- [ ] **Step 2: Run the waveform test to verify the new callback is missing**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/components/studio/StudioWaveform.test.tsx
```

Expected: fail because `onBoundaryChange` and boundary controls do not exist yet.

- [ ] **Step 3: Add boundary controls to `StudioWaveform.tsx`**

Extend the waveform props:

```tsx
onBoundaryChange?: (segmentId: string, edge: "start" | "end", nextValue: number) => void;
```

For each selected segment lane, render two compact controls:

```tsx
{lane.selected && onBoundaryChange ? (
  <div className="studio-segment-handle-row">
    <button
      type="button"
      className="button secondary"
      onClick={() => onBoundaryChange(lane.id, "start", Number((((lane.left / 100) * durationSeconds) - 0.5).toFixed(1)))}
    >
      Move {lane.label} start earlier
    </button>
    <button
      type="button"
      className="button secondary"
      onClick={() => onBoundaryChange(lane.id, "end", Number(((((lane.left + lane.width) / 100) * durationSeconds) + 0.5).toFixed(1)))}
    >
      Move {lane.label} end later
    </button>
  </div>
) : null}
```

Wire `JobWorkspacePage.tsx` so `onBoundaryChange` calls `moveSegmentBoundary(...)`, then refreshes:
- `stepOneDraft`
- `playbackRange` when the edited segment is selected

- [ ] **Step 4: Run the focused waveform + route tests**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/components/studio/StudioWaveform.test.tsx src/routes/JobWorkspacePage.test.tsx
```

Expected: both pass.

## Task 2: Add Pure Step 2 Transcript Helpers

**Files:**
- Create: `frontend/src/lib/studioStepTwo.ts`
- Create: `frontend/src/lib/studioStepTwo.test.ts`

- [ ] **Step 1: Write failing helper tests for transcript draft selection**

Create `frontend/src/lib/studioStepTwo.test.ts`:

```ts
import { describe, expect, it } from "vitest";

import { buildStepTwoDraft, selectTranscriptSegment } from "./studioStepTwo";

const detail = {
  segments: [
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
      review_status: "unreviewed",
      source_text: "How are you",
      source_text_raw: "How are you",
      expression_summary: null,
      translated_text: "Comment ca va",
      tts_audio_uri: null,
      alignment_summary: null,
    },
  ],
} as const;

describe("studioStepTwo helpers", () => {
  it("builds transcript reading rows from job detail segments", () => {
    const draft = buildStepTwoDraft(detail.segments);
    expect(draft.rows).toHaveLength(2);
    expect(draft.rows[0].displayText).toBe("Hello there");
  });

  it("selects the requested transcript segment and exposes editor fields", () => {
    const draft = buildStepTwoDraft(detail.segments);
    const selected = selectTranscriptSegment(draft, "seg-2");
    expect(selected.selectedSegmentId).toBe("seg-2");
    expect(selected.editorText).toBe("How are you");
  });
});
```

- [ ] **Step 2: Run the Step 2 helper test to verify the module is missing**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/lib/studioStepTwo.test.ts
```

Expected: fail because `studioStepTwo.ts` does not exist yet.

- [ ] **Step 3: Implement `studioStepTwo.ts`**

Create:

```ts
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
```

- [ ] **Step 4: Run the Step 2 helper tests**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/lib/studioStepTwo.test.ts
```

Expected: pass.

## Task 3: Build the Step 2 Transcript Checkpoint UI

**Files:**
- Create: `frontend/src/components/studio/StepTwoTranscriptPanel.tsx`
- Create: `frontend/src/components/studio/StepTwoContextRail.tsx`
- Create: `frontend/src/components/studio/StepTwoTranscriptPanel.test.tsx`
- Modify: `frontend/src/components/studio/StudioContextRail.tsx`
- Modify: `frontend/src/styles.css`
- Modify: `frontend/src/i18n/translations.ts`

- [ ] **Step 1: Write a failing Step 2 panel test**

Create `frontend/src/components/studio/StepTwoTranscriptPanel.test.tsx`:

```tsx
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StepTwoTranscriptPanel } from "./StepTwoTranscriptPanel";

describe("StepTwoTranscriptPanel", () => {
  it("shows a reading view and updates the selected transcript segment", async () => {
    const user = userEvent.setup();
    const onSelectSegment = vi.fn();

    renderWithProviders(
      <StepTwoTranscriptPanel
        rows={[
          { segmentId: "seg-1", speakerId: "spk-1", startSeconds: 0, endSeconds: 4, displayText: "Hello there", reviewStatus: "unreviewed" },
          { segmentId: "seg-2", speakerId: "spk-2", startSeconds: 4, endSeconds: 8, displayText: "How are you", reviewStatus: "unreviewed" },
        ]}
        selectedSegmentId="seg-1"
        editorText="Hello there"
        onSelectSegment={onSelectSegment}
        onEditorTextChange={() => {}}
      />,
    );

    await user.click(screen.getByRole("button", { name: /how are you/i }));
    expect(onSelectSegment).toHaveBeenCalledWith("seg-2");
    expect(screen.getByRole("textbox", { name: /transcript editor/i })).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run the Step 2 panel test to verify the component is missing**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/components/studio/StepTwoTranscriptPanel.test.tsx
```

Expected: fail because the component does not exist yet.

- [ ] **Step 3: Implement the Step 2 panel and context rail**

Create `StepTwoTranscriptPanel.tsx` with:
- left reading list of transcript rows
- right selected-segment editor
- header copy using new translation keys

Create `StepTwoContextRail.tsx` with:
- selected segment timing
- speaker id / review status
- draft persistence hint

Update `StudioContextRail.tsx` so it can render the Step 2 rail through `children` like Step 1 already does.

- [ ] **Step 4: Run the Step 2 panel test**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/components/studio/StepTwoTranscriptPanel.test.tsx
```

Expected: pass.

## Task 4: Integrate Step 2 into `JobWorkspacePage`

**Files:**
- Modify: `frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `frontend/src/routes/JobWorkspacePage.test.tsx`
- Modify: `frontend/src/components/studio/StudioWorkspaceShell.tsx`
- Modify: `frontend/src/components/studio/StudioActionBar.tsx`

- [ ] **Step 1: Extend the route test with a transcription-step case**

Add a new case in `JobWorkspacePage.test.tsx`:

```tsx
it("shows the transcription checkpoint when the studio workflow is in ASR review", async () => {
  getWorkspaceJobMock.mockResolvedValueOnce({
    ...baseJob,
    progress: {
      ...baseJob.progress,
      current_stage: "ASR",
      pending_stage: "TRANSCRIPT_CORRECT",
      requires_review: true,
    },
  });

  renderWithProviders(<JobWorkspacePage />, {
    initialEntries: ["/jobs/job-1?access_token=token"],
  });

  expect(await screen.findByText(/review transcript text before translation/i)).toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: /transcript editor/i })).toBeInTheDocument();
});
```

- [ ] **Step 2: Run the route test to verify the transcription case fails**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected: fail because transcription-step UI does not exist yet.

- [ ] **Step 3: Add Step 2 state and persistence wiring**

In `JobWorkspacePage.tsx`:
- add `stepTwoDraft` state
- derive it from `detail?.segments` when `currentStudioStep === "transcription"`
- add selected transcript segment state
- load the selected segment workbench when the transcription editor selection changes
- map `workbench.corrected_text_current` / `workbench.draft.corrected_text` into the editor as the persistent draft seam

Use a small autosave path:

```tsx
await updateWorkspaceSegmentWorkbench(job.job_id, selectedSegmentId, {
  corrected_text: nextText,
  translated_text: currentWorkbench.draft.translated_text,
  tts_emotion_hint: currentWorkbench.draft.tts_emotion_hint,
  tts_tone_hint: currentWorkbench.draft.tts_tone_hint,
  notes: currentWorkbench.draft.notes,
}, job.access_token ?? undefined);
```

Render `StepTwoTranscriptPanel` when:

```tsx
showStudioShell && currentStudioStep === "transcription" && stepTwoDraft
```

Use `StepTwoContextRail` in the shell `contextRail` prop for the same step.

Wire the action bar for Step 2:
- save draft -> flush current selected transcript draft
- approve and continue -> refresh job state after successful save

- [ ] **Step 4: Run the focused Phase 3 bundle**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/components/studio/StudioWaveform.test.tsx src/lib/studioStepTwo.test.ts src/components/studio/StepTwoTranscriptPanel.test.tsx src/routes/JobWorkspacePage.test.tsx
npm run build
```

Expected: pass.

## Task 5: Full Verification and Wrap-Up

**Files:**
- Verify all files changed in Tasks 1-4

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

- [ ] **Step 4: Commit the Phase 3 slice**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex commit -am "feat: add studio transcription checkpoint"
```

- [ ] **Step 5: Summarize remaining follow-on gaps**

Call out:
- Step 2 uses existing workbench persistence, not a dedicated transcript-review backend contract
- Step 3 translation checkpoint is next
- Step 4 still needs the generated-audio compare player and speaker-level voice control flow

## Self-Review

- Spec coverage: this plan covers the next approved phase boundary by finishing Step 1 interaction polish and adding the Step 2 transcription checkpoint. It intentionally does not enter translation, TTS review, or review-results work yet.
- Placeholder scan: each task is tied to specific files, commands, and concrete code seams already present in the app.
- Type consistency: the plan keeps Step 1 on `StepOneDraft`, adds a separate `StepTwoDraft`, and uses the existing `SegmentView` / segment workbench contracts rather than inventing new ad hoc structures.

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-05-07-studio-control-redesign-phase-3.md`.

Two execution options:

1. **Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration
2. **Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

The user has already asked me to keep moving, so default to **Subagent-Driven** for this phase unless they redirect.
