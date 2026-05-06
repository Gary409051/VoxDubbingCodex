# Product Acceptance Test Plan

## Purpose

This document defines the manual product acceptance test for the current VoxDubbing product surface.

The goal is to verify that the product is coherent across the complete user journey:

1. enter product
2. create job
3. review / refine
4. preview
5. pay / unlock
6. export
7. account / wallet / saved voices

This is a product-level acceptance pass, not a backend-only pipeline test.

## Current product assumptions

This acceptance plan reflects the current implementation state:

- frontend app exists in `frontend/`
- anonymous and account-backed jobs are both supported
- account identity is currently a lightweight **account key session**, not full auth
- payment flow supports:
  - Stripe-shaped checkout
  - mock/manual completion path for local/dev verification
- credits wallet, credit packs, saved voices, Studio Control, and Segment Workbench are implemented

## Test environment

Recommended environment:

- backend API running on `http://127.0.0.1:8000`
- frontend app running on `http://127.0.0.1:5173`
- clean browser session for anonymous flow
- second pass with remembered account session for registered/account flow

Suggested media fixtures:

- short single-speaker clip
- short multi-speaker clip
- one clip long enough to exercise preview + payment + export
- one clip suitable for source-speaker voice save / reuse

## Exit criteria

The product acceptance test is considered ready to pass when:

- all core scenarios below can be completed end-to-end
- no blocking navigation dead ends appear
- no core action silently fails
- payment/unlock/export flow is understandable
- retention expectations are visible to the user
- multilingual UI switching remains usable on the tested surfaces

## Scenario 1: Anonymous Instant Dub

### Steps

1. Open home page.
2. Confirm navigation shows Upload, Pricing, Terms, Privacy, Disclaimer.
3. Start a new job without signing in.
4. Upload a video.
5. Choose target language.
6. Keep workflow in `Instant Dub`.
7. Submit job.
8. Verify workspace opens with anonymous access token in URL.
9. Wait for progress to advance.
10. Open Preview.

### Expected result

- upload form works without account
- retention is shown as temporary / 24h
- preview eventually appears
- preview is presented as watermarked
- full result is locked before payment
- completion checklist updates meaningfully

## Scenario 2: Anonymous Studio Control

### Steps

1. Start a new anonymous job.
2. Choose `Studio Control`.
3. Open `Speakers`.
4. Open `Script`.
5. Open `Workbench`.

### Expected result

- user can review speakers without account
- user can review script / translated segments
- user can mark segments:
  - unreviewed
  - approved
  - needs work
- user can filter by review status
- user can navigate filtered queue with:
  - buttons
  - keyboard shortcuts
- workbench opens and can save draft

## Scenario 3: Segment Workbench refinement

### Steps

1. From Script, open a segment in Workbench.
2. Edit corrected text.
3. Edit translated text.
4. Change emotion / tone hints.
5. Save draft.
6. Regenerate from translation or dub.
7. Apply to final mix.
8. Mark approved and move to next.

### Expected result

- workbench shows source of each active control:
  - automatic
  - manual override
- reset controls work
- history is recorded
- A/B comparison is visible
- `Apply and next` / `Approve and next` work

## Scenario 4: Segment split / merge

### Steps

1. Open a segment in Workbench.
2. Split at a valid time.
3. Reopen affected segments.
4. Merge with previous or next.

### Expected result

- split and merge succeed
- affected segments requeue cleanly
- stale workbench state does not cling to reshaped segments

## Scenario 5: Review completion flow

### Steps

1. Mark some segments `Needs work`.
2. Verify Overview and Script show review completion and remaining review items.
3. Use:
   - `Resume review`
   - `Open next needs work`
   - `Open next unreviewed`
4. Finish all review items.

### Expected result

- Overview, Script, and Workbench stay in sync
- review mode banner appears when relevant
- all-review-complete state appears when queue is cleared

## Scenario 6: Preview, payment, unlock

### Steps

1. Reach a job with preview ready.
2. Open Preview.
3. Review checklist and next-step callout.
4. Start checkout.
5. Complete payment using either:
   - configured Stripe flow, or
   - local/dev confirm path
6. Return to workspace.

### Expected result

- checkout state is visible
- payment status changes meaningfully
- unlock status changes meaningfully
- success return state is understandable
- unlocked Preview shows export state instead of only old locked messaging

## Scenario 7: Export delivery

### Steps

1. Unlock a job.
2. Open Preview.
3. Use final export actions.

### Expected result

- final video open action works when final video asset exists
- final video download action works
- mixed audio open/download works when mixed audio asset exists
- anonymous jobs clearly warn about retention expiry
- account jobs clearly indicate persistence

## Scenario 8: Account session flow

### Steps

1. Open Sign in page.
2. Enter account key.
3. Continue into account page.
4. Refresh browser.
5. Inspect top navigation.
6. Open new job page again.

### Expected result

- account key session is remembered locally
- top nav changes from `Sign in` to `Account` + `Sign out`
- new job pre-fills saved account key
- new job picks up account defaults for:
  - target language
  - workflow mode

## Scenario 9: Wallet and credit packs

### Steps

1. Open wallet page for account.
2. Review wallet balance and recent activity.
3. Start a credit pack checkout.
4. Complete it via Stripe or local/dev completion path.

### Expected result

- wallet balance updates
- active pack checkout is visible
- ledger history updates
- wallet remains linked back to account and new job flow

## Scenario 10: Saved voice library

### Steps

1. Open account page.
2. Upload a sample voice.
3. Record a sample voice in-browser.
4. Save a source-speaker voice from a job.
5. Rename a saved voice and edit metadata.
6. Return to a Studio Control job and open Speakers.
7. Apply a saved voice to a speaker.

### Expected result

- account page shows saved voice cards with:
  - source type
  - preview text
  - reference duration
  - playable reference audio
- saved voices can be edited and deleted
- Speakers tab can filter and pick saved voices
- recommended/default voice state is still understandable after overrides

## Scenario 11: Voice source chooser

### Steps

1. In Speakers tab, inspect a speaker card.
2. Use:
   - source speaker
   - uploaded sample
   - recorded sample
   - saved voice
3. Observe retention and cost hints.

### Expected result

- chooser paths are legible
- source badges and retention notes are understandable
- anonymous temporary vs account-saved differences are clear

## Scenario 12: Legal / trust surfaces

### Steps

1. Open:
   - Pricing
   - Terms
   - Privacy
   - Disclaimer
2. Open New Job page.
3. Review upload disclosures.

### Expected result

- legal/trust pages render
- upload-time disclosures exist where the user makes the upload decision
- no dead links in header/footer legal navigation

## Multilingual UI spot check

Repeat quick checks after switching UI language:

- Home
- New Job
- Preview
- Account
- Wallet
- Speakers

Expected:

- layout remains usable
- buttons and panels remain readable
- no obvious English-only hardcoded product copy in tested surfaces

## Known acceptable limitations for this acceptance pass

These are acceptable for the current product acceptance run as long as they are understood:

- account identity is account-key based, not full secure auth
- some checkout confirmation still supports local/dev completion flow
- product copy is implemented for current supported locales only
- legal content is product-surface copy, not final lawyer-reviewed text

## Blocking failures

Any of the following should block acceptance:

- cannot create or open a job
- preview never becomes reachable in a successful processing case
- unlock flow has no comprehensible path to completion
- unlocked job still gives no way to access final assets
- account session breaks account/wallet/job navigation
- Studio Control review loop becomes stuck or loses segment navigation
- saved voice application silently fails or corrupts the current speaker flow

