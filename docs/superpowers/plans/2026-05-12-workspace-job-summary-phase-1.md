# Workspace Job Summary Expansion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expand the workspace `Job summary` frame so it shows richer job, duration, billing, and payment-status information, and supports inline persistent alias editing.

**Architecture:** Add two small workspace-job fields on the backend (`job_alias`, `original_video_duration_seconds`) plus one lightweight alias update endpoint, then rebuild the summary rendering in the existing workspace sidebar using the expanded payload. Keep storage in `job_presentation_states.metadata_json` and avoid schema migration.

**Tech Stack:** FastAPI, SQLAlchemy, Pydantic, React, TypeScript, Vitest, pytest

---

## File Map

- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/domain/contracts.py`
  - Extend workspace contracts for alias and original duration, and add a small alias-update request model.
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/application/jobs.py`
  - Populate the new summary fields, derive payment-status labels, and implement alias persistence helpers.
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/api/main.py`
  - Add a workspace alias update endpoint and route it to the application helper.
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/types.ts`
  - Extend the workspace types for alias and original duration.
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/api/client.ts`
  - Add the alias update client call.
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.tsx`
  - Rebuild the summary frame and add inline alias editing.
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/i18n/translations.ts`
  - Add labels for the new summary rows and payment-status strings.
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/styles.css`
  - Add lightweight summary layout and alias-edit styling.
- Modify/Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`
  - Add backend coverage for alias and original duration behavior.
- Modify/Test: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.test.tsx`
  - Add summary rendering and alias-edit interaction coverage.

### Task 1: Extend backend workspace summary contract

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/domain/contracts.py`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`

- [ ] **Step 1: Write the failing backend contract test**

Add a test near the existing workspace view coverage asserting that `get_workspace_job_view(...)` returns:

```python
assert view.job_alias == "Client demo"
assert view.original_video_duration_seconds == 95.25
```

Set up the job so:
- `job_presentation_states.metadata_json["job_alias"] = "Client demo"`
- source video metadata carries `duration_seconds = 95.25`

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
PYTHONPATH=src /Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest /Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py -k "job_alias and original_video_duration_seconds" -v
```

Expected:
- FAIL because `WorkspaceJobView` does not yet expose the new fields.

- [ ] **Step 3: Add the contract fields**

Extend `WorkspaceJobView` and add an alias update request model:

```python
class WorkspaceJobView(BaseModel):
    ...
    job_alias: str | None = None
    original_video_duration_seconds: float | None = None


class WorkspaceJobSummaryUpdate(BaseModel):
    job_alias: str = ""
```

- [ ] **Step 4: Run the targeted test again**

Run the same pytest command.

Expected:
- still FAIL, now because the application layer is not populating the fields yet.

- [ ] **Step 5: Commit**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add src/voxdubbing/domain/contracts.py tests/test_pipeline.py
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "test: extend workspace summary contract coverage"
```

### Task 2: Populate alias and original duration in workspace job view

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/application/jobs.py`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`

- [ ] **Step 1: Write the failing behavior test for original-duration fallback**

Add a second backend test covering:
- no stored duration metadata on the source video asset
- no source video asset available

Assert:

```python
assert view.original_video_duration_seconds is None
```

- [ ] **Step 2: Run the new focused tests to verify they fail**

Run:

```bash
PYTHONPATH=src /Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest /Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py -k "original_video_duration_seconds or job_alias" -v
```

Expected:
- FAIL because the workspace builder still omits the new summary values.

- [ ] **Step 3: Implement minimal summary helpers**

In `jobs.py`, add focused helpers:

```python
def _job_alias(job: Job) -> str | None:
    presentation = job.presentation_state
    if presentation is None:
        return None
    alias = str((presentation.metadata_json or {}).get("job_alias") or "").strip()
    return alias or None


def _original_video_duration_seconds(job: Job) -> float | None:
    source_video = _latest_asset_of_kind(job.assets, AssetKind.SOURCE_VIDEO.value)
    if source_video is None:
        return None
    metadata = dict(source_video.metadata_json or {})
    duration = metadata.get("duration_seconds")
    if duration is None:
        return None
    try:
        return round(float(duration), 3)
    except (TypeError, ValueError):
        return None
```

Then include them in the workspace view payload:

```python
"job_alias": _job_alias(job),
"original_video_duration_seconds": _original_video_duration_seconds(job),
```

- [ ] **Step 4: Run the focused tests to verify they pass**

Run the same pytest command.

Expected:
- PASS

- [ ] **Step 5: Commit**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add src/voxdubbing/application/jobs.py tests/test_pipeline.py
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: expose workspace alias and source duration"
```

### Task 3: Add alias update endpoint

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/application/jobs.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/api/main.py`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`

- [ ] **Step 1: Write the failing alias update test**

Add a backend test that:
- creates a job
- calls the application helper or API handler path with `job_alias="Launch reel"`
- reloads the workspace job view

Assert:

```python
assert refreshed.job_alias == "Launch reel"
```

Also cover clearing:

```python
assert cleared.job_alias is None
```

- [ ] **Step 2: Run the targeted test to verify it fails**

Run:

```bash
PYTHONPATH=src /Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest /Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py -k "alias update" -v
```

Expected:
- FAIL because no update helper or route exists yet.

- [ ] **Step 3: Implement the backend update seam**

Add an application helper:

```python
def update_workspace_job_summary(
    session: Session,
    job_id: str,
    request: WorkspaceJobSummaryUpdate,
) -> WorkspaceJobView | None:
    job = session.get(Job, job_id)
    if job is None:
        return None
    presentation = _ensure_job_presentation_state(session, job)
    metadata = dict(presentation.metadata_json or {})
    alias = request.job_alias.strip()
    if alias:
        metadata["job_alias"] = alias
    else:
        metadata.pop("job_alias", None)
    presentation.metadata_json = metadata
    session.commit()
    session.refresh(job)
    return get_workspace_job_view(session, job_id)
```

Wire it in `main.py`:

```python
@app.patch("/workspace/jobs/{job_id}/summary", response_model=WorkspaceJobView)
def patch_workspace_job_summary(...):
    ...
```

- [ ] **Step 4: Run the alias update tests again**

Run the same pytest command.

Expected:
- PASS

- [ ] **Step 5: Commit**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add src/voxdubbing/application/jobs.py src/voxdubbing/api/main.py tests/test_pipeline.py
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: add workspace job alias update"
```

### Task 4: Extend frontend workspace types and API client

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/types.ts`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/api/client.ts`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.test.tsx`

- [ ] **Step 1: Write the failing frontend interaction test**

Add a test that renders the workspace page with:

```ts
job_alias: "Launch reel",
original_video_duration_seconds: 95.25,
```

Then simulate editing the alias and assert the update client call fires.

- [ ] **Step 2: Run the single frontend test to verify it fails**

Run:

```bash
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected:
- FAIL because the frontend types and API client do not yet support the alias update call.

- [ ] **Step 3: Add the minimal client seam**

In `types.ts`:

```ts
export interface WorkspaceJobView {
  ...
  job_alias: string | null;
  original_video_duration_seconds: number | null;
}
```

Add request type:

```ts
export interface WorkspaceJobSummaryUpdate {
  job_alias: string;
}
```

In `client.ts` add:

```ts
export async function updateWorkspaceJobSummary(
  jobId: string,
  payload: WorkspaceJobSummaryUpdate,
): Promise<WorkspaceJobView> {
  return apiFetch(`/workspace/jobs/${encodeURIComponent(jobId)}/summary`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}
```

- [ ] **Step 4: Run the frontend test again**

Run the same `npm run test` command.

Expected:
- still FAIL, now at the UI layer because the summary frame has not yet been updated.

- [ ] **Step 5: Commit**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add frontend/src/types.ts frontend/src/api/client.ts frontend/src/routes/JobWorkspacePage.test.tsx
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "test: extend workspace summary frontend seam"
```

### Task 5: Rebuild the job summary frame with alias editing

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/i18n/translations.ts`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/styles.css`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.test.tsx`

- [ ] **Step 1: Expand the failing UI assertions**

Add assertions for:
- alias row
- created-at row
- source and target language rows
- original and dubbed duration rows
- total charge / credits used / amount due rows
- alias edit/save/cancel behavior

Example assertions:

```ts
expect(screen.getByText(/job alias/i)).toBeInTheDocument();
expect(screen.getByText("Launch reel")).toBeInTheDocument();
expect(screen.getByText(/original video duration/i)).toBeInTheDocument();
expect(screen.getByText(/dubbed voice duration/i)).toBeInTheDocument();
```

- [ ] **Step 2: Run the test to verify it fails**

Run:

```bash
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected:
- FAIL because the current summary layout does not render the new rows or alias editor.

- [ ] **Step 3: Implement the minimal UI**

In `JobWorkspacePage.tsx`:
- add local state for alias editing
- call `updateWorkspaceJobSummary(...)` on save
- render summary sections in this shape:

```tsx
<div className="summary-section">
  <div className="summary-row">
    <span>{t("jobAliasLabel")}</span>
    <strong>{job.job_alias ?? fallbackAlias}</strong>
  </div>
</div>
```

Add rows for:
- status
- created at
- source language
- target language
- original video duration
- dubbed voice duration
- total charge
- credits used
- credits status
- amount due
- amount due status

In `translations.ts`, add strings for:
- `jobAliasLabel`
- `jobCreatedAt`
- `sourceLanguageLabel`
- `targetLanguageLabel`
- `originalVideoDurationLabel`
- `dubbedVoiceDurationLabel`
- `creditsStatusLabel`
- `amountDueStatusLabel`
- `editAlias`
- `saveAlias`
- `cancelAlias`
- payment-status labels

In `styles.css`, add only the styling needed for:
- summary sections
- alias edit row
- compact inline actions

- [ ] **Step 4: Run the frontend test and build**

Run:

```bash
npm run test -- src/routes/JobWorkspacePage.test.tsx
npm run build
```

Expected:
- tests PASS
- build PASS

- [ ] **Step 5: Commit**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add frontend/src/routes/JobWorkspacePage.tsx frontend/src/i18n/translations.ts frontend/src/styles.css frontend/src/routes/JobWorkspacePage.test.tsx
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: expand workspace job summary sidebar"
```

### Task 6: Payment-status derivation polish

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/application/jobs.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.tsx`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.test.tsx`

- [ ] **Step 1: Write the failing status-label tests**

Add focused backend/frontend expectations for:
- no credits used -> `Not used`
- payment processing with reserved credits -> `Reserved` and `Processing`
- unlocked wallet-only -> `Applied` and `Not required`
- failed checkout -> `Released` and `Failed`

- [ ] **Step 2: Run the focused tests to verify they fail**

Run:

```bash
PYTHONPATH=src /Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest /Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py -k "credits status or amount due status" -v
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected:
- FAIL because the statuses are not yet derived consistently.

- [ ] **Step 3: Add small derivation helpers**

Prefer small helpers rather than inline branches:

```python
def _credits_status_for_job(job: Job, quote: dict) -> str: ...
def _amount_due_status_for_job(job: Job, quote: dict) -> str: ...
```

Expose the derived values through the existing workspace payload or compute them in the UI from existing fields if the logic remains simple enough.

- [ ] **Step 4: Run the focused tests again**

Run the same two commands.

Expected:
- PASS

- [ ] **Step 5: Commit**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add src/voxdubbing/application/jobs.py tests/test_pipeline.py frontend/src/routes/JobWorkspacePage.tsx frontend/src/routes/JobWorkspacePage.test.tsx
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: clarify workspace summary payment statuses"
```

### Task 7: Full verification

**Files:**
- No new files

- [ ] **Step 1: Run full backend suite**

Run:

```bash
PYTHONPATH=src /Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest /Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py
```

Expected:
- PASS

- [ ] **Step 2: Run full frontend suite**

Run:

```bash
npm run test
```

Expected:
- PASS

- [ ] **Step 3: Run frontend build**

Run:

```bash
npm run build
```

Expected:
- PASS

- [ ] **Step 4: Manual browser verification**

Check the workspace sidebar on:
- an automation job
- a studio job

Verify:
- alias edit/save/cancel works
- summary rows are readable on narrow screens
- no duplicate status row appears
- durations and billing rows render in the expected order

- [ ] **Step 5: Commit verification-only follow-up if needed**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add .
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "test: verify workspace summary expansion"
```

