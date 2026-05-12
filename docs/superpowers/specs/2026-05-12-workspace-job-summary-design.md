# Workspace Job Summary Expansion

## Goal

Upgrade the `Job summary` frame in the workspace so it gives users a fuller operational picture of the job without making them hunt across the page for core facts.

This applies to both automation and studio jobs, with the same underlying data model and a summary layout that remains compact enough for the existing sidebar.

## What Users Need

The summary should surface:

1. `Total charge`
2. `Credits used for this job` plus a credits payment status
3. `Amount due` plus a payment status
4. `Source language`
5. `Target language`
6. `Original video duration`
7. `Dubbed voice duration`
8. `Status` if not already clearly present
9. `Job created at`
10. `Job alias name`

Users should also be able to rename the job inline from the summary frame.

## Recommended Approach

Use a targeted workspace-summary upgrade rather than a generic metadata system.

This means:

- reuse existing workspace job data where it already exists
- add only the missing backend fields:
  - `job_alias`
  - `original_video_duration_seconds`
- add one small update action for inline alias editing
- keep the rest as a UI layout and labeling improvement

This is the smallest change that gives users a real persistent alias and accurate duration information.

## Data Model

### Existing Data We Can Reuse

Already present in the workspace view or derivable from it:

- `status`
- `source_language`
- `target_language`
- `created_at`
- `quote.total_charge`
- `quote.credits_applied`
- `quote.amount_due`
- `quote.dubbed_duration_seconds`
- `unlock.payment_status`
- `unlock.unlock_status`

### New Data

#### `job_alias`

Store the alias in `job_presentation_states.metadata_json`.

Proposed metadata key:

- `job_alias`

Reasons:

- no schema migration is needed
- alias is presentation-facing rather than pipeline-facing
- it naturally belongs with other job-level UI metadata

#### `original_video_duration_seconds`

Expose this as a field on `WorkspaceJobView`.

Source of truth:

1. if the uploaded source video asset has duration metadata, use it
2. otherwise, fall back to probing the source video asset once on the backend
3. if duration still cannot be determined, return `null`

The workspace API should not force the frontend to infer this from unrelated values.

## API Changes

### Extend `WorkspaceJobView`

Add:

- `job_alias: str | None = None`
- `original_video_duration_seconds: float | None = None`

### Add Alias Update Endpoint

Add a small workspace action for updating the alias.

Recommended shape:

- `PATCH /workspace/jobs/{job_id}/summary`

Request body:

- `job_alias: string`

Behavior:

- trims surrounding whitespace
- allows empty string, which clears the alias
- persists into `job_presentation_states.metadata_json`
- returns the refreshed workspace job view or a small success payload with the saved alias

This endpoint should be lightweight and should not interact with pipeline processing state.

## Summary UI Layout

The job summary frame should keep the existing right-rail form factor but become more structured.

### Section Order

1. `Job alias`
2. `Lifecycle`
3. `Languages and durations`
4. `Billing`
5. existing wallet/top-up area for signed-in users

### Rows

#### Identity

- `Job alias`
  - inline display
  - edit action
  - save and cancel controls while editing

If alias is blank, show a fallback display:

- `Job <short-id>`

The fallback is only display text. It should not be written back as the alias.

#### Lifecycle

- `Status`
- `Created at`

Keep `Status` only once. If the existing summary already clearly shows it in the same frame, avoid duplicate presentation.

#### Languages and durations

- `Source language`
- `Target language`
- `Original video duration`
- `Dubbed voice duration`

Formatting rules:

- languages should use human-readable display labels where available
- durations should use the same workspace formatter already used elsewhere
- unavailable original duration shows `—`

#### Billing

- `Total charge`
- `Credits used`
- `Credits status`
- `Amount due`
- `Amount due status`

## Payment Status Rules

The summary should separate wallet usage from Stripe remainder state.

### Credits Status

Possible labels:

- `Pending`
- `Reserved`
- `Applied`
- `Released`
- `Not used`

Interpretation:

- `Not used` when `credits_applied == 0`
- `Reserved` when there is a processing payment attempt holding credits
- `Applied` when payment is completed and reserved credits were consumed
- `Released` when a checkout failed or expired and reserved credits were returned
- `Pending` when the summary is showing a planned credit application before confirmation

### Amount Due Status

Possible labels:

- `Pending`
- `Processing`
- `Paid`
- `Failed`
- `Not required`

Interpretation:

- `Not required` when `amount_due == 0`
- `Pending` before checkout confirmation
- `Processing` while Stripe checkout is active
- `Paid` after full unlock
- `Failed` if checkout failed

This keeps the summary honest in mixed wallet-plus-Stripe cases.

## Alias Editing UX

Inline alias editing happens directly in the summary frame.

### Default State

Show:

- alias text or fallback label
- `Edit` button

### Editing State

Show:

- text input
- `Save`
- `Cancel`

Behavior:

- save is optimistic only after backend success
- while saving, disable controls and show working state
- cancel restores the last saved alias
- editing the alias must not interfere with pipeline polling or current tab state

## Automation and Studio Behavior

The same summary data model should work in both modes.

Differences:

- studio mode may continue to show additional workflow controls elsewhere in the shell
- automation mode should keep the summary more operational and less review-oriented

The new summary rows should not reintroduce review-specific noise into automation mode.

## Testing

### Backend

Add coverage for:

- workspace job view includes `job_alias`
- workspace job view includes `original_video_duration_seconds`
- alias update persists into presentation metadata
- clearing alias works
- original duration returns `null` cleanly when unavailable

### Frontend

Add coverage for:

- summary renders the new language, duration, billing, and created-at rows
- alias field enters edit mode
- save action updates the rendered alias
- cancel restores prior alias
- billing statuses render correctly for:
  - pending confirmation
  - wallet-only unlock
  - wallet plus Stripe processing
  - failed payment

## Out of Scope

Not part of this slice:

- generic editable metadata for all job properties
- alias editing from account job lists
- alias-based search or filtering
- database schema migration for a first-class alias column
- changing pricing logic

## Implementation Notes

- keep alias in presentation metadata unless a future broader metadata refactor justifies a dedicated column
- keep original duration read-only in the workspace API
- avoid adding duplicate status rows if the sidebar already presents the same fact clearly
- prefer small helper functions for payment-status derivation so UI logic does not sprawl inside `JobWorkspacePage.tsx`

