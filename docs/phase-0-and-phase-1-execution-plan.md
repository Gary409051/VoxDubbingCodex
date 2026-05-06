# VoxDubbing Phase 0 + Phase 1 Execution Plan

## 1. Purpose

This document turns the implementation backlog into a concrete execution plan for:

- Phase 0: Design-to-Build Foundation
- Phase 1: Anonymous Core Workflow

It is grounded in the current repo state rather than assuming a greenfield app.

## 2. Current Repo Baseline

Current strengths already present in the repo:

- FastAPI application in `src/voxdubbing/api/main.py`
- backend job creation and job detail flows
- pipeline worker orchestration
- diarization review endpoints
- preview-oriented smoke-test UI served from FastAPI root
- strong media/pipeline backend already exists

Current product gaps relative to the new product design:

- no real production frontend application yet
- current UI is a smoke-test console, not product UX
- no explicit product-level job state model for payment/preview/unlock
- no multilingual UI architecture
- no payment/credits/entitlements model
- no anonymous product session design
- no persistent product-oriented job workspace tabs

## 3. Phase 0 Outcome

At the end of Phase 0, we should have:

- a stable application shell direction
- a clear product state model
- a real frontend foundation
- API contracts shaped for product UI rather than only smoke testing
- i18n architecture in place before major UI buildout

## 4. Phase 1 Outcome

At the end of Phase 1, an anonymous user should be able to:

1. open the site
2. upload a video
3. choose target language and workflow mode
4. create a job
5. see progress in a real workspace
6. receive a watermarked preview
7. see the locked final-result state

Phase 1 does **not** require:

- real payment integration yet, if we want to stage it
- Studio Control review tools
- cloning
- credits

But it should leave clean seams for all of them.

## 5. Recommended Technical Direction for These Phases

## 5.1 Frontend

Recommendation:

- introduce a dedicated frontend app instead of continuing to grow the HTML string inside FastAPI

Reason:

- the product now needs complex multi-screen workflow
- multilingual UI
- tabbed workspace
- waveform-driven review screens
- future Segment Workbench

These are poor fits for a single inline HTML response in `main.py`.

Recommended shape:

- a TypeScript frontend app under something like `frontend/`
- talk to FastAPI over JSON APIs

The current smoke-test UI can remain temporarily as:

- internal/debug console
- or a transitional dev-only route

## 5.2 Backend

Keep:

- FastAPI as the API/application server
- existing worker/pipeline architecture

Add:

- product-oriented job state fields
- preview/unlock model
- UI-facing job summary contracts
- anonymous session support

## 5.3 Internationalization

Internationalization must begin in Phase 0.

Do not defer it.

Minimum requirement:

- all frontend strings behind translation keys from day one

## 6. Phase 0 Workstreams

## 6.1 Workstream A: Product State Model

### Goal

Create a stable job/product state model that both UI and backend can rely on.

### Tasks

- define top-level product job states
- define review-related substates
- define preview state
- define payment/unlock placeholders
- define anonymous vs registered capability flags

### Recommended state fields

- `job_status`
- `processing_stage`
- `mode`
- `is_anonymous`
- `preview_status`
- `preview_uri`
- `full_result_status`
- `payment_status`
- `unlock_status`
- `expires_at`

### Acceptance criteria

- UI can render job state without inferring behavior from low-level pipeline tasks alone
- backend can expose a stable summary contract for workspace rendering

## 6.2 Workstream B: Frontend App Foundation

### Goal

Create a real product frontend foundation.

### Tasks

- choose and scaffold frontend app
- define routing structure
- define layout shell
- define shared component primitives
- define API client layer
- define error/loading patterns

### Recommended routes for Phase 0

- `/`
- `/jobs/new`
- `/jobs/:jobId`

Phase 0 does not need all final product pages yet.

### Acceptance criteria

- frontend app runs independently
- can call FastAPI APIs
- has route structure for job workspace

## 6.3 Workstream C: Multilingual UI Foundation

### Goal

Make localization structural from the start.

### Tasks

- add locale provider/state
- define translation key file structure
- create at least one non-English locale file in addition to English
- separate:
  - UI locale
  - source language
  - target language
- add locale-aware formatting helpers for durations and currency

### Acceptance criteria

- all new UI strings in Phase 0/1 use translation keys
- top nav can switch UI language

## 6.4 Workstream D: API Contract Refactor for Product UI

### Goal

Make the API easier for a product frontend to consume.

### Tasks

- define workspace-friendly job summary response
- define job creation response suitable for redirect to workspace
- define polling or refresh strategy for job progress
- expose preview availability fields
- expose expiry countdown fields

### Notes

The current detailed job response may already contain many useful parts, but product UI should not have to reconstruct its state from many low-level fragments if we can avoid it.

### Acceptance criteria

- one primary job detail endpoint can hydrate the main workspace
- UI does not need to over-query multiple endpoints just to render basic state

## 6.5 Workstream E: Smoke UI Separation

### Goal

Prevent product UI and smoke/debug UI from becoming tangled.

### Tasks

- keep current smoke-test UI behind a debug route, or
- mark it as internal-only
- stop treating `/` inline HTML as the future production path

### Acceptance criteria

- product frontend foundation is clearly separated from the old smoke console

## 7. Phase 1 Workstreams

## 7.1 Workstream F: Anonymous Job Creation Flow

### Goal

Support the main anonymous entry path.

### Tasks

- build Home page
- build Upload / New Job page
- allow upload without account
- allow target language selection
- allow mode selection:
  - Instant Dub
  - Studio Control
- create anonymous job and redirect into workspace

### Backend tasks

- accept product-level job creation fields
- generate anonymous-access job session/token model if needed
- persist expires-at for anonymous jobs

### Acceptance criteria

- anonymous user can create a job without signing in
- job workspace opens immediately after submission

## 7.2 Workstream G: Overview / Progress Workspace

### Goal

Create the first real product workspace screen.

### Tasks

- build workspace shell
- build Overview tab
- show:
  - file info
  - mode
  - source/target language
  - job progress
  - current action
  - expiry countdown

### Backend tasks

- expose job progress summary
- expose current product stage label
- expose next expected action

### Acceptance criteria

- user can understand what the job is doing
- user can see whether input is needed or not

## 7.3 Workstream H: Preview and Locked Result State

### Goal

Implement the trust hinge of the product without full payment integration yet.

### Tasks

- add preview state to workspace
- show watermarked preview when ready
- show full result as locked before payment/unlock
- display price estimate/refined estimate placeholder fields

### Backend tasks

- expose preview asset URI or placeholder preview state
- expose final result lock state
- expose price summary placeholder fields if billing is not implemented yet

### Acceptance criteria

- anonymous user can watch a watermarked preview
- user cannot access unlocked full result
- UI clearly explains that full result requires payment later

## 7.4 Workstream I: Anonymous Session Continuity

### Goal

Avoid fragile anonymous UX where users lose their job immediately.

### Tasks

- decide anonymous job re-entry mechanism
- preserve access for 24 hours
- show expiry countdown in workspace

### Possible approaches

- signed one-time job token
- opaque job access token in URL
- session-bound token plus recovery link

### Recommendation

Prefer a stable re-entry link or tokenized URL for anonymous jobs.

Reason:

- users may close the tab
- they need to revisit preview/export before expiry

### Acceptance criteria

- anonymous user can re-open the in-progress or completed job within retention window

## 7.5 Workstream J: Design System and Shared Product Components

### Goal

Avoid building every Phase 1 screen ad hoc.

### Components to create early

- top nav
- language switcher
- page shell
- job header
- progress rail
- status badge
- right-side summary panel
- primary/secondary action rows
- empty/error/loading states

### Acceptance criteria

- Home, Upload, and Workspace share a coherent skeleton

## 8. Recommended API Additions for Phase 0 + 1

These are product-facing additions, not full final API design.

### POST `/jobs`

Should accept or evolve toward:

- source language
- target language
- mode
- profile if still needed internally
- upload file
- optional anonymous session context

### GET `/jobs/{job_id}`

Should expose:

- product job summary
- progress summary
- preview state
- expiry info
- lock/unlock state
- mode
- anonymous/registered context

### Optional helper endpoints

- preview asset fetch
- anonymous job session validation
- locale preference update

## 9. Data Model Tasks for Phase 0 + 1

### Add or formalize product-layer fields

- `ui_locale`
- `mode`
- `expires_at`
- `preview_status`
- `preview_asset_id` or equivalent
- `full_result_locked`
- `payment_status` placeholder

### Keep internal pipeline details separate from product summary

Recommendation:

- do not force the UI to derive product truth from task tables directly

## 10. Testing Backlog for Phase 0 + 1

## Backend tests

- anonymous job creation
- job summary serialization
- expiry calculation
- preview state exposure
- full result lock state

## Frontend tests

- route rendering
- locale switching
- upload form behavior
- workspace progress rendering
- preview locked/unlocked state rendering

## UX acceptance checks

- no account required for standard flow
- UI language switcher works independently from target language
- preview is visibly watermarked
- full result remains clearly locked

## 11. Out of Scope for These Phases

Do not try to fully build these in Phase 0 + 1:

- full Studio Control editing
- Segment Workbench
- credits purchase flow
- Stripe Checkout integration
- voice library
- saved clone reuse
- legal page final copy

Those should stay in later phases.

## 12. Recommended Team Sequence

If work is split across parallel streams, recommended order is:

1. backend product state model
2. frontend app shell
3. i18n infrastructure
4. job creation flow
5. workspace overview
6. preview locked state
7. anonymous re-entry

This keeps the product usable early and avoids wasted frontend effort on unstable state definitions.

## 13. Definition of Done for Phase 0 + 1

Phase 0 + 1 are complete when:

- a real frontend app exists
- multilingual UI infrastructure exists
- anonymous user can create a job
- user is routed into a real workspace
- workspace shows progress and expiry
- preview appears when ready
- full result remains locked
- no registration is required for this end-to-end flow

## 14. Recommended Immediate Next Task List

Start with these concrete tasks:

1. Create product frontend app scaffold
2. Define job workspace route and shell
3. Add UI locale support with translation keys
4. Add `mode`, `ui_locale`, `expires_at`, `preview_status`, and `full_result_locked` to the product-facing job model
5. Refactor `/jobs` and `/jobs/{job_id}` contracts for product UI
6. Build Upload / New Job screen
7. Build Overview workspace tab
8. Build Preview / locked-result state
9. Add anonymous re-entry strategy

That is the cleanest starting slice. 
