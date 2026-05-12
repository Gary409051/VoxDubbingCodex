from __future__ import annotations

import tempfile
from threading import Lock
from pathlib import Path
from mimetypes import guess_type
from uuid import uuid4

from fastapi import BackgroundTasks, Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from voxdubbing.application.pipeline import create_pipeline_run, ensure_task
from voxdubbing.application.jobs import (
    _build_preview_state,
    apply_recommended_voice_to_workspace_speaker,
    apply_source_speaker_voice_to_workspace_speaker,
    apply_uploaded_voice_sample_to_workspace_speaker,
    apply_saved_voice_to_workspace_speaker,
    apply_workspace_payment_event,
    apply_workspace_segment_to_final_mix,
    approve_workspace_diarization_review,
    complete_workspace_job_checkout,
    complete_credit_pack_checkout,
    confirm_workspace_job_checkout,
    create_job,
    create_saved_voice_from_upload,
    delete_account_saved_voice,
    get_account_workspace_view,
    get_current_credit_pack_checkout,
    get_credit_wallet_view,
    get_job_detail,
    approve_workspace_transcript_review,
    approve_workspace_translation_review,
    approve_workspace_voice_review,
    get_workspace_transcript_review,
    save_workspace_transcript_review,
    get_workspace_segment_workbench,
    get_workspace_job_settings,
    get_workspace_job_view,
    get_workspace_translation_review,
    get_workspace_voice_review,
    list_credit_packs,
    merge_workspace_segment,
    regenerate_workspace_segment,
    save_workspace_speaker_voice,
    split_workspace_segment,
    start_credit_pack_checkout,
    start_workspace_job_checkout,
    top_up_credit_wallet,
    update_account_saved_voice,
    update_account_profile,
    update_workspace_segment_review_status,
    update_workspace_segment_workbench_draft,
    update_workspace_job_summary,
    update_workspace_job_settings,
    save_workspace_translation_review,
    save_workspace_voice_review,
)
from voxdubbing.domain.contracts import (
    ApplySpeakerVoiceResponse,
    ApplySavedVoiceRequest,
    ApplySavedVoiceResponse,
    AccountProfileUpdate,
    AccountProfileView,
    AccountWorkspaceView,
    CreditPackCheckoutView,
    CreditPackView,
    CreditWalletTopUpRequest,
    CreditWalletView,
    DiarizationPreview,
    DiarizationRefineResponse,
    DiarizationReviewUpdate,
    JobCreateRequest,
    JobDetail,
    SegmentEditResponse,
    SegmentMergeRequest,
    SegmentSplitRequest,
    SegmentWorkbenchApplyResponse,
    SegmentWorkbenchDraft,
    SegmentWorkbenchRegenerateRequest,
    SegmentWorkbenchRegenerateResponse,
    SegmentReviewStatusUpdate,
    SegmentWorkbenchView,
    SaveSpeakerVoiceRequest,
    SavedVoiceView,
    TranscriptReviewApproveResponse,
    TranscriptReviewSaveRequest,
    TranscriptReviewView,
    TranslationReviewApproveResponse,
    TranslationReviewSaveRequest,
    TranslationReviewView,
    UpdateSavedVoiceRequest,
    VoiceReviewApproveResponse,
    VoiceReviewSaveRequest,
    VoiceReviewView,
    WorkspaceCheckoutConfirmRequest,
    WorkspaceCheckoutView,
    WorkspaceJobSettings,
    WorkspaceJobSummaryUpdate,
    WorkspaceJobView,
)
from voxdubbing.domain.enums import AssetKind, JobMode, PipelineStage
from voxdubbing.infrastructure.database import init_database
from voxdubbing.infrastructure.diarization_review import (
    build_diarization_preview_payload,
    default_diarization_review_payload,
    load_latest_json_asset,
)
from voxdubbing.infrastructure.models import AccountSavedVoice, Job, MediaAsset, Segment, Speaker, Task
from voxdubbing.infrastructure.payments import build_payment_provider
from voxdubbing.infrastructure.settings import load_settings
from voxdubbing.infrastructure.storage import LocalObjectStorage
from voxdubbing.infrastructure.voice_onboarding import build_voice_onboarder
from voxdubbing.workers.db_worker import DemoPipelineWorker


settings = load_settings()
SessionLocal = init_database(settings)
storage = LocalObjectStorage(settings.storage_root)
_RUNNING_WORKSPACE_JOBS: set[str] = set()
_RUNNING_WORKSPACE_JOBS_LOCK = Lock()
app = FastAPI(title="VoxDubbingCodex")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_origin_regex=r"https?://(127\.0\.0\.1|localhost)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", response_class=HTMLResponse)
def smoke_test_ui() -> str:
    return _SMOKE_TEST_HTML


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _run_job_in_background(job_id: str, mode: str = "continue", max_tasks: int = 500) -> None:
    try:
        worker = DemoPipelineWorker(settings=settings)
        if mode == "review_gate":
            worker.run_job_stages_until_idle(
                job_id,
                allowed_stages={
                    PipelineStage.AUDIO_EXTRACT,
                    PipelineStage.SPEECH_ANALYZE,
                    PipelineStage.DIARIZE,
                },
                max_tasks=max_tasks,
            )
        elif mode == "refine_only":
            worker.run_job_stages_until_idle(
                job_id,
                allowed_stages={PipelineStage.SPEAKER_REFINE},
                max_tasks=max_tasks,
            )
        else:
            worker.run_job_until_idle(job_id, max_tasks=max_tasks)
    finally:
        with _RUNNING_WORKSPACE_JOBS_LOCK:
            _RUNNING_WORKSPACE_JOBS.discard(job_id)


def _schedule_job_processing(
    job_id: str,
    *,
    background_tasks: BackgroundTasks,
    mode: str = "continue",
    max_tasks: int = 500,
) -> bool:
    with _RUNNING_WORKSPACE_JOBS_LOCK:
        if job_id in _RUNNING_WORKSPACE_JOBS:
            return False
        _RUNNING_WORKSPACE_JOBS.add(job_id)
    background_tasks.add_task(_run_job_in_background, job_id, mode, max_tasks)
    return True


@app.post("/jobs", response_model=JobDetail)
async def create_job_endpoint(
    background_tasks: BackgroundTasks,
    source_language: str = Form(...),
    target_language: str = Form(...),
    profile: str = Form("demo"),
    auto_start: bool = Form(True),
    mode: JobMode = Form(JobMode.INSTANT),
    ui_locale: str = Form("en"),
    is_anonymous: bool = Form(True),
    account_key: str | None = Form(None),
    input_uri: str | None = Form(None),
    file: UploadFile | None = File(None),
) -> JobDetail:
    request = JobCreateRequest(
        source_language=source_language,
        target_language=target_language,
        profile=profile,
        auto_start=auto_start,
        mode=mode,
        ui_locale=ui_locale,
        is_anonymous=is_anonymous,
        account_key=account_key,
        input_uri=input_uri,
    )
    upload_path: Path | None = None
    upload_name: str | None = None

    if file is not None:
        suffix = Path(file.filename or "upload.bin").suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
            handle.write(await file.read())
            upload_path = Path(handle.name)
        upload_name = file.filename or "upload.bin"

    try:
        with SessionLocal() as session:
            job = create_job(
                session,
                storage,
                request,
                upload_path=upload_path,
                upload_filename=upload_name,
            )
            detail = get_job_detail(session, job.job_id)
            assert detail is not None
            if request.auto_start:
                _schedule_job_processing(job.job_id, background_tasks=background_tasks, mode="continue")
            return detail
    finally:
        if upload_path and upload_path.exists():
            upload_path.unlink()


@app.get("/jobs/{job_id}", response_model=JobDetail)
def get_job_endpoint(job_id: str) -> JobDetail:
    with SessionLocal() as session:
        detail = get_job_detail(session, job_id)
        if detail is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return detail


@app.post("/workspace/jobs", response_model=WorkspaceJobView)
async def create_workspace_job_endpoint(
    background_tasks: BackgroundTasks,
    source_language: str = Form(...),
    target_language: str = Form(...),
    profile: str = Form("demo"),
    auto_start: bool = Form(True),
    mode: JobMode = Form(JobMode.INSTANT),
    ui_locale: str = Form("en"),
    is_anonymous: bool = Form(True),
    account_key: str | None = Form(None),
    input_uri: str | None = Form(None),
    file: UploadFile | None = File(None),
) -> WorkspaceJobView:
    request = JobCreateRequest(
        source_language=source_language,
        target_language=target_language,
        profile=profile,
        auto_start=auto_start,
        mode=mode,
        ui_locale=ui_locale,
        is_anonymous=is_anonymous,
        account_key=account_key,
        input_uri=input_uri,
    )
    upload_path: Path | None = None
    upload_name: str | None = None

    if file is not None:
        suffix = Path(file.filename or "upload.bin").suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
            handle.write(await file.read())
            upload_path = Path(handle.name)
        upload_name = file.filename or "upload.bin"

    try:
        with SessionLocal() as session:
            job = create_job(
                session,
                storage,
                request,
                upload_path=upload_path,
                upload_filename=upload_name,
            )
            workspace = get_workspace_job_view(
                session,
                job.job_id,
                access_token=job.presentation_state.access_token if job.presentation_state else None,
                settings=settings,
            )
            assert workspace is not None
            if request.auto_start:
                _schedule_job_processing(job.job_id, background_tasks=background_tasks, mode="continue")
            return _publicize_workspace_job_view(workspace)
    finally:
        if upload_path and upload_path.exists():
            upload_path.unlink()


@app.get("/workspace/jobs/{job_id}", response_model=WorkspaceJobView)
def get_workspace_job_endpoint(job_id: str, access_token: str | None = None) -> WorkspaceJobView:
    with SessionLocal() as session:
        detail = get_workspace_job_view(session, job_id, access_token=access_token, settings=settings)
        if detail is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return _publicize_workspace_job_view(detail)


@app.patch("/workspace/jobs/{job_id}/summary", response_model=WorkspaceJobView)
def update_workspace_job_summary_endpoint(
    job_id: str,
    summary_update: WorkspaceJobSummaryUpdate = Body(...),
    access_token: str | None = None,
) -> WorkspaceJobView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        detail = update_workspace_job_summary(session, job_id, summary_update, settings=settings)
        if detail is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return _publicize_workspace_job_view(detail)


@app.get("/workspace/jobs/{job_id}/detail", response_model=JobDetail)
def get_workspace_job_detail_endpoint(job_id: str, access_token: str | None = None) -> JobDetail:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        detail = get_job_detail(session, job_id)
        if detail is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return detail


@app.get("/workspace/jobs/{job_id}/transcription/review", response_model=TranscriptReviewView)
def get_workspace_transcript_review_endpoint(job_id: str, access_token: str | None = None) -> TranscriptReviewView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        review = get_workspace_transcript_review(session, job_id)
        if review is None:
            raise HTTPException(status_code=404, detail="Transcript review not found")
        return review


@app.put("/workspace/jobs/{job_id}/transcription/review", response_model=TranscriptReviewView)
def save_workspace_transcript_review_endpoint(
    job_id: str,
    review_update: TranscriptReviewSaveRequest = Body(...),
    access_token: str | None = None,
) -> TranscriptReviewView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        review = save_workspace_transcript_review(session, job_id, review_update)
        if review is None:
            raise HTTPException(status_code=404, detail="Transcript review not found")
        return review


@app.post("/workspace/jobs/{job_id}/transcription/review/approve", response_model=TranscriptReviewApproveResponse)
def approve_workspace_transcript_review_endpoint(
    background_tasks: BackgroundTasks,
    job_id: str,
    access_token: str | None = None,
) -> TranscriptReviewApproveResponse:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        response = approve_workspace_transcript_review(session, job_id)
        if response is None:
            raise HTTPException(status_code=404, detail="Transcript review not found")
        _schedule_job_processing(job_id, background_tasks=background_tasks, mode="continue")
        return response


@app.get("/workspace/jobs/{job_id}/translation/review", response_model=TranslationReviewView)
def get_workspace_translation_review_endpoint(job_id: str, access_token: str | None = None) -> TranslationReviewView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        review = get_workspace_translation_review(session, job_id)
        if review is None:
            raise HTTPException(status_code=404, detail="Translation review not found")
        return review


@app.put("/workspace/jobs/{job_id}/translation/review", response_model=TranslationReviewView)
def save_workspace_translation_review_endpoint(
    job_id: str,
    review_update: TranslationReviewSaveRequest = Body(...),
    access_token: str | None = None,
) -> TranslationReviewView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        review = save_workspace_translation_review(session, job_id, review_update)
        if review is None:
            raise HTTPException(status_code=404, detail="Translation review not found")
        return review


@app.post("/workspace/jobs/{job_id}/translation/review/approve", response_model=TranslationReviewApproveResponse)
def approve_workspace_translation_review_endpoint(
    background_tasks: BackgroundTasks,
    job_id: str,
    access_token: str | None = None,
) -> TranslationReviewApproveResponse:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        response = approve_workspace_translation_review(session, job_id)
        if response is None:
            raise HTTPException(status_code=404, detail="Translation review not found")
        _schedule_job_processing(job_id, background_tasks=background_tasks, mode="continue")
        return response


@app.get("/workspace/jobs/{job_id}/voice/review", response_model=VoiceReviewView)
def get_workspace_voice_review_endpoint(job_id: str, access_token: str | None = None) -> VoiceReviewView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        review = get_workspace_voice_review(session, job_id)
        if review is None:
            raise HTTPException(status_code=404, detail="Voice review not found")
        return review


@app.put("/workspace/jobs/{job_id}/voice/review", response_model=VoiceReviewView)
def save_workspace_voice_review_endpoint(
    job_id: str,
    review_update: VoiceReviewSaveRequest = Body(...),
    access_token: str | None = None,
) -> VoiceReviewView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        review = save_workspace_voice_review(session, job_id, review_update)
        if review is None:
            raise HTTPException(status_code=404, detail="Voice review not found")
        return review


@app.post("/workspace/jobs/{job_id}/voice/review/approve", response_model=VoiceReviewApproveResponse)
def approve_workspace_voice_review_endpoint(
    background_tasks: BackgroundTasks,
    job_id: str,
    access_token: str | None = None,
) -> VoiceReviewApproveResponse:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        response = approve_workspace_voice_review(session, job_id, settings=settings)
        if response is None:
            raise HTTPException(status_code=404, detail="Voice review not found")
        _schedule_job_processing(job_id, background_tasks=background_tasks, mode="continue")
        return response


@app.get("/workspace/jobs/{job_id}/assets/{asset_id}")
def get_workspace_asset_endpoint(job_id: str, asset_id: str, access_token: str | None = None) -> FileResponse:
    with SessionLocal() as session:
        job = _require_workspace_job_access(session, job_id, access_token)
        asset = session.get(MediaAsset, asset_id)
        if asset is None or asset.job_id != job_id:
            raise HTTPException(status_code=404, detail="Asset not found")
        if not _workspace_asset_allowed(job, asset):
            raise HTTPException(status_code=403, detail="Asset is locked until payment.")
        asset_path = storage.uri_to_path(asset.uri)
        if not asset_path.exists():
            raise HTTPException(status_code=404, detail="Asset file not found")
        media_type = guess_type(asset_path.name)[0] or "application/octet-stream"
        return FileResponse(asset_path, media_type=media_type, filename=asset_path.name)


@app.get("/workspace/jobs/{job_id}/diarization/preview", response_model=DiarizationPreview)
def get_workspace_diarization_preview_endpoint(job_id: str, access_token: str | None = None) -> DiarizationPreview:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        job = session.get(Job, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        source_audio = _latest_asset(session, job_id, AssetKind.SOURCE_AUDIO.value)
        speakers = session.scalars(
            select(Speaker).where(Speaker.job_id == job_id).order_by(Speaker.label.asc())
        ).all()
        segments = session.scalars(
            select(Segment).where(Segment.job_id == job_id).order_by(Segment.start_seconds.asc())
        ).all()
        review_payload = _load_diarization_review_payload(session, job_id)
        source_duration_seconds = 0.0
        source_audio_path: Path | None = None
        source_audio_uri: str | None = None
        if source_audio is not None:
            source_audio_uri = source_audio.uri
            source_duration_seconds = float(source_audio.metadata_json.get("duration_seconds") or 0.0)
            source_audio_path = storage.uri_to_path(source_audio.uri)
        preview = build_diarization_preview_payload(
            job_id=job_id,
            source_audio_uri=source_audio_uri,
            source_audio_path=source_audio_path,
            source_duration_seconds=source_duration_seconds,
            speakers=speakers,
            segments=segments,
            origin="current",
            review_payload=review_payload,
        )
        return DiarizationPreview.model_validate(preview)


@app.get("/workspace/jobs/{job_id}/diarization/review", response_model=DiarizationReviewUpdate)
def get_workspace_diarization_review_endpoint(job_id: str, access_token: str | None = None) -> DiarizationReviewUpdate:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        if session.get(Job, job_id) is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return DiarizationReviewUpdate.model_validate(_load_diarization_review_payload(session, job_id))


@app.put("/workspace/jobs/{job_id}/diarization/review", response_model=DiarizationReviewUpdate)
def update_workspace_diarization_review_endpoint(
    background_tasks: BackgroundTasks,
    job_id: str,
    review: DiarizationReviewUpdate = Body(...),
    access_token: str | None = None,
) -> DiarizationReviewUpdate:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        if session.get(Job, job_id) is None:
            raise HTTPException(status_code=404, detail="Job not found")
        payload = review.model_dump()
        uri = storage.write_text_artifact(
            job_id,
            "artifacts/diarization/review.json",
            review.model_dump_json(indent=2),
        )
        session.add(
            MediaAsset(
                asset_id=str(uuid4()),
                job_id=job_id,
                kind=AssetKind.DIARIZATION_REVIEW.value,
                uri=uri,
                metadata_json={
                    "expected_speaker_count": payload.get("expected_speaker_count"),
                    "speaker_hint_count": len(payload.get("speaker_hints") or []),
                    "boundary_hint_count": len(payload.get("boundary_hints") or []),
                    "user_confirmed": bool(payload.get("user_confirmed")),
                },
            )
        )
        session.flush()
        if review.user_confirmed:
            response = approve_workspace_diarization_review(session, job_id)
            if response is None:
                raise HTTPException(status_code=404, detail="Job not found")
            _schedule_job_processing(job_id, background_tasks=background_tasks, mode="continue")
        else:
            session.commit()
        return review


@app.get("/workspace/jobs/{job_id}/settings", response_model=WorkspaceJobSettings)
def get_workspace_job_settings_endpoint(job_id: str, access_token: str | None = None) -> WorkspaceJobSettings:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        settings_view = get_workspace_job_settings(session, job_id)
        if settings_view is None:
            raise HTTPException(status_code=404, detail="Job settings not found")
        return settings_view


@app.put("/workspace/jobs/{job_id}/settings", response_model=WorkspaceJobSettings)
def update_workspace_job_settings_endpoint(
    job_id: str,
    settings_update: WorkspaceJobSettings = Body(...),
    access_token: str | None = None,
) -> WorkspaceJobSettings:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        return update_workspace_job_settings(session, job_id, settings_update)


@app.post("/workspace/jobs/{job_id}/speakers/{speaker_id}/saved-voice", response_model=SavedVoiceView)
def save_workspace_speaker_voice_endpoint(
    job_id: str,
    speaker_id: str,
    request: SaveSpeakerVoiceRequest = Body(...),
    access_token: str | None = None,
) -> SavedVoiceView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        try:
            return save_workspace_speaker_voice(session, job_id, speaker_id, request)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/workspace/jobs/{job_id}/speakers/{speaker_id}/apply-saved-voice", response_model=ApplySavedVoiceResponse)
def apply_saved_voice_to_workspace_speaker_endpoint(
    job_id: str,
    speaker_id: str,
    request: ApplySavedVoiceRequest = Body(...),
    access_token: str | None = None,
) -> ApplySavedVoiceResponse:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        try:
            return apply_saved_voice_to_workspace_speaker(session, job_id, speaker_id, request)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/workspace/jobs/{job_id}/speakers/{speaker_id}/use-source-voice", response_model=ApplySpeakerVoiceResponse)
def apply_source_speaker_voice_to_workspace_speaker_endpoint(
    job_id: str,
    speaker_id: str,
    access_token: str | None = None,
) -> ApplySpeakerVoiceResponse:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        try:
            return apply_source_speaker_voice_to_workspace_speaker(
                session,
                storage,
                settings,
                build_voice_onboarder(settings),
                job_id,
                speaker_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/workspace/jobs/{job_id}/speakers/{speaker_id}/upload-voice-sample", response_model=ApplySpeakerVoiceResponse)
async def apply_uploaded_voice_sample_to_workspace_speaker_endpoint(
    job_id: str,
    speaker_id: str,
    label: str = Form(""),
    preview_text: str = Form(""),
    file: UploadFile = File(...),
    access_token: str | None = None,
) -> ApplySpeakerVoiceResponse:
    suffix = Path(file.filename or "upload.bin").suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
        handle.write(await file.read())
        upload_path = Path(handle.name)
    try:
        with SessionLocal() as session:
            _require_workspace_job_access(session, job_id, access_token)
            try:
                return apply_uploaded_voice_sample_to_workspace_speaker(
                    session,
                    storage,
                    settings,
                    build_voice_onboarder(settings),
                    job_id,
                    speaker_id,
                    source_path=upload_path,
                    filename=file.filename or "upload.bin",
                    label=label,
                    preview_text=preview_text,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        if upload_path.exists():
            upload_path.unlink()


@app.post("/workspace/jobs/{job_id}/speakers/{speaker_id}/reset-recommended-voice", response_model=ApplySpeakerVoiceResponse)
def apply_recommended_voice_to_workspace_speaker_endpoint(
    job_id: str,
    speaker_id: str,
    access_token: str | None = None,
) -> ApplySpeakerVoiceResponse:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        try:
            return apply_recommended_voice_to_workspace_speaker(session, job_id, speaker_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/workspace/jobs/{job_id}/checkout", response_model=WorkspaceCheckoutView)
def start_workspace_checkout_endpoint(job_id: str, access_token: str | None = None) -> WorkspaceCheckoutView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        result = start_workspace_job_checkout(
            session,
            job_id,
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        if result is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return result


@app.post("/workspace/jobs/{job_id}/checkout/confirm", response_model=WorkspaceCheckoutView)
def confirm_workspace_checkout_endpoint(
    job_id: str,
    request: WorkspaceCheckoutConfirmRequest = Body(...),
    access_token: str | None = None,
) -> WorkspaceCheckoutView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        try:
            result = confirm_workspace_job_checkout(
                session,
                job_id,
                request,
                settings=settings,
                payment_provider=build_payment_provider(settings),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return result


@app.post("/workspace/jobs/{job_id}/checkout/complete", response_model=WorkspaceCheckoutView)
def complete_workspace_checkout_endpoint(job_id: str, access_token: str | None = None) -> WorkspaceCheckoutView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        try:
            result = complete_workspace_job_checkout(session, job_id, settings=settings)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return result


@app.post("/payments/webhooks/mock-stripe", response_model=WorkspaceCheckoutView)
def mock_stripe_webhook_endpoint(payload: dict = Body(...)) -> WorkspaceCheckoutView:
    provider = build_payment_provider(settings, provider_name="mock_stripe")
    event = provider.parse_webhook_event(payload)
    if event is None:
        raise HTTPException(status_code=400, detail="Invalid webhook payload.")
    with SessionLocal() as session:
        result = apply_workspace_payment_event(session, event=event)
        if result is None:
            raise HTTPException(status_code=404, detail="Payment attempt not found")
        return result


@app.post("/payments/webhooks/stripe")
async def stripe_webhook_endpoint(request: Request) -> dict[str, str | bool]:
    provider = build_payment_provider(settings, provider_name="stripe")
    raw_body = await request.body()
    try:
        event = provider.parse_webhook_request(raw_body=raw_body, headers=dict(request.headers))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if event is None:
        raise HTTPException(status_code=400, detail="Invalid Stripe webhook payload.")
    with SessionLocal() as session:
        result = apply_workspace_payment_event(session, event=event)
        return {
            "received": True,
            "outcome": result.checkout_state if result is not None else "not_found",
        }


@app.get("/workspace/wallets/{account_key}", response_model=CreditWalletView)
def get_workspace_wallet_endpoint(account_key: str, currency: str = "USD") -> CreditWalletView:
    with SessionLocal() as session:
        return get_credit_wallet_view(session, account_key, currency=currency.upper())


@app.get("/workspace/accounts/{account_key}", response_model=AccountWorkspaceView)
def get_workspace_account_endpoint(account_key: str) -> AccountWorkspaceView:
    with SessionLocal() as session:
        return get_account_workspace_view(session, account_key)


@app.put("/workspace/accounts/{account_key}", response_model=AccountProfileView)
def update_workspace_account_endpoint(
    account_key: str,
    profile_update: AccountProfileUpdate = Body(...),
) -> AccountProfileView:
    with SessionLocal() as session:
        return update_account_profile(session, account_key, profile_update)


@app.get("/workspace/accounts/{account_key}/saved-voices", response_model=list[SavedVoiceView])
def list_saved_voices_endpoint(account_key: str) -> list[SavedVoiceView]:
    with SessionLocal() as session:
        return get_account_workspace_view(session, account_key).saved_voices


@app.delete("/workspace/accounts/{account_key}/saved-voices/{saved_voice_id}")
def delete_saved_voice_endpoint(account_key: str, saved_voice_id: str) -> dict[str, bool]:
    with SessionLocal() as session:
        deleted = delete_account_saved_voice(session, account_key, saved_voice_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Saved voice not found")
        return {"deleted": True}


@app.put("/workspace/accounts/{account_key}/saved-voices/{saved_voice_id}", response_model=SavedVoiceView)
def update_saved_voice_endpoint(
    account_key: str,
    saved_voice_id: str,
    request: UpdateSavedVoiceRequest = Body(...),
) -> SavedVoiceView:
    with SessionLocal() as session:
        updated = update_account_saved_voice(session, account_key, saved_voice_id, request)
        if updated is None:
            raise HTTPException(status_code=404, detail="Saved voice not found")
        return updated


@app.get("/workspace/accounts/{account_key}/saved-voices/{saved_voice_id}/reference")
def get_saved_voice_reference_endpoint(account_key: str, saved_voice_id: str) -> FileResponse:
    with SessionLocal() as session:
        saved_voice = session.scalar(
            select(AccountSavedVoice).where(
                AccountSavedVoice.account_key == account_key,
                AccountSavedVoice.saved_voice_id == saved_voice_id,
            )
        )
        if saved_voice is None:
            raise HTTPException(status_code=404, detail="Saved voice not found")
        reference_uri = str((saved_voice.metadata_json or {}).get("reference_audio_uri") or "").strip()
        if not reference_uri:
            raise HTTPException(status_code=404, detail="Reference audio not found")
        asset_path = storage.uri_to_path(reference_uri)
        if not asset_path.exists():
            raise HTTPException(status_code=404, detail="Reference audio file not found")
        media_type = guess_type(asset_path.name)[0] or "application/octet-stream"
        return FileResponse(asset_path, media_type=media_type, filename=asset_path.name)


@app.post("/workspace/accounts/{account_key}/saved-voices/upload", response_model=SavedVoiceView)
async def upload_saved_voice_endpoint(
    account_key: str,
    label: str = Form(""),
    preview_text: str = Form(""),
    file: UploadFile = File(...),
) -> SavedVoiceView:
    suffix = Path(file.filename or "reference.bin").suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
        handle.write(await file.read())
        upload_path = Path(handle.name)
    try:
        with SessionLocal() as session:
            return create_saved_voice_from_upload(
                session,
                storage,
                settings,
                build_voice_onboarder(settings),
                account_key,
                source_path=upload_path,
                filename=file.filename or "reference.bin",
                label=label,
                preview_text=preview_text or None,
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        if upload_path.exists():
            upload_path.unlink()


@app.post("/workspace/wallets/{account_key}/topups", response_model=CreditWalletView)
def top_up_workspace_wallet_endpoint(
    account_key: str,
    top_up_request: CreditWalletTopUpRequest = Body(...),
) -> CreditWalletView:
    with SessionLocal() as session:
        return top_up_credit_wallet(session, account_key, top_up_request)


@app.get("/workspace/credit-packs", response_model=list[CreditPackView])
def list_credit_packs_endpoint() -> list[CreditPackView]:
    return list_credit_packs(settings)


@app.post("/workspace/wallets/{account_key}/credit-packs/{pack_id}/checkout", response_model=CreditPackCheckoutView)
def start_credit_pack_checkout_endpoint(account_key: str, pack_id: str) -> CreditPackCheckoutView:
    with SessionLocal() as session:
        try:
            return start_credit_pack_checkout(
                session,
                account_key,
                pack_id,
                settings=settings,
                payment_provider=build_payment_provider(settings),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/workspace/wallets/{account_key}/credit-pack-checkouts/current", response_model=CreditPackCheckoutView)
def get_current_credit_pack_checkout_endpoint(account_key: str) -> CreditPackCheckoutView:
    with SessionLocal() as session:
        checkout = get_current_credit_pack_checkout(session, account_key, settings=settings)
        if checkout is None:
            raise HTTPException(status_code=404, detail="No active credit pack checkout")
        return checkout


@app.post(
    "/workspace/wallets/{account_key}/credit-pack-checkouts/{payment_id}/complete",
    response_model=CreditWalletView,
)
def complete_credit_pack_checkout_endpoint(account_key: str, payment_id: str) -> CreditWalletView:
    with SessionLocal() as session:
        wallet = complete_credit_pack_checkout(session, account_key, payment_id, settings=settings)
        if wallet is None:
            raise HTTPException(status_code=404, detail="Credit pack checkout not found")
        return wallet


@app.get("/workspace/jobs/{job_id}/segments/{segment_id}/workbench", response_model=SegmentWorkbenchView)
def get_workspace_segment_workbench_endpoint(
    job_id: str,
    segment_id: str,
    access_token: str | None = None,
) -> SegmentWorkbenchView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        workbench = get_workspace_segment_workbench(session, job_id, segment_id)
        if workbench is None:
            raise HTTPException(status_code=404, detail="Segment workbench not found")
        return _publicize_segment_workbench_view(workbench, access_token=access_token)


@app.put("/workspace/jobs/{job_id}/segments/{segment_id}/workbench", response_model=SegmentWorkbenchView)
def update_workspace_segment_workbench_endpoint(
    job_id: str,
    segment_id: str,
    draft_update: SegmentWorkbenchDraft = Body(...),
    access_token: str | None = None,
) -> SegmentWorkbenchView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        workbench = update_workspace_segment_workbench_draft(session, job_id, segment_id, draft_update)
        if workbench is None:
            raise HTTPException(status_code=404, detail="Segment workbench not found")
        return _publicize_segment_workbench_view(workbench, access_token=access_token)


@app.put("/workspace/jobs/{job_id}/segments/{segment_id}/review-status", response_model=SegmentWorkbenchView)
def update_workspace_segment_review_status_endpoint(
    job_id: str,
    segment_id: str,
    review_update: SegmentReviewStatusUpdate = Body(...),
    access_token: str | None = None,
) -> SegmentWorkbenchView:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        workbench = update_workspace_segment_review_status(session, job_id, segment_id, review_update)
        if workbench is None:
            raise HTTPException(status_code=404, detail="Segment workbench not found")
        return _publicize_segment_workbench_view(workbench, access_token=access_token)


@app.post("/workspace/jobs/{job_id}/segments/{segment_id}/split", response_model=SegmentEditResponse)
def split_workspace_segment_endpoint(
    job_id: str,
    segment_id: str,
    split_request: SegmentSplitRequest = Body(...),
    access_token: str | None = None,
) -> SegmentEditResponse:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        try:
            result = split_workspace_segment(session, job_id, segment_id, split_request, settings=settings)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=404, detail="Segment not found")
        return result


@app.post("/workspace/jobs/{job_id}/segments/{segment_id}/merge", response_model=SegmentEditResponse)
def merge_workspace_segment_endpoint(
    job_id: str,
    segment_id: str,
    merge_request: SegmentMergeRequest = Body(...),
    access_token: str | None = None,
) -> SegmentEditResponse:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        try:
            result = merge_workspace_segment(session, job_id, segment_id, merge_request)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=404, detail="Segment not found")
        return result


@app.post(
    "/workspace/jobs/{job_id}/segments/{segment_id}/workbench/regenerate",
    response_model=SegmentWorkbenchRegenerateResponse,
)
def regenerate_workspace_segment_endpoint(
    job_id: str,
    segment_id: str,
    regenerate_request: SegmentWorkbenchRegenerateRequest = Body(...),
    access_token: str | None = None,
) -> SegmentWorkbenchRegenerateResponse:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        result = regenerate_workspace_segment(session, job_id, segment_id, regenerate_request)
        if result is None:
            raise HTTPException(status_code=404, detail="Segment workbench not found")
        return result


@app.post(
    "/workspace/jobs/{job_id}/segments/{segment_id}/workbench/apply",
    response_model=SegmentWorkbenchApplyResponse,
)
def apply_workspace_segment_endpoint(
    job_id: str,
    segment_id: str,
    access_token: str | None = None,
) -> SegmentWorkbenchApplyResponse:
    with SessionLocal() as session:
        _require_workspace_job_access(session, job_id, access_token)
        result = apply_workspace_segment_to_final_mix(
            session,
            job_id,
            segment_id,
            force_segment_remix=settings.tts_synthesis_mode == "dialogue",
        )
        if result is None:
            raise HTTPException(status_code=404, detail="Segment workbench not found")
        return result


@app.get("/jobs")
def list_jobs_endpoint(limit: int = 20) -> dict:
    with SessionLocal() as session:
        jobs = session.scalars(
            select(Job).order_by(Job.created_at.desc()).limit(max(1, min(limit, 100)))
        ).all()
        return {
            "jobs": [
                {
                    "job_id": job.job_id,
                    "status": job.status,
                    "source_language": job.source_language,
                    "target_language": job.target_language,
                    "profile": job.profile,
                    "created_at": job.created_at.isoformat(),
                    "updated_at": job.updated_at.isoformat(),
                }
                for job in jobs
            ]
        }


@app.get("/jobs/{job_id}/diarization/preview", response_model=DiarizationPreview)
def get_diarization_preview_endpoint(job_id: str) -> DiarizationPreview:
    with SessionLocal() as session:
        job = session.get(Job, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        source_audio = _latest_asset(session, job_id, AssetKind.SOURCE_AUDIO.value)
        speakers = session.scalars(
            select(Speaker).where(Speaker.job_id == job_id).order_by(Speaker.label.asc())
        ).all()
        segments = session.scalars(
            select(Segment).where(Segment.job_id == job_id).order_by(Segment.start_seconds.asc())
        ).all()
        review_payload = _load_diarization_review_payload(session, job_id)
        source_duration_seconds = 0.0
        source_audio_path: Path | None = None
        source_audio_uri: str | None = None
        if source_audio is not None:
            source_audio_uri = source_audio.uri
            source_duration_seconds = float(source_audio.metadata_json.get("duration_seconds") or 0.0)
            source_audio_path = storage.uri_to_path(source_audio.uri)
        preview = build_diarization_preview_payload(
            job_id=job_id,
            source_audio_uri=source_audio_uri,
            source_audio_path=source_audio_path,
            source_duration_seconds=source_duration_seconds,
            speakers=speakers,
            segments=segments,
            origin="current",
            review_payload=review_payload,
        )
        return DiarizationPreview.model_validate(preview)


@app.get("/jobs/{job_id}/diarization/review", response_model=DiarizationReviewUpdate)
def get_diarization_review_endpoint(job_id: str) -> DiarizationReviewUpdate:
    with SessionLocal() as session:
        if session.get(Job, job_id) is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return DiarizationReviewUpdate.model_validate(_load_diarization_review_payload(session, job_id))


@app.put("/jobs/{job_id}/diarization/review", response_model=DiarizationReviewUpdate)
def update_diarization_review_endpoint(
    job_id: str,
    review: DiarizationReviewUpdate = Body(...),
) -> DiarizationReviewUpdate:
    with SessionLocal() as session:
        if session.get(Job, job_id) is None:
            raise HTTPException(status_code=404, detail="Job not found")
        payload = review.model_dump()
        uri = storage.write_text_artifact(
            job_id,
            "artifacts/diarization/review.json",
            review.model_dump_json(indent=2),
        )
        session.add(
            MediaAsset(
                asset_id=str(uuid4()),
                job_id=job_id,
                kind=AssetKind.DIARIZATION_REVIEW.value,
                uri=uri,
                metadata_json={
                    "expected_speaker_count": payload.get("expected_speaker_count"),
                    "speaker_hint_count": len(payload.get("speaker_hints") or []),
                    "boundary_hint_count": len(payload.get("boundary_hints") or []),
                    "user_confirmed": bool(payload.get("user_confirmed")),
                },
            )
        )
        session.commit()
        return review


@app.post("/jobs/{job_id}/diarization/refine", response_model=DiarizationRefineResponse)
def refine_diarization_endpoint(job_id: str) -> DiarizationRefineResponse:
    with SessionLocal() as session:
        stmt = (
            select(Job)
            .where(Job.job_id == job_id)
            .options(selectinload(Job.segments))
        )
        job = session.scalar(stmt)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        if not job.segments:
            raise HTTPException(status_code=409, detail="No diarized segments available yet")
        existing_task = session.scalar(
            select(Task)
            .where(
                Task.job_id == job_id,
                Task.stage == PipelineStage.SPEAKER_REFINE.value,
                Task.status.in_(["PENDING", "PROCESSING"]),
            )
            .order_by(Task.created_at.asc())
            .limit(1)
        )
        if existing_task is not None:
            return DiarizationRefineResponse(
                job_id=job_id,
                run_id=existing_task.run_id,
                task_id=existing_task.task_id,
                status=existing_task.status,
            )
        run = create_pipeline_run(session, job)
        task = ensure_task(session, run, PipelineStage.SPEAKER_REFINE, payload={"trigger": "user_review"})
        session.commit()
        return DiarizationRefineResponse(
            job_id=job_id,
            run_id=run.run_id,
            task_id=task.task_id,
            status=task.status,
        )


@app.post("/jobs/{job_id}/run")
def run_job_until_idle_endpoint(job_id: str, mode: str = "continue", max_tasks: int = 500) -> dict:
    with SessionLocal() as session:
        if session.get(Job, job_id) is None:
            raise HTTPException(status_code=404, detail="Job not found")
    worker = DemoPipelineWorker(settings=settings)
    if mode == "review_gate":
        processed = worker.run_job_stages_until_idle(
            job_id,
            allowed_stages={
                PipelineStage.AUDIO_EXTRACT,
                PipelineStage.SPEECH_ANALYZE,
                PipelineStage.DIARIZE,
            },
            max_tasks=max_tasks,
        )
    elif mode == "refine_only":
        processed = worker.run_job_stages_until_idle(
            job_id,
            allowed_stages={PipelineStage.SPEAKER_REFINE},
            max_tasks=max_tasks,
        )
    elif mode == "continue":
        processed = worker.run_job_until_idle(job_id, max_tasks=max_tasks)
    else:
        raise HTTPException(status_code=400, detail="Unsupported run mode")
    with SessionLocal() as session:
        detail = get_job_detail(session, job_id)
        assert detail is not None
        pending_count = session.scalar(
            select(func.count(Task.task_id)).where(Task.job_id == job_id, Task.status == "PENDING")
        ) or 0
        return {
            "job_id": job_id,
            "mode": mode,
            "processed_task_count": processed,
            "status": detail.status,
            "pending_task_count": pending_count,
        }


def _latest_asset(session, job_id: str, kind: str) -> MediaAsset | None:
    assets = session.scalars(
        select(MediaAsset).where(MediaAsset.job_id == job_id, MediaAsset.kind == kind)
    ).all()
    if not assets:
        return None
    return sorted(assets, key=lambda item: item.created_at)[-1]


def _load_diarization_review_payload(session, job_id: str) -> dict:
    assets = session.scalars(
        select(MediaAsset).where(MediaAsset.job_id == job_id, MediaAsset.kind == AssetKind.DIARIZATION_REVIEW.value)
    ).all()
    payload = load_latest_json_asset(storage, assets) if assets else None
    return payload or default_diarization_review_payload()


def _require_workspace_job_access(session, job_id: str, access_token: str | None) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    presentation = job.presentation_state
    if presentation and presentation.is_anonymous and presentation.access_token and access_token != presentation.access_token:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


def _publicize_workspace_job_view(detail: WorkspaceJobView) -> WorkspaceJobView:
    if detail.preview.asset_id is None:
        return detail
    access_suffix = f"?access_token={detail.access_token}" if detail.access_token else ""
    preview_uri = f"/workspace/jobs/{detail.job_id}/assets/{detail.preview.asset_id}{access_suffix}"
    return detail.model_copy(
        update={
            "preview": detail.preview.model_copy(
                update={
                    "uri": preview_uri,
                }
            )
        }
    )


def _publicize_segment_workbench_view(
    detail: SegmentWorkbenchView,
    *,
    access_token: str | None,
) -> SegmentWorkbenchView:
    return detail.model_copy(
        update={
            "source_audio": _publicize_audio_slot(detail.job_id, detail.source_audio, access_token=access_token),
            "tts_audio": _publicize_audio_slot(detail.job_id, detail.tts_audio, access_token=access_token),
            "aligned_audio": _publicize_audio_slot(detail.job_id, detail.aligned_audio, access_token=access_token),
            "history": [
                entry.model_copy(
                    update={
                        "source_audio": _publicize_audio_slot(detail.job_id, entry.source_audio, access_token=access_token),
                        "tts_audio": _publicize_audio_slot(detail.job_id, entry.tts_audio, access_token=access_token),
                        "aligned_audio": _publicize_audio_slot(detail.job_id, entry.aligned_audio, access_token=access_token),
                    }
                )
                for entry in detail.history
            ],
        }
    )


def _publicize_audio_slot(job_id: str, slot, *, access_token: str | None):
    if slot.asset_id is None:
        return slot
    access_suffix = f"?access_token={access_token}" if access_token else ""
    return slot.model_copy(
        update={
            "uri": f"/workspace/jobs/{job_id}/assets/{slot.asset_id}{access_suffix}",
        }
    )


def _workspace_asset_allowed(job: Job, asset: MediaAsset) -> bool:
    presentation = job.presentation_state
    if presentation is None or presentation.unlock_status == "UNLOCKED":
        return True
    if asset.kind not in {AssetKind.FINAL_VIDEO.value, AssetKind.MIXED_AUDIO.value}:
        return True
    preview = _build_preview_state(job.assets, presentation)
    return asset.asset_id == preview.get("asset_id")


_SMOKE_TEST_HTML = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>VoxDubbingCodex Smoke Test</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f5f7fb;
      --panel: #ffffff;
      --line: #d7deea;
      --ink: #172033;
      --muted: #5a6781;
      --accent: #2563eb;
      --accent-2: #0f766e;
      --warn: #b45309;
      --danger: #b91c1c;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: var(--ink);
      background: var(--bg);
    }
    .page {
      max-width: 1440px;
      margin: 0 auto;
      padding: 20px;
      display: grid;
      gap: 16px;
    }
    .grid {
      display: grid;
      grid-template-columns: 340px minmax(0, 1fr);
      gap: 16px;
      align-items: start;
    }
    .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 16px;
    }
    h1, h2, h3 {
      margin: 0 0 12px;
      font-size: 16px;
    }
    h1 {
      font-size: 20px;
    }
    p, label, small {
      color: var(--muted);
    }
    .row, .stack {
      display: grid;
      gap: 10px;
    }
    .row-2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
    }
    input, textarea, select, button {
      font: inherit;
    }
    input, textarea, select {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 10px 12px;
      background: #fff;
      color: var(--ink);
    }
    textarea {
      min-height: 96px;
      resize: vertical;
    }
    button {
      border: 1px solid var(--line);
      background: #fff;
      color: var(--ink);
      border-radius: 6px;
      padding: 9px 12px;
      cursor: pointer;
    }
    button.primary {
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
    }
    button.secondary {
      background: var(--accent-2);
      border-color: var(--accent-2);
      color: #fff;
    }
    .button-row {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .jobs {
      display: grid;
      gap: 8px;
      max-height: 320px;
      overflow: auto;
    }
    .job-card {
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 10px;
      background: #fbfcff;
      cursor: pointer;
    }
    .job-card.active {
      border-color: var(--accent);
      box-shadow: 0 0 0 1px var(--accent) inset;
    }
    .pill {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 12px;
      background: #eef2ff;
      color: #3730a3;
    }
    .pill.done { background: #dcfce7; color: #166534; }
    .pill.failed { background: #fee2e2; color: #991b1b; }
    .pill.processing { background: #dbeafe; color: #1d4ed8; }
    .pill.pending { background: #f3f4f6; color: #374151; }
    .meta {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 10px;
      margin-bottom: 10px;
    }
    .metric {
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 10px;
      background: #fbfcff;
    }
    .metric strong {
      display: block;
      color: var(--ink);
    }
    .task-list, .segment-list {
      display: grid;
      gap: 6px;
      max-height: 260px;
      overflow: auto;
    }
    .task, .segment {
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 8px 10px;
      background: #fff;
    }
    .wave {
      position: relative;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: #fcfdff;
      height: 180px;
      overflow: hidden;
    }
    .wave-bars {
      position: absolute;
      inset: 0;
      display: flex;
      align-items: center;
      gap: 1px;
      padding: 0 6px;
    }
    .wave-bar {
      flex: 1 1 auto;
      background: #cbd5e1;
      border-radius: 999px;
      opacity: 0.9;
    }
    .segment-overlay {
      position: absolute;
      bottom: 8px;
      height: 34px;
      border-radius: 4px;
      opacity: 0.72;
      border: 1px solid rgba(15, 23, 42, 0.15);
      overflow: hidden;
    }
    .segment-overlay span {
      position: absolute;
      inset: 0;
      padding: 4px 6px;
      font-size: 11px;
      color: #0f172a;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    pre {
      margin: 0;
      white-space: pre-wrap;
      word-break: break-word;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12px;
      color: #1f2937;
    }
    .muted {
      color: var(--muted);
    }
    .notice {
      font-size: 13px;
      color: var(--muted);
      margin-top: 6px;
    }
  </style>
</head>
<body>
  <div class="page">
    <div class="panel">
      <h1>VoxDubbingCodex Smoke Test Console</h1>
      <p>A lightweight UI for creating jobs, running the worker, reviewing diarization, and checking end-to-end pipeline behavior.</p>
    </div>

    <div class="grid">
      <div class="stack">
        <div class="panel">
          <h2>Create Job</h2>
          <form id="job-form" class="stack">
            <div class="row-2">
              <div>
                <label>Source language</label>
                <input name="source_language" value="en" required>
              </div>
              <div>
                <label>Target language</label>
                <input name="target_language" value="zh" required>
              </div>
            </div>
            <div>
              <label>Profile</label>
              <input name="profile" value="demo">
            </div>
            <div>
              <label>Input URI (optional)</label>
              <input name="input_uri" placeholder="file:///path/to/video.mp4">
            </div>
            <div>
              <label>Upload file (optional)</label>
              <input name="file" type="file" accept="video/*,audio/*">
            </div>
            <label><input type="checkbox" name="auto_start" checked> Auto start</label>
            <div class="button-row">
              <button class="primary" type="submit">Create Job</button>
              <button type="button" id="refresh-jobs">Refresh Jobs</button>
            </div>
          </form>
          <div id="create-status" class="notice"></div>
        </div>

        <div class="panel">
          <h2>Recent Jobs</h2>
          <div id="jobs" class="jobs"></div>
        </div>
      </div>

      <div class="stack">
        <div class="panel">
            <div class="button-row" style="justify-content: space-between; align-items: center;">
              <h2 style="margin: 0;">Current Job</h2>
              <div class="button-row">
                <button id="refresh-job">Refresh</button>
                <button class="secondary" id="run-review-gate">1. Run to Review Gate</button>
                <button id="continue-job">4. Continue Pipeline</button>
                <button id="load-preview">Reload Preview</button>
              </div>
            </div>
          <div id="current-job" class="notice">No job selected yet.</div>
          <div id="job-meta" class="meta"></div>
          <div class="row-2">
            <div>
              <h3>Tasks</h3>
              <div id="tasks" class="task-list"></div>
            </div>
            <div>
              <h3>Segments</h3>
              <div id="segments" class="segment-list"></div>
            </div>
          </div>
        </div>

        <div class="panel">
          <h2>Diarization Review</h2>
          <div id="preview-summary" class="notice">Preview not loaded yet.</div>
          <div id="waveform" class="wave"></div>
          <div class="row-2" style="margin-top: 12px;">
            <div>
              <label>Expected speaker count</label>
              <input id="expected-speaker-count" type="number" min="1" step="1" placeholder="optional">
            </div>
            <div>
              <label>User confirmed</label>
              <select id="user-confirmed">
                <option value="false">false</option>
                <option value="true">true</option>
              </select>
            </div>
          </div>
          <div style="margin-top: 10px;">
            <label>Speaker hints JSON</label>
            <textarea id="speaker-hints">[]</textarea>
            <div class="notice">Use one sample region per speaker. That anchor region is enough for review-driven refinement.</div>
          </div>
          <div style="margin-top: 10px;">
            <label>Optional tags JSON</label>
            <textarea id="optional-tags">{}</textarea>
          </div>
          <div style="margin-top: 10px;">
            <label>Notes</label>
            <textarea id="review-notes"></textarea>
          </div>
          <div class="button-row" style="margin-top: 10px;">
            <button class="primary" id="save-review">Save Review Only</button>
            <button class="secondary" id="apply-review">2. Apply Review + Refresh</button>
            <button id="reload-review">Reload Review</button>
          </div>
          <div id="review-status" class="notice"></div>
        </div>

        <div class="panel">
          <h2>Raw Preview Payload</h2>
          <pre id="preview-json">{}</pre>
        </div>
      </div>
    </div>
  </div>

  <script>
    let currentJobId = null;
    let currentPreview = null;

    function escapeHtml(value) {
      return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;");
    }

    function statusClass(status) {
      const key = String(status || "").toLowerCase();
      if (key.includes("done")) return "done";
      if (key.includes("fail")) return "failed";
      if (key.includes("process")) return "processing";
      return "pending";
    }

    async function api(path, options = {}) {
      const response = await fetch(path, options);
      if (!response.ok) {
        const text = await response.text();
        throw new Error(text || response.statusText);
      }
      const contentType = response.headers.get("content-type") || "";
      if (contentType.includes("application/json")) {
        return await response.json();
      }
      return await response.text();
    }

    async function refreshJobs() {
      const data = await api("/jobs");
      const jobsEl = document.getElementById("jobs");
      jobsEl.innerHTML = "";
      for (const job of data.jobs) {
        const card = document.createElement("button");
        card.type = "button";
        card.className = "job-card" + (job.job_id === currentJobId ? " active" : "");
        card.innerHTML = `
          <div style="display:flex; justify-content:space-between; gap:8px; align-items:center;">
            <strong>${escapeHtml(job.job_id)}</strong>
            <span class="pill ${statusClass(job.status)}">${escapeHtml(job.status)}</span>
          </div>
          <div class="muted" style="margin-top:6px;">${escapeHtml(job.source_language)} -> ${escapeHtml(job.target_language)}</div>
          <div class="muted" style="margin-top:4px;">${escapeHtml(job.created_at)}</div>
        `;
        card.addEventListener("click", async () => {
          currentJobId = job.job_id;
          await refreshJobs();
          await loadJob(job.job_id);
          await loadReview();
        });
        jobsEl.appendChild(card);
      }
    }

    async function loadJob(jobId = currentJobId) {
      if (!jobId) return;
      const job = await api(`/jobs/${jobId}`);
      currentJobId = job.job_id;
      document.getElementById("current-job").innerHTML = `
        <strong>${escapeHtml(job.job_id)}</strong>
        <span class="pill ${statusClass(job.status)}">${escapeHtml(job.status)}</span>
      `;
      document.getElementById("job-meta").innerHTML = `
        <div class="metric"><small>Languages</small><strong>${escapeHtml(job.source_language)} -> ${escapeHtml(job.target_language)}</strong></div>
        <div class="metric"><small>Assets</small><strong>${job.assets.length}</strong></div>
        <div class="metric"><small>Speakers</small><strong>${job.speakers.length}</strong></div>
        <div class="metric"><small>Segments</small><strong>${job.segments.length}</strong></div>
      `;
      document.getElementById("tasks").innerHTML = job.tasks.map(task => `
        <div class="task">
          <div style="display:flex; justify-content:space-between; gap:8px;">
            <strong>${escapeHtml(task.stage)}</strong>
            <span class="pill ${statusClass(task.status)}">${escapeHtml(task.status)}</span>
          </div>
          <div class="muted">segment=${escapeHtml(task.segment_id || "job")} attempts=${task.attempts}</div>
          ${task.error_message ? `<div style="color:#991b1b; margin-top:4px;">${escapeHtml(task.error_message)}</div>` : ""}
        </div>
      `).join("");
      document.getElementById("segments").innerHTML = job.segments.map(segment => `
        <div class="segment">
          <div style="display:flex; justify-content:space-between; gap:8px;">
            <strong>${escapeHtml(segment.segment_id)}</strong>
            <span class="pill ${statusClass(segment.status)}">${escapeHtml(segment.status)}</span>
          </div>
          <div class="muted">${segment.start_seconds.toFixed(2)}s - ${segment.end_seconds.toFixed(2)}s</div>
          <div style="margin-top:4px;">${escapeHtml(segment.source_text || segment.source_text_raw || "")}</div>
          ${segment.translated_text ? `<div class="muted" style="margin-top:4px;">${escapeHtml(segment.translated_text)}</div>` : ""}
        </div>
      `).join("");
      await refreshJobs();
    }

    function renderWaveform(preview) {
      const container = document.getElementById("waveform");
      container.innerHTML = "";
      if (!preview || !preview.waveform || !preview.waveform.points || !preview.waveform.points.length) {
        container.innerHTML = '<div class="notice" style="padding:12px;">No waveform preview yet.</div>';
        return;
      }
      const bars = document.createElement("div");
      bars.className = "wave-bars";
      for (const point of preview.waveform.points) {
        const bar = document.createElement("div");
        bar.className = "wave-bar";
        bar.style.height = `${Math.max(4, point * 100)}%`;
        bars.appendChild(bar);
      }
      container.appendChild(bars);

      const duration = preview.duration_seconds || 1;
      for (const segment of preview.segments || []) {
        const overlay = document.createElement("div");
        overlay.className = "segment-overlay";
        overlay.style.left = `${(segment.start_seconds / duration) * 100}%`;
        overlay.style.width = `${Math.max(((segment.end_seconds - segment.start_seconds) / duration) * 100, 1)}%`;
        overlay.style.background = segment.color || "#94a3b8";
        overlay.innerHTML = `<span>${escapeHtml(segment.speaker_label || "unknown")}</span>`;
        container.appendChild(overlay);
      }
    }

    async function loadPreview() {
      if (!currentJobId) return;
      currentPreview = await api(`/jobs/${currentJobId}/diarization/preview`);
      document.getElementById("preview-summary").textContent =
        `origin=${currentPreview.origin} | speakers=${currentPreview.summary.speaker_count} | segments=${currentPreview.summary.segment_count} | overlaps=${currentPreview.summary.overlap_segment_count}`;
      document.getElementById("preview-json").textContent = JSON.stringify(currentPreview, null, 2);
      renderWaveform(currentPreview);
    }

    async function loadReview() {
      if (!currentJobId) return;
      const review = await api(`/jobs/${currentJobId}/diarization/review`);
      document.getElementById("expected-speaker-count").value = review.expected_speaker_count ?? "";
      document.getElementById("user-confirmed").value = String(Boolean(review.user_confirmed));
      document.getElementById("speaker-hints").value = JSON.stringify(review.speaker_hints || [], null, 2);
      document.getElementById("optional-tags").value = JSON.stringify(review.optional_tags || {}, null, 2);
      document.getElementById("review-notes").value = review.notes || "";
    }

    async function saveReview() {
      if (!currentJobId) return;
      const payload = {
        expected_speaker_count: document.getElementById("expected-speaker-count").value ? Number(document.getElementById("expected-speaker-count").value) : null,
        user_confirmed: document.getElementById("user-confirmed").value === "true",
        speaker_hints: JSON.parse(document.getElementById("speaker-hints").value || "[]"),
        boundary_hints: [],
        optional_tags: JSON.parse(document.getElementById("optional-tags").value || "{}"),
        notes: document.getElementById("review-notes").value || "",
      };
      await api(`/jobs/${currentJobId}/diarization/review`, {
        method: "PUT",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload),
      });
      document.getElementById("review-status").textContent = "Review saved.";
      await loadPreview();
    }

    async function runRefine() {
      if (!currentJobId) return;
      const result = await api(`/jobs/${currentJobId}/diarization/refine`, {method: "POST"});
      document.getElementById("review-status").textContent = `Refine task queued: ${result.task_id}`;
      await loadJob();
    }

    async function runReviewGate() {
      if (!currentJobId) return;
      document.getElementById("review-status").textContent = "Running to diarization review gate...";
      const result = await api(`/jobs/${currentJobId}/run?mode=review_gate`, {method: "POST"});
      document.getElementById("review-status").textContent = `Review gate reached after ${result.processed_task_count} task(s).`;
      await loadJob();
      await loadPreview();
      await loadReview();
    }

    async function continuePipeline() {
      if (!currentJobId) return;
      document.getElementById("review-status").textContent = "Continuing remaining pipeline tasks...";
      const result = await api(`/jobs/${currentJobId}/run?mode=continue`, {method: "POST"});
      document.getElementById("review-status").textContent = `Pipeline continued with ${result.processed_task_count} task(s).`;
      await loadJob();
      try { await loadPreview(); } catch {}
    }

    async function applyReviewAndRefresh() {
      if (!currentJobId) return;
      await saveReview();
      await runRefine();
      document.getElementById("review-status").textContent = "Applying review hints...";
      const result = await api(`/jobs/${currentJobId}/run?mode=refine_only`, {method: "POST"});
      document.getElementById("review-status").textContent = `Review applied with ${result.processed_task_count} refine task(s).`;
      await loadJob();
      await loadPreview();
      await loadReview();
    }

    document.getElementById("job-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      if (!form.get("input_uri")) form.delete("input_uri");
      if (!form.get("file") || !form.get("file").name) form.delete("file");
      form.set("auto_start", form.get("auto_start") ? "true" : "false");
      const job = await api("/jobs", {method: "POST", body: form});
      currentJobId = job.job_id;
      document.getElementById("create-status").textContent = `Created job ${job.job_id}`;
      await refreshJobs();
      await loadJob(job.job_id);
      await loadReview();
    });

    document.getElementById("refresh-jobs").addEventListener("click", refreshJobs);
    document.getElementById("refresh-job").addEventListener("click", () => loadJob());
    document.getElementById("run-review-gate").addEventListener("click", runReviewGate);
    document.getElementById("continue-job").addEventListener("click", continuePipeline);
    document.getElementById("load-preview").addEventListener("click", loadPreview);
    document.getElementById("save-review").addEventListener("click", saveReview);
    document.getElementById("apply-review").addEventListener("click", applyReviewAndRefresh);
    document.getElementById("reload-review").addEventListener("click", loadReview);

    refreshJobs().catch((error) => {
      document.getElementById("create-status").textContent = String(error);
    });
  </script>
</body>
</html>
"""
