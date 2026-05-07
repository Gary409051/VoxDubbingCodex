# Studio Control Redesign Phase 4 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the Step 3 translation checkpoint to the redesigned Studio Control workspace, using the same reading-view plus selected-line editor rhythm as Step 2.

**Architecture:** Extend the existing Phase 3 shell and route integration instead of introducing a new workflow model. Translation review should mirror the transcription checkpoint structurally, but its draft seam should be the segment workbench `translated_text` fields rather than `corrected_text`, so we can ship a real editor with existing backend persistence.

**Tech Stack:** React 18, TypeScript, React Router, Vitest, Testing Library, existing fetch client, existing global stylesheet

---

## Scope Split

This phase covers:

- Step 3 translation helper state
- Step 3 reading-view and selected-line editor UI
- Step 3 context rail
- Step 3 route integration, autosave, and approve/save action bar wiring

This phase does **not** cover:

1. Step 4 voice and expression control
2. the second TTS review player
3. Review Results / controlled preview
4. moving Segment Workbench after Step 4

## File Structure

### New files in this plan

- `frontend/src/lib/studioStepThree.ts`
  - Pure helpers for translation rows, selection, and editor draft state
- `frontend/src/lib/studioStepThree.test.ts`
  - Unit coverage for translation helper behavior
- `frontend/src/components/studio/StepThreeTranslationPanel.tsx`
  - Main Step 3 center-panel layout with reading view + selected translation editor
- `frontend/src/components/studio/StepThreeTranslationPanel.test.tsx`
  - Focused Step 3 UI behavior coverage
- `frontend/src/components/studio/StepThreeContextRail.tsx`
  - Step 3 adaptive context rail content

### Existing files modified in this plan

- `frontend/src/routes/JobWorkspacePage.tsx`
  - Add Step 3 state, selection, autosave, and action-bar integration
- `frontend/src/routes/JobWorkspacePage.test.tsx`
  - Extend route coverage for the translation checkpoint
- `frontend/src/i18n/translations.ts`
  - Add Step 3 copy used by the new panel and rail
- `frontend/src/styles.css`
  - Add Step 3 layout and state styles, reusing existing Step 2 structure where possible

## Task 1: Add Pure Step 3 Translation Helpers

**Files:**
- Create: `frontend/src/lib/studioStepThree.ts`
- Create: `frontend/src/lib/studioStepThree.test.ts`

- [ ] **Step 1: Write the failing helper tests**

Create `frontend/src/lib/studioStepThree.test.ts`:

```ts
import { describe, expect, it } from "vitest";

import { buildStepThreeDraft, selectTranslationSegment } from "./studioStepThree";
import type { SegmentView } from "../types";

const segments: SegmentView[] = [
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
    review_status: "approved",
    source_text: "How are you",
    source_text_raw: "How are you",
    expression_summary: null,
    translated_text: "Comment ca va",
    tts_audio_uri: null,
    alignment_summary: null,
  },
];

describe("studioStepThree helpers", () => {
  it("builds translation reading rows from job detail segments", () => {
    const draft = buildStepThreeDraft(segments);

    expect(draft.rows).toHaveLength(2);
    expect(draft.rows[0].displayText).toBe("Bonjour");
    expect(draft.rows[0].sourceText).toBe("Hello there");
  });

  it("selects the requested translation segment and exposes editor fields", () => {
    const draft = buildStepThreeDraft(segments);
    const selected = selectTranslationSegment(draft, "seg-2");

    expect(selected.selectedSegmentId).toBe("seg-2");
    expect(selected.editorText).toBe("Comment ca va");
  });
});
```

- [ ] **Step 2: Run the helper test to verify the module is missing**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/lib/studioStepThree.test.ts
```

Expected: fail because `studioStepThree.ts` does not exist yet.

- [ ] **Step 3: Implement the minimal helper**

Create `frontend/src/lib/studioStepThree.ts`:

```ts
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
```

- [ ] **Step 4: Run the helper tests**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/lib/studioStepThree.test.ts
```

Expected: pass.

## Task 2: Build the Step 3 Translation Checkpoint UI

**Files:**
- Create: `frontend/src/components/studio/StepThreeTranslationPanel.tsx`
- Create: `frontend/src/components/studio/StepThreeTranslationPanel.test.tsx`
- Create: `frontend/src/components/studio/StepThreeContextRail.tsx`
- Modify: `frontend/src/i18n/translations.ts`
- Modify: `frontend/src/styles.css`

- [ ] **Step 1: Write the failing Step 3 panel test**

Create `frontend/src/components/studio/StepThreeTranslationPanel.test.tsx`:

```tsx
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import { StepThreeTranslationPanel } from "./StepThreeTranslationPanel";

describe("StepThreeTranslationPanel", () => {
  it("switches the selected translation row when a reading entry is clicked", async () => {
    const user = userEvent.setup();
    const onSelectSegment = vi.fn();

    renderWithProviders(
      <StepThreeTranslationPanel
        rows={[
          {
            segmentId: "seg-1",
            speakerId: "spk-1",
            startSeconds: 0,
            endSeconds: 4,
            sourceText: "Hello there",
            displayText: "Bonjour",
            reviewStatus: "unreviewed",
          },
          {
            segmentId: "seg-2",
            speakerId: "spk-2",
            startSeconds: 4,
            endSeconds: 8,
            sourceText: "How are you",
            displayText: "Comment ca va",
            reviewStatus: "approved",
          },
        ]}
        selectedSegmentId="seg-1"
        editorText="Bonjour"
        onSelectSegment={onSelectSegment}
        onEditorTextChange={() => {}}
      />,
    );

    await user.click(screen.getByRole("button", { name: /comment ca va/i }));

    expect(onSelectSegment).toHaveBeenCalledWith("seg-2");
    expect(screen.getByRole("textbox", { name: /translation text/i })).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run the Step 3 panel test to verify the component is missing**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/components/studio/StepThreeTranslationPanel.test.tsx
```

Expected: fail because the Step 3 components do not exist yet.

- [ ] **Step 3: Implement the panel and context rail**

Create `StepThreeTranslationPanel.tsx` with:
- left reading list of translated rows
- source-text hint in each row or editor summary
- right selected-segment translation editor
- Step 3 translation-specific copy

Create `StepThreeContextRail.tsx` with:
- selected segment timing
- speaker id
- selected line index
- short checkpoint summary

Add Step 3 translation keys to `translations.ts` and add matching layout classes to `styles.css`, reusing the Step 2 structural style classes where sensible.

- [ ] **Step 4: Run the Step 3 panel test**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/components/studio/StepThreeTranslationPanel.test.tsx
```

Expected: pass.

## Task 3: Integrate Step 3 into `JobWorkspacePage`

**Files:**
- Modify: `frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `frontend/src/routes/JobWorkspacePage.test.tsx`

- [ ] **Step 1: Add the failing translation-step route test**

Extend `frontend/src/routes/JobWorkspacePage.test.tsx` with:

```tsx
it("shows the translation checkpoint when the studio workflow is in translation review", async () => {
  getWorkspaceJobMock.mockResolvedValueOnce({
    ...baseJob,
    progress: {
      ...baseJob.progress,
      current_stage: "TRANSLATE",
      pending_stage: "VOICE_ONBOARD",
      requires_review: true,
    },
  });

  renderWithProviders(<JobWorkspacePage />, {
    initialEntries: ["/jobs/job-1?access_token=token"],
  });

  expect(await screen.findByText(/review translated lines before voice assignment/i)).toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: /translation text/i })).toBeInTheDocument();
});
```

- [ ] **Step 2: Run the route test to verify the Step 3 case fails**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected: fail because the translation-step UI does not exist yet.

- [ ] **Step 3: Add Step 3 state and persistence wiring**

In `JobWorkspacePage.tsx`:
- add `stepThreeDraft`, `stepThreeSaving`, and `selectedStepThreeSegmentId` state
- derive translation rows from `detail.segments` when `currentStudioStep === "translation"`
- load the selected segment workbench for translation review
- map `workbench.draft.translated_text` and `workbench.translated_text_current` into the Step 3 editor
- autosave via `updateWorkspaceSegmentWorkbench(...)`, preserving the other workbench draft fields

Use a draft payload shaped like:

```tsx
{
  corrected_text: stepThreeWorkbench.draft.corrected_text,
  translated_text: stepThreeDraft.editorText,
  tts_emotion_hint: stepThreeWorkbench.draft.tts_emotion_hint,
  tts_tone_hint: stepThreeWorkbench.draft.tts_tone_hint,
  notes: stepThreeWorkbench.draft.notes,
}
```

Render `StepThreeTranslationPanel` in the studio overview path when the current step is translation. Use `StepThreeContextRail` in the shell `contextRail` prop. Keep the top waveform persistent with segment overlays and playback range synchronized to the selected Step 3 row.

Wire the action bar for Step 3:
- save draft -> flush the current translation draft
- approve and continue -> save, then refresh job/detail state

- [ ] **Step 4: Run the focused Phase 4 bundle**

Run:

```bash
cd /Users/garychu/Dev/VoxDubbingCodex/frontend
npm run test -- src/lib/studioStepThree.test.ts src/components/studio/StepThreeTranslationPanel.test.tsx src/routes/JobWorkspacePage.test.tsx
npm run build
```

Expected: pass.

## Task 4: Full Verification and Wrap-Up

**Files:**
- Verify all files changed in Tasks 1-3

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

- [ ] **Step 4: Commit the Phase 4 slice**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex commit -am "feat: add studio translation checkpoint"
```

- [ ] **Step 5: Summarize remaining follow-on gaps**

Call out:
- Step 3 still relies on the segment workbench draft seam instead of a dedicated translation-review backend contract
- Step 4 voices + expression tags are next
- the second TTS review player still needs to appear after Step 4

## Self-Review

- Spec coverage: this plan covers the next approved phase boundary by adding the Step 3 translation checkpoint with the same checkpoint model already established for Step 2.
- Placeholder scan: each task includes exact files, test targets, commands, and the persistence seam to use.
- Type consistency: this plan keeps the existing `JobDetail.segments` and `SegmentWorkbenchView` contracts, adding `StepThreeDraft` as the translation parallel to `StepTwoDraft`.

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-05-07-studio-control-redesign-phase-4.md`.

The user already asked me to keep moving into the next phase, so proceed with **Inline Execution** in this session using the plan steps directly.
