# Studio Checkpoint Backend Spine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Step 2-4 Studio checkpoint workbench seam with dedicated backend review contracts, approval endpoints, and frontend data flows.

**Architecture:** Add a new `studio_review` metadata namespace on segments and a `studio_checkpoint_state` namespace on `JobPresentationState.metadata_json`. Build dedicated transcript, translation, and voice review APIs on top of those structures, then switch the Studio frontend to consume them instead of `getWorkspaceSegmentWorkbench` and `updateWorkspaceSegmentWorkbench`.

**Tech Stack:** FastAPI, SQLAlchemy ORM, Pydantic models, React, TypeScript, Vitest, Pytest

---

## File map

### Backend contracts and API
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/domain/contracts.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/application/jobs.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/api/main.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`

### Frontend API and types
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/api/client.ts`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/types.ts`

### Frontend Studio route
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.test.tsx`

### Planning artifact
- Create: `/Users/garychu/Dev/VoxDubbingCodex/docs/superpowers/plans/2026-05-07-studio-checkpoint-backend-phase-8.md`

---

### Task 1: Add shared checkpoint contracts and metadata helpers

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/domain/contracts.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/application/jobs.py`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`

- [ ] **Step 1: Write failing backend tests for checkpoint metadata fallback**

Add tests that prove:
- transcript review falls back to canonical corrected text when no `studio_review.transcription` draft exists
- translation review falls back to canonical translated text when no `studio_review.translation` draft exists
- voice review falls back to canonical expression summary when no `studio_review.voice` draft exists
- approval state defaults to unapproved when `studio_checkpoint_state` is absent

Add test names in `tests/test_pipeline.py`:

```python
def test_transcript_review_falls_back_to_canonical_segment_values(tmp_path):
    ...

def test_translation_review_falls_back_to_canonical_segment_values(tmp_path):
    ...

def test_voice_review_falls_back_to_expression_summary(tmp_path):
    ...

def test_checkpoint_approval_defaults_to_unapproved(tmp_path):
    ...
```

- [ ] **Step 2: Run the new tests to verify they fail**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "transcript_review_falls_back or translation_review_falls_back or voice_review_falls_back or checkpoint_approval_defaults"
```

Expected:
- failures because the new review getter functions and contracts do not exist yet

- [ ] **Step 3: Add the shared contracts in `contracts.py`**

Add the minimal models:

```python
class TranscriptReviewLineView(BaseModel):
    segment_id: str
    speaker_id: str | None
    speaker_label: str | None
    start_seconds: float
    end_seconds: float
    source_text_raw: str | None = None
    corrected_text_current: str | None = None
    draft_text: str | None = None


class TranscriptReviewView(BaseModel):
    job_id: str
    checkpoint: str = "transcription"
    approved: bool = False
    approved_at: datetime | None = None
    lines: list[TranscriptReviewLineView] = Field(default_factory=list)


class TranscriptReviewSaveItem(BaseModel):
    segment_id: str
    draft_text: str = ""


class TranscriptReviewSaveRequest(BaseModel):
    lines: list[TranscriptReviewSaveItem] = Field(default_factory=list)


class TranscriptReviewApproveResponse(BaseModel):
    job_id: str
    checkpoint: str = "transcription"
    approved: bool = True
    approved_at: datetime
```
```

Mirror that shape for:
- `TranslationReview*`
- `VoiceReview*`

For voice review, keep:
- speaker-level voice data in one list
- segment-level expression draft data in another list

- [ ] **Step 4: Add shared metadata helpers in `jobs.py`**

Add focused internal helpers:

```python
def _segment_studio_review(segment: Segment) -> dict:
    metadata = dict(segment.metadata_json or {})
    return dict(metadata.get("studio_review") or {})


def _update_segment_studio_review(segment: Segment, section: str, payload: dict) -> None:
    metadata = dict(segment.metadata_json or {})
    studio_review = dict(metadata.get("studio_review") or {})
    studio_review[section] = payload
    metadata["studio_review"] = studio_review
    segment.metadata_json = metadata


def _presentation_checkpoint_state(job: Job) -> dict:
    presentation = _ensure_job_presentation_state(...)
    metadata = dict(presentation.metadata_json or {})
    return dict(metadata.get("studio_checkpoint_state") or {})


def _mark_checkpoint_approved(job: Job, checkpoint: str) -> datetime:
    ...
```
```

Keep these helpers small and local to `jobs.py`.

- [ ] **Step 5: Re-run the focused tests**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "transcript_review_falls_back or translation_review_falls_back or voice_review_falls_back or checkpoint_approval_defaults"
```

Expected:
- still partially failing until concrete getters are added in the next tasks

---

### Task 2: Implement transcript review backend and API

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/application/jobs.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/api/main.py`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`

- [ ] **Step 1: Write failing transcript review endpoint tests**

Add tests:

```python
def test_get_workspace_transcript_review_returns_lines_and_drafts(tmp_path):
    ...

def test_save_workspace_transcript_review_persists_studio_review_metadata(tmp_path):
    ...

def test_approve_workspace_transcript_review_marks_checkpoint_state(tmp_path):
    ...
```

Verify:
- GET returns current corrected text plus draft overlay
- PUT writes `segment.metadata_json["studio_review"]["transcription"]`
- POST approve writes `presentation.metadata_json["studio_checkpoint_state"]["transcription"]`

- [ ] **Step 2: Run transcript tests to verify they fail**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "workspace_transcript_review"
```

Expected:
- failures because endpoint/application functions do not exist

- [ ] **Step 3: Implement transcript review functions**

Add in `jobs.py`:

```python
def get_workspace_transcript_review(session: Session, job_id: str) -> TranscriptReviewView | None:
    ...

def save_workspace_transcript_review(
    session: Session,
    job_id: str,
    review_update: TranscriptReviewSaveRequest,
) -> TranscriptReviewView | None:
    ...

def approve_workspace_transcript_review(
    session: Session,
    job_id: str,
) -> TranscriptReviewApproveResponse | None:
    ...
```
```

Rules:
- sort lines by `start_seconds`
- use canonical `transcript_correction_result.corrected_text` as current value
- overlay draft from `studio_review.transcription.draft_text`

- [ ] **Step 4: Add transcript review endpoints in `main.py`**

Add:

```python
@app.get("/workspace/jobs/{job_id}/transcription/review", response_model=TranscriptReviewView)
def get_workspace_transcript_review_endpoint(...):
    ...

@app.put("/workspace/jobs/{job_id}/transcription/review", response_model=TranscriptReviewView)
def save_workspace_transcript_review_endpoint(...):
    ...

@app.post("/workspace/jobs/{job_id}/transcription/review/approve", response_model=TranscriptReviewApproveResponse)
def approve_workspace_transcript_review_endpoint(...):
    ...
```
```

Use `_require_workspace_job_access(...)` exactly like the existing workspace endpoints.

- [ ] **Step 5: Re-run transcript review tests**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "workspace_transcript_review"
```

Expected:
- PASS

---

### Task 3: Implement translation review backend and API

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/application/jobs.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/api/main.py`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`

- [ ] **Step 1: Write failing translation review tests**

Add:

```python
def test_get_workspace_translation_review_returns_lines_and_drafts(tmp_path):
    ...

def test_save_workspace_translation_review_persists_studio_review_metadata(tmp_path):
    ...

def test_approve_workspace_translation_review_marks_checkpoint_state(tmp_path):
    ...
```

- [ ] **Step 2: Run translation tests to verify they fail**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "workspace_translation_review"
```

Expected:
- FAIL

- [ ] **Step 3: Implement translation review functions**

Add:

```python
def get_workspace_translation_review(session: Session, job_id: str) -> TranslationReviewView | None:
    ...

def save_workspace_translation_review(
    session: Session,
    job_id: str,
    review_update: TranslationReviewSaveRequest,
) -> TranslationReviewView | None:
    ...

def approve_workspace_translation_review(
    session: Session,
    job_id: str,
) -> TranslationReviewApproveResponse | None:
    ...
```
```

Use canonical `SegmentTranslation.translated_text` as the current value.

- [ ] **Step 4: Add translation review endpoints**

Add:

```python
@app.get("/workspace/jobs/{job_id}/translation/review", response_model=TranslationReviewView)
...

@app.put("/workspace/jobs/{job_id}/translation/review", response_model=TranslationReviewView)
...

@app.post("/workspace/jobs/{job_id}/translation/review/approve", response_model=TranslationReviewApproveResponse)
...
```
```

- [ ] **Step 5: Re-run translation tests**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "workspace_translation_review"
```

Expected:
- PASS

---

### Task 4: Implement voice review backend and API

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/application/jobs.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/api/main.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/domain/contracts.py`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`

- [ ] **Step 1: Write failing voice review tests**

Add:

```python
def test_get_workspace_voice_review_returns_speakers_and_expression_drafts(tmp_path):
    ...

def test_save_workspace_voice_review_persists_expression_drafts(tmp_path):
    ...

def test_approve_workspace_voice_review_marks_checkpoint_state(tmp_path):
    ...
```

Verify:
- speaker list includes current voice assignment / recommended voice profile
- segment rows include expression summary plus draft hints
- approval state is persisted separately from workbench

- [ ] **Step 2: Run voice review tests to verify they fail**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "workspace_voice_review"
```

Expected:
- FAIL

- [ ] **Step 3: Implement voice review functions**

Add:

```python
def get_workspace_voice_review(session: Session, job_id: str) -> VoiceReviewView | None:
    ...

def save_workspace_voice_review(
    session: Session,
    job_id: str,
    review_update: VoiceReviewSaveRequest,
) -> VoiceReviewView | None:
    ...

def approve_workspace_voice_review(
    session: Session,
    job_id: str,
) -> VoiceReviewApproveResponse | None:
    ...
```
```

Rules:
- speaker voice state is read-only in this slice except for current existing voice assignment flows
- save endpoint only persists segment-level expression draft fields
- expression draft fields live under `studio_review.voice`

- [ ] **Step 4: Add voice review endpoints**

Add:

```python
@app.get("/workspace/jobs/{job_id}/voice/review", response_model=VoiceReviewView)
...

@app.put("/workspace/jobs/{job_id}/voice/review", response_model=VoiceReviewView)
...

@app.post("/workspace/jobs/{job_id}/voice/review/approve", response_model=VoiceReviewApproveResponse)
...
```
```

- [ ] **Step 5: Re-run voice review tests**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "workspace_voice_review"
```

Expected:
- PASS

---

### Task 5: Add frontend API client and type support

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/api/client.ts`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/types.ts`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.test.tsx`

- [ ] **Step 1: Write failing frontend route expectations for new checkpoint calls**

Extend `JobWorkspacePage.test.tsx` so Step 2/3/4 setup mocks dedicated endpoints instead of workbench for checkpoint state:

```ts
getWorkspaceTranscriptReviewMock.mockResolvedValue(...)
saveWorkspaceTranscriptReviewMock.mockResolvedValue(...)
approveWorkspaceTranscriptReviewMock.mockResolvedValue(...)
```

Mirror for translation and voice review.

- [ ] **Step 2: Run route test to verify it fails**

Run:

```bash
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected:
- FAIL because new client functions/types do not exist

- [ ] **Step 3: Add client functions and types**

In `frontend/src/types.ts`, add:

```ts
export type TranscriptReviewLineView = { ... };
export type TranscriptReviewView = { ... };
export type TranslationReviewLineView = { ... };
export type TranslationReviewView = { ... };
export type VoiceReviewSpeakerView = { ... };
export type VoiceReviewSegmentView = { ... };
export type VoiceReviewView = { ... };
```

In `frontend/src/api/client.ts`, add:

```ts
export async function getWorkspaceTranscriptReview(...) { ... }
export async function saveWorkspaceTranscriptReview(...) { ... }
export async function approveWorkspaceTranscriptReview(...) { ... }
```

Mirror for translation and voice review.

- [ ] **Step 4: Re-run route test**

Run:

```bash
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected:
- still failing until the route switches off the workbench seam

---

### Task 6: Switch Step 2-4 frontend checkpoint flows off workbench persistence

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.test.tsx`

- [ ] **Step 1: Replace Step 2 load/save/approve flow**

Update `JobWorkspacePage.tsx` so Step 2:
- loads `getWorkspaceTranscriptReview(...)`
- saves `saveWorkspaceTranscriptReview(...)`
- approves through `approveWorkspaceTranscriptReview(...)`

Remove the Step 2 dependency on:
- `stepTwoWorkbench`
- `getWorkspaceSegmentWorkbench(...)`
- `updateWorkspaceSegmentWorkbench(...)`

- [ ] **Step 2: Replace Step 3 load/save/approve flow**

Do the same for translation review using the new translation checkpoint API.

- [ ] **Step 3: Replace Step 4 checkpoint persistence**

Do the same for voice review:
- keep existing speaker voice assignment actions
- move segment expression persistence to the voice review API
- keep the generated-audio review player behavior intact

- [ ] **Step 4: Run focused route tests**

Run:

```bash
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected:
- PASS

---

### Task 7: Full verification and clean commit

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/docs/superpowers/plans/2026-05-07-studio-checkpoint-backend-phase-8.md`

- [ ] **Step 1: Run full frontend tests**

Run:

```bash
npm run test
```

Expected:
- all frontend tests pass

- [ ] **Step 2: Run frontend build**

Run:

```bash
npm run build
```

Expected:
- production build succeeds

- [ ] **Step 3: Run backend regression suite**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest
```

Expected:
- all backend tests pass

- [ ] **Step 4: Commit the Phase 8 slice**

Stage only the Phase 8 files:

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add \
  docs/superpowers/plans/2026-05-07-studio-checkpoint-backend-phase-8.md \
  src/voxdubbing/domain/contracts.py \
  src/voxdubbing/application/jobs.py \
  src/voxdubbing/api/main.py \
  tests/test_pipeline.py \
  frontend/src/api/client.ts \
  frontend/src/types.ts \
  frontend/src/routes/JobWorkspacePage.tsx \
  frontend/src/routes/JobWorkspacePage.test.tsx
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: add studio checkpoint backend spine"
```

Expected:
- commit succeeds without bundling unrelated doc edits

---

## Self-review

- Spec coverage: this plan covers the approved Phase 8 slice by introducing dedicated backend review contracts for Steps 2-4, switching frontend persistence off the workbench seam, and preserving Workbench as a separate refinement tool.
- Placeholder scan: no TBD/TODO markers remain; each task has explicit files and commands.
- Type consistency: the plan uses one naming family across contracts, application functions, API endpoints, and frontend client calls:
  - transcript review
  - translation review
  - voice review
