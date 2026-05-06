# VoxDubbing Implementation Backlog

## 1. Purpose

This document converts the current product and UX design into an implementation backlog.

It is intended to help sequence work across:

- frontend
- backend
- payments
- storage/retention
- product operations

This is not a sprint board. It is a product implementation roadmap with dependency-aware phases.

## 2. Guiding Build Strategy

The product should be built in layers:

1. foundation and shared system concerns
2. anonymous core job experience
3. Studio Control review tools
4. pricing/payment/credits
5. cloning and saved assets
6. multilingual UI hardening
7. legal/compliance completion

Recommended principle:

- get the end-to-end anonymous standard workflow stable first
- then add precision tools
- then add premium and persistent features

## 3. Phase Overview

### Phase 0: Design-to-Build Foundation

Goal:

- align repo structure, product state model, and shared UI/system primitives before building major screens

### Phase 1: Anonymous Core Workflow

Goal:

- make the main non-account dubbing flow usable end to end

### Phase 2: Studio Control Core

Goal:

- allow speaker review, script review, and selective workflow control

### Phase 3: Segment Workbench

Goal:

- allow targeted segment repair without changing the whole workflow model

### Phase 4: Payment, Credits, and Unlocking

Goal:

- make preview-before-payment commercially complete

### Phase 5: Voice Cloning and Voice Library

Goal:

- support temporary anonymous cloning and persistent registered cloning

### Phase 6: Multilingual UI Completion

Goal:

- make the full product properly localizable and usable across multiple UI languages

### Phase 7: Legal, Retention, and Operational Hardening

Goal:

- finalize trust, policy, and lifecycle behavior

## 4. Detailed Backlog by Phase

## Phase 0: Design-to-Build Foundation

### Frontend

- define app routing structure
- define global layout shell
- define job workspace tab structure
- define shared design tokens or UI primitives
- define i18n string-key architecture from day one

### Backend / Product Model

- define product job state model
- define distinction between:
  - UI language
  - source language
  - target language
- define anonymous vs registered capability flags
- define preview lock vs unlock states

### Data Model

- model job
- model job mode:
  - instant
  - studio
- model entitlement state
- model preview state
- model clone persistence mode:
  - temporary
  - saved

### Deliverables

- app shell
- route map
- state machine draft
- translation key structure

## Phase 1: Anonymous Core Workflow

### Goal

Ship a usable first end-to-end experience for:

- upload
- automatic processing
- preview
- payment gate placeholder or later real integration
- export unlock behavior

### Frontend backlog

- landing page
- upload/new job page
- overview/progress workspace tab
- preview/export screen
- anonymous session continuity
- retention countdown display

### Backend backlog

- create anonymous job
- upload handling
- job state transitions
- preview generation state exposure
- final result lock/unlock flag
- 24-hour expiry support

### Product behavior backlog

- estimated dubbed duration display
- estimated price display
- watermarked preview display state
- locked final-result state

### Milestone outcome

Anonymous user can:

- upload a video
- run automatic dubbing
- receive preview
- see locked full result state

## Phase 2: Studio Control Core

### Goal

Add key review checkpoints without breaking the simple default flow.

### Frontend backlog

- Speakers tab
- Script tab
- studio/instant mode branching in UI
- checkpoint status banners
- review-required state handling

### Speakers backlog

- waveform review view
- speaker cards
- speaker count adjustment UI
- speaker sample region editing
- speaker rename / type tags

### Script backlog

- transcript display
- translated text display
- selective dub scope controls
- optimized segment list display
- split/merge controls for Studio Control

### Backend backlog

- endpoints/state for review checkpoints
- persistent user adjustments for:
  - speaker count
  - speaker regions
  - selective dubbing scope
  - segment split/merge decisions

### Milestone outcome

Studio Control user can:

- review speakers
- review script and segmentation
- selectively dub regions
- continue workflow

## Phase 3: Segment Workbench

### Goal

Allow targeted regeneration and approval for difficult segments.

### Frontend backlog

- Segment Workbench tab
- segment browser
- selected segment detail view
- regenerate/compare/approve UX

### Segment editing backlog

- transcript correction override field
- translation override field
- segment-specific voice override
- segment-specific TTS control tags
- version comparison UI

### Backend backlog

- per-segment override storage
- per-segment regeneration endpoint/workflow
- version history for segment attempts
- approved segment state

### Milestone outcome

User can:

- open a problematic segment
- adjust targeted inputs
- regenerate only that segment
- compare versions
- approve it and return

## Phase 4: Payment, Credits, and Unlocking

### Goal

Make the preview-before-payment product commercially complete.

### Frontend backlog

- payment summary panel
- watermarked preview messaging
- unlock CTA
- credit application summary
- billing/credits page

### Backend backlog

- charge calculation by dubbed duration
- cloning charge calculation
- credits application logic
- unlock state after successful settlement
- Stripe Checkout session creation
- Stripe success/cancel handling

### Registered billing backlog

- credit balance storage
- credit transaction ledger
- credit pack purchase flow
- billing history view

### Product rules to implement

- final charge based on dubbed duration
- credits usable for all charges
- unlock immediately if credits fully cover cost

### Milestone outcome

User can:

- preview result
- see final price
- apply credits if eligible
- pay remaining amount
- unlock full result

## Phase 5: Voice Cloning and Voice Library

### Goal

Support current-job anonymous clones and persistent registered clones.

### Frontend backlog

- clone source chooser
  - source speaker
  - uploaded sample
  - recorded sample
- clone pricing disclosure
- clone quality warning UI
- temporary clone messaging for anonymous users
- saved voice library page for registered users

### Backend backlog

- temporary anonymous clone lifecycle
- registered saved clone lifecycle
- clone metadata model
- voice library storage and retrieval
- clone deletion behavior

### Studio Control integration

- per-speaker clone flow
- clone fallback to catalog voice
- clone eligibility feedback

### Milestone outcome

Anonymous user can:

- clone for current job only

Registered user can:

- save and reuse clones across jobs

## Phase 6: Multilingual UI Completion

### Goal

Make the entire product properly internationalized.

### Frontend backlog

- global UI language switcher
- locale-aware routing or locale preference
- extract all UI strings to translation keys
- localize:
  - landing
  - job workspace
  - preview/payment
  - billing
  - legal navigation

### UX hardening backlog

- label expansion handling
- multiline button/header tolerance
- CJK transcript layout checks
- mixed-language rendering checks

### Backend / system backlog

- locale persistence per session/user
- locale-aware formatting helpers

### Milestone outcome

User can:

- use the product UI in supported locales independently of dubbing target language

## Phase 7: Legal, Retention, and Operational Hardening

### Goal

Finish the trust and policy layer so the product is launch-ready.

### Legal/product backlog

- terms page content
- privacy policy content
- acceptable use policy content
- voice cloning policy content
- copyright/rights notice

### Retention backlog

- scheduled deletion for anonymous jobs
- deletion countdown UX
- expired state UX
- temporary clone deletion with job cleanup

### Operational backlog

- support flow for payment failure
- support flow for failed jobs
- abuse-prevention rules for preview generation and cloning
- logging/audit basics for payments and unlocks

### Milestone outcome

The product clearly communicates:

- what is deleted
- what is saved
- what is paid for
- what rights/responsibilities users have

## 5. Cross-Cutting Systems

These need to be handled across multiple phases, not treated as one-off tasks.

### A. State Machine

Needs shared design across frontend and backend for:

- job processing
- review checkpoints
- preview readiness
- payment states
- unlock states
- expiry

### B. Internationalization

Must start in Phase 0 and continue through all UI work.

### C. Entitlements

Need a consistent application-level model for:

- anonymous vs registered
- temporary vs saved clones
- locked vs unlocked outputs
- credits vs cash settlement

### D. Media Retention

Retention is not a final-phase afterthought. It affects:

- storage
- asset lifecycle
- user messaging
- billing expectations

## 6. Recommended Build Order Within Frontend

Suggested screen order:

1. app shell and top navigation
2. upload/new job
3. job overview/progress
4. preview/export locked state
5. speakers
6. script/segmentation review
7. segment workbench
8. billing/credits
9. voice library

## 7. Recommended Build Order Within Backend

Suggested backend order:

1. job/product state model
2. anonymous job lifecycle
3. preview/result lock model
4. review checkpoint persistence
5. segment override persistence
6. charge calculation model
7. credit ledger
8. clone lifecycle model
9. retention cleanup logic

## 8. Suggested Milestone Releases

### Milestone A

Anonymous automatic workflow with preview and locked full result

### Milestone B

Studio Control with speaker/script review

### Milestone C

Segment Workbench

### Milestone D

Payments, credits, and unlock

### Milestone E

Voice cloning and voice library

### Milestone F

Multilingual UI completion

### Milestone G

Legal/retention launch hardening

## 9. Highest-Risk Areas

These are the biggest execution risks:

1. letting Studio Control become too dense
2. inconsistent entitlement rules between anonymous and registered users
3. payment/unlock bugs causing trust damage
4. clone persistence rules becoming confusing
5. multilingual UI retrofitting too late

## 10. Recommended Immediate Next Build Step

If we follow the current design strictly, the best immediate implementation step is:

- **Phase 0 + Phase 1 foundation work**

That means:

- define the product state model
- define app routing and workspace shell
- build upload/new job
- build overview/progress
- build preview/export locked state

That will create the stable base we need before the more complicated Studio Control tools.
