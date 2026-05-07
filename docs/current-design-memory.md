# VoxDubbing Current Design Memory

## Purpose

This document is the compact memory snapshot of the current non-technical product design direction for VoxDubbing.

It summarizes the product model, UX rules, workflow decisions, and key policy choices that have already been agreed.

Related detailed documents:

- [product-ux-spec.md](/Users/garychu/Documents/Codex/2026-04-28/files-mentioned-by-the-user-chatgpt/product-ux-spec.md)
- [user-flow-and-screen-states.md](/Users/garychu/Documents/Codex/2026-04-28/files-mentioned-by-the-user-chatgpt/user-flow-and-screen-states.md)
- [sitemap-and-page-hierarchy.md](/Users/garychu/Documents/Codex/2026-04-28/files-mentioned-by-the-user-chatgpt/sitemap-and-page-hierarchy.md)
- [low-fi-wireframes.md](/Users/garychu/Documents/Codex/2026-04-28/files-mentioned-by-the-user-chatgpt/low-fi-wireframes.md)

## Core Product Direction

VoxDubbing is a no-subscription dubbing product built around:

- pay-as-you-go pricing
- optional prepaid credits
- preview before payment
- anonymous use for standard jobs
- deeper Studio Control for users who want precision

The product should feel:

- fast to start
- transparent about pricing
- trustworthy before payment
- powerful without feeling technical

Approved visual direction:

- studio-grade operational UI
- quiet, dense, and multilingual-safe
- professional localization workspace, not marketing-heavy creator software

Theme sentence:

- a professional localization studio with a fast front door and a calm finishing room

## Product Modes

### Instant Dub

Fast path:

- upload video
- choose target language
- automatic workflow runs
- preview sample generated
- user pays to unlock full result

### Studio Control

Advanced path:

- user can review key pipeline checkpoints
- user can adjust speaker structure
- user can adjust transcript and segmentation
- user can adjust translation and TTS controls
- user can choose voices and cloning options
- user can selectively dub only certain regions

Studio Control is not meant to force users through every step, but it must allow deliberate intervention when needed.

## Segment Workbench

Segment Workbench is an advanced tool inside Studio Control.

It is **not** the main workflow mode.

Purpose:

- let users repair only targeted problematic segments
- avoid turning the whole product into a segment-by-segment editing treadmill

Rules:

- base unit = optimized dubbing segment
- user may split/merge segments only in Studio Control
- user may regenerate individual segments in Segment Workbench

Per-segment controls may include:

- transcript correction override
- translation override
- speaker assignment override
- voice choice override
- TTS tone/emotion/control tags
- regenerate and compare

## User Types

### Anonymous Users

Anonymous users may:

- use Instant Dub
- use full Studio Control
- preview results
- pay for one-off jobs
- download results during retention window
- use voice cloning within the current job

Anonymous users may not:

- hold credits
- persist cloned voices across jobs
- retain permanent account assets

Anonymous cloned voices are temporary and deleted with job retention.

### Registered Users

Registered users may:

- buy and hold credits
- use Studio Control and cloning
- save cloned voices
- reuse saved cloned voices across jobs
- access billing history and longer-lived account assets

Registered cloned voices persist until the user deletes them.

## Voice Cloning Policy

Voice cloning is allowed in Studio Control for both anonymous and registered users.

Difference:

- anonymous clones are temporary and job-scoped
- registered clones can be saved and reused

Cloning sources supported:

1. clone from detected source speaker audio
2. clone from uploaded reference audio
3. clone from recorded reference audio

If cloning quality is weak, the product should offer catalog voice fallback.

## Pricing Policy

Pricing model:

- pay-as-you-go by dubbed duration
- optional prepaid credits
- credits can be used for all charges, including cloning

Preview/payment model:

- preview first
- payment unlocks the full watermark-free result

Voice cloning:

- charged as an additional premium feature

## Preview Policy

Preview exists before payment and acts as the trust hinge of the product.

Rules:

- preview sample is watermarked
- full unlocked export is watermark-free

Preview duration rule:

- if dubbed duration is 20 seconds or less:
  - preview = max(6 seconds, 50 percent of dubbed duration), capped by total dubbed duration
- if dubbed duration is more than 20 seconds:
  - preview = 10 seconds

Preview should be representative, not merely the first segment.

## Retention Policy

Standard job data:

- automatically deleted after 24 hours

Anonymous temporary clones:

- deleted with the job lifecycle

Registered saved cloned voices:

- remain until the user deletes them

## Main Workflow Model

The product is centered around one object:

- the job

Recommended main job tabs:

1. Overview
2. Speakers
3. Script
4. Segment Workbench
5. Preview & Export

This keeps the whole experience inside one coherent workspace rather than scattering it across unrelated tools.

## Review Checkpoints in Studio Control

Studio Control should support review at these key checkpoints:

1. Speaker Review
   - speaker count
   - speaker regions
   - speaker labels
   - narrator/system voice tagging

2. Transcript and Segmentation Review
   - source transcript
   - corrected transcript
   - optimized dubbing segments
   - split/merge where needed

3. Translation and Voice Review
   - translated text
   - selective dubbing scope
   - voice assignment
   - cloning choices
   - TTS controls

4. Preview Review
   - watermarked preview
   - payment summary
   - unlock decision

## Multilingual UI Requirement

Multilingual UI is a first-class product requirement.

The product must distinguish between:

- UI language
- source language
- target dubbing language

Requirements:

- all visible UI strings must be localizable
- pricing, durations, dates, and times must be locale-aware
- transcript and editor screens must support mixed-language content
- layouts must tolerate longer translated labels
- CJK and Latin text must render comfortably side by side
- architecture should not block future RTL support

Recommended visible product behavior:

- UI language switcher in global navigation
- UI locale independent from dubbing target language

## UX Principles

The current agreed product principles are:

1. show value before asking for commitment
2. do not require account creation for standard dubbing
3. keep automation as the default path
4. reveal complexity only when needed
5. show pricing early
6. preview before payment
7. keep premium features optional and justified
8. support multilingual UI from the start

## IA and Navigation Direction

Top-level product surfaces:

- Home
- Pricing
- Sign In / Register
- Upload / New Job
- Job Workspace
- Credits & Billing
- Voice Library
- Legal pages

Anonymous users do not need a dashboard before creating a job.

Registered users additionally benefit from:

- dashboard
- credits/billing
- voice library
- account management

## Wireframe Priorities

The low-fi wireframe set currently covers:

1. Home
2. Upload / New Job
3. Job Workspace Overview
4. Speakers
5. Script / Segmentation Review
6. Segment Workbench
7. Preview & Export

The most complexity-sensitive screens are:

- Speakers
- Script / Segmentation Review
- Segment Workbench

These need the most careful simplification and iteration before visual design.

## Current Design Tension to Watch

The biggest product risk is not lack of capability. It is over-density.

Specifically:

- Speakers can become too complex
- Script can carry too many responsibilities
- Segment Workbench can become too technical

So the ongoing design goal is:

- keep the default path simple
- keep advanced control available
- never make the whole product feel like a professional editing suite unless the user chooses to go deeper
