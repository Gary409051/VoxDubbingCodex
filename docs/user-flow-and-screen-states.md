# VoxDubbing User Flow and Screen States

## 1. Purpose

This document converts the product UX spec into:

- concrete user flows
- screen transitions
- state logic
- gating behavior
- recovery paths

It is intended to guide:

- product design
- frontend design
- backend orchestration
- payment and job-state logic
- multilingual UI behavior

## 2. Primary Experience Model

The product has one core object:

- a **job**

Everything the user does belongs to a job:

- upload
- analysis
- review
- preview
- payment
- export

The product should avoid scattering work across too many pages. The user should feel like they are moving through a guided workspace rather than getting sent to unrelated tools.

The product must also distinguish clearly between:

- UI language
- source media language
- target dubbing language

## 3. Primary User Flows

There are four major flows:

1. Anonymous Instant Dub
2. Anonymous Studio Control
3. Registered Standard Use
4. Registered Voice Cloning Flow

---

## 4. Flow A: Anonymous Instant Dub

### Goal

Let a new user get to a preview and payment with minimal friction.

### Flow

1. Land on homepage
2. Upload video
3. Choose target language
4. Select `Instant Dub`
5. View estimated cost and retention notice
6. Start processing
7. Wait while automatic workflow runs
8. Preview sample is generated
9. Review preview
10. Pay through Stripe Checkout
11. Unlock full result
12. Download result
13. Job expires after 24 hours

### Main screens

- Landing
- Upload
- Job Overview / Processing
- Preview and Payment
- Export

### State transitions

`landing -> upload -> job_created -> processing -> preview_ready -> payment_pending -> unlocked -> expired`

---

## 5. Flow B: Anonymous Studio Control

### Goal

Let a user perform selective review and control without forcing registration, including current-job voice cloning and targeted segment refinement.

### Flow

1. Land on homepage
2. Upload video
3. Choose target language
4. Select `Studio Control`
5. Start initial processing
6. System pauses after speaker analysis
7. User reviews speakers
8. User optionally adjusts:
   - speaker count
   - speaker regions
   - dubbing scope
   - per-speaker catalog voice
   - cloning source
9. User reviews transcript and segmentation checkpoints
10. User reviews translation and TTS controls
11. User optionally opens Segment Workbench for targeted fixes
12. User continues workflow
13. System completes dubbing preview
14. Preview sample is generated
15. User reviews watermarked preview
16. User pays
17. Full result unlocks
18. Download available for 24 hours

### Main screens

- Landing
- Upload
- Job Overview
- Speaker Review
- Scope and Voice Control
- Transcript and Segmentation Review
- Segment Workbench
- Preview and Payment
- Export

### State transitions

`landing -> upload -> job_created -> initial_processing -> review_required -> review_applied -> script_review -> segment_workbench_optional -> final_processing -> preview_ready -> payment_pending -> unlocked -> expired`

---

## 6. Flow C: Registered Standard Use

### Goal

Support repeat users with saved history and optional credits while keeping the core flow familiar.

### Flow

1. Sign in
2. Upload video
3. Choose target language
4. Select mode
5. Start job
6. Complete workflow
7. Preview sample
8. Credits auto-apply if available
9. If needed, user pays remainder
10. Full result unlocks
11. Result appears in job history

### Main screens

- Dashboard
- Upload
- Job Workspace
- Preview and Payment
- Export

### State transitions

`dashboard -> upload -> job_created -> processing/review -> preview_ready -> payment_pending_or_credit_settlement -> unlocked -> archived`

---

## 7. Flow D: Registered Voice Cloning

### Goal

Allow premium users to clone one or more speaker voices as part of a controlled workflow.

### Flow

1. Sign in
2. Create Studio Control job
3. Reach Speaker Review or Voice Assignment
4. Choose `Clone voice` for one or more speakers
5. User chooses clone source:
   - detected source speaker
   - uploaded or recorded sample
6. System evaluates whether source audio is sufficient
7. User provides additional reference audio if needed
8. System shows cloning charge and consent
9. User confirms cloning
10. System creates clone and assigns it to speaker
11. Workflow continues
12. Preview sample generated
13. User pays for dubbing and any remaining charges
14. Full result unlocks
15. Cloned voice remains in account library

### Main screens

- Dashboard
- Upload
- Speaker Review
- Voice Assignment
- Clone Voice Modal / Flow
- Preview and Payment
- Export

### State transitions

`dashboard -> upload -> initial_processing -> review_required -> voice_clone_gate -> clone_ready -> final_processing -> preview_ready -> settlement -> unlocked`

---

## 8. Global Navigation Model

## 8.1 Top-Level Pages

Recommended top-level pages:

- Home
- Pricing
- Sign In
- Dashboard
- Job Workspace
- Legal pages

Anonymous users do not need a dashboard before creating a job.

UI language selector should be available globally, independent from job language controls.

## 8.2 Job Workspace Tabs

Each job should live inside one workspace with stable tabs:

1. Overview
2. Speakers
3. Script
4. Segment Workbench
5. Preview and Export

This lets users revisit previous steps without feeling lost.

---

## 9. Screen States by Page

## 9.1 Landing Page States

### Default

Show:

- core value proposition
- upload CTA
- mode explanation
- pricing explanation
- account-optional reassurance
- UI language switcher

### Returning visitor

Show:

- resume recent job if session still valid
- sign-in prompt if user has account history

### Error

If site issue or unsupported browser:

- show clear explanation
- keep upload CTA disabled if necessary

---

## 9.2 Upload Page States

### Empty

Show:

- file upload zone
- UI locale remains independent from source/target language selectors
- target language selector
- mode selector
- estimated pricing note

### File selected

Show:

- filename
- duration if available
- source language mode
- target language
- mode summary

### Validation error

Examples:

- unsupported file type
- file too large
- upload failed

Show:

- plain-language error
- retry option

### Ready to submit

Primary action:

- Start Dubbing

---

## 9.3 Job Overview States

### Queued

Show:

- upload completed
- waiting to begin processing

### Processing

Show:

- current stage
- completed stages
- estimated remaining time
- whether the workflow will pause for review

### Review required

Only for Studio Control or when system confidence is low.

Show:

- clear message:
  - “We found speakers and need your confirmation before continuing.”

Primary action:

- Review Speakers

### Final processing

Show:

- review already applied
- workflow continuing

### Preview ready

Show:

- success summary
- preview CTA

### Error

Show:

- what failed
- whether retry is possible
- whether user will be charged

---

## 9.4 Speaker Screen States

### Loading

Show:

- waveform skeleton
- speaker cards loading

### Auto-detected review

Show:

- waveform with color-coded segments
- speaker cards
- system confidence note if useful
- clone source options for each speaker

### User editing

Show:

- active selection state
- selected speaker
- editable boundaries
- undo/redo if implemented

### Review dirty

When user changes something but has not applied it yet:

- highlight unsaved changes
- show `Apply and Refresh`

### Review applying

Show:

- speaker refinement running
- prevent conflicting edits until refresh completes

### Review applied

Show:

- refreshed waveform
- success confirmation
- Continue button

### Locked clone option

When cloning is unavailable for quality or system reasons:

- explain why cloning cannot proceed
- offer catalog voice fallback

---

## 9.5 Script Screen States

### Auto-generated transcript available

Show:

- source transcript
- translated transcript
- speaker labels
- dubbing regions
- multilingual rendering support for mixed-language content

### Scope editing

Allow:

- selecting regions
- choosing:
  - dub
  - keep original
  - exclude

### Partial dub configured

Show:

- summary of dubbed versus untouched regions

### Segmentation editing

Allow:

- review optimized dubbing segments
- split segment
- merge neighboring segments
- open segment workbench for deeper fixes

### Read-only

For Instant Dub:

- simpler transcript summary only

---

## 9.6 Segment Workbench States

### Closed

Show:

- no active segment selected
- guidance that Segment Workbench is for targeted fixes only

### Segment selected

Show:

- source transcript for segment
- corrected transcript
- translation
- speaker assignment
- voice assignment
- TTS control tags
- regenerate controls
- layout that tolerates multilingual text expansion

### Regenerating

Show:

- progress indicator for single-segment regeneration

### Comparison ready

Show:

- previous version
- current version
- approve / retry actions

### Approved

Show:

- segment marked ready
- return to main workflow CTA

---

## 9.7 Voice Assignment Screen States

### Auto-cast default

Show:

- suggested voice per speaker
- confidence or rationale hint

### User selecting catalog voice

Show:

- searchable or filterable catalog
- preview controls
- confirm assignment action

### Clone gated

Anonymous user may clone for current job only:

- explain temporary retention
- offer sign-up if user wants to save cloned voices

### Clone eligibility check

Show:

- whether source audio seems sufficient
- prompt for additional sample if needed
- clone source choice:
  - detected source speaker
  - uploaded sample
  - recorded sample

### Clone running

Show:

- cloning in progress
- expected wait time if possible

### Clone ready

Show:

- cloned voice assigned
- saved in user library for registered users
- marked temporary for anonymous users

### Clone failed

Show:

- reason
- fallback to catalog voice

---

## 9.8 Preview and Payment Screen States

### Preview generating

Show:

- preview generation status

### Preview ready

Show:

- dubbed sample player
- original sample player
- A/B comparison
- preview notes
- final charge
- watermark on preview sample
- locale-aware pricing and duration formatting

### Credits applied

Registered users only.

Show:

- original price
- credits used
- remaining payment

### Fully covered by credits

Show:

- no payment required
- Unlock button

### Payment pending

Show:

- Stripe Checkout CTA

### Payment processing

Show:

- waiting confirmation

### Payment failed or canceled

Show:

- neutral explanation
- retry payment CTA

### Payment success

Show:

- full result unlocked

---

## 9.8 Export Screen States

### Locked

Before payment:

- show preview only
- show locked final result messaging

### Unlocked

After successful payment:

- full video player
- download CTA
- expiry countdown if anonymous

### Expiring soon

Show:

- clear countdown
- reminder to download

### Expired

Show:

- result removed
- create new job CTA

---

## 10. Job State Machine

The backend and UI should share a stable mental model.

Recommended top-level job states:

- `created`
- `uploading`
- `uploaded`
- `processing_initial`
- `review_required`
- `review_in_progress`
- `processing_final`
- `preview_generating`
- `preview_ready`
- `payment_pending`
- `payment_processing`
- `unlocked`
- `expired`
- `failed`

Recommended supporting flags:

- `is_anonymous`
- `mode = instant | studio`
- `clone_requested`
- `credits_applied`
- `payment_required`
- `full_result_available`

---

## 11. Gating and Decision Rules

## 11.1 Mode Gate

If user picks Instant Dub:

- skip manual review screens unless system confidence is unusually low and intervention is necessary

If user picks Studio Control:

- always expose speaker and scope review before final processing

## 11.2 Account Gate

Anonymous users may:

- run standard workflows
- switch freely between Instant Dub and Studio Control
- preview
- pay once
- download within retention window
- clone voices within the current job

Anonymous users may not:

- buy credits
- retain assets permanently
- persist cloned voices across jobs

## 11.3 Payment Gate

Before successful settlement:

- expose only a watermarked preview sample
- do not expose full result playback or download

After successful settlement:

- unlock full result immediately

## 11.4 Retention Gate

Anonymous jobs:

- delete after 24 hours

Registered jobs:

- policy to be defined later, but should be longer-lived

Cloned voices:

- for anonymous users, remain only for the current job retention window
- for registered users, remain until the user deletes them

---

## 12. Critical UX Moments

These moments need especially good language and polish.

### 12.1 First Upload

The product must reassure users that:

- they do not need an account
- they will see a preview before paying

### 12.2 Review Pause

The product must explain:

- why the workflow paused
- what the user needs to do
- that rough correction is enough

### 12.3 Preview Before Payment

This is the trust hinge.

The product must show:

- the system has done real work
- the result is credible
- payment unlocks the full version, not an unknown future promise

### 12.4 Clone Gate

The product must avoid surprising the user.

Show clearly:

- cloning costs extra
- cloning quality depends on source/reference quality
- anonymous clones are temporary
- saved reusable clones require account

### 12.5 Expiry Warning

The product must remind anonymous users in time:

- before the result disappears

---

## 13. Suggested Copy Patterns

Use language that is clear and calm.

Good patterns:

- “No account required for standard dubbing.”
- “Preview first, pay only to unlock the full result.”
- “We found 3 speakers. Please confirm or adjust before we continue.”
- “Voice cloning requires an account and additional credits.”
- “This project will be deleted in 24 hours.”

Avoid:

- technical backend jargon
- overly legalistic language in core workflow
- vague progress states like “processing...”

---

## 14. Design Recommendations for V1

For V1, keep these flows strongest:

### Must feel polished

- Upload
- Processing overview
- Speaker review
- Transcript and segmentation review
- Segment Workbench for targeted fixes
- Preview and payment
- Export

### Can be simpler initially

- Detailed script editing
- Deep catalog browsing
- Complex voice library management

### Should not ship half-broken

- payment gating
- job expiry messaging
- clone gating logic

---

## 15. Next Design Deliverables

Recommended order:

1. Sitemap
2. Low-fidelity wireframes
3. Multilingual UI and localization state matrix by page
4. Pricing and payment rules spec
5. Data lifecycle and legal requirements spec
