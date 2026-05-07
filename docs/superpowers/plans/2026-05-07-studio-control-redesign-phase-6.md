# Studio Control Redesign Phase 6 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the Step 5 Review Results checkpoint with controlled preview, flagged segment review, Workbench entry, and a lightweight jump-back path into earlier Studio steps.

**Architecture:** Reuse the existing preview sample, segment metadata, and workbench entry points instead of inventing a new backend contract. The frontend will derive a review-results model from `WorkspaceJobView` + `JobDetail`, render it inside the new Studio shell when the workflow reaches `review`, and support temporary “revisit step” overrides so users can jump back into earlier checkpoint UIs from Review Results.

**Tech Stack:** React 18, TypeScript, React Router, Vitest, Testing Library, existing fetch client, existing global stylesheet

---

## Scope Split

This phase covers:

- Step 5 Review Results in the new Studio shell
- controlled preview behavior before payment:
  - sample preview
  - stitched preview suggestions
  - flagged segment list
  - selected-range inspection
- entry from Review Results into Segment Workbench
- lightweight jump-back flow from Review Results into earlier Studio steps
- review-step context rail and route coverage

This phase does **not** cover:

1. a dedicated backend API for stitched preview reels
2. moving payment/unlock fully into the Studio step rail
3. a dedicated backend checkpoint contract for review approval

## File Structure

### New files

- `frontend/src/lib/studioReviewResults.ts`
  - Pure helper state for flagged segments, stitched preview suggestions, and selected review ranges
- `frontend/src/lib/studioReviewResults.test.ts`
  - Unit coverage for review-results derivation rules
- `frontend/src/components/studio/ReviewResultsPanel.tsx`
  - Main Step 5 controlled-review panel
- `frontend/src/components/studio/ReviewResultsPanel.test.tsx`
  - Focused review-results interaction coverage
- `frontend/src/components/studio/ReviewResultsContextRail.tsx`
  - Step 5 right-rail content

### Existing files modified

- `frontend/src/routes/JobWorkspacePage.tsx`
  - Review Results step integration, jump-back override state, and Workbench entry wiring
- `frontend/src/routes/JobWorkspacePage.test.tsx`
  - Review Results route coverage
- `frontend/src/components/studio/StudioWorkspaceShell.tsx`
  - Allow the shell to reflect a temporary review-step override instead of always deriving the active step from job state
- `frontend/src/components/studio/StudioStepRail.tsx`
  - Respect the shell-supplied active step while preserving state styling
- `frontend/src/i18n/translations.ts`
  - Step 5 review-results copy
- `frontend/src/styles.css`
  - Review Results layout, flagged-segment cards, stitched-preview cards, and jump-back controls

## Task 1: Add Pure Review Results Helper State

**Files:**
- Create: `frontend/src/lib/studioReviewResults.ts`
- Create: `frontend/src/lib/studioReviewResults.test.ts`

- [ ] Write a failing helper test for:
  - collecting user-marked `needs_work` segments
  - adding system-detected flags when generated audio is missing
  - generating a stitched-preview suggestion list with broad coverage
- [ ] Verify it fails because `studioReviewResults.ts` is missing.
- [ ] Implement the minimal helper with:
  - a review-results draft/model type
  - flagged-segment derivation
  - stitched-preview suggestion derivation
  - selected-range helper support
- [ ] Re-run the helper test and confirm it passes.

## Task 2: Build the Review Results Panel and Context Rail

**Files:**
- Create: `frontend/src/components/studio/ReviewResultsPanel.tsx`
- Create: `frontend/src/components/studio/ReviewResultsPanel.test.tsx`
- Create: `frontend/src/components/studio/ReviewResultsContextRail.tsx`
- Modify: `frontend/src/i18n/translations.ts`
- Modify: `frontend/src/styles.css`

- [ ] Write a failing panel test that proves:
  - flagged segments render
  - selecting a flagged segment calls the range-selection callback
  - the refine action calls the Workbench-entry callback
- [ ] Verify the test fails because the component does not exist yet.
- [ ] Implement the Step 5 panel with:
  - sample-preview section
  - stitched preview suggestions
  - flagged segments
  - jump-back step actions
  - payment handoff CTA
- [ ] Implement the Step 5 context rail with:
  - selected review range summary
  - preview readiness
  - payment/unlock state
- [ ] Add Review Results copy and styling.
- [ ] Re-run the Step 5 panel test and confirm it passes.

## Task 3: Integrate Review Results into `JobWorkspacePage`

**Files:**
- Modify: `frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `frontend/src/components/studio/StudioWorkspaceShell.tsx`
- Modify: `frontend/src/components/studio/StudioStepRail.tsx`

- [ ] Add a temporary `reviewStepOverride` state that is only active when the workflow step is `review`.
- [ ] Update the shell/step rail so the active step can reflect that override while step-state styling still comes from the job.
- [ ] Derive Review Results helper state from:
  - `job.preview`
  - `detail.segments`
  - review statuses
  - current playback range
- [ ] Render the Review Results panel when the workflow reaches Step 5 and no override is active.
- [ ] Wire:
  - range selection back into the top waveform/player state
  - `Refine segments` / flagged-segment actions into `openWorkbench(segmentId)`
  - jump-back actions into the override state
  - “return to review results” through the action bar back action while revisiting an earlier step
- [ ] Keep the existing preview/payment tab intact; Review Results should remain a controlled pre-payment surface, not the export page.

## Task 4: Add Route-Level Review Results Coverage

**Files:**
- Modify: `frontend/src/routes/JobWorkspacePage.test.tsx`

- [ ] Add a failing route test for the Step 5 workflow state.
- [ ] Verify it fails before route wiring is complete.
- [ ] Cover:
  - Review Results visible when preview is ready
  - flagged segment list visible
  - refine action opens Workbench
  - jump-back action opens an earlier checkpoint panel
- [ ] Re-run the route test and confirm it passes.

## Task 5: Full Verification and Wrap-Up

**Files:**
- Verify all files changed in Tasks 1-4

- [ ] Run the focused Phase 6 frontend bundle.
- [ ] Run `npm run test` in `frontend/`.
- [ ] Run `npm run build` in `frontend/`.
- [ ] Run `/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest`.
- [ ] Commit with:

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: add studio review results checkpoint"
```

- [ ] Summarize remaining follow-on gaps:
  - stitched preview is still frontend-derived, not backend-curated
  - payment/unlock is still primarily carried by the preview/export tab rather than a full Step 6 studio redesign
  - Segment Workbench entry is now connected, but its deeper repositioning/polish is still ahead

## Self-Review

- Spec coverage: this plan maps directly to Step 5 in the approved redesign spec: controlled review, flagged segments, jump-back to earlier steps, and Workbench entry.
- Placeholder scan: each task maps to explicit files and existing route/shell seams.
- Type consistency: the plan keeps `WorkspaceJobView`, `JobDetail`, `SegmentView`, and existing workbench APIs as the data backbone, adding only a local review-results helper layer and a temporary review-step override.

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-05-07-studio-control-redesign-phase-6.md`.

The user asked me to keep moving, so proceed with **Inline Execution** in this session.
