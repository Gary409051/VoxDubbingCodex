# Studio Control Redesign Phase 5 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the Step 4 voice assignment and segment-level TTS expression checkpoint, plus the first real generated-audio player in the Studio media deck.

**Architecture:** Promote existing speaker-assignment and expression-control capabilities into the new Studio step flow instead of inventing a second implementation. The route already knows how to save speaker voices and segment-level TTS hints through existing APIs, so this phase should wrap those seams in a new Step 4 panel and connect the selected segment’s generated audio into the top media deck.

**Tech Stack:** React 18, TypeScript, React Router, Vitest, Testing Library, existing fetch client, existing global stylesheet

---

## Scope Split

This phase covers:

- Step 4 helper state for speaker selection and segment-level expression review
- Step 4 panel UI with:
  - speaker-level voice assignment on top
  - segment-level expression review below
- Step 4 context rail
- top media deck upgrade to support a real original-audio player and a generated-audio player with exclusive playback
- Step 4 route integration, draft autosave, and approve/save action bar wiring

This phase does **not** cover:

1. Review Results / controlled preview
2. moving Segment Workbench into the post-Step-4 flow
3. a dedicated backend step-approval contract for Step 4

## File Structure

### New files

- `frontend/src/lib/studioStepFour.ts`
  - Pure helper state for segment rows and selected expression controls
- `frontend/src/lib/studioStepFour.test.ts`
  - Unit coverage for Step 4 helper behavior
- `frontend/src/components/studio/StepFourVoicePanel.tsx`
  - Step 4 main panel with speaker assignment and segment expression review
- `frontend/src/components/studio/StepFourVoicePanel.test.tsx`
  - Focused Step 4 panel behavior coverage
- `frontend/src/components/studio/StepFourContextRail.tsx`
  - Step 4 context rail content

### Existing files modified

- `frontend/src/components/studio/StudioMediaDeck.tsx`
  - Upgrade from placeholder generated-audio block to real audio players
- `frontend/src/components/studio/StudioWorkspaceShell.tsx`
  - Pass real audio-player metadata into the media deck
- `frontend/src/routes/JobWorkspacePage.tsx`
  - Step 4 state, selection, persistence, and media-deck wiring
- `frontend/src/routes/JobWorkspacePage.test.tsx`
  - Step 4 route coverage
- `frontend/src/i18n/translations.ts`
  - Step 4 copy
- `frontend/src/styles.css`
  - Step 4 layout and media-deck audio-player styling

## Task 1: Add Pure Step 4 Helper State

**Files:**
- Create: `frontend/src/lib/studioStepFour.ts`
- Create: `frontend/src/lib/studioStepFour.test.ts`

- [ ] Write a failing helper test for building segment rows and selecting a segment.
- [ ] Verify it fails because `studioStepFour.ts` is missing.
- [ ] Implement the minimal helper with:
  - `StepFourExpressionRow`
  - `StepFourDraft`
  - `buildStepFourDraft(segments)`
  - `selectStepFourSegment(draft, segmentId)`
- [ ] Re-run the helper test and confirm it passes.

## Task 2: Build the Step 4 Panel and Context Rail

**Files:**
- Create: `frontend/src/components/studio/StepFourVoicePanel.tsx`
- Create: `frontend/src/components/studio/StepFourVoicePanel.test.tsx`
- Create: `frontend/src/components/studio/StepFourContextRail.tsx`
- Modify: `frontend/src/i18n/translations.ts`
- Modify: `frontend/src/styles.css`

- [ ] Write a failing Step 4 panel test that proves clicking a segment row changes selection and that emotion/tone inputs are present.
- [ ] Verify the test fails because the component does not exist yet.
- [ ] Implement the Step 4 panel:
  - top section = speaker roster plus selected-speaker assignment controls
  - bottom section = reading list of segments plus selected segment emotion/tone editor
  - keep the segment review visually aligned with Steps 2 and 3
- [ ] Implement the Step 4 context rail with selected speaker/segment info and generated-audio readiness.
- [ ] Add Step 4 copy and styles.
- [ ] Re-run the Step 4 panel test and confirm it passes.

## Task 3: Upgrade the Media Deck to Real Audio Comparison

**Files:**
- Modify: `frontend/src/components/studio/StudioMediaDeck.tsx`
- Modify: `frontend/src/components/studio/StudioWorkspaceShell.tsx`

- [ ] Add a failing test or minimally verify current behavior if no existing media-deck test is present.
- [ ] Update the media deck API so callers can provide:
  - original audio URI
  - generated audio URI
  - readiness/status copy
- [ ] Render real `<audio controls>` elements for original and generated audio when URIs exist.
- [ ] Implement exclusive playback between the two players by pausing the other player on `play`.
- [ ] Preserve the waveform presentation above the players.

## Task 4: Integrate Step 4 into `JobWorkspacePage`

**Files:**
- Modify: `frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `frontend/src/routes/JobWorkspacePage.test.tsx`

- [ ] Add a failing route test for the Step 4 voices checkpoint.
- [ ] Verify it fails before wiring the new UI.
- [ ] Add Step 4 state:
  - `stepFourDraft`
  - `stepFourSaving`
  - `stepFourWorkbench`
  - `selectedStepFourSegmentId`
  - `selectedStepFourSpeakerId`
- [ ] Derive Step 4 rows from `detail.segments` when `currentStudioStep === "voices"`.
- [ ] Load selected segment workbench data and map:
  - `workbench.draft.tts_emotion_hint`
  - `workbench.draft.tts_tone_hint`
  - `workbench.expression_summary`
  - `workbench.tts_audio.uri`
- [ ] Reuse existing speaker actions from the route:
  - source speaker
  - reset recommended
  - save voice
  - apply saved voice
  - upload/apply sample
- [ ] Wire autosave through `updateWorkspaceSegmentWorkbench(...)`, preserving corrected/translated text while saving only the segment-level TTS controls from Step 4.
- [ ] Pass original audio + generated audio metadata into the media deck.
- [ ] Wire the Step 4 action bar to save and approve.
- [ ] Re-run the route test and confirm it passes.

## Task 5: Full Verification and Wrap-Up

**Files:**
- Verify all files changed in Tasks 1-4

- [ ] Run the focused Phase 5 bundle.
- [ ] Run `npm run test` in `frontend/`.
- [ ] Run `npm run build` in `frontend/`.
- [ ] Run `/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest`.
- [ ] Commit with:

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: add studio voice control checkpoint"
```

- [ ] Summarize remaining follow-on gaps:
  - Step 4 still uses existing workbench persistence rather than a dedicated voice-checkpoint backend contract
  - Review Results / controlled preview is next
  - Segment Workbench still needs to be repositioned after Step 4 in the new workflow

## Self-Review

- Spec coverage: this plan maps directly to the approved Step 4 structure: speaker-level voice assignment, segment-level expression review, and generated-audio comparison entering the media deck.
- Placeholder scan: each task is tied to actual files and existing frontend seams.
- Type consistency: this plan keeps `SegmentWorkbenchView`, `SpeakerView`, and `SegmentView` as the persistence/data backbone, adding only a local `StepFourDraft` helper layer.

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-05-07-studio-control-redesign-phase-5.md`.

The user asked me to keep moving, so proceed with **Inline Execution** in this session.
