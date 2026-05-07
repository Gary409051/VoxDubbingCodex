# Studio Checkpoint Backend Spine Design

## Goal

Give Studio Control Steps 2-4 a dedicated backend checkpoint spine so transcription review, translation review, and voice/TTS review no longer persist through the Segment Workbench draft API.

This design keeps the current Studio UI shape intact while making the backend reflect the real product model:

- Studio checkpoints are structured upstream review
- Segment Workbench is downstream local repair

## Problem

The current Step 2, Step 3, and Step 4 screens autosave through `updateWorkspaceSegmentWorkbench(...)` and load state through `getWorkspaceSegmentWorkbench(...)`.

That worked as a transitional seam, but it creates three problems:

1. **Wrong domain boundary**
   - transcript review
   - translation review
   - voice/expression review

   are global checkpoint activities, not local repair sessions

2. **Conflated persistence**
   Step drafts and workbench drafts live in the same metadata structure, which makes it hard to reason about lifecycle, approval, and future analytics

3. **Approval has no backend identity**
   the frontend can present `Approve and continue`, but the backend still treats these as draft edits rather than step-native review state

## Chosen approach

We will introduce **step-native review contracts** for Steps 2-4 while keeping persistence **segment-scoped** internally.

This means:

- Step 2 gets a transcript review API
- Step 3 gets a translation review API
- Step 4 gets a voice/expression review API
- each step owns:
  - load view
  - save draft
  - approve checkpoint

Under the hood, per-segment review draft state will still be stored alongside segments in a dedicated metadata namespace, not in a separate top-level document store.

This is intentionally smaller than a full job-document rewrite, but much cleaner than continuing to overload the workbench seam.

## Non-goals

This slice will **not**:

- redesign the Segment Workbench API
- move Step 1 diarization review off its current seam
- redesign payment/review gating
- invent a generic workflow engine for all future step types
- remove existing workbench draft/history behavior

## Architecture

### 1. Separate checkpoint namespace from workbench namespace

Today, workbench state is materialized from:

- `segment.metadata_json["workbench"]`

We will keep that intact for local repair, but add a parallel structure for Studio checkpoint review:

- `segment.metadata_json["studio_review"]`

Recommended structure:

```json
{
  "studio_review": {
    "transcription": {
      "draft_text": "...",
      "updated_at": "..."
    },
    "translation": {
      "draft_text": "...",
      "updated_at": "..."
    },
    "voice": {
      "tts_emotion_hint": "...",
      "tts_tone_hint": "...",
      "updated_at": "..."
    }
  }
}
```

This keeps the checkpoint seam:

- local to each segment
- easy to migrate incrementally
- clearly distinct from workbench history/draft state

### 2. Add job-level checkpoint progress state

Studio checkpoints also need backend approval identity.

We will store step-level approval state in `JobPresentationState.metadata_json`, under a dedicated namespace:

```json
{
  "studio_checkpoint_state": {
    "transcription": {
      "approved_at": "...",
      "approved_by": "workspace_user"
    },
    "translation": {
      "approved_at": "...",
      "approved_by": "workspace_user"
    },
    "voice": {
      "approved_at": "...",
      "approved_by": "workspace_user"
    }
  }
}
```

This is enough for now to support:

- explicit approval state
- workflow advancement checks
- future auditability

We do **not** need a new database table in this slice.

### 3. Introduce dedicated contracts

We should add new response/request models in `domain/contracts.py`.

#### Step 2: transcription review

- `TranscriptReviewLineView`
- `TranscriptReviewView`
- `TranscriptReviewSaveRequest`
- `TranscriptReviewApproveResponse`

Suggested response shape:

```python
class TranscriptReviewLineView(BaseModel):
    segment_id: str
    speaker_id: str | None
    speaker_label: str | None
    start_seconds: float
    end_seconds: float
    source_text_raw: str | None
    corrected_text_current: str | None
    draft_text: str | None

class TranscriptReviewView(BaseModel):
    job_id: str
    checkpoint: str = "transcription"
    approved: bool = False
    approved_at: datetime | None = None
    lines: list[TranscriptReviewLineView]
```

#### Step 3: translation review

- `TranslationReviewLineView`
- `TranslationReviewView`
- `TranslationReviewSaveRequest`
- `TranslationReviewApproveResponse`

#### Step 4: voice/TTS review

- `VoiceReviewSpeakerView`
- `VoiceReviewSegmentView`
- `VoiceReviewView`
- `VoiceReviewSaveRequest`
- `VoiceReviewApproveResponse`

This step should support:

- speaker-level voice assignment data
- segment-level expression tag draft data

Important rule:

- **voice selection remains speaker-level**
- **expression controls remain segment-level**

### 4. Add dedicated application-layer functions

In `application/jobs.py`, add separate functions for:

#### Transcription

- `get_workspace_transcript_review(...)`
- `save_workspace_transcript_review(...)`
- `approve_workspace_transcript_review(...)`

#### Translation

- `get_workspace_translation_review(...)`
- `save_workspace_translation_review(...)`
- `approve_workspace_translation_review(...)`

#### Voice

- `get_workspace_voice_review(...)`
- `save_workspace_voice_review(...)`
- `approve_workspace_voice_review(...)`

These should:

- read canonical current values from existing result tables
- overlay draft values from `segment.metadata_json["studio_review"]`
- mark approval in `JobPresentationState.metadata_json["studio_checkpoint_state"]`

### 5. Keep workflow advancement pragmatic

This slice should not build a new orchestration engine.

Approval handlers should do the minimal backend action needed:

- persist approval state
- refresh/advance the job view in a way the frontend can observe

If explicit task requeueing or stage transition is already available and cheap, use it.
If not, this slice may initially stop at:

- storing approval state
- exposing it through `WorkspaceJobView`/derived logic

The key thing is that checkpoint approval must become a **backend-recognized state**, not only a frontend ritual.

## API surface

Recommended endpoints:

### Step 2

- `GET /workspace/jobs/{job_id}/transcription/review`
- `PUT /workspace/jobs/{job_id}/transcription/review`
- `POST /workspace/jobs/{job_id}/transcription/review/approve`

### Step 3

- `GET /workspace/jobs/{job_id}/translation/review`
- `PUT /workspace/jobs/{job_id}/translation/review`
- `POST /workspace/jobs/{job_id}/translation/review/approve`

### Step 4

- `GET /workspace/jobs/{job_id}/voice/review`
- `PUT /workspace/jobs/{job_id}/voice/review`
- `POST /workspace/jobs/{job_id}/voice/review/approve`

All endpoints should reuse the existing workspace access-token protection path.

## Frontend integration impact

Once the backend contracts exist:

- Step 2 should stop loading/saving through `getWorkspaceSegmentWorkbench` and `updateWorkspaceSegmentWorkbench`
- Step 3 should do the same
- Step 4 should save expression-tag state through the new voice review API

Segment Workbench remains untouched conceptually:

- still opened from Review Results
- still owns local regeneration/history/apply behavior
- no longer doubles as checkpoint persistence

## Data migration strategy

No formal migration is required for this slice.

If `studio_review` metadata is missing:

- getters should fall back to canonical current values
- save endpoints create the namespace lazily

If checkpoint approval state is missing:

- treat as unapproved

This keeps the change backward-compatible with existing jobs.

## Testing strategy

### Backend unit/integration tests

Add tests for:

1. transcript review load/save/approve
2. translation review load/save/approve
3. voice review load/save/approve
4. fallback behavior when no `studio_review` metadata exists
5. approval state persistence in `JobPresentationState.metadata_json`

### Frontend route tests

Update `JobWorkspacePage.test.tsx` so Step 2/3/4:

- consume the new checkpoint endpoints
- keep current rendering behavior
- still allow `Approve and continue`

### Regression protection

Keep tests around:

- Segment Workbench draft save/history
- Review Results → refinement handoff
- non-studio workspace behavior

## Risks

### 1. Duplicate truth between canonical fields and drafts

Mitigation:

- canonical fields remain the source of truth for completed pipeline output
- `studio_review` only stores draft overlay values

### 2. Approval semantics remain partially synthetic

Mitigation:

- make approval persistence explicit now
- leave orchestration deepening for a later slice if needed

### 3. Step 4 can drift between speaker-level voice state and segment-level expression state

Mitigation:

- keep the contract split explicit in the response model
- do not store speaker voice choice in the same payload as segment expression drafts without clear separation

## Success criteria

This slice is successful when:

1. Steps 2-4 no longer depend on workbench endpoints for draft persistence
2. each step has a dedicated backend contract and endpoint set
3. checkpoint approvals are stored as real backend state
4. Segment Workbench remains available as a later refinement tool, not the hidden backing store for checkpoint review
5. existing jobs without new metadata continue to load safely
