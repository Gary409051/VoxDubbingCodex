# Studio Control Redesign Phase 7 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reposition Segment Workbench as a refinement surface that belongs to the Studio review step instead of reading like a permanently equal top-level tool.

**Architecture:** Keep the existing `tab=workbench` route seam for now, but when a studio job is in the review phase treat that workbench view as a refinement mode with its own shell back-path, context rail, and calmer navigation. This keeps the implementation small while moving the UX toward the approved workflow shape.

**Tech Stack:** React, TypeScript, React Router, Vitest, existing Studio shell components

---

### Task 1: Lock the refinement UX with tests

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.test.tsx`

- [ ] Add a failing route test that opens Segment Workbench from Review Results and asserts:
  - the Studio shell exposes a “return to review results” back action
  - the generic Workbench tab is not shown for studio jobs before review
  - the refinement surface still renders the selected segment workbench content

### Task 2: Add a review-refinement rail and navigation seam

**Files:**
- Create: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/components/studio/ReviewRefinementContextRail.tsx`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/i18n/translations.ts`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/styles.css`

- [ ] Add a small review-refinement rail that summarizes the selected segment, queue position, review status, and return path
- [ ] Update `JobWorkspacePage` so studio-review workbench mode:
  - shows the new context rail
  - uses the Studio action bar back action to return to Review Results
  - updates the workbench heading/copy to read as refinement, not a generic detached tool

### Task 3: Reduce the “always-on tab” feel

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.tsx`

- [ ] Adjust studio workspace tabs so Segment Workbench is only surfaced when it is contextually relevant:
  - hide it before the review phase
  - keep it visible once review/refinement is active so deep links and current state still make sense

### Task 4: Verify and commit

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/docs/superpowers/plans/2026-05-07-studio-control-redesign-phase-7.md`

- [ ] Run focused route/component tests
- [ ] Run full frontend tests
- [ ] Run frontend build
- [ ] Run backend pytest regression suite
- [ ] Commit only the Phase 7 files
