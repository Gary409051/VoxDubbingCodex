# VoxDubbing Phase 0 + Phase 1 Engineering Checklist

## 1. Purpose

This checklist turns the Phase 0 + Phase 1 execution plan into concrete engineering tasks tied to the current repo structure.

It is scoped to:

- current backend in `src/voxdubbing`
- current FastAPI app
- a recommended new frontend app
- product-facing state and contract work

This document is intentionally implementation-oriented.

## 2. Current Repo Constraints

The repo currently has:

- FastAPI backend in `src/voxdubbing/api/main.py`
- product/pipeline logic in:
  - `src/voxdubbing/application`
  - `src/voxdubbing/domain`
  - `src/voxdubbing/infrastructure`
  - `src/voxdubbing/workers`
- current smoke-test HTML UI embedded in `src/voxdubbing/api/main.py`
- no dedicated production frontend app yet
- no explicit product-layer payment/unlock state model yet

## 3. Phase 0 + 1 Engineering Goal

Deliver a real foundation where an anonymous user can:

1. open the site
2. upload a video
3. choose target language and mode
4. create a job
5. enter a real workspace
6. see progress and expiry
7. see a watermarked preview when ready
8. see that the full result is still locked

## 4. Workstream 1: Frontend App Foundation

### Recommendation

Create a dedicated frontend app instead of growing the inline HTML response in:

- `src/voxdubbing/api/main.py`

### New files/directories

- `frontend/`
- `frontend/package.json`
- `frontend/src/`
- `frontend/src/main.*`
- `frontend/src/App.*`
- `frontend/src/routes/`
- `frontend/src/components/`
- `frontend/src/i18n/`
- `frontend/src/api/`
- `frontend/src/types/`

Exact framework choice can be decided next, but the structure should support:

- routing
- localization
- API integration
- tabbed job workspace

### Backend file to update

- `src/voxdubbing/api/main.py`

### Tasks

- add a production frontend serving strategy
- keep current smoke UI on a debug/internal route, not the main future product route
- make room for a frontend build output mount if using a compiled frontend

### Acceptance criteria

- production UI is no longer architecturally tied to inline HTML string responses
- smoke test UI remains available separately if needed

## 5. Workstream 2: Product-Facing Job State Model

### Existing files to update

- `src/voxdubbing/infrastructure/models.py`
- `src/voxdubbing/domain/contracts.py`
- `src/voxdubbing/application/jobs.py`
- possibly `src/voxdubbing/domain/enums.py`

### Goal

Create a product-level state model that the new frontend can trust.

### Model additions to `Job`

Recommended fields to add:

- `mode`
- `ui_locale`
- `expires_at`
- `preview_status`
- `preview_asset_id` or `preview_uri`
- `full_result_locked`
- `payment_status`
- `unlock_status`
- optional `access_token` or anonymous-access marker if needed

These should live on `Job` or a closely related product config/state table.

### Contract additions

Update or add product-facing models in:

- `src/voxdubbing/domain/contracts.py`

Recommended models:

- `ProductJobSummary`
- `WorkspaceOverview`
- `JobCreateResponse`
- `PreviewStateView`
- `UnlockStateView`

Keep existing detailed pipeline detail models if still useful for debug/admin purposes.

### Application-layer changes

In:

- `src/voxdubbing/application/jobs.py`

Tasks:

- initialize new job product fields during creation
- populate product-facing summary fields in read APIs
- stop forcing the future UI to infer lock/preview state from raw task data

### Acceptance criteria

- one product-facing job detail response can hydrate the workspace shell
- expiry, mode, lock state, and preview state are explicit

## 6. Workstream 3: Anonymous Job Lifecycle

### Existing files to update

- `src/voxdubbing/application/jobs.py`
- `src/voxdubbing/infrastructure/models.py`
- `src/voxdubbing/api/main.py`
- possibly `src/voxdubbing/infrastructure/settings.py`

### Goal

Support anonymous user job continuity for the 24-hour retention window.

### Tasks

- define how anonymous access is represented
- add `expires_at` on job creation
- add anonymous re-entry strategy

Possible implementation options:

1. signed access token stored with the job link
2. opaque job access token stored in DB
3. session-bound token plus recovery token

### Recommendation

Prefer:

- opaque access token or signed access token that can survive tab close and allow re-entry

### API tasks

In `src/voxdubbing/api/main.py`:

- return job access context in create-job response
- validate anonymous access on job detail requests if required by final design

### Acceptance criteria

- anonymous user can return to the same job within retention window
- access is not tied only to the currently open tab

## 7. Workstream 4: Locale and Multilingual UI Foundation

### Backend files to update

- `src/voxdubbing/domain/contracts.py`
- `src/voxdubbing/application/jobs.py`
- `src/voxdubbing/api/main.py`

### Frontend files to add

- `frontend/src/i18n/index.*`
- `frontend/src/i18n/locales/en.*`
- `frontend/src/i18n/locales/zh-Hans.*`
- shared formatting helpers

### Goal

Make UI locale a first-class part of the product from day one.

### Tasks

- add `ui_locale` to job creation payload and/or session state
- separate `ui_locale` from `source_language` and `target_language`
- ensure all frontend strings go through translation keys
- define locale-aware formatting helpers for:
  - currency
  - time
  - duration

### Acceptance criteria

- UI language is switchable
- target language selection does not affect UI language
- new frontend strings are not hardcoded

## 8. Workstream 5: Product-Facing Create Job API

### Existing files to update

- `src/voxdubbing/domain/contracts.py`
- `src/voxdubbing/api/main.py`
- `src/voxdubbing/application/jobs.py`

### Current baseline

`JobCreateRequest` currently includes:

- `source_language`
- `target_language`
- `input_uri`
- `profile`
- `auto_start`

### Required expansion

Add product-facing fields such as:

- `mode`
- `ui_locale`
- possibly `dub_scope_mode` placeholder for later

### Create-job response

Add or evolve response shape so it includes:

- `job_id`
- workspace URL or equivalent route data
- expiry info
- anonymous access token if used
- initial state summary

### Acceptance criteria

- frontend can submit one clean product job creation request
- frontend gets everything needed to route into the workspace

## 9. Workstream 6: Product-Facing Job Detail / Workspace API

### Existing files to update

- `src/voxdubbing/application/jobs.py`
- `src/voxdubbing/domain/contracts.py`
- `src/voxdubbing/api/main.py`

### Goal

Provide one main endpoint that powers the Overview tab.

### Tasks

- add explicit overview summary fields
- expose:
  - progress
  - mode
  - preview state
  - lock state
  - expiry info
  - source/target language
  - UI locale if useful

### Suggested approach

Keep the existing `JobDetail` for now if helpful, but add a cleaner product-facing contract, for example:

- `WorkspaceJobView`

### Acceptance criteria

- Overview screen can be rendered from a single primary payload

## 10. Workstream 7: Home Page

### Frontend files to add

- `frontend/src/routes/home/*`
- shared hero/pricing/trust components if needed

### Goal

Build the first real product surface.

### Requirements

- upload CTA
- pricing link
- sign-in link
- UI language switcher
- preview-before-payment message
- no-subscription message

### Acceptance criteria

- page reflects current product positioning
- page works in at least two UI locales

## 11. Workstream 8: Upload / New Job Screen

### Frontend files to add

- `frontend/src/routes/jobs-new/*`
- `frontend/src/components/upload/*`
- `frontend/src/components/forms/*`

### Backend files to update

- `src/voxdubbing/api/main.py`
- `src/voxdubbing/domain/contracts.py`
- `src/voxdubbing/application/jobs.py`

### Goal

Enable anonymous product job creation with the new UX shape.

### Required fields on screen

- file upload
- source language
- target language
- mode selector
- estimate panel

### Important product rule

- UI locale control is global, not part of source/target language selection

### Acceptance criteria

- user can submit upload and be routed into workspace

## 12. Workstream 9: Workspace Shell + Overview Tab

### Frontend files to add

- `frontend/src/routes/job-workspace/*`
- `frontend/src/components/workspace/*`
- `frontend/src/components/progress/*`

### Goal

Create the stable workspace shell that later tabs can plug into.

### Required UI pieces

- workspace tab bar
- job header
- progress rail
- right summary panel
- current status card
- expiry countdown

### Acceptance criteria

- job workspace route exists
- Overview tab renders from real API data
- UI handles loading, error, and success states

## 13. Workstream 10: Preview State + Locked Full Result State

### Existing backend files to update

- `src/voxdubbing/application/jobs.py`
- `src/voxdubbing/domain/contracts.py`
- `src/voxdubbing/api/main.py`

### Frontend files to add/update

- `frontend/src/routes/job-workspace/preview/*`
- `frontend/src/components/preview/*`

### Goal

Represent the product’s preview-before-payment model even before full payment integration is finished.

### Tasks

- expose preview availability
- expose preview asset URI when ready
- expose watermark/locked metadata
- expose full-result locked state

### Acceptance criteria

- user can see:
  - preview pending
  - preview ready
  - full result locked

## 14. Workstream 11: Watermarked Preview Handling

### Existing backend areas likely involved

- `src/voxdubbing/infrastructure/rendering.py`
- `src/voxdubbing/workers/db_worker.py`
- `src/voxdubbing/infrastructure/storage.py`

### Goal

Prepare the preview product surface to support watermarked sample delivery.

### Phase 0 + 1 expectation

We do not necessarily need final polished watermarking implementation immediately if preview generation is still evolving, but we do need:

- preview asset distinction
- contract-level support for “preview is watermarked”

### Acceptance criteria

- product model distinguishes preview output from final unlocked result

## 15. Workstream 12: Expiry Countdown and Retention Messaging

### Backend files to update

- `src/voxdubbing/application/jobs.py`
- `src/voxdubbing/domain/contracts.py`

### Frontend files to add/update

- workspace summary components
- export/preview components

### Goal

Reflect anonymous 24-hour lifecycle clearly in the product UI.

### Tasks

- calculate and expose `expires_at`
- show countdown in Overview
- show retention note in Upload and Preview/Export

### Acceptance criteria

- users can see job expiry timing clearly

## 16. Workstream 13: Smoke UI Demotion

### Existing file to update

- `src/voxdubbing/api/main.py`

### Goal

Stop the current inline smoke UI from being mistaken for the future product.

### Tasks

- move smoke UI off `/` or clearly label it as internal/debug
- reserve `/` for real product frontend or frontend mount

### Acceptance criteria

- architecture clearly separates debug console from product UI

## 17. Recommended New Files Summary

### Backend/Product

- possible new product contract module:
  - `src/voxdubbing/domain/product_contracts.py`
- or extend:
  - `src/voxdubbing/domain/contracts.py`

### Frontend

- `frontend/`
- `frontend/src/routes/home/*`
- `frontend/src/routes/jobs-new/*`
- `frontend/src/routes/job-workspace/*`
- `frontend/src/components/layout/*`
- `frontend/src/components/workspace/*`
- `frontend/src/components/preview/*`
- `frontend/src/i18n/*`
- `frontend/src/api/*`

## 18. Recommended Order of Actual Engineering Work

1. Add product job state fields to backend model
2. Add product-facing contracts
3. Refactor create-job and job-detail API responses
4. Scaffold frontend app
5. Add i18n infrastructure
6. Build Home page
7. Build Upload / New Job page
8. Build Workspace shell + Overview
9. Build Preview / locked state
10. Move smoke UI behind debug route

## 19. Acceptance Checklist

Mark Phase 0 + 1 complete only when all are true:

- [ ] Real frontend app exists
- [ ] UI strings go through localization keys
- [ ] Anonymous user can create a job
- [ ] Job mode is part of product model
- [ ] Job overview route renders real progress
- [ ] Expiry countdown is visible
- [ ] Preview state is visible
- [ ] Full result locked state is visible
- [ ] Smoke UI is clearly separated from product UI

## 20. Best Immediate Starter Tasks

If we start implementation next, the cleanest first three engineering tasks are:

1. Extend `Job` model and contracts with product-facing fields
2. Scaffold the frontend app with i18n and a workspace shell
3. Refactor `POST /jobs` and `GET /jobs/{job_id}` for the product UI contract

That will unlock almost everything else in these phases.
