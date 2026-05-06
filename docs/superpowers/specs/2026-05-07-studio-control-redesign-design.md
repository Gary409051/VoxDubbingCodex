# Studio Control Redesign Design

## Summary

This redesign turns VoxDubbing into a clearer two-track product:

- a concise, default **Automation** path for fast dubbing
- a professional, dark-theme **Studio Control** path for guided review and refinement

The landing flow should become much simpler and more decisive. Studio Control should become a checkpoint-based workspace with persistent media context, explicit approval gates, and a calmer visual hierarchy for dense review tasks.

The guiding theme is:

> A professional localization studio with a fast front door and a calm finishing room.

## Goals

- Make the landing experience concise, obvious, and professional
- Keep **Automation** as the default mode
- Introduce **Studio Control** only after upload and target-language selection
- Reframe Studio Control as a guided step workflow inside one persistent workspace
- Keep the original waveform/audio context visible throughout the review process
- Preserve commercial value by allowing controlled review before payment without giving away unrestricted final playback
- Move Segment Workbench out of the main path and position it as a targeted post-pass repair tool

## Non-Goals

- This redesign does not introduce a full DAW-style timeline editor
- This redesign does not make Segment Workbench a first-class step in the main rail
- This redesign does not allow unrestricted full dubbed-video review before payment
- This redesign does not change core billing rules beyond how preview/review access is presented

## Product Entry

### Landing Page

The landing page should be thoroughly redesigned in a dark theme.

It should be:

- concise
- high-confidence
- upload-first
- visually calmer than the current product pages

The current landing page is too complex and does not make the primary idea prominent enough. The redesign should take inspiration from the concise feel of the reference at `http://127.0.0.1:3000/`, especially:

- one dominant action
- very little above-the-fold competition
- immediate clarity about what the product does

### Entry Flow

The first flow should be:

1. upload source video
2. choose target language
3. choose mode

Mode choice should happen **after** upload and target-language selection, not before.

### Mode Choice Presentation

Mode choice should use a side-by-side comparison panel with two options:

- **Automation**
- **Studio Control**

Automation should be the default, simpler path. Studio Control should be presented as the more detailed workflow for users who want review and refinement before purchase.

## Workspace Architecture

Studio Control should use one persistent dark-theme workspace rather than multiple disjoint screens or a wizard that changes UI paradigms between steps.

### Primary Layout

The workspace should have four structural zones:

1. **Top media area**
2. **Left step rail**
3. **Center step workspace**
4. **Adaptive right context rail**

There should also be a **sticky bottom-right action bar** for progression actions.

### Top Media Area

The top media area should persist across all Studio Control steps.

It should include:

- an original-audio waveform/player
- range-based playback selection on the waveform
- step-specific overlays on a single shared master waveform

After Step 4, a second player for TTS output should appear below the original player.

The original and TTS players should use **exclusive playback**:

- if the user plays the original player, the TTS player pauses
- if the user plays the TTS player, the original player pauses
- each player keeps its own paused position

This avoids chaotic simultaneous audio while still supporting efficient comparison.

### Shared Waveform Model

The waveform should be one stable master waveform with overlays that change by step.

Examples:

- Step 1: speaker and segment overlays
- Step 2: transcript-linked ranges
- Step 3: translation-linked ranges
- Step 4: TTS-control and review markers

This keeps orientation stable while letting the workspace surface the right review context at each stage.

### Left Step Rail

Studio Control should use a vertical step rail on the left. This is more suitable than a horizontal bar because it can display:

- step labels
- current step
- completed steps
- steps waiting for processing
- steps ready for review
- steps that need attention

The left rail should feel like a professional workflow spine, not a decorative nav list.

### Right Context Rail

The right rail should be **adaptive**, not permanently dense.

It should appear when useful, and its contents should change by step. It may show:

- selected speaker context
- selected segment metadata
- flagged items
- job state
- preview/payment readiness
- delivery/export readiness

The right rail must support the current task, not compete with it.

### Action Bar

Each review step should end in a sticky bottom-right action bar with explicit progression controls. The standard action family should be:

- `Back`
- `Save draft`
- `Approve and continue`

This gives the workspace a stable review rhythm.

## Workflow Model

Studio Control should use an **open workspace with checkpoint gates**.

That means:

- all major steps belong to one persistent workspace
- steps unlock in order
- earlier approved steps remain revisitable
- the user is guided, but not trapped

### Draft and Approval Behavior

Edits within a step should:

- auto-save as draft
- remain available when the user returns
- not automatically advance the workflow

A step only advances when the user explicitly chooses `Approve and continue`.

### Processing Behavior

After the user approves a step, the next step should start processing automatically.

While the next step is running:

- the previously approved step remains visible
- a clear processing banner/state is shown
- when the next step is ready, the center panel transitions into the next review step

This keeps the experience continuous instead of jarring.

## Step Design

### Prepare

Before review begins, the system automatically performs:

- upload ingest
- audio extraction
- separation

The user does not review this as a formal checkpoint step. It is preparation for Step 1.

### Step 1: Diarization + Segmentation

This is the first formal checkpoint.

When diarization and segmentation complete, the workflow pauses for user review.

The waveform overlay should use two stacked lanes:

- top lane = speakers
- bottom lane = segments

Users must be able to:

- add speakers
- delete speakers
- merge a speaker with the previous or next speaker
- drag segment boundaries to adjust ranges

This step is for structural correctness of who is speaking and where the timing units should be.

### Step 2: Transcription Review

After Step 1 approval, transcription runs automatically. Once transcription is ready, the workflow pauses again.

The top waveform remains present.

The center panel should use a hybrid reading/editing layout:

- left side = continuous reading view
- right side = selected segment editor

The user should be able to read the flow naturally while still editing segment-anchored content precisely.

### Step 3: Translation Review

After Step 2 approval, translation runs automatically. Once ready, the workflow pauses for translation review.

This step should use the same hybrid structure as transcription review:

- left side = continuous reading view
- right side = selected segment editor

This keeps the mental model stable while shifting the review focus from source transcript to translated result.

### Step 4: Voice + TTS Controls

After Step 3 approval, voice and TTS-control preparation runs automatically. Once ready, the workflow pauses for voice and expression review.

Step 4 is intentionally split into two layers:

1. **speaker-level voice assignment**
2. **segment-level expression/control tag review**

#### Voice Assignment Model

Voice choice is made at the **speaker level across the entire dubbing range**. It is not a per-segment voice-selection workflow.

Users should be able to choose from:

- selected voice
- adopted/original-voice path
- uploaded voice sample

The exact UI wording can evolve, but the behavioral rule must stay: voice assignment is stable per speaker.

#### Segment-Level TTS Control Model

Other TTS controls are reviewed at the **segment level**.

Examples include:

- emotion
- tone
- delivery style
- other expressive tags

The system should auto-generate these tags first. Users should only need to change the segments that seem wrong.

#### Layout

Step 4 should use:

- top section = speaker-level voice assignment
- bottom section = continuous script + selected segment tag editor

This keeps speaker casting and line-level expressive review in one coherent step without hiding one inside nested tabs.

#### TTS Review Player

After Step 4, the top media area should include a second TTS player beneath the original player so users can compare source audio and generated output.

## Review Results

After Step 4 is approved, the system generates the first dubbed pass and sends the user to a **Review Results** screen.

This is not full unrestricted delivery. It is a controlled inspection surface.

### Purpose

Review Results should help users decide whether:

- the job is good enough to buy
- they need to go back to an earlier structured step
- they need local surgical repairs through Segment Workbench

### Allowed Actions

From Review Results, users should be able to:

- review sample output
- inspect a stitched preview reel
- inspect flagged segments
- inspect user-selected ranges
- compare original and TTS audio
- jump back to any earlier Studio Control step
- open Segment Workbench
- continue toward payment and unlock

### Flagged Segments

The flagged-segment list should include **both**:

- system-detected likely issues
- user-marked `Needs work` segments

System-detected issues may include:

- timing mismatch risk
- low confidence
- awkward duration
- unusual control-tag outcomes

### Preview Media Access Rules

Before payment, users must **not** receive unrestricted access to the final dubbed result.

They may review:

- a sample preview
- a stitched preview reel
- flagged segments
- selected ranges
- original vs TTS audio comparison

They may not access:

- unrestricted full dubbed video playback
- final export/download assets
- the complete uninterrupted deliverable

This controlled-review model protects the commercial value of payment while still giving enough confidence to purchase.

### Sample Preview and Stitched Reel

Studio Control should keep the sample-preview concept for consistency with Automation mode.

The difference is that Studio Control gets additional review power on top of that:

- sample preview
- stitched preview reel
- flagged segment inspection
- selected-range inspection

The stitched reel should be:

- system-generated by default
- user-adjustable if needed

The default reel should use a hybrid selection strategy:

- broad coverage across the content
- plus higher-risk or more informative moments

Watermarking may still be retained as a support safeguard, but the primary protection should be **access gating**, not watermarking alone.

## Segment Workbench

Segment Workbench should be repositioned as a post-Step-4 advanced tool, not a main step.

### Purpose

Its purpose is local downstream repair, not structured upstream correction.

Users should go back to earlier steps when the problem is structural:

- speaker attribution
- segmentation
- transcript
- translation
- speaker-level voice choice
- globally wrong TTS-control defaults

Users should use Segment Workbench when the problem is local:

- one or a few awkward lines
- one line needs another regeneration
- one line needs expression refinement
- one line needs a precise repair without disturbing broader approved work

### Entry Points

From Review Results, users should be able to enter Segment Workbench through:

- a general `Refine segments` action
- direct entry from flagged segments

This provides both broad and surgical entry paths.

## Payment Boundary

The redesign must preserve a clear value boundary between review and delivery.

### Before Payment

Users can:

- assess quality
- review limited preview content
- inspect likely problems
- perform refinements

### After Payment

Users unlock:

- full continuous dubbed playback
- full mixed audio playback
- final export assets

This distinction must remain obvious in both the Review Results screen and any later export/delivery screens.

## Visual Design Direction

The full experience should be redesigned into a cohesive dark-theme system.

### Landing

The landing page should feel:

- concise
- controlled
- premium
- immediately understandable

It should not feel like a dashboard before the user has even started a job.

### Studio Control

The Studio Control workspace should feel:

- dense but calm
- operational
- trustworthy
- professional

It should look more like a localization studio than a collection of generic product cards.

### General UI Principles

- strong hierarchy
- restrained accent use
- minimal decorative clutter
- clear active step and active task focus
- visual consistency across Automation and Studio Control entry points
- dark theme across landing and studio surfaces

## Error Handling and Recovery Expectations

The redesigned workflow should make failure states legible.

Examples:

- if a processing step fails, the user should see which step failed
- the user should know whether they can retry or revise inputs
- if preview generation is incomplete, the user should understand what is still pending
- if review results are limited because content is still processing, that should be explicit

These states should be designed as first-class workflow moments, not buried in generic alerts.

## Testing and Validation Expectations

Implementation should verify:

- concise landing flow and dark-theme mode-choice path
- step-gated Studio Control navigation
- persistent waveform behavior across steps
- exclusive original/TTS playback
- step-specific waveform overlays
- draft persistence within steps
- `Approve and continue` step progression
- paused review checkpoints after each processing stage
- Review Results access gating before payment
- jump-back behavior to earlier steps
- Segment Workbench entry from Review Results
- post-payment unlock of full playback and export

## Open Questions Resolved By This Spec

This spec intentionally resolves the following decisions so they do not stay ambiguous in implementation:

- mode choice happens after upload and target-language selection
- Studio Control uses a left step rail, not a top wizard bar
- the workspace uses one master waveform with step-specific overlays
- original and TTS players are exclusive, not simultaneous
- steps auto-save drafts but require explicit approval to advance
- processing continues automatically after approval
- Step 1 uses two timeline lanes
- Steps 2 and 3 use continuous-reading plus selected-segment editing
- Step 4 uses speaker-level voice assignment and segment-level expressive controls
- Review Results uses controlled preview access, not unrestricted final playback
- Segment Workbench is mainly post-Step-4 and post-pass

## Implementation Boundary

This document defines the product and workflow redesign. It does not define the detailed task breakdown. That belongs in the implementation plan created after user review of this spec.
