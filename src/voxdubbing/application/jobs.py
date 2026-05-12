from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import urlencode
from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from voxdubbing.application.pipeline import create_pipeline_run, ensure_task
from voxdubbing.domain.contracts import (
    AccountJobListItem,
    AccountProfileUpdate,
    AccountProfileView,
    AccountWorkspaceView,
    ApplySpeakerVoiceResponse,
    ApplySavedVoiceRequest,
    ApplySavedVoiceResponse,
    CreditPackCheckoutView,
    CreditPackView,
    CreditWalletTopUpRequest,
    CreditWalletView,
    DiarizationReviewUpdate,
    JobCreateRequest,
    SegmentEditResponse,
    SegmentWorkbenchApplyResponse,
    JobDetail,
    SaveSpeakerVoiceRequest,
    SavedVoiceView,
    UpdateSavedVoiceRequest,
    SegmentWorkbenchDraft,
    SegmentWorkbenchHistoryEntry,
    SegmentMergeRequest,
    SegmentReviewStatusUpdate,
    SegmentSplitRequest,
    SegmentWorkbenchRegenerateRequest,
    SegmentWorkbenchRegenerateResponse,
    SegmentWorkbenchView,
    TranscriptReviewApproveResponse,
    TranscriptReviewSaveRequest,
    TranscriptReviewView,
    TranscriptReviewLineView,
    TranslationReviewApproveResponse,
    TranslationReviewSaveRequest,
    TranslationReviewView,
    TranslationReviewLineView,
    VoiceReviewApproveResponse,
    VoiceReviewSaveRequest,
    VoiceReviewView,
    VoiceReviewSegmentView,
    VoiceReviewSpeakerView,
    WorkspaceCheckoutConfirmRequest,
    WorkspaceCheckoutView,
    WorkspaceJobSettings,
    WorkspaceJobSummaryUpdate,
    WorkspaceJobView,
)
from voxdubbing.domain.enums import (
    AssetKind,
    JobMode,
    PaymentStatus,
    PipelineStage,
    PreviewStatus,
    ProcessingStatus,
    SegmentReviewStatus,
    UnlockStatus,
)
from voxdubbing.infrastructure.models import (
    AccountProfile,
    AccountSavedVoice,
    CreditLedgerEntry,
    CreditWallet,
    Job,
    JobConfig,
    JobPresentationState,
    MediaAsset,
    PaymentAttempt,
    PipelineRun,
    Segment,
    SegmentAlignment,
    SegmentExpression,
    SegmentTTS,
    SegmentTranscriptCorrection,
    SegmentTranslation,
    Speaker,
    Task,
)
from voxdubbing.infrastructure.models import now_utc
from voxdubbing.infrastructure.payments import PaymentProvider, PaymentWebhookEvent
from voxdubbing.infrastructure.rendering import probe_duration_seconds
from voxdubbing.infrastructure.voice_onboarding import VoiceOnboarder
from voxdubbing.infrastructure.storage import LocalObjectStorage
from voxdubbing.infrastructure.settings import Settings
from voxdubbing.infrastructure.canonical import build_canonical_job_understanding, load_job_with_pipeline_context
from voxdubbing.infrastructure.enrichment import enrich_canonical_job_understanding
from voxdubbing.infrastructure.tts import build_dialogue_tts_batches


def _queue_voice_refresh_for_speaker(
    session: Session,
    *,
    job: Job,
    speaker_id: str,
) -> tuple[int, int]:
    run = create_pipeline_run(session, job)
    queued_task_count = 0
    affected_segment_ids: set[str] = set()
    queued_anchor_ids: set[str] = set()
    for segment in sorted(job.segments, key=lambda item: item.start_seconds):
        if segment.speaker_id != speaker_id:
            continue
        affected_segment_ids.add(segment.segment_id)
        dialogue_window = dict(segment.metadata_json.get("tts_dialogue_window") or {})
        anchor_segment_id = str(dialogue_window.get("anchor_segment_id") or "").strip()
        if anchor_segment_id:
            if anchor_segment_id in queued_anchor_ids:
                continue
            queued_anchor_ids.add(anchor_segment_id)
            queued_task_count += 1
            ensure_task(
                session,
                run,
                PipelineStage.TTS,
                segment_id=anchor_segment_id,
                payload={
                    "tts_mode": "dialogue",
                    "window_id": dialogue_window.get("window_id"),
                    "segment_ids": list(dialogue_window.get("segment_ids") or []),
                    "start_seconds": dialogue_window.get("start_seconds"),
                    "end_seconds": dialogue_window.get("end_seconds"),
                },
            )
        else:
            queued_task_count += 1
            ensure_task(session, run, PipelineStage.TTS, segment_id=segment.segment_id)
    return len(affected_segment_ids), queued_task_count


def create_job(
    session: Session,
    storage: LocalObjectStorage,
    request: JobCreateRequest,
    *,
    upload_path: Path | None = None,
    upload_filename: str | None = None,
) -> Job:
    job = Job(
        job_id=str(uuid4()),
        status=ProcessingStatus.PENDING.value,
        source_language=request.source_language,
        target_language=request.target_language,
        profile=request.profile,
    )
    session.add(job)
    session.flush()

    session.add(
        JobConfig(
            job_id=job.job_id,
            config_json={
                "profile": request.profile,
                "auto_start": request.auto_start,
            },
        )
    )
    session.add(
        JobPresentationState(
            job_id=job.job_id,
            mode=request.mode.value,
            ui_locale=request.ui_locale,
            is_anonymous=request.is_anonymous,
            account_key=request.account_key,
            access_token=token_urlsafe(24) if request.is_anonymous else None,
            expires_at=now_utc() + timedelta(hours=24) if request.is_anonymous else None,
            preview_status=PreviewStatus.PENDING.value,
            payment_status=PaymentStatus.PENDING.value,
            unlock_status=UnlockStatus.LOCKED.value,
        )
    )
    if request.account_key:
        _ensure_account_profile(
            session,
            request.account_key,
            ui_locale=request.ui_locale,
            target_language=request.target_language,
            mode=request.mode.value,
        )

    if upload_path and upload_filename:
        input_uri = storage.store_upload(job.job_id, upload_path, upload_filename)
        metadata = {"source": "upload", "filename": upload_filename}
    elif request.input_uri:
        input_uri = request.input_uri
        metadata = {"source": "uri"}
    else:
        raise ValueError("Either upload_path or input_uri must be provided.")

    session.add(
        MediaAsset(
            asset_id=str(uuid4()),
            job_id=job.job_id,
            kind=AssetKind.INPUT_VIDEO.value,
            uri=input_uri,
            metadata_json=metadata,
        )
    )

    run = create_pipeline_run(session, job)
    if request.auto_start:
        ensure_task(session, run, PipelineStage.AUDIO_EXTRACT)

    session.commit()
    session.refresh(job)
    return job


def get_job_detail(session: Session, job_id: str) -> JobDetail | None:
    stmt = (
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.presentation_state),
            selectinload(Job.assets),
            selectinload(Job.speakers),
            selectinload(Job.segments).selectinload(Segment.asr_result),
            selectinload(Job.segments).selectinload(Segment.expression_result),
            selectinload(Job.segments).selectinload(Segment.transcript_correction_result),
            selectinload(Job.segments).selectinload(Segment.translation_result),
            selectinload(Job.segments).selectinload(Segment.tts_result),
            selectinload(Job.segments).selectinload(Segment.alignment_result),
            selectinload(Job.pipeline_runs).selectinload(PipelineRun.tasks),
        )
    )
    job = session.scalar(stmt)
    if not job:
        return None

    latest_run = sorted(job.pipeline_runs, key=lambda run: run.created_at)[-1] if job.pipeline_runs else None
    tasks = latest_run.tasks if latest_run else []
    presentation = job.presentation_state
    preview = _build_preview_state(job.assets, presentation)

    return JobDetail.model_validate(
        {
            "job_id": job.job_id,
            "status": job.status,
            "source_language": job.source_language,
            "target_language": job.target_language,
            "profile": job.profile,
            "mode": presentation.mode if presentation else "instant",
            "ui_locale": presentation.ui_locale if presentation else "en",
            "is_anonymous": presentation.is_anonymous if presentation else True,
            "account_key": presentation.account_key if presentation else None,
            "access_token": presentation.access_token if presentation else None,
            "expires_at": presentation.expires_at if presentation else None,
            "preview_status": preview["status"],
            "preview_asset_id": preview["asset_id"],
            "preview_uri": preview["uri"],
            "preview_is_watermarked": preview["is_watermarked"],
            "payment_status": presentation.payment_status if presentation else PaymentStatus.PENDING.value,
            "unlock_status": presentation.unlock_status if presentation else UnlockStatus.LOCKED.value,
            "full_result_locked": (
                (presentation.unlock_status if presentation else UnlockStatus.LOCKED.value)
                != UnlockStatus.UNLOCKED.value
            ),
            "assets": [
                {"asset_id": asset.asset_id, "kind": asset.kind, "uri": asset.uri}
                for asset in sorted(job.assets, key=lambda asset: asset.created_at)
            ],
            "speakers": [
                {
                    "speaker_id": speaker.speaker_id,
                    "label": speaker.label,
                    "voice_profile": speaker.metadata_json.get("voice_profile"),
                    "recommended_voice_profile": speaker.metadata_json.get("recommended_voice_profile"),
                    "voice_assignment": speaker.metadata_json.get("voice_assignment"),
                }
                for speaker in sorted(job.speakers, key=lambda speaker: speaker.label)
            ],
            "segments": [
                {
                    "segment_id": segment.segment_id,
                    "speaker_id": segment.speaker_id,
                    "start_seconds": segment.start_seconds,
                    "end_seconds": segment.end_seconds,
                    "status": segment.status,
                    "review_status": _segment_review_status(segment),
                    "source_text": _preferred_source_text(segment),
                    "source_text_raw": segment.asr_result.source_text if segment.asr_result else None,
                    "expression_summary": (
                        segment.expression_result.features_json if segment.expression_result else None
                    ),
                    "translated_text": (
                        segment.translation_result.translated_text if segment.translation_result else None
                    ),
                    "tts_audio_uri": _tts_uri_for_segment(job.assets, segment),
                    "alignment_summary": (
                        {
                            "target_start_seconds": segment.alignment_result.target_start_seconds,
                            "target_end_seconds": segment.alignment_result.target_end_seconds,
                            "stretch_ratio": segment.alignment_result.stretch_ratio,
                            **segment.alignment_result.metadata_json,
                        }
                        if segment.alignment_result
                        else None
                    ),
                }
                for segment in sorted(job.segments, key=lambda segment: segment.start_seconds)
            ],
            "tasks": [
                {
                    "task_id": task.task_id,
                    "stage": task.stage,
                    "status": task.status,
                    "segment_id": task.segment_id,
                    "attempts": task.attempts,
                    "error_message": task.error_message,
                }
                for task in sorted(tasks, key=lambda task: task.created_at)
            ],
        }
    )


def get_workspace_job_view(
    session: Session,
    job_id: str,
    *,
    access_token: str | None = None,
    settings: Settings | None = None,
) -> WorkspaceJobView | None:
    stmt = (
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.presentation_state),
            selectinload(Job.configs),
            selectinload(Job.assets),
            selectinload(Job.payment_attempts),
            selectinload(Job.speakers),
            selectinload(Job.segments).selectinload(Segment.asr_result),
            selectinload(Job.segments).selectinload(Segment.transcript_correction_result),
            selectinload(Job.segments).selectinload(Segment.translation_result),
            selectinload(Job.segments).selectinload(Segment.expression_result),
            selectinload(Job.pipeline_runs).selectinload(PipelineRun.tasks),
        )
    )
    job = session.scalar(stmt)
    if not job:
        return None

    presentation = job.presentation_state
    if presentation and presentation.is_anonymous and presentation.access_token:
        if access_token != presentation.access_token:
            return None

    latest_run = sorted(job.pipeline_runs, key=lambda run: run.created_at)[-1] if job.pipeline_runs else None
    tasks = latest_run.tasks if latest_run else []
    progress = _build_workspace_progress_state(job, tasks, session=session)
    preview = _build_preview_state(job.assets, presentation)
    unlock = {
        "payment_status": presentation.payment_status if presentation else PaymentStatus.PENDING.value,
        "unlock_status": presentation.unlock_status if presentation else UnlockStatus.LOCKED.value,
        "full_result_locked": (
            (presentation.unlock_status if presentation else UnlockStatus.LOCKED.value)
            != UnlockStatus.UNLOCKED.value
        ),
    }
    estimated_dubbed_duration_seconds = round(
        sum(max(0.0, segment.end_seconds - segment.start_seconds) for segment in job.segments), 3
    )
    quote = _build_workspace_quote(job, session=session, settings=settings)
    job_alias = _job_alias(job)
    original_video_duration_seconds = _original_video_duration_seconds(job, settings=settings)

    return WorkspaceJobView.model_validate(
        {
            "job_id": job.job_id,
            "status": job.status,
            "job_alias": job_alias,
            "source_language": job.source_language,
            "target_language": job.target_language,
            "profile": job.profile,
            "mode": presentation.mode if presentation else "instant",
            "ui_locale": presentation.ui_locale if presentation else "en",
            "is_anonymous": presentation.is_anonymous if presentation else True,
            "account_key": presentation.account_key if presentation else None,
            "access_token": presentation.access_token if presentation else None,
            "expires_at": presentation.expires_at if presentation else None,
            "created_at": job.created_at,
            "updated_at": job.updated_at,
            "speaker_count": len(job.speakers),
            "segment_count": len(job.segments),
            "original_video_duration_seconds": original_video_duration_seconds,
            "estimated_dubbed_duration_seconds": estimated_dubbed_duration_seconds,
            "progress": progress,
            "preview": preview,
            "unlock": unlock,
            "quote": quote,
        }
    )


def update_workspace_job_summary(
    session: Session,
    job_id: str,
    summary_update: WorkspaceJobSummaryUpdate,
    *,
    settings: Settings | None = None,
) -> WorkspaceJobView | None:
    job = session.get(Job, job_id)
    if job is None:
        return None
    presentation = _ensure_job_presentation_state(session, job)
    metadata = dict(presentation.metadata_json or {})
    alias = summary_update.job_alias.strip()
    if alias:
        metadata["job_alias"] = alias
    else:
        metadata.pop("job_alias", None)
    presentation.metadata_json = metadata
    session.commit()
    return get_workspace_job_view(session, job_id, access_token=presentation.access_token, settings=settings)


def get_workspace_job_settings(session: Session, job_id: str) -> WorkspaceJobSettings | None:
    job_config = session.scalar(select(JobConfig).where(JobConfig.job_id == job_id))
    if job_config is None:
        return None
    settings = {
        "dub_scope_mode": job_config.config_json.get("dub_scope_mode", "all"),
        "dubbed_segment_ids": list(job_config.config_json.get("dubbed_segment_ids") or []),
        "keep_original_segment_ids": list(job_config.config_json.get("keep_original_segment_ids") or []),
    }
    return WorkspaceJobSettings.model_validate(settings)


def get_account_workspace_view(session: Session, account_key: str) -> AccountWorkspaceView:
    profile = _ensure_account_profile(session, account_key)
    jobs = session.scalars(
        select(Job)
        .join(JobPresentationState, JobPresentationState.job_id == Job.job_id)
        .where(JobPresentationState.account_key == account_key)
        .options(selectinload(Job.presentation_state), selectinload(Job.assets))
        .order_by(Job.created_at.desc())
    ).all()
    saved_voices = session.scalars(
        select(AccountSavedVoice)
        .where(AccountSavedVoice.account_key == account_key)
        .order_by(AccountSavedVoice.created_at.desc())
    ).all()
    return AccountWorkspaceView.model_validate(
        {
            "profile": {
                "account_key": profile.account_key,
                "display_name": profile.display_name,
                "preferred_ui_locale": profile.preferred_ui_locale,
                "default_target_language": profile.default_target_language,
                "default_mode": profile.default_mode,
            },
            "recent_jobs": [
                {
                    "job_id": job.job_id,
                    "target_language": job.target_language,
                    "mode": job.presentation_state.mode if job.presentation_state else JobMode.INSTANT.value,
                    "is_anonymous": job.presentation_state.is_anonymous if job.presentation_state else True,
                    "access_token": job.presentation_state.access_token if job.presentation_state else None,
                    "status": job.status,
                    "payment_status": (
                        job.presentation_state.payment_status if job.presentation_state else PaymentStatus.PENDING.value
                    ),
                    "unlock_status": (
                        job.presentation_state.unlock_status if job.presentation_state else UnlockStatus.LOCKED.value
                    ),
                    "created_at": job.created_at,
                    "updated_at": job.updated_at,
                    "preview_status": _build_preview_state(job.assets, job.presentation_state)["status"],
                }
                for job in jobs[:20]
            ],
            "saved_voices": [_build_saved_voice_view(saved_voice) for saved_voice in saved_voices],
        }
    )


def update_account_profile(
    session: Session,
    account_key: str,
    profile_update: AccountProfileUpdate,
) -> AccountProfileView:
    profile = _ensure_account_profile(session, account_key)
    profile.display_name = profile_update.display_name
    profile.preferred_ui_locale = profile_update.preferred_ui_locale
    profile.default_target_language = profile_update.default_target_language
    profile.default_mode = profile_update.default_mode.value
    session.commit()
    return AccountProfileView.model_validate(
        {
            "account_key": profile.account_key,
            "display_name": profile.display_name,
            "preferred_ui_locale": profile.preferred_ui_locale,
            "default_target_language": profile.default_target_language,
            "default_mode": profile.default_mode,
        }
    )


def save_workspace_speaker_voice(
    session: Session,
    job_id: str,
    speaker_id: str,
    request: SaveSpeakerVoiceRequest,
) -> SavedVoiceView:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(selectinload(Job.presentation_state), selectinload(Job.speakers))
    )
    if job is None or job.presentation_state is None or not job.presentation_state.account_key:
        raise ValueError("Saved voices require a registered account job.")
    speaker = next((item for item in job.speakers if item.speaker_id == speaker_id), None)
    if speaker is None:
        raise ValueError("Speaker not found for this job.")

    voice_profile = dict(speaker.metadata_json.get("voice_profile") or {})
    voice_id = str(voice_profile.get("voice_id") or "").strip()
    if not voice_id:
        raise ValueError("Speaker does not have a reusable voice assignment yet.")

    label = request.label.strip() or speaker.label or f"Saved voice {voice_id}"
    saved_voice = session.scalar(
        select(AccountSavedVoice).where(
            AccountSavedVoice.account_key == job.presentation_state.account_key,
            AccountSavedVoice.voice_id == voice_id,
        )
    )
    if saved_voice is None:
        saved_voice = AccountSavedVoice(
            saved_voice_id=str(uuid4()),
            account_key=job.presentation_state.account_key,
            label=label,
            voice_id=voice_id,
            voice_origin=str(voice_profile.get("voice_origin") or "catalog"),
            source_job_id=job_id,
            source_speaker_id=speaker_id,
            metadata_json={
                "source_type": "source_speaker",
                "speaker_label": speaker.label,
                "reference_audio_uri": str(voice_profile.get("reference_audio_uri") or "") or None,
                "reference_duration_seconds": voice_profile.get("reference_duration_seconds"),
                "preview_text": voice_profile.get("preview_text"),
                "preferred_language": None,
                "tags": [],
                "notes": "",
                "voice_profile": voice_profile,
            },
        )
        session.add(saved_voice)
    else:
        saved_voice.label = label
        saved_voice.voice_origin = str(voice_profile.get("voice_origin") or saved_voice.voice_origin)
        saved_voice.source_job_id = job_id
        saved_voice.source_speaker_id = speaker_id
        saved_voice.metadata_json = {
            **dict(saved_voice.metadata_json or {}),
            "source_type": "source_speaker",
            "speaker_label": speaker.label,
            "reference_audio_uri": str(voice_profile.get("reference_audio_uri") or "") or None,
            "reference_duration_seconds": voice_profile.get("reference_duration_seconds"),
            "preview_text": voice_profile.get("preview_text"),
            "preferred_language": dict(saved_voice.metadata_json or {}).get("preferred_language"),
            "tags": list(dict(saved_voice.metadata_json or {}).get("tags") or []),
            "notes": str(dict(saved_voice.metadata_json or {}).get("notes") or ""),
            "voice_profile": voice_profile,
        }

    session.commit()
    session.refresh(saved_voice)
    return _build_saved_voice_view(saved_voice)


def delete_account_saved_voice(session: Session, account_key: str, saved_voice_id: str) -> bool:
    saved_voice = session.get(AccountSavedVoice, saved_voice_id)
    if saved_voice is None or saved_voice.account_key != account_key:
        return False
    session.delete(saved_voice)
    session.commit()
    return True


def update_account_saved_voice(
    session: Session,
    account_key: str,
    saved_voice_id: str,
    request: UpdateSavedVoiceRequest,
) -> SavedVoiceView | None:
    saved_voice = session.get(AccountSavedVoice, saved_voice_id)
    if saved_voice is None or saved_voice.account_key != account_key:
        return None
    metadata = dict(saved_voice.metadata_json or {})
    saved_voice.label = request.label.strip() or saved_voice.label
    saved_voice.metadata_json = {
        **metadata,
        "preferred_language": request.preferred_language.strip() if request.preferred_language else None,
        "tags": [tag.strip() for tag in request.tags if tag.strip()],
        "notes": request.notes.strip(),
    }
    session.commit()
    session.refresh(saved_voice)
    return _build_saved_voice_view(saved_voice)


def apply_saved_voice_to_workspace_speaker(
    session: Session,
    job_id: str,
    speaker_id: str,
    request: ApplySavedVoiceRequest,
) -> ApplySavedVoiceResponse:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(selectinload(Job.presentation_state), selectinload(Job.speakers), selectinload(Job.segments))
    )
    if job is None or job.presentation_state is None or not job.presentation_state.account_key:
        raise ValueError("Applying saved voices requires a registered account job.")
    speaker = next((item for item in job.speakers if item.speaker_id == speaker_id), None)
    if speaker is None:
        raise ValueError("Speaker not found for this job.")
    saved_voice = session.get(AccountSavedVoice, request.saved_voice_id)
    if saved_voice is None or saved_voice.account_key != job.presentation_state.account_key:
        raise ValueError("Saved voice not found for this account.")

    saved_profile = dict((saved_voice.metadata_json or {}).get("voice_profile") or {})
    current_profile = dict(speaker.metadata_json.get("voice_profile") or {})
    speaker.metadata_json = {
        **speaker.metadata_json,
        "voice_profile": {
            **current_profile,
            **saved_profile,
            "voice_id": saved_voice.voice_id,
            "voice_origin": "account_saved_voice",
            "saved_voice_id": saved_voice.saved_voice_id,
            "saved_voice_label": saved_voice.label,
            "saved_voice_origin": saved_voice.voice_origin,
        },
    }
    queued_segment_count, queued_task_count = _queue_voice_refresh_for_speaker(
        session,
        job=job,
        speaker_id=speaker_id,
    )

    session.commit()
    return ApplySavedVoiceResponse.model_validate(
        {
            "job_id": job_id,
            "speaker_id": speaker_id,
            "saved_voice_id": saved_voice.saved_voice_id,
            "queued_segment_count": queued_segment_count,
            "queued_task_count": queued_task_count,
            "status": job.status,
            "message": f"Applied saved voice to {queued_segment_count} segment(s).",
        }
    )


def apply_source_speaker_voice_to_workspace_speaker(
    session: Session,
    storage: LocalObjectStorage,
    settings: Settings,
    voice_onboarder: VoiceOnboarder,
    job_id: str,
    speaker_id: str,
) -> ApplySpeakerVoiceResponse:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(selectinload(Job.presentation_state), selectinload(Job.speakers), selectinload(Job.segments))
    )
    if job is None:
        raise ValueError("Job not found.")
    speaker = next((item for item in job.speakers if item.speaker_id == speaker_id), None)
    if speaker is None:
        raise ValueError("Speaker not found for this job.")
    current_profile = dict(speaker.metadata_json.get("voice_profile") or {})
    reference_audio_uri = str(current_profile.get("reference_audio_uri") or "").strip()
    if not reference_audio_uri:
        raise ValueError("This speaker does not have source reference audio available.")
    reference_path = storage.uri_to_path(reference_audio_uri)
    preview_text = str(current_profile.get("preview_text") or settings.tts_clone_preview_text).strip()
    reference_duration_seconds = float(current_profile.get("reference_duration_seconds") or 0.0)
    onboarding = voice_onboarder.onboard_speaker(
        speaker_id=speaker.speaker_id,
        speaker_label=speaker.label,
        reference_audio_path=reference_path,
        reference_duration_seconds=reference_duration_seconds,
        preview_text=preview_text,
        existing_profile=current_profile,
    )
    speaker.metadata_json = {
        **speaker.metadata_json,
        "voice_profile": {
            **current_profile,
            "voice_id": onboarding.voice_id,
            "voice_origin": onboarding.provider,
            "onboarding_status": onboarding.status,
            "source_type": "source_speaker",
            "reference_audio_uri": reference_audio_uri,
            "reference_duration_seconds": round(reference_duration_seconds, 3),
            "preview_text": preview_text,
            **onboarding.metadata,
        },
    }
    queued_segment_count, queued_task_count = _queue_voice_refresh_for_speaker(
        session,
        job=job,
        speaker_id=speaker_id,
    )
    session.commit()
    return ApplySpeakerVoiceResponse.model_validate(
        {
            "job_id": job_id,
            "speaker_id": speaker_id,
            "queued_segment_count": queued_segment_count,
            "queued_task_count": queued_task_count,
            "status": job.status,
            "voice_origin": onboarding.provider,
            "message": f"Applied source-speaker voice to {queued_segment_count} segment(s).",
        }
    )


def apply_uploaded_voice_sample_to_workspace_speaker(
    session: Session,
    storage: LocalObjectStorage,
    settings: Settings,
    voice_onboarder: VoiceOnboarder,
    job_id: str,
    speaker_id: str,
    *,
    source_path: Path,
    filename: str,
    label: str,
    preview_text: str | None = None,
) -> ApplySpeakerVoiceResponse:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(selectinload(Job.presentation_state), selectinload(Job.speakers), selectinload(Job.segments))
    )
    if job is None:
        raise ValueError("Job not found.")
    speaker = next((item for item in job.speakers if item.speaker_id == speaker_id), None)
    if speaker is None:
        raise ValueError("Speaker not found for this job.")
    sanitized_name = Path(filename or "reference.wav").name
    reference_uri = storage.store_upload(job_id, source_path, f"{speaker_id}-{uuid4()}-{sanitized_name}")
    reference_path = storage.uri_to_path(reference_uri)
    try:
        reference_duration_seconds = probe_duration_seconds(reference_path, settings.ffprobe_path)
    except Exception:
        reference_duration_seconds = 0.0
    current_profile = dict(speaker.metadata_json.get("voice_profile") or {})
    resolved_preview_text = (preview_text or settings.tts_clone_preview_text).strip()
    resolved_label = label.strip() or speaker.label
    onboarding = voice_onboarder.onboard_speaker(
        speaker_id=speaker.speaker_id,
        speaker_label=resolved_label,
        reference_audio_path=reference_path,
        reference_duration_seconds=reference_duration_seconds,
        preview_text=resolved_preview_text,
        existing_profile=current_profile,
    )
    speaker.metadata_json = {
        **speaker.metadata_json,
        "voice_profile": {
            **current_profile,
            "voice_id": onboarding.voice_id,
            "voice_origin": onboarding.provider,
            "onboarding_status": onboarding.status,
            "source_type": "uploaded_sample",
            "reference_audio_uri": reference_uri,
            "reference_duration_seconds": round(reference_duration_seconds, 3),
            "preview_text": resolved_preview_text,
            "voice_label": resolved_label,
            **onboarding.metadata,
        },
    }
    queued_segment_count, queued_task_count = _queue_voice_refresh_for_speaker(
        session,
        job=job,
        speaker_id=speaker_id,
    )
    session.commit()
    return ApplySpeakerVoiceResponse.model_validate(
        {
            "job_id": job_id,
            "speaker_id": speaker_id,
            "queued_segment_count": queued_segment_count,
            "queued_task_count": queued_task_count,
            "status": job.status,
            "voice_origin": onboarding.provider,
            "message": f"Applied uploaded sample voice to {queued_segment_count} segment(s).",
        }
    )


def apply_recommended_voice_to_workspace_speaker(
    session: Session,
    job_id: str,
    speaker_id: str,
) -> ApplySpeakerVoiceResponse:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(selectinload(Job.presentation_state), selectinload(Job.speakers), selectinload(Job.segments))
    )
    if job is None:
        raise ValueError("Job not found.")
    speaker = next((item for item in job.speakers if item.speaker_id == speaker_id), None)
    if speaker is None:
        raise ValueError("Speaker not found for this job.")
    recommended_profile = dict(speaker.metadata_json.get("recommended_voice_profile") or {})
    if not recommended_profile:
        raise ValueError("No recommended voice profile is available for this speaker.")
    current_profile = dict(speaker.metadata_json.get("voice_profile") or {})
    speaker.metadata_json = {
        **speaker.metadata_json,
        "voice_profile": {
            **current_profile,
            **recommended_profile,
        },
    }
    queued_segment_count, queued_task_count = _queue_voice_refresh_for_speaker(
        session,
        job=job,
        speaker_id=speaker_id,
    )
    session.commit()
    return ApplySpeakerVoiceResponse.model_validate(
        {
            "job_id": job_id,
            "speaker_id": speaker_id,
            "queued_segment_count": queued_segment_count,
            "queued_task_count": queued_task_count,
            "status": job.status,
            "voice_origin": str(recommended_profile.get("voice_origin") or ""),
            "message": f"Reset speaker voice to the recommended default for {queued_segment_count} segment(s).",
        }
    )


def create_saved_voice_from_upload(
    session: Session,
    storage: LocalObjectStorage,
    settings: Settings,
    voice_onboarder: VoiceOnboarder,
    account_key: str,
    *,
    source_path: Path,
    filename: str,
    label: str,
    preview_text: str | None = None,
) -> SavedVoiceView:
    _ensure_account_profile(session, account_key)
    saved_voice_id = str(uuid4())
    sanitized_name = Path(filename or "reference.wav").name
    reference_uri = storage.store_account_upload(
        account_key,
        f"saved_voices/{saved_voice_id}/reference/{sanitized_name}",
        source_path,
    )
    reference_path = storage.uri_to_path(reference_uri)
    try:
        reference_duration_seconds = probe_duration_seconds(reference_path, settings.ffprobe_path)
    except Exception:
        reference_duration_seconds = 0.0

    resolved_label = label.strip() or Path(sanitized_name).stem or "Uploaded voice"
    onboarding = voice_onboarder.onboard_speaker(
        speaker_id=saved_voice_id,
        speaker_label=resolved_label,
        reference_audio_path=reference_path,
        reference_duration_seconds=reference_duration_seconds,
        preview_text=(preview_text or settings.tts_clone_preview_text).strip(),
        existing_profile={},
    )
    saved_voice = AccountSavedVoice(
        saved_voice_id=saved_voice_id,
        account_key=account_key,
        label=resolved_label,
        voice_id=onboarding.voice_id,
        voice_origin=onboarding.provider,
        source_job_id=None,
        source_speaker_id=None,
        metadata_json={
            "source_type": "uploaded_sample",
            "reference_audio_uri": reference_uri,
            "reference_duration_seconds": round(reference_duration_seconds, 3),
            "preview_text": (preview_text or settings.tts_clone_preview_text).strip(),
            "preferred_language": None,
            "tags": [],
            "notes": "",
            "onboarding_status": onboarding.status,
            **onboarding.metadata,
        },
    )
    session.add(saved_voice)
    session.commit()
    session.refresh(saved_voice)
    return _build_saved_voice_view(saved_voice)


def get_credit_wallet_view(
    session: Session,
    account_key: str,
    *,
    currency: str = "USD",
) -> CreditWalletView:
    wallet = session.scalar(
        select(CreditWallet)
        .where(CreditWallet.account_key == account_key, CreditWallet.currency == currency)
        .options(selectinload(CreditWallet.ledger_entries))
    )
    if wallet is None:
        return CreditWalletView.model_validate(
            {
                "wallet_id": f"virtual:{account_key}:{currency}",
                "account_key": account_key,
                "currency": currency,
                "balance": 0.0,
                "ledger_entries": [],
            }
        )
    ledger_entries = sorted(wallet.ledger_entries, key=lambda entry: entry.created_at, reverse=True)[:20]
    return CreditWalletView.model_validate(
        {
            "wallet_id": wallet.wallet_id,
            "account_key": wallet.account_key,
            "currency": wallet.currency,
            "balance": round(wallet.balance, 2),
            "ledger_entries": [
                {
                    "entry_id": entry.entry_id,
                    "entry_type": entry.entry_type,
                    "amount": round(entry.amount, 2),
                    "balance_after": round(entry.balance_after, 2),
                    "job_id": entry.job_id,
                    "created_at": entry.created_at,
                    "metadata": dict(entry.metadata_json or {}),
                }
                for entry in ledger_entries
            ],
        }
    )


def top_up_credit_wallet(
    session: Session,
    account_key: str,
    top_up: CreditWalletTopUpRequest,
) -> CreditWalletView:
    currency = top_up.currency.upper()
    wallet = session.scalar(
        select(CreditWallet).where(CreditWallet.account_key == account_key, CreditWallet.currency == currency)
    )
    if wallet is None:
        wallet = CreditWallet(
            wallet_id=str(uuid4()),
            account_key=account_key,
            currency=currency,
            balance=0.0,
            metadata_json={},
        )
        session.add(wallet)
        session.flush()
    wallet.balance = round(wallet.balance + top_up.amount, 2)
    session.add(
        CreditLedgerEntry(
            entry_id=str(uuid4()),
            wallet_id=wallet.wallet_id,
            job_id=None,
            payment_id=None,
            entry_type="top_up",
            amount=round(top_up.amount, 2),
            balance_after=wallet.balance,
            metadata_json={"note": top_up.note},
        )
    )
    session.commit()
    return get_credit_wallet_view(session, account_key, currency=currency)  # type: ignore[return-value]


def list_credit_packs(settings: Settings) -> list[CreditPackView]:
    return [_parse_credit_pack_entry(entry, settings.billing_currency) for entry in settings.billing_credit_packs]


def start_credit_pack_checkout(
    session: Session,
    account_key: str,
    pack_id: str,
    *,
    settings: Settings,
    payment_provider: PaymentProvider | None = None,
) -> CreditPackCheckoutView:
    pack = _credit_pack_by_id(settings, pack_id)
    if pack is None:
        raise ValueError("Credit pack not found.")
    wallet = _ensure_wallet(session, account_key, currency=pack.currency)
    existing_attempt = next(
        (
            attempt
            for attempt in session.scalars(
                select(PaymentAttempt)
                .where(
                    PaymentAttempt.job_id.is_(None),
                    PaymentAttempt.provider == "stripe_checkout",
                    PaymentAttempt.status == PaymentStatus.PROCESSING.value,
                )
                .order_by(PaymentAttempt.created_at.desc())
            ).all()
            if (attempt.metadata_json or {}).get("checkout_kind") == "credit_pack"
            and (attempt.metadata_json or {}).get("account_key") == account_key
        ),
        None,
    )
    if existing_attempt is not None:
        return _build_credit_pack_checkout_view(existing_attempt, pack, account_key)
    if payment_provider is None:
        raise ValueError("Payment provider is required for credit pack checkout.")
    payment_id = str(uuid4())
    checkout_session = payment_provider.create_checkout_session(
        job_id=f"credit-pack:{account_key}:{pack.pack_id}",
        amount_due=pack.price,
        currency=pack.currency,
        success_url=(
            f"{settings.app_base_url.rstrip('/')}/accounts/{account_key}/wallet"
            f"?checkout=success&payment_id={payment_id}&session_id={{CHECKOUT_SESSION_ID}}"
        ),
        cancel_url=(
            f"{settings.app_base_url.rstrip('/')}/accounts/{account_key}/wallet"
            f"?checkout=cancelled&payment_id={payment_id}"
        ),
        metadata={
            "checkout_kind": "credit_pack",
            "account_key": account_key,
            "credit_pack_id": pack.pack_id,
            "credit_amount": pack.credit_amount,
        },
        line_item_name=f"{pack.label} credits",
        line_item_description=pack.description or f"{pack.credit_amount:.0f} credits for VoxDubbing",
    )
    payment_attempt = PaymentAttempt(
        payment_id=payment_id,
        job_id=None,
        provider=checkout_session.provider,
        provider_reference=checkout_session.provider_reference,
        status=PaymentStatus.PROCESSING.value,
        amount_due=pack.price,
        currency=pack.currency,
        metadata_json={
            "checkout_url": checkout_session.checkout_url,
            "checkout_kind": "credit_pack",
            "account_key": account_key,
            "wallet_id": wallet.wallet_id,
            "credit_pack_id": pack.pack_id,
            "credit_amount": pack.credit_amount,
            "pack_label": pack.label,
            **checkout_session.metadata,
        },
    )
    session.add(payment_attempt)
    session.commit()
    return _build_credit_pack_checkout_view(payment_attempt, pack, account_key)


def get_current_credit_pack_checkout(
    session: Session,
    account_key: str,
    *,
    settings: Settings,
) -> CreditPackCheckoutView | None:
    del settings
    payment_attempt = next(
        (
            attempt
            for attempt in session.scalars(
                select(PaymentAttempt)
                .where(
                    PaymentAttempt.job_id.is_(None),
                    PaymentAttempt.provider == "stripe_checkout",
                    PaymentAttempt.status == PaymentStatus.PROCESSING.value,
                )
                .order_by(PaymentAttempt.created_at.desc())
            ).all()
            if (attempt.metadata_json or {}).get("checkout_kind") == "credit_pack"
            and (attempt.metadata_json or {}).get("account_key") == account_key
        ),
        None,
    )
    if payment_attempt is None:
        return None
    pack_id = str((payment_attempt.metadata_json or {}).get("credit_pack_id") or "").strip()
    if not pack_id:
        return None
    pack = _credit_pack_by_id(settings, pack_id)
    if pack is None:
        return None
    return _build_credit_pack_checkout_view(payment_attempt, pack, account_key)


def complete_credit_pack_checkout(
    session: Session,
    account_key: str,
    payment_id: str,
    *,
    settings: Settings,
) -> CreditWalletView | None:
    del settings
    payment_attempt = session.get(PaymentAttempt, payment_id)
    if payment_attempt is None:
        return None
    metadata = dict(payment_attempt.metadata_json or {})
    if metadata.get("account_key") != account_key or metadata.get("checkout_kind") != "credit_pack":
        return None
    event = PaymentWebhookEvent(
        provider=payment_attempt.provider,
        provider_reference=payment_attempt.provider_reference,
        event_type="checkout.session.completed",
        payload={
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": payment_attempt.provider_reference,
                    "client_reference_id": f"credit-pack:{account_key}:{metadata.get('credit_pack_id')}",
                    "metadata": {
                        "account_key": account_key,
                        "checkout_kind": "credit_pack",
                        "credit_pack_id": metadata.get("credit_pack_id"),
                        "credit_amount": metadata.get("credit_amount"),
                    },
                }
            },
        },
        job_id=None,
    )
    settled_attempt = _settle_payment_event(session, event)
    if settled_attempt is None:
        return None
    return get_credit_wallet_view(session, account_key, currency=payment_attempt.currency)


def start_workspace_job_checkout(
    session: Session,
    job_id: str,
    *,
    settings: Settings,
    payment_provider: PaymentProvider | None = None,
) -> WorkspaceCheckoutView | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.presentation_state),
            selectinload(Job.configs),
            selectinload(Job.payment_attempts),
            selectinload(Job.speakers),
            selectinload(Job.segments),
        )
    )
    if job is None:
        return None
    presentation = _ensure_job_presentation_state(session, job)

    quote = _build_workspace_quote(job, session=session, settings=settings)
    settlement_mode = _workspace_checkout_settlement_mode(
        total_charge=quote["total_charge"],
        credits_applied=quote["credits_applied"],
    )
    latest_attempt = _latest_payment_attempt(job)
    if presentation.unlock_status == UnlockStatus.UNLOCKED.value:
        return WorkspaceCheckoutView.model_validate(
            {
                "job_id": job_id,
                "payment_status": presentation.payment_status,
                "unlock_status": presentation.unlock_status,
                "amount_due": quote["amount_due"],
                "total_charge": quote["total_charge"],
                "credits_applied": quote["credits_applied"],
                "currency": quote["currency"],
                "checkout_state": "unlocked",
                "settlement_mode": _payment_attempt_settlement_mode(latest_attempt, settlement_mode),
                "provider": latest_attempt.provider if latest_attempt else "stripe_checkout",
                "checkout_reference": latest_attempt.provider_reference if latest_attempt else None,
                "checkout_url": (latest_attempt.metadata_json or {}).get("checkout_url") if latest_attempt else None,
                "message": "Job is already unlocked.",
            }
        )

    if latest_attempt is not None and latest_attempt.status == PaymentStatus.PROCESSING.value:
        attempt_total_charge, attempt_credits_applied = _payment_attempt_checkout_amounts(latest_attempt)
        return WorkspaceCheckoutView.model_validate(
            {
                "job_id": job_id,
                "payment_status": presentation.payment_status,
                "unlock_status": presentation.unlock_status,
                "amount_due": latest_attempt.amount_due,
                "total_charge": attempt_total_charge,
                "credits_applied": attempt_credits_applied,
                "currency": quote["currency"],
                "checkout_state": "awaiting_payment",
                "settlement_mode": _payment_attempt_settlement_mode(latest_attempt, settlement_mode),
                "provider": latest_attempt.provider,
                "checkout_reference": latest_attempt.provider_reference,
                "checkout_url": (latest_attempt.metadata_json or {}).get("checkout_url"),
                "message": "Checkout already in progress. Confirm payment to unlock the full result.",
            }
        )

    return WorkspaceCheckoutView.model_validate(
        {
            "job_id": job_id,
            "payment_status": presentation.payment_status,
            "unlock_status": presentation.unlock_status,
            "amount_due": quote["amount_due"],
            "total_charge": quote["total_charge"],
            "credits_applied": quote["credits_applied"],
            "currency": quote["currency"],
            "checkout_state": "confirmation_required",
            "settlement_mode": settlement_mode,
            "provider": payment_provider.provider_name if payment_provider is not None else "stripe_checkout",
            "checkout_reference": None,
            "checkout_url": None,
            "message": "Confirm payment to unlock the full result.",
        }
    )


def confirm_workspace_job_checkout(
    session: Session,
    job_id: str,
    request: WorkspaceCheckoutConfirmRequest,
    *,
    settings: Settings,
    payment_provider: PaymentProvider | None = None,
) -> WorkspaceCheckoutView | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.presentation_state),
            selectinload(Job.configs),
            selectinload(Job.payment_attempts),
            selectinload(Job.speakers),
            selectinload(Job.segments),
        )
    )
    if job is None:
        return None
    presentation = _ensure_job_presentation_state(session, job)

    quote = _build_workspace_quote(job, session=session, settings=settings)
    credits_applied = quote["credits_applied"] if request.use_credits else 0.0
    amount_due = round(max(quote["total_charge"] - credits_applied, 0.0), 2)
    settlement_mode = _workspace_checkout_settlement_mode(
        total_charge=quote["total_charge"],
        credits_applied=credits_applied,
    )
    latest_attempt = _latest_payment_attempt(job)
    if presentation.unlock_status == UnlockStatus.UNLOCKED.value:
        return WorkspaceCheckoutView.model_validate(
            {
                "job_id": job_id,
                "payment_status": presentation.payment_status,
                "unlock_status": presentation.unlock_status,
                "amount_due": 0.0,
                "total_charge": quote["total_charge"],
                "credits_applied": credits_applied,
                "currency": quote["currency"],
                "checkout_state": "unlocked",
                "settlement_mode": _payment_attempt_settlement_mode(latest_attempt, settlement_mode),
                "provider": latest_attempt.provider if latest_attempt else "stripe_checkout",
                "checkout_reference": latest_attempt.provider_reference if latest_attempt else None,
                "checkout_url": (latest_attempt.metadata_json or {}).get("checkout_url") if latest_attempt else None,
                "message": "Job is already unlocked.",
            }
        )
    if latest_attempt is not None and latest_attempt.status == PaymentStatus.PROCESSING.value:
        attempt_total_charge, attempt_credits_applied = _payment_attempt_checkout_amounts(latest_attempt)
        return WorkspaceCheckoutView.model_validate(
            {
                "job_id": job_id,
                "payment_status": presentation.payment_status,
                "unlock_status": presentation.unlock_status,
                "amount_due": latest_attempt.amount_due,
                "total_charge": attempt_total_charge,
                "credits_applied": attempt_credits_applied,
                "currency": quote["currency"],
                "checkout_state": "awaiting_payment",
                "settlement_mode": _payment_attempt_settlement_mode(latest_attempt, settlement_mode),
                "provider": latest_attempt.provider,
                "checkout_reference": latest_attempt.provider_reference,
                "checkout_url": (latest_attempt.metadata_json or {}).get("checkout_url"),
                "message": "Checkout already in progress. Confirm payment to unlock the full result.",
            }
        )

    wallet = _wallet_for_job(session, job, currency=quote["currency"])
    if amount_due <= 0:
        payment_id = str(uuid4())
        reserved_credits = _reserve_wallet_credits(
            session,
            wallet=wallet,
            amount=credits_applied,
            job_id=job_id,
            payment_id=payment_id,
            reason="checkout_confirm_wallet_only",
        )
        if credits_applied > 0 and reserved_credits < credits_applied:
            session.rollback()
            raise ValueError("Available credits changed. Refresh checkout and confirm again.")
        payment_attempt = PaymentAttempt(
            payment_id=payment_id,
            job_id=job_id,
            provider="internal_zero_due",
            provider_reference=str(uuid4()),
            status=PaymentStatus.PAID.value,
            amount_due=0.0,
            currency=quote["currency"],
            metadata_json={
                "settlement_reason": "wallet_confirmation",
                "reserved_credits": reserved_credits,
                "total_charge": quote["total_charge"],
                "credits_applied": credits_applied,
                "settlement_mode": settlement_mode,
            },
            settled_at=now_utc(),
        )
        if reserved_credits > 0:
            _attach_credit_reservation(
                session,
                wallet=wallet,
                payment_attempt=payment_attempt,
                amount=reserved_credits,
                reason="checkout_confirm_wallet_only",
            )
        session.add(payment_attempt)
        presentation.payment_status = PaymentStatus.PAID.value
        presentation.unlock_status = UnlockStatus.UNLOCKED.value
        presentation.metadata_json = {
            **(presentation.metadata_json or {}),
            "payment_completed_at": now_utc().isoformat(),
            "unlocked_at": now_utc().isoformat(),
            "unlock_reason": "wallet_confirmation",
        }
        session.commit()
        return WorkspaceCheckoutView.model_validate(
            {
                "job_id": job_id,
                "payment_status": presentation.payment_status,
                "unlock_status": presentation.unlock_status,
                "amount_due": 0.0,
                "total_charge": quote["total_charge"],
                "credits_applied": credits_applied,
                "currency": quote["currency"],
                "checkout_state": "unlocked",
                "settlement_mode": settlement_mode,
                "provider": payment_attempt.provider,
                "checkout_reference": payment_attempt.provider_reference,
                "checkout_url": None,
                "message": "Credits confirmed. Full result is now unlocked.",
            }
        )

    provider = payment_provider
    if provider is None:
        raise ValueError("Payment provider is required for checkout confirmation.")
    checkout_query_base = {"tab": "preview"}
    if presentation.is_anonymous and presentation.access_token:
        checkout_query_base["access_token"] = presentation.access_token
    checkout_session = provider.create_checkout_session(
        job_id=job_id,
        amount_due=amount_due,
        currency=quote["currency"],
        success_url=(
            f"{settings.app_base_url.rstrip('/')}/jobs/{job_id}"
            f"?{urlencode({**checkout_query_base, 'checkout': 'success', 'session_id': '{CHECKOUT_SESSION_ID}'})}"
        ),
        cancel_url=(
            f"{settings.app_base_url.rstrip('/')}/jobs/{job_id}"
            f"?{urlencode({**checkout_query_base, 'checkout': 'cancelled'})}"
        ),
        metadata={"job_id": job_id},
    )
    checkout_reference = checkout_session.provider_reference
    checkout_url = checkout_session.checkout_url
    payment_id = str(uuid4())
    reserved_credits = _reserve_wallet_credits(
        session,
        wallet=wallet,
        amount=credits_applied,
        job_id=job_id,
        payment_id=payment_id,
        reason="checkout_confirm_reserve",
    )
    if credits_applied > 0 and reserved_credits < credits_applied:
        session.rollback()
        raise ValueError("Available credits changed. Refresh checkout and confirm again.")
    payment_attempt = PaymentAttempt(
        payment_id=payment_id,
        job_id=job_id,
        provider=checkout_session.provider,
        provider_reference=checkout_reference,
        status=PaymentStatus.PROCESSING.value,
        amount_due=amount_due,
        currency=quote["currency"],
        metadata_json={
            "checkout_url": checkout_url,
            "credits_applied": credits_applied,
            "total_charge": quote["total_charge"],
            "settlement_mode": settlement_mode,
            "reserved_credits": reserved_credits,
            **checkout_session.metadata,
        },
    )
    if reserved_credits > 0:
        _attach_credit_reservation(
            session,
            wallet=wallet,
            payment_attempt=payment_attempt,
            amount=reserved_credits,
            reason="checkout_confirm_reserve",
        )
    session.add(payment_attempt)
    presentation.payment_status = PaymentStatus.PROCESSING.value
    presentation.metadata_json = {
        **(presentation.metadata_json or {}),
        "pending_checkout_reference": checkout_reference,
        "checkout_started_at": now_utc().isoformat(),
    }
    session.commit()
    return WorkspaceCheckoutView.model_validate(
        {
            "job_id": job_id,
            "payment_status": presentation.payment_status,
            "unlock_status": presentation.unlock_status,
            "amount_due": amount_due,
            "total_charge": quote["total_charge"],
            "credits_applied": credits_applied,
            "currency": quote["currency"],
            "checkout_state": "awaiting_payment",
            "settlement_mode": settlement_mode,
            "provider": payment_attempt.provider,
            "checkout_reference": checkout_reference,
            "checkout_url": checkout_url,
            "message": "Checkout started. Confirm payment to unlock the full result.",
        }
    )


def complete_workspace_job_checkout(
    session: Session,
    job_id: str,
    *,
    settings: Settings,
) -> WorkspaceCheckoutView | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.presentation_state),
            selectinload(Job.configs),
            selectinload(Job.payment_attempts),
            selectinload(Job.speakers),
            selectinload(Job.segments),
        )
    )
    if job is None:
        return None
    presentation = _ensure_job_presentation_state(session, job)

    quote = _build_workspace_quote(job, session=session, settings=settings)
    checkout_reference = str((presentation.metadata_json or {}).get("pending_checkout_reference") or "").strip()
    if presentation.unlock_status == UnlockStatus.UNLOCKED.value:
        latest_attempt = _latest_payment_attempt(job)
        return WorkspaceCheckoutView.model_validate(
            {
                "job_id": job_id,
                "payment_status": presentation.payment_status,
                "unlock_status": presentation.unlock_status,
                "amount_due": quote["amount_due"],
                "currency": quote["currency"],
                "checkout_state": "unlocked",
                "provider": latest_attempt.provider if latest_attempt else "stripe_checkout",
                "checkout_reference": latest_attempt.provider_reference if latest_attempt else None,
                "checkout_url": (latest_attempt.metadata_json or {}).get("checkout_url") if latest_attempt else None,
                "message": "Job is already unlocked.",
            }
        )
    if quote["amount_due"] > 0 and not checkout_reference:
        raise ValueError("Checkout has not been started for this job.")

    payment_attempt = _latest_payment_attempt(job)
    if payment_attempt is None:
        raise ValueError("Payment attempt not found for this job.")
    return apply_workspace_payment_event(
        session,
        event=PaymentWebhookEvent(
            provider=payment_attempt.provider,
            provider_reference=payment_attempt.provider_reference or "",
            event_type="checkout.session.completed",
            payload={
                "type": "checkout.session.completed",
                "data": {
                    "object": {
                        "id": payment_attempt.provider_reference,
                        "job_id": job_id,
                    }
                },
            },
        ),
    )


def apply_workspace_payment_event(
    session: Session,
    *,
    event: PaymentWebhookEvent,
) -> WorkspaceCheckoutView | None:
    payment_attempt = _settle_payment_event(session, event)
    if payment_attempt is None or payment_attempt.job is None:
        return None
    return _build_workspace_checkout_view(payment_attempt, event.event_type)


def _settle_payment_event(session: Session, event: PaymentWebhookEvent) -> PaymentAttempt | None:
    payment_attempt = _find_payment_attempt_for_event(session, event)
    if payment_attempt is None:
        return None

    metadata = dict(payment_attempt.metadata_json or {})
    checkout_kind = str(metadata.get("checkout_kind") or "job_unlock")

    if event.event_type == "checkout.session.completed":
        payment_attempt.status = PaymentStatus.PAID.value
        payment_attempt.settled_at = now_utc()
        payment_attempt.metadata_json = {
            **metadata,
            "last_event_type": event.event_type,
            "last_event_payload": event.payload,
        }
        if checkout_kind == "credit_pack":
            wallet_id = metadata.get("wallet_id")
            credit_amount = round(float(metadata.get("credit_amount") or 0.0), 2)
            if wallet_id and credit_amount > 0:
                wallet = session.get(CreditWallet, wallet_id)
                if wallet is not None and not metadata.get("credits_granted_at"):
                    wallet.balance = round(wallet.balance + credit_amount, 2)
                    session.add(
                        CreditLedgerEntry(
                            entry_id=str(uuid4()),
                            wallet_id=wallet.wallet_id,
                            job_id=None,
                            payment_id=payment_attempt.payment_id,
                            entry_type="credit_pack_purchase",
                            amount=credit_amount,
                            balance_after=wallet.balance,
                            metadata_json={"credit_pack_id": metadata.get("credit_pack_id")},
                        )
                    )
                    payment_attempt.metadata_json = {
                        **payment_attempt.metadata_json,
                        "credits_granted_at": now_utc().isoformat(),
                    }
        elif payment_attempt.job is not None:
            presentation = _ensure_job_presentation_state(session, payment_attempt.job)
            presentation.payment_status = PaymentStatus.PAID.value
            presentation.unlock_status = UnlockStatus.UNLOCKED.value
            presentation_metadata = dict(presentation.metadata_json or {})
            presentation_metadata.pop("pending_checkout_reference", None)
            presentation_metadata["payment_completed_at"] = now_utc().isoformat()
            presentation_metadata["unlocked_at"] = now_utc().isoformat()
            presentation_metadata["unlock_reason"] = "provider_webhook"
            presentation.metadata_json = presentation_metadata
        session.commit()
        return payment_attempt

    if event.event_type in {"checkout.session.expired", "payment_intent.payment_failed"}:
        released_credits = _release_reserved_credits(session, payment_attempt)
        failure_metadata = dict(payment_attempt.metadata_json or {})
        payment_attempt.status = PaymentStatus.FAILED.value
        payment_attempt.metadata_json = {
            **failure_metadata,
            "last_event_type": event.event_type,
            "last_event_payload": event.payload,
            "released_credits": max(
                round(float(failure_metadata.get("released_credits") or 0.0), 2),
                released_credits,
            ),
        }
        if payment_attempt.job is not None:
            presentation = _ensure_job_presentation_state(session, payment_attempt.job)
            presentation.payment_status = PaymentStatus.FAILED.value
            presentation.unlock_status = UnlockStatus.LOCKED.value
        session.commit()
        return payment_attempt

    session.commit()
    return payment_attempt


def _find_payment_attempt_for_event(session: Session, event: PaymentWebhookEvent) -> PaymentAttempt | None:
    payment_attempt = None
    if event.provider_reference:
        payment_attempt = session.scalar(
            select(PaymentAttempt)
            .where(
                PaymentAttempt.provider == event.provider,
                PaymentAttempt.provider_reference == event.provider_reference,
            )
            .options(selectinload(PaymentAttempt.job).selectinload(Job.presentation_state))
        )
    if payment_attempt is None and event.job_id:
        payment_attempt = session.scalar(
            select(PaymentAttempt)
            .where(
                PaymentAttempt.job_id == event.job_id,
                PaymentAttempt.provider == event.provider,
            )
            .order_by(PaymentAttempt.created_at.desc())
            .options(selectinload(PaymentAttempt.job).selectinload(Job.presentation_state))
        )
    if payment_attempt is None and event.account_key:
        payment_attempt = next(
            (
                attempt
                for attempt in session.scalars(
                    select(PaymentAttempt)
                    .where(
                        PaymentAttempt.job_id.is_(None),
                        PaymentAttempt.provider == event.provider,
                        PaymentAttempt.status == PaymentStatus.PROCESSING.value,
                    )
                    .order_by(PaymentAttempt.created_at.desc())
                ).all()
                if (attempt.metadata_json or {}).get("checkout_kind") == "credit_pack"
                and (attempt.metadata_json or {}).get("account_key") == event.account_key
            ),
            None,
        )
    return payment_attempt


def _build_workspace_checkout_view(payment_attempt: PaymentAttempt, event_type: str) -> WorkspaceCheckoutView:
    job = payment_attempt.job
    if job is None or job.presentation_state is None:
        raise ValueError("Workspace checkout view requires a job payment attempt.")
    presentation = job.presentation_state
    total_charge, credits_applied = _payment_attempt_checkout_amounts(payment_attempt)
    settlement_mode = _payment_attempt_settlement_mode(payment_attempt)
    if payment_attempt.status == PaymentStatus.PAID.value:
        return WorkspaceCheckoutView.model_validate(
            {
                "job_id": job.job_id,
                "payment_status": presentation.payment_status,
                "unlock_status": presentation.unlock_status,
                "amount_due": 0.0,
                "total_charge": total_charge,
                "credits_applied": credits_applied,
                "currency": payment_attempt.currency,
                "checkout_state": "unlocked",
                "settlement_mode": settlement_mode,
                "provider": payment_attempt.provider,
                "checkout_reference": payment_attempt.provider_reference,
                "checkout_url": (payment_attempt.metadata_json or {}).get("checkout_url"),
                "message": "Payment confirmed. Full result is now unlocked.",
            }
        )
    if payment_attempt.status == PaymentStatus.FAILED.value:
        return WorkspaceCheckoutView.model_validate(
            {
                "job_id": job.job_id,
                "payment_status": presentation.payment_status,
                "unlock_status": presentation.unlock_status,
                "amount_due": payment_attempt.amount_due,
                "total_charge": total_charge,
                "credits_applied": credits_applied,
                "currency": payment_attempt.currency,
                "checkout_state": "failed",
                "settlement_mode": settlement_mode,
                "provider": payment_attempt.provider,
                "checkout_reference": payment_attempt.provider_reference,
                "checkout_url": (payment_attempt.metadata_json or {}).get("checkout_url"),
                "message": "Payment failed. Full result remains locked.",
            }
        )
    return WorkspaceCheckoutView.model_validate(
        {
            "job_id": job.job_id,
            "payment_status": presentation.payment_status,
            "unlock_status": presentation.unlock_status,
            "amount_due": payment_attempt.amount_due,
            "total_charge": total_charge,
            "credits_applied": credits_applied,
            "currency": payment_attempt.currency,
            "checkout_state": "ignored",
            "settlement_mode": settlement_mode,
            "provider": payment_attempt.provider,
            "checkout_reference": payment_attempt.provider_reference,
            "checkout_url": (payment_attempt.metadata_json or {}).get("checkout_url"),
            "message": f"Ignored payment event: {event_type}",
        }
    )


def _workspace_checkout_settlement_mode(*, total_charge: float, credits_applied: float) -> str:
    if total_charge <= 0 or credits_applied >= total_charge:
        return "wallet_only"
    if credits_applied > 0:
        return "wallet_plus_stripe"
    return "stripe_only"


def _payment_attempt_checkout_amounts(payment_attempt: PaymentAttempt) -> tuple[float, float]:
    metadata = dict(payment_attempt.metadata_json or {})
    credits_applied = round(float(metadata.get("credits_applied") or metadata.get("reserved_credits") or 0.0), 2)
    total_charge = round(
        float(metadata.get("total_charge") or round(payment_attempt.amount_due + credits_applied, 2)),
        2,
    )
    return total_charge, credits_applied


def _payment_attempt_settlement_mode(
    payment_attempt: PaymentAttempt | None,
    fallback: str | None = None,
) -> str | None:
    if payment_attempt is None:
        return fallback
    metadata = dict(payment_attempt.metadata_json or {})
    settlement_mode = str(metadata.get("settlement_mode") or "").strip()
    return settlement_mode or fallback


def _build_workspace_quote(job: Job, *, session: Session | None = None, settings: Settings | None) -> dict:
    frozen_quote = _frozen_workspace_quote_snapshot(job)
    if frozen_quote is not None:
        available_credits, credits_applied = _credit_position_for_job(
            session,
            job,
            currency=frozen_quote["currency"],
            total_charge=frozen_quote["total_charge"],
            settings=settings,
        )
        return {
            **frozen_quote,
            "available_credits": available_credits,
            "credits_applied": credits_applied,
            "amount_due": round(max(frozen_quote["total_charge"] - credits_applied, 0.0), 2),
        }

    pricing_settings = settings
    job_config = job.configs[0].config_json if job.configs else {}
    dub_scope_mode = str(job_config.get("dub_scope_mode", "all"))
    selected_dubbed_ids = set(job_config.get("dubbed_segment_ids") or [])

    if dub_scope_mode == "selected":
        billed_segments = [segment for segment in job.segments if segment.segment_id in selected_dubbed_ids]
    else:
        billed_segments = list(job.segments)

    dubbed_duration_seconds = round(
        sum(max(0.0, segment.end_seconds - segment.start_seconds) for segment in billed_segments),
        3,
    )
    cloned_speaker_count = sum(
        1
        for speaker in job.speakers
        if "clone" in str((speaker.metadata_json.get("voice_profile") or {}).get("voice_origin") or "").lower()
    )
    currency = pricing_settings.billing_currency if pricing_settings else "USD"
    dubbing_rate = pricing_settings.billing_dubbing_rate_per_minute if pricing_settings else 2.4
    clone_rate = pricing_settings.billing_clone_rate_per_speaker if pricing_settings else 4.0
    minimum_charge = pricing_settings.billing_minimum_charge if pricing_settings else 0.5
    raw_dubbing_charge = round((dubbed_duration_seconds / 60.0) * dubbing_rate, 2)
    dubbing_charge = _stabilize_small_dubbing_charge(
        raw_dubbing_charge,
        cloned_speaker_count=cloned_speaker_count,
    )
    cloning_charge = round(cloned_speaker_count * clone_rate, 2)
    total_charge = round(dubbing_charge + cloning_charge, 2)
    if total_charge > 0:
        total_charge = round(max(total_charge, minimum_charge), 2)
    available_credits, credits_applied = _credit_position_for_job(
        session,
        job,
        currency=currency,
        total_charge=total_charge,
        settings=settings,
    )
    amount_due = round(max(total_charge - credits_applied, 0.0), 2)
    quote = {
        "currency": currency,
        "pricing_stage": "refined" if billed_segments else "estimated",
        "dubbed_duration_seconds": dubbed_duration_seconds,
        "cloned_speaker_count": cloned_speaker_count,
        "available_credits": available_credits,
        "dubbing_charge": dubbing_charge,
        "cloning_charge": cloning_charge,
        "credits_applied": credits_applied,
        "total_charge": total_charge,
        "amount_due": amount_due,
    }
    _freeze_workspace_quote_snapshot_if_needed(session, job, quote)
    return quote


def _stabilize_small_dubbing_charge(raw_dubbing_charge: float, *, cloned_speaker_count: int) -> float:
    if cloned_speaker_count > 0 or raw_dubbing_charge <= 0 or raw_dubbing_charge >= 1.0:
        return raw_dubbing_charge
    return round(round(raw_dubbing_charge / 0.05) * 0.05, 2)


def _frozen_workspace_quote_snapshot(job: Job) -> dict | None:
    presentation = job.presentation_state
    if presentation is None:
        return None
    metadata = dict(presentation.metadata_json or {})
    snapshot = dict(metadata.get("billing_quote_snapshot") or {})
    quote = snapshot.get("quote")
    if not isinstance(quote, dict):
        return None
    return dict(quote)


def _freeze_workspace_quote_snapshot_if_needed(
    session: Session | None,
    job: Job,
    quote: dict[str, float | int | str],
) -> None:
    if session is None or quote.get("pricing_stage") != "refined":
        return
    presentation = job.presentation_state
    if presentation is None or presentation.mode != JobMode.INSTANT.value:
        return
    metadata = dict(presentation.metadata_json or {})
    if isinstance((metadata.get("billing_quote_snapshot") or {}).get("quote"), dict):
        return
    metadata["billing_quote_snapshot"] = {
        "quote": {
            "currency": quote["currency"],
            "pricing_stage": quote["pricing_stage"],
            "dubbed_duration_seconds": quote["dubbed_duration_seconds"],
            "cloned_speaker_count": quote["cloned_speaker_count"],
            "dubbing_charge": quote["dubbing_charge"],
            "cloning_charge": quote["cloning_charge"],
            "total_charge": quote["total_charge"],
        },
        "frozen_at": now_utc().isoformat(),
    }
    presentation.metadata_json = metadata
    session.commit()


def _credit_pack_by_id(settings: Settings, pack_id: str) -> CreditPackView | None:
    for entry in settings.billing_credit_packs:
        pack = _parse_credit_pack_entry(entry, settings.billing_currency)
        if pack.pack_id == pack_id:
            return pack
    return None


def _parse_credit_pack_entry(entry: str, currency: str) -> CreditPackView:
    pack_id, credit_amount, price, *rest = [part.strip() for part in entry.split("|")]
    label = rest[0] if rest else pack_id.replace("-", " ").title()
    description = rest[1] if len(rest) > 1 else ""
    return CreditPackView.model_validate(
        {
            "pack_id": pack_id,
            "label": label,
            "credit_amount": float(credit_amount),
            "price": float(price),
            "currency": currency,
            "description": description,
        }
    )


def _ensure_wallet(session: Session, account_key: str, *, currency: str) -> CreditWallet:
    wallet = session.scalar(
        select(CreditWallet).where(CreditWallet.account_key == account_key, CreditWallet.currency == currency)
    )
    if wallet is not None:
        return wallet
    wallet = CreditWallet(
        wallet_id=str(uuid4()),
        account_key=account_key,
        currency=currency,
        balance=0.0,
        metadata_json={},
    )
    session.add(wallet)
    session.flush()
    return wallet


def _build_credit_pack_checkout_view(
    payment_attempt: PaymentAttempt,
    pack: CreditPackView,
    account_key: str,
) -> CreditPackCheckoutView:
    return CreditPackCheckoutView.model_validate(
        {
            "payment_id": payment_attempt.payment_id,
            "account_key": account_key,
            "pack": pack,
            "payment_status": payment_attempt.status,
            "amount_due": payment_attempt.amount_due,
            "currency": payment_attempt.currency,
            "provider": payment_attempt.provider,
            "checkout_reference": payment_attempt.provider_reference,
            "checkout_url": (payment_attempt.metadata_json or {}).get("checkout_url"),
            "checkout_state": "awaiting_payment" if payment_attempt.status == PaymentStatus.PROCESSING.value else "paid",
            "message": (
                "Credit pack checkout started. Complete payment to add credits."
                if payment_attempt.status == PaymentStatus.PROCESSING.value
                else "Credit pack paid."
            ),
        }
    )


def _build_saved_voice_view(saved_voice: AccountSavedVoice) -> SavedVoiceView:
    metadata = dict(saved_voice.metadata_json or {})
    return SavedVoiceView.model_validate(
        {
            "saved_voice_id": saved_voice.saved_voice_id,
            "account_key": saved_voice.account_key,
            "label": saved_voice.label,
            "voice_id": saved_voice.voice_id,
            "voice_origin": saved_voice.voice_origin,
            "source_type": str(metadata.get("source_type") or "saved_voice"),
            "source_job_id": saved_voice.source_job_id,
            "source_speaker_id": saved_voice.source_speaker_id,
            "reference_audio_uri": (
                f"/workspace/accounts/{saved_voice.account_key}/saved-voices/{saved_voice.saved_voice_id}/reference"
                if metadata.get("reference_audio_uri")
                else None
            ),
            "reference_duration_seconds": (
                float(metadata["reference_duration_seconds"])
                if metadata.get("reference_duration_seconds") is not None
                else None
            ),
            "preview_text": str(metadata.get("preview_text") or "") or None,
            "preferred_language": (
                str(metadata.get("preferred_language") or "").strip() or None
            ),
            "tags": [str(tag) for tag in list(metadata.get("tags") or []) if str(tag).strip()],
            "notes": str(metadata.get("notes") or ""),
            "metadata": metadata,
            "created_at": saved_voice.created_at,
        }
    )


def _ensure_account_profile(
    session: Session,
    account_key: str,
    *,
    ui_locale: str = "en",
    target_language: str = "zh",
    mode: str = JobMode.INSTANT.value,
) -> AccountProfile:
    profile = session.get(AccountProfile, account_key)
    if profile is not None:
        return profile
    profile = AccountProfile(
        account_key=account_key,
        display_name="",
        preferred_ui_locale=ui_locale,
        default_target_language=target_language,
        default_mode=mode,
        metadata_json={},
    )
    session.add(profile)
    session.flush()
    return profile


def _ensure_job_presentation_state(session: Session, job: Job) -> JobPresentationState:
    presentation = job.presentation_state
    if presentation is not None:
        return presentation
    presentation = JobPresentationState(
        job_id=job.job_id,
        mode=JobMode.INSTANT.value,
        ui_locale="en",
        is_anonymous=True,
        account_key=None,
        access_token=None,
        expires_at=None,
        preview_status=PreviewStatus.PENDING.value,
        payment_status=PaymentStatus.PENDING.value,
        unlock_status=UnlockStatus.LOCKED.value,
        metadata_json={},
    )
    session.add(presentation)
    session.flush()
    job.presentation_state = presentation
    return presentation


def _segment_studio_review(segment: Segment) -> dict:
    metadata = dict(segment.metadata_json or {})
    return dict(metadata.get("studio_review") or {})


def _update_segment_studio_review(segment: Segment, section: str, payload: dict) -> None:
    metadata = dict(segment.metadata_json or {})
    studio_review = dict(metadata.get("studio_review") or {})
    studio_review[section] = payload
    metadata["studio_review"] = studio_review
    segment.metadata_json = metadata


def _presentation_checkpoint_state(job: Job, *, session: Session | None = None) -> dict:
    presentation = job.presentation_state
    if presentation is None:
        if session is None:
            return {}
        presentation = _ensure_job_presentation_state(session, job)
    metadata = dict(presentation.metadata_json or {})
    return dict(metadata.get("studio_checkpoint_state") or {})


def _checkpoint_approval_state(job: Job, checkpoint: str, *, session: Session | None = None) -> tuple[bool, datetime | None]:
    checkpoint_state = _presentation_checkpoint_state(job, session=session)
    raw_checkpoint = dict(checkpoint_state.get(checkpoint) or {})
    approved = bool(raw_checkpoint.get("approved", False))
    approved_at_raw = raw_checkpoint.get("approved_at")
    approved_at = None
    if isinstance(approved_at_raw, str) and approved_at_raw.strip():
        try:
            approved_at = datetime.fromisoformat(approved_at_raw)
        except ValueError:
            approved_at = None
    return approved, approved_at


def _mark_checkpoint_approved(job: Job, checkpoint: str, *, session: Session) -> datetime:
    presentation = _ensure_job_presentation_state(session, job)
    metadata = dict(presentation.metadata_json or {})
    checkpoint_state = dict(metadata.get("studio_checkpoint_state") or {})
    approved_at = now_utc()
    checkpoint_state[checkpoint] = {
        "approved": True,
        "approved_at": approved_at.isoformat(),
    }
    metadata["studio_checkpoint_state"] = checkpoint_state
    presentation.metadata_json = metadata
    return approved_at


def _clear_checkpoint_approvals(job: Job, checkpoints: list[str], *, session: Session) -> None:
    if not checkpoints:
        return
    presentation = _ensure_job_presentation_state(session, job)
    metadata = dict(presentation.metadata_json or {})
    checkpoint_state = dict(metadata.get("studio_checkpoint_state") or {})
    changed = False
    for checkpoint in checkpoints:
        if checkpoint in checkpoint_state:
            checkpoint_state.pop(checkpoint, None)
            changed = True
    if changed:
        metadata["studio_checkpoint_state"] = checkpoint_state
        presentation.metadata_json = metadata


def update_workspace_job_settings(
    session: Session,
    job_id: str,
    settings_update: WorkspaceJobSettings,
) -> WorkspaceJobSettings:
    job_config = session.scalar(select(JobConfig).where(JobConfig.job_id == job_id))
    if job_config is None:
        raise ValueError("Job configuration not found")
    job_config.config_json = {
        **job_config.config_json,
        "dub_scope_mode": settings_update.dub_scope_mode,
        "dubbed_segment_ids": list(settings_update.dubbed_segment_ids),
        "keep_original_segment_ids": list(settings_update.keep_original_segment_ids),
    }
    session.commit()
    session.refresh(job_config)
    return WorkspaceJobSettings.model_validate(
        {
            "dub_scope_mode": job_config.config_json.get("dub_scope_mode", "all"),
            "dubbed_segment_ids": list(job_config.config_json.get("dubbed_segment_ids") or []),
            "keep_original_segment_ids": list(job_config.config_json.get("keep_original_segment_ids") or []),
        }
    )


def approve_workspace_diarization_review(session: Session, job_id: str) -> DiarizationReviewUpdate | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.presentation_state),
            selectinload(Job.segments).selectinload(Segment.asr_result),
            selectinload(Job.segments).selectinload(Segment.expression_result),
            selectinload(Job.segments).selectinload(Segment.transcript_correction_result),
            selectinload(Job.segments).selectinload(Segment.translation_result),
            selectinload(Job.segments).selectinload(Segment.tts_result),
            selectinload(Job.segments).selectinload(Segment.alignment_result),
        )
    )
    if job is None:
        return None

    if _job_uses_studio_checkpoint_orchestration(job):
        _clear_checkpoint_approvals(job, ["transcription", "translation", "voice"], session=session)
        _invalidate_studio_job_from_stage(session, job, start_stage="asr")
        _clear_pending_tasks_for_stages(
            session,
            job.job_id,
            {
                PipelineStage.SEGMENT_OPTIMIZE,
                PipelineStage.CANONICAL_RECONCILE,
                PipelineStage.ASR,
                PipelineStage.EXPRESSION_ANALYZE,
                PipelineStage.TRANSCRIPT_CORRECT,
                PipelineStage.TRANSLATE,
                PipelineStage.VOICE_ONBOARD,
                PipelineStage.TTS,
                PipelineStage.ALIGN,
                PipelineStage.MIX,
                PipelineStage.RENDER,
            },
        )
        _queue_studio_speaker_review_handoff(session, job)
    session.commit()
    return DiarizationReviewUpdate.model_validate({"user_confirmed": True})


def get_workspace_transcript_review(session: Session, job_id: str) -> TranscriptReviewView | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.presentation_state),
            selectinload(Job.segments).selectinload(Segment.asr_result),
            selectinload(Job.segments).selectinload(Segment.transcript_correction_result),
            selectinload(Job.segments).selectinload(Segment.speaker),
        )
    )
    if job is None:
        return None

    approved, approved_at = _checkpoint_approval_state(job, "transcription", session=session)
    lines = []
    for segment in sorted(job.segments, key=lambda item: (item.start_seconds, item.end_seconds, item.segment_id)):
        review_payload = dict(_segment_studio_review(segment).get("transcription") or {})
        corrected_text_current = (
            segment.transcript_correction_result.corrected_text
            if segment.transcript_correction_result is not None
            else None
        )
        source_text_raw = segment.asr_result.source_text if segment.asr_result is not None else None
        lines.append(
            TranscriptReviewLineView.model_validate(
                {
                    "segment_id": segment.segment_id,
                    "speaker_id": segment.speaker_id,
                    "speaker_label": (
                        segment.speaker.label
                        if segment.speaker is not None
                        else str((segment.metadata_json or {}).get("speaker_label") or "") or None
                    ),
                    "start_seconds": segment.start_seconds,
                    "end_seconds": segment.end_seconds,
                    "source_text_raw": source_text_raw,
                    "corrected_text_current": corrected_text_current,
                    "draft_text": review_payload.get("draft_text") or corrected_text_current or source_text_raw,
                }
            )
        )
    return TranscriptReviewView.model_validate(
        {
            "job_id": job.job_id,
            "approved": approved,
            "approved_at": approved_at,
            "lines": lines,
        }
    )


def save_workspace_transcript_review(
    session: Session,
    job_id: str,
    review_update: TranscriptReviewSaveRequest,
) -> TranscriptReviewView | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(selectinload(Job.segments))
    )
    if job is None:
        return None

    segments_by_id = {segment.segment_id: segment for segment in job.segments}
    for line in review_update.lines:
        segment = segments_by_id.get(line.segment_id)
        if segment is None:
            continue
        _update_segment_studio_review(
            segment,
            "transcription",
            {
                "draft_text": line.draft_text,
                "updated_at": now_utc().isoformat(),
            },
        )
    session.commit()
    return get_workspace_transcript_review(session, job_id)


def approve_workspace_transcript_review(
    session: Session,
    job_id: str,
) -> TranscriptReviewApproveResponse | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.presentation_state),
            selectinload(Job.segments).selectinload(Segment.asr_result),
            selectinload(Job.segments).selectinload(Segment.transcript_correction_result),
            selectinload(Job.segments).selectinload(Segment.translation_result),
            selectinload(Job.segments).selectinload(Segment.tts_result),
            selectinload(Job.segments).selectinload(Segment.alignment_result),
        )
    )
    if job is None:
        return None

    _apply_transcript_review_drafts(session, job)
    if _job_uses_studio_checkpoint_orchestration(job):
        _clear_checkpoint_approvals(job, ["translation", "voice"], session=session)
        _invalidate_studio_job_from_stage(session, job, start_stage="translation")
        _queue_studio_translation_review_handoff(session, job)
    approved_at = _mark_checkpoint_approved(job, "transcription", session=session)
    session.commit()
    return TranscriptReviewApproveResponse.model_validate(
        {
            "job_id": job.job_id,
            "approved": True,
            "approved_at": approved_at,
        }
    )


def get_workspace_translation_review(session: Session, job_id: str) -> TranslationReviewView | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.presentation_state),
            selectinload(Job.segments).selectinload(Segment.transcript_correction_result),
            selectinload(Job.segments).selectinload(Segment.translation_result),
            selectinload(Job.segments).selectinload(Segment.asr_result),
            selectinload(Job.segments).selectinload(Segment.speaker),
        )
    )
    if job is None:
        return None

    approved, approved_at = _checkpoint_approval_state(job, "translation", session=session)
    lines = []
    for segment in sorted(job.segments, key=lambda item: (item.start_seconds, item.end_seconds, item.segment_id)):
        review_payload = dict(_segment_studio_review(segment).get("translation") or {})
        corrected_text_current = _preferred_source_text(segment)
        translated_text_current = (
            segment.translation_result.translated_text
            if segment.translation_result is not None
            else None
        )
        lines.append(
            TranslationReviewLineView.model_validate(
                {
                    "segment_id": segment.segment_id,
                    "speaker_id": segment.speaker_id,
                    "speaker_label": (
                        segment.speaker.label
                        if segment.speaker is not None
                        else str((segment.metadata_json or {}).get("speaker_label") or "") or None
                    ),
                    "start_seconds": segment.start_seconds,
                    "end_seconds": segment.end_seconds,
                    "corrected_text_current": corrected_text_current,
                    "translated_text_current": translated_text_current,
                    "draft_text": review_payload.get("draft_text") or translated_text_current,
                }
            )
        )
    return TranslationReviewView.model_validate(
        {
            "job_id": job.job_id,
            "approved": approved,
            "approved_at": approved_at,
            "lines": lines,
        }
    )


def save_workspace_translation_review(
    session: Session,
    job_id: str,
    review_update: TranslationReviewSaveRequest,
) -> TranslationReviewView | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(selectinload(Job.segments))
    )
    if job is None:
        return None

    segments_by_id = {segment.segment_id: segment for segment in job.segments}
    for line in review_update.lines:
        segment = segments_by_id.get(line.segment_id)
        if segment is None:
            continue
        _update_segment_studio_review(
            segment,
            "translation",
            {
                "draft_text": line.draft_text,
                "updated_at": now_utc().isoformat(),
            },
        )
    session.commit()
    return get_workspace_translation_review(session, job_id)


def approve_workspace_translation_review(
    session: Session,
    job_id: str,
) -> TranslationReviewApproveResponse | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.presentation_state),
            selectinload(Job.segments).selectinload(Segment.translation_result),
            selectinload(Job.segments).selectinload(Segment.tts_result),
            selectinload(Job.segments).selectinload(Segment.alignment_result),
        )
    )
    if job is None:
        return None

    _apply_translation_review_drafts(session, job)
    if _job_uses_studio_checkpoint_orchestration(job):
        _clear_checkpoint_approvals(job, ["voice"], session=session)
        _invalidate_studio_job_from_stage(session, job, start_stage="tts")
        _queue_studio_voice_review_handoff(session, job)
    approved_at = _mark_checkpoint_approved(job, "translation", session=session)
    session.commit()
    return TranslationReviewApproveResponse.model_validate(
        {
            "job_id": job.job_id,
            "approved": True,
            "approved_at": approved_at,
        }
    )


def get_workspace_voice_review(session: Session, job_id: str) -> VoiceReviewView | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.presentation_state),
            selectinload(Job.speakers),
            selectinload(Job.segments).selectinload(Segment.expression_result),
            selectinload(Job.segments).selectinload(Segment.speaker),
        )
    )
    if job is None:
        return None

    approved, approved_at = _checkpoint_approval_state(job, "voice", session=session)
    ordered_segments = sorted(job.segments, key=lambda item: (item.start_seconds, item.end_seconds, item.segment_id))

    speakers = []
    for speaker in sorted(job.speakers, key=lambda item: (item.label, item.speaker_id)):
        speaker_review_payload = {}
        for segment in ordered_segments:
            if segment.speaker_id != speaker.speaker_id:
                continue
            speaker_review_payload = dict(_segment_studio_review(segment).get("voice") or {})
            if speaker_review_payload:
                break
        voice_assignment = dict(speaker.metadata_json.get("voice_assignment") or {}) or None
        draft_voice_assignment = speaker_review_payload.get("draft_voice_assignment")
        speakers.append(
            VoiceReviewSpeakerView.model_validate(
                {
                    "speaker_id": speaker.speaker_id,
                    "label": speaker.label,
                    "voice_assignment": voice_assignment,
                    "draft_voice_assignment": draft_voice_assignment or voice_assignment,
                }
            )
        )

    segments = []
    for segment in ordered_segments:
        review_payload = dict(_segment_studio_review(segment).get("voice") or {})
        expression_summary_current = (
            dict(segment.expression_result.features_json or {})
            if segment.expression_result is not None
            else None
        )
        segments.append(
            VoiceReviewSegmentView.model_validate(
                {
                    "segment_id": segment.segment_id,
                    "speaker_id": segment.speaker_id,
                    "speaker_label": (
                        segment.speaker.label
                        if segment.speaker is not None
                        else str((segment.metadata_json or {}).get("speaker_label") or "") or None
                    ),
                    "start_seconds": segment.start_seconds,
                    "end_seconds": segment.end_seconds,
                    "expression_summary_current": expression_summary_current,
                    "draft_expression_summary": (
                        review_payload.get("draft_expression_summary") or expression_summary_current
                    ),
                }
            )
        )

    return VoiceReviewView.model_validate(
        {
            "job_id": job.job_id,
            "approved": approved,
            "approved_at": approved_at,
            "speakers": speakers,
            "segments": segments,
        }
    )


def save_workspace_voice_review(
    session: Session,
    job_id: str,
    review_update: VoiceReviewSaveRequest,
) -> VoiceReviewView | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(selectinload(Job.speakers), selectinload(Job.segments))
    )
    if job is None:
        return None

    speakers_by_id = {speaker.speaker_id: speaker for speaker in job.speakers}
    segments_by_id = {segment.segment_id: segment for segment in job.segments}

    for speaker_update in review_update.speakers:
        speaker = speakers_by_id.get(speaker_update.speaker_id)
        if speaker is None:
            continue
        for segment in job.segments:
            if segment.speaker_id != speaker.speaker_id:
                continue
            existing = dict(_segment_studio_review(segment).get("voice") or {})
            _update_segment_studio_review(
                segment,
                "voice",
                {
                    **existing,
                    "draft_voice_assignment": dict(speaker_update.draft_voice_assignment),
                    "updated_at": now_utc().isoformat(),
                },
            )

    for segment_update in review_update.segments:
        segment = segments_by_id.get(segment_update.segment_id)
        if segment is None:
            continue
        existing = dict(_segment_studio_review(segment).get("voice") or {})
        _update_segment_studio_review(
            segment,
            "voice",
            {
                **existing,
                "draft_expression_summary": dict(segment_update.draft_expression_summary),
                "updated_at": now_utc().isoformat(),
            },
        )

    session.commit()
    return get_workspace_voice_review(session, job_id)


def approve_workspace_voice_review(
    session: Session,
    job_id: str,
    *,
    settings: Settings | None = None,
) -> VoiceReviewApproveResponse | None:
    job = session.scalar(
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.presentation_state),
            selectinload(Job.speakers),
            selectinload(Job.segments).selectinload(Segment.expression_result),
            selectinload(Job.segments).selectinload(Segment.tts_result),
            selectinload(Job.segments).selectinload(Segment.alignment_result),
        )
    )
    if job is None:
        return None

    _apply_voice_review_drafts(session, job)
    if _job_uses_studio_checkpoint_orchestration(job):
        _invalidate_studio_job_from_stage(session, job, start_stage="tts")
        _queue_studio_tts_review_handoff(session, job, settings=settings)
    approved_at = _mark_checkpoint_approved(job, "voice", session=session)
    session.commit()
    return VoiceReviewApproveResponse.model_validate(
        {
            "job_id": job.job_id,
            "approved": True,
            "approved_at": approved_at,
        }
    )


def get_workspace_segment_workbench(
    session: Session,
    job_id: str,
    segment_id: str,
) -> SegmentWorkbenchView | None:
    stmt = (
        select(Job)
        .where(Job.job_id == job_id)
        .options(
            selectinload(Job.assets),
            selectinload(Job.segments).selectinload(Segment.asr_result),
            selectinload(Job.segments).selectinload(Segment.transcript_correction_result),
            selectinload(Job.segments).selectinload(Segment.translation_result),
            selectinload(Job.segments).selectinload(Segment.expression_result),
            selectinload(Job.segments).selectinload(Segment.alignment_result),
            selectinload(Job.segments).selectinload(Segment.tts_result),
            selectinload(Job.segments).selectinload(Segment.speaker),
        )
    )
    job = session.scalar(stmt)
    if job is None:
        return None
    segment = next((candidate for candidate in job.segments if candidate.segment_id == segment_id), None)
    if segment is None:
        return None
    workbench_payload = dict((segment.metadata_json or {}).get("workbench") or {})
    draft_payload = dict(workbench_payload.get("draft") or {})
    source_audio_asset = _segment_audio_asset(job.assets, segment.segment_id)
    tts_asset = _tts_asset_for_segment(job.assets, segment)
    aligned_audio_asset = _aligned_audio_asset(job.assets, segment.segment_id)
    history_entries = [
        _materialize_workbench_history_entry(entry)
        for entry in list(workbench_payload.get("history") or [])
    ]
    return SegmentWorkbenchView.model_validate(
        {
            "job_id": job.job_id,
            "segment_id": segment.segment_id,
            "status": segment.status,
            "speaker_id": segment.speaker_id,
            "speaker_label": (
                segment.speaker.label
                if segment.speaker is not None
                else (segment.metadata_json or {}).get("speaker_label")
            ),
            "start_seconds": segment.start_seconds,
            "end_seconds": segment.end_seconds,
            "source_text_raw": segment.asr_result.source_text if segment.asr_result else None,
            "corrected_text_current": (
                segment.transcript_correction_result.corrected_text
                if segment.transcript_correction_result
                else None
            ),
            "translated_text_current": (
                segment.translation_result.translated_text
                if segment.translation_result
                else None
            ),
            "approved_for_final_mix": bool(workbench_payload.get("approved_for_final_mix")),
            "review_status": _segment_review_status(segment),
            "expression_summary": (
                segment.expression_result.features_json if segment.expression_result else None
            ),
            "draft": SegmentWorkbenchDraft.model_validate(draft_payload),
            "source_audio": {
                "asset_id": source_audio_asset.asset_id if source_audio_asset else None,
                "uri": source_audio_asset.uri if source_audio_asset else None,
            },
            "tts_audio": {
                "asset_id": tts_asset.asset_id if tts_asset else None,
                "uri": tts_asset.uri if tts_asset else None,
            },
            "aligned_audio": {
                "asset_id": aligned_audio_asset.asset_id if aligned_audio_asset else None,
                "uri": aligned_audio_asset.uri if aligned_audio_asset else None,
            },
            "history": history_entries,
        }
    )


def update_workspace_segment_workbench_draft(
    session: Session,
    job_id: str,
    segment_id: str,
    draft_update: SegmentWorkbenchDraft,
) -> SegmentWorkbenchView | None:
    segment = session.get(Segment, segment_id)
    if segment is None or segment.job_id != job_id:
        return None
    metadata = dict(segment.metadata_json or {})
    workbench = dict(metadata.get("workbench") or {})
    _append_workbench_history_entry(
        workbench,
        action="draft_saved",
        label="Draft saved",
        draft=draft_update,
        segment=segment,
        assets=_assets_for_job(session, job_id),
    )
    workbench["draft"] = draft_update.model_dump()
    workbench["updated_at"] = now_utc().isoformat()
    metadata["workbench"] = workbench
    segment.metadata_json = metadata
    session.commit()
    return get_workspace_segment_workbench(session, job_id, segment_id)


def update_workspace_segment_review_status(
    session: Session,
    job_id: str,
    segment_id: str,
    review_update: SegmentReviewStatusUpdate,
) -> SegmentWorkbenchView | None:
    segment = session.get(Segment, segment_id)
    if segment is None or segment.job_id != job_id:
        return None
    metadata = dict(segment.metadata_json or {})
    workbench = dict(metadata.get("workbench") or {})
    workbench["review_status"] = review_update.review_status.value
    _append_workbench_history_entry(
        workbench,
        action=f"review_status:{review_update.review_status.value}",
        label=f"Marked {review_update.review_status.value}",
        draft=SegmentWorkbenchDraft.model_validate(dict(workbench.get("draft") or {})),
        segment=segment,
        assets=_assets_for_job(session, job_id),
    )
    metadata["workbench"] = workbench
    segment.metadata_json = metadata
    session.commit()
    return get_workspace_segment_workbench(session, job_id, segment_id)


def split_workspace_segment(
    session: Session,
    job_id: str,
    segment_id: str,
    split_request: SegmentSplitRequest,
    *,
    settings: Settings,
) -> SegmentEditResponse | None:
    job = session.get(Job, job_id)
    segment = session.get(Segment, segment_id)
    if job is None or segment is None or segment.job_id != job_id:
        return None
    boundary_seconds = round(float(split_request.boundary_seconds), 3)
    epsilon = 1e-3
    if boundary_seconds <= segment.start_seconds + epsilon or boundary_seconds >= segment.end_seconds - epsilon:
        raise ValueError("Split boundary must fall inside the segment.")
    minimum_duration = max(settings.diarization_min_segment_seconds, 0.05)
    if (boundary_seconds - segment.start_seconds) < minimum_duration or (segment.end_seconds - boundary_seconds) < minimum_duration:
        raise ValueError("Split would create a segment shorter than the minimum duration.")

    original_end = segment.end_seconds
    split_note = {
        "boundary_seconds": boundary_seconds,
        "source_segment_id": segment.segment_id,
    }
    inherited_metadata = dict(segment.metadata_json or {})
    inherited_metadata.pop("workbench", None)
    inherited_metadata["user_review_split"] = split_note

    segment.end_seconds = boundary_seconds
    segment.metadata_json = inherited_metadata
    _invalidate_segment_outputs_for_stage(session, job_id=job_id, segment=segment, start_stage="asr")

    right_segment = Segment(
        segment_id=str(uuid4()),
        job_id=segment.job_id,
        speaker_id=segment.speaker_id,
        start_seconds=boundary_seconds,
        end_seconds=original_end,
        overlap=segment.overlap,
        status=ProcessingStatus.PENDING.value,
        metadata_json=dict(inherited_metadata),
    )
    session.add(right_segment)
    session.flush()

    _invalidate_job_preview_outputs(session, job)
    _invalidate_job_dialogue_outputs(session, job)
    if job.presentation_state is not None:
        job.presentation_state.preview_status = PreviewStatus.PENDING.value

    source_audio = _latest_asset_of_kind(job.assets, AssetKind.SOURCE_AUDIO.value)
    if source_audio is None:
        raise RuntimeError("Missing source audio asset for segment split.")

    run = create_pipeline_run(session, job)
    ensure_task(session, run, PipelineStage.ASR, segment_id=segment.segment_id)
    ensure_task(session, run, PipelineStage.ASR, segment_id=right_segment.segment_id)
    session.commit()
    return SegmentEditResponse.model_validate(
        {
            "job_id": job_id,
            "primary_segment_id": segment.segment_id,
            "affected_segment_ids": [segment.segment_id, right_segment.segment_id],
            "run_id": run.run_id,
            "queued_stage": PipelineStage.ASR,
            "status": ProcessingStatus.PENDING,
            "message": "Segment split and queued for reprocessing.",
        }
    )


def merge_workspace_segment(
    session: Session,
    job_id: str,
    segment_id: str,
    merge_request: SegmentMergeRequest,
) -> SegmentEditResponse | None:
    job = session.get(Job, job_id)
    segment = session.get(Segment, segment_id)
    if job is None or segment is None or segment.job_id != job_id:
        return None
    ordered_segments = session.scalars(
        select(Segment).where(Segment.job_id == job_id).order_by(Segment.start_seconds.asc(), Segment.end_seconds.asc())
    ).all()
    index = next((idx for idx, candidate in enumerate(ordered_segments) if candidate.segment_id == segment_id), None)
    if index is None:
        return None
    if merge_request.direction == "previous":
        if index == 0:
            raise ValueError("No previous segment to merge with.")
        left_segment = ordered_segments[index - 1]
        right_segment = segment
    else:
        if index >= len(ordered_segments) - 1:
            raise ValueError("No next segment to merge with.")
        left_segment = segment
        right_segment = ordered_segments[index + 1]

    left_segment.end_seconds = max(left_segment.end_seconds, right_segment.end_seconds)
    left_segment.overlap = bool(left_segment.overlap or right_segment.overlap)
    merged_metadata = dict(left_segment.metadata_json or {})
    merged_metadata.pop("workbench", None)
    merged_metadata["user_review_merge"] = {
        "left_segment_id": left_segment.segment_id,
        "right_segment_id": right_segment.segment_id,
    }
    if left_segment.speaker_id is None:
        left_segment.speaker_id = right_segment.speaker_id
    left_segment.metadata_json = merged_metadata
    _invalidate_segment_outputs_for_stage(session, job_id=job_id, segment=left_segment, start_stage="asr")
    _delete_segment_records(session, job_id=job_id, segment=right_segment)

    _invalidate_job_preview_outputs(session, job)
    _invalidate_job_dialogue_outputs(session, job)
    if job.presentation_state is not None:
        job.presentation_state.preview_status = PreviewStatus.PENDING.value

    run = create_pipeline_run(session, job)
    ensure_task(session, run, PipelineStage.ASR, segment_id=left_segment.segment_id)
    session.commit()
    return SegmentEditResponse.model_validate(
        {
            "job_id": job_id,
            "primary_segment_id": left_segment.segment_id,
            "affected_segment_ids": [left_segment.segment_id],
            "run_id": run.run_id,
            "queued_stage": PipelineStage.ASR,
            "status": ProcessingStatus.PENDING,
            "message": "Segments merged and queued for reprocessing.",
        }
    )


def regenerate_workspace_segment(
    session: Session,
    job_id: str,
    segment_id: str,
    request: SegmentWorkbenchRegenerateRequest,
) -> SegmentWorkbenchRegenerateResponse | None:
    job = session.get(Job, job_id)
    segment = session.get(Segment, segment_id)
    if job is None or segment is None or segment.job_id != job_id:
        return None

    draft = SegmentWorkbenchDraft.model_validate(
        dict((segment.metadata_json or {}).get("workbench", {}).get("draft") or {})
    )
    metadata = dict(segment.metadata_json or {})
    workbench = dict(metadata.get("workbench") or {})
    _append_workbench_history_entry(
        workbench,
        action=f"regenerate_{request.start_stage}",
        label=f"Regenerate from {request.start_stage}",
        draft=draft,
        segment=segment,
        assets=_assets_for_job(session, job_id),
    )
    metadata["workbench"] = workbench
    segment.metadata_json = metadata

    queued_stage = request.start_stage
    if queued_stage == "transcript" and draft.corrected_text.strip():
        session.merge(
            SegmentTranscriptCorrection(
                segment_id=segment.segment_id,
                corrected_text=draft.corrected_text.strip(),
                notes_json={
                    "provider": "workbench-override",
                    "notes": draft.notes,
                },
                model_name="workbench-override",
            )
        )
        queued_stage = "translation"

    if queued_stage in {"translation", "tts"} and draft.corrected_text.strip():
        session.merge(
            SegmentTranscriptCorrection(
                segment_id=segment.segment_id,
                corrected_text=draft.corrected_text.strip(),
                notes_json={
                    "provider": "workbench-override",
                    "notes": draft.notes,
                },
                model_name="workbench-override",
            )
        )

    if queued_stage == "translation" and draft.translated_text.strip():
        session.merge(
            SegmentTranslation(
                segment_id=segment.segment_id,
                translated_text=draft.translated_text.strip(),
                notes_json={
                    "provider": "workbench-override",
                    "notes": draft.notes,
                },
                model_name="workbench-override",
            )
        )
        queued_stage = "tts"

    _invalidate_segment_outputs_for_stage(session, job_id=job_id, segment=segment, start_stage=queued_stage)
    _invalidate_job_preview_outputs(session, job)

    presentation = job.presentation_state
    if presentation is not None:
        presentation.preview_status = PreviewStatus.PENDING.value

    run = create_pipeline_run(session, job)
    task = ensure_task(
        session,
        run,
        _pipeline_stage_for_workbench(queued_stage),
        segment_id=segment.segment_id,
        payload={"workbench_preview": True},
    )
    session.commit()
    return SegmentWorkbenchRegenerateResponse.model_validate(
        {
            "job_id": job_id,
            "segment_id": segment_id,
            "run_id": run.run_id,
            "task_id": task.task_id,
            "queued_stage": task.stage,
            "status": task.status,
        }
    )


def apply_workspace_segment_to_final_mix(
    session: Session,
    job_id: str,
    segment_id: str,
    *,
    force_segment_remix: bool,
) -> SegmentWorkbenchApplyResponse | None:
    job = session.get(Job, job_id)
    segment = session.get(Segment, segment_id)
    if job is None or segment is None or segment.job_id != job_id:
        return None

    presentation = job.presentation_state
    metadata = dict(segment.metadata_json or {})
    workbench = dict(metadata.get("workbench") or {})
    draft = SegmentWorkbenchDraft.model_validate(dict(workbench.get("draft") or {}))
    _append_workbench_history_entry(
        workbench,
        action="apply_final_mix",
        label="Applied to final mix",
        draft=draft,
        segment=segment,
        assets=_assets_for_job(session, job_id),
    )
    workbench["draft"] = draft.model_dump()
    workbench["approved_for_final_mix"] = True
    workbench["approved_at"] = now_utc().isoformat()
    metadata["workbench"] = workbench
    segment.metadata_json = metadata

    if force_segment_remix:
        if presentation is not None:
            presentation.metadata_json = {
                **dict(presentation.metadata_json or {}),
                "force_segment_mix": True,
            }
        _apply_workbench_text_overrides(session, segment, draft)
        for candidate in session.scalars(select(Segment).where(Segment.job_id == job_id)).all():
            _invalidate_segment_outputs_for_stage(session, job_id=job_id, segment=candidate, start_stage="tts")
        _invalidate_job_preview_outputs(session, job)
        if presentation is not None:
            presentation.preview_status = PreviewStatus.PENDING.value
        run = create_pipeline_run(session, job)
        queued_task_count = 0
        for candidate in session.scalars(select(Segment).where(Segment.job_id == job_id)).all():
            ensure_task(session, run, PipelineStage.TTS, segment_id=candidate.segment_id)
            queued_task_count += 1
        session.commit()
        return SegmentWorkbenchApplyResponse.model_validate(
            {
                "job_id": job_id,
                "segment_id": segment_id,
                "run_id": run.run_id,
                "queued_stage": PipelineStage.TTS,
                "queued_task_count": queued_task_count,
                "status": ProcessingStatus.PENDING,
                "message": "Queued per-segment final remix for approved workbench overrides.",
            }
        )

    start_stage = _resolve_apply_start_stage(segment, draft)
    _apply_workbench_text_overrides(session, segment, draft)
    _invalidate_segment_outputs_for_stage(session, job_id=job_id, segment=segment, start_stage=start_stage)
    _invalidate_job_preview_outputs(session, job)
    if presentation is not None:
        presentation.preview_status = PreviewStatus.PENDING.value
    run = create_pipeline_run(session, job)
    task = ensure_task(
        session,
        run,
        _pipeline_stage_for_workbench(start_stage),
        segment_id=segment.segment_id,
    )
    session.commit()
    return SegmentWorkbenchApplyResponse.model_validate(
        {
            "job_id": job_id,
            "segment_id": segment_id,
            "run_id": run.run_id,
            "queued_stage": task.stage,
            "queued_task_count": 1,
            "status": task.status,
            "message": "Queued approved segment into final remix.",
        }
    )


def _tts_uri_for_segment(assets: list[MediaAsset], segment: Segment) -> str | None:
    if not segment.tts_result:
        return None
    for asset in assets:
        if asset.asset_id == segment.tts_result.audio_asset_id:
            return asset.uri
    return None


def _preferred_source_text(segment: Segment) -> str | None:
    if segment.transcript_correction_result:
        return segment.transcript_correction_result.corrected_text
    if segment.asr_result:
        return segment.asr_result.source_text
    return None


def _build_preview_state(assets: list[MediaAsset], presentation: JobPresentationState | None) -> dict:
    preview_video = _latest_asset_of_kind(assets, AssetKind.PREVIEW_VIDEO.value)
    final_video = _latest_asset_of_kind(assets, AssetKind.FINAL_VIDEO.value)
    unlocked = presentation is None or presentation.unlock_status == UnlockStatus.UNLOCKED.value
    if unlocked and final_video is not None:
        return {
            "status": PreviewStatus.READY.value,
            "asset_id": final_video.asset_id,
            "uri": final_video.uri,
            "is_watermarked": False,
        }
    if preview_video is not None:
        return {
            "status": PreviewStatus.READY.value,
            "asset_id": preview_video.asset_id,
            "uri": preview_video.uri,
            "is_watermarked": True,
        }
    mixed_audio = _latest_asset_of_kind(assets, AssetKind.MIXED_AUDIO.value)
    if mixed_audio is not None:
        return {
            "status": PreviewStatus.PENDING.value,
            "asset_id": None,
            "uri": None,
            "is_watermarked": False,
        }
    return {
        "status": PreviewStatus.PENDING.value,
        "asset_id": None,
        "uri": None,
        "is_watermarked": False,
    }


def _latest_asset_of_kind(assets: list[MediaAsset], kind: str) -> MediaAsset | None:
    matching = [asset for asset in assets if asset.kind == kind]
    if not matching:
        return None
    return sorted(matching, key=lambda asset: asset.created_at)[-1]


def _latest_payment_attempt(job: Job) -> PaymentAttempt | None:
    if not job.payment_attempts:
        return None
    return sorted(job.payment_attempts, key=lambda payment: payment.created_at)[-1]


def _job_alias(job: Job) -> str | None:
    presentation = job.presentation_state
    if presentation is None:
        return None
    alias = str((presentation.metadata_json or {}).get("job_alias") or "").strip()
    return alias or None


def _original_video_duration_seconds(job: Job, *, settings: Settings | None = None) -> float | None:
    for kind in (AssetKind.INPUT_VIDEO.value, AssetKind.SOURCE_AUDIO.value):
        asset = _latest_asset_of_kind(job.assets, kind)
        if asset is None:
            continue
        metadata = dict(asset.metadata_json or {})
        duration = metadata.get("duration_seconds")
        if duration is not None:
            try:
                return round(float(duration), 3)
            except (TypeError, ValueError):
                pass
        if kind != AssetKind.INPUT_VIDEO.value or settings is None:
            continue
        try:
            storage = LocalObjectStorage(settings.storage_root)
            input_path = storage.uri_to_path(asset.uri)
            return round(probe_duration_seconds(input_path, ffprobe_path=settings.ffprobe_path), 3)
        except Exception:
            return None
    return None


def _studio_diarization_review_confirmed(job: Job) -> bool:
    review_asset = _latest_asset_of_kind(job.assets, AssetKind.DIARIZATION_REVIEW.value)
    if review_asset is None:
        return False
    return bool((review_asset.metadata_json or {}).get("user_confirmed"))


def _reserved_credits_for_job(job: Job) -> float:
    latest_attempt = _latest_payment_attempt(job)
    if latest_attempt is None:
        return 0.0
    if latest_attempt.status not in {PaymentStatus.PROCESSING.value, PaymentStatus.PAID.value}:
        return 0.0
    metadata = latest_attempt.metadata_json or {}
    if metadata.get("credits_released_at"):
        return 0.0
    return round(float(metadata.get("reserved_credits") or 0.0), 2)


def _credit_position_for_job(
    session: Session | None,
    job: Job,
    *,
    currency: str,
    total_charge: float,
    settings: Settings | None = None,
) -> tuple[float, float]:
    wallet_balance = _available_credits_for_job(session, job, currency=currency)
    latest_attempt = _latest_payment_attempt(job)
    if latest_attempt is None:
        return wallet_balance, _recommended_checkout_credits_applied(
            wallet_balance,
            total_charge,
            settings=settings,
        )
    reserved_credits = _reserved_credits_for_job(job)
    if latest_attempt.status == PaymentStatus.PROCESSING.value:
        return wallet_balance, round(min(reserved_credits, total_charge), 2)
    if latest_attempt.status == PaymentStatus.PAID.value:
        applied = round(min(reserved_credits, total_charge), 2)
        return wallet_balance, applied
    return wallet_balance, _recommended_checkout_credits_applied(
        wallet_balance,
        total_charge,
        settings=settings,
    )


def _recommended_checkout_credits_applied(
    wallet_balance: float,
    total_charge: float,
    *,
    settings: Settings | None = None,
) -> float:
    credits_applied = round(min(wallet_balance, total_charge), 2)
    if credits_applied <= 0 or total_charge <= 0:
        return 0.0
    if wallet_balance >= total_charge:
        return credits_applied
    minimum_amount_due = _minimum_provider_amount_due(settings)
    current_amount_due = round(max(total_charge - credits_applied, 0.0), 2)
    if 0 < current_amount_due < minimum_amount_due:
        return round(max(total_charge - minimum_amount_due, 0.0), 2)
    return credits_applied


def _minimum_provider_amount_due(settings: Settings | None) -> float:
    if settings is None:
        return 0.5
    if settings.payment_provider not in {"stripe", "mock_stripe"}:
        return 0.0
    return round(max(settings.billing_minimum_charge, 0.5), 2)


def _available_credits_for_job(session: Session | None, job: Job, *, currency: str) -> float:
    presentation = job.presentation_state
    if session is None or presentation is None or not presentation.account_key:
        return 0.0
    wallet = _wallet_for_job(session, job, currency=currency)
    return round(max(wallet.balance, 0.0), 2) if wallet is not None else 0.0


def _wallet_for_job(session: Session, job: Job, *, currency: str) -> CreditWallet | None:
    presentation = job.presentation_state
    if presentation is None or not presentation.account_key:
        return None
    wallet = session.scalar(
        select(CreditWallet).where(
            CreditWallet.account_key == presentation.account_key,
            CreditWallet.currency == currency,
        )
    )
    return wallet


def _reserve_wallet_credits(
    session: Session,
    *,
    wallet: CreditWallet | None,
    amount: float,
    job_id: str,
    payment_id: str | None,
    reason: str,
) -> float:
    if wallet is None:
        return 0.0
    reserve_amount = round(max(amount, 0.0), 2)
    if reserve_amount <= 0:
        return 0.0
    result = session.execute(
        update(CreditWallet)
        .where(
            CreditWallet.wallet_id == wallet.wallet_id,
            CreditWallet.balance >= reserve_amount,
        )
        .values(balance=CreditWallet.balance - reserve_amount)
    )
    if (result.rowcount or 0) <= 0:
        session.refresh(wallet)
        return 0.0
    session.refresh(wallet)
    session.add(
        CreditLedgerEntry(
            entry_id=str(uuid4()),
            wallet_id=wallet.wallet_id,
            job_id=job_id,
            payment_id=payment_id,
            entry_type="reserve",
            amount=-reserve_amount,
            balance_after=wallet.balance,
            metadata_json={"reason": reason},
        )
    )
    return reserve_amount


def _attach_credit_reservation(
    session: Session,
    *,
    wallet: CreditWallet | None,
    payment_attempt: PaymentAttempt,
    amount: float,
    reason: str,
) -> None:
    if wallet is None or amount <= 0:
        return
    payment_attempt.metadata_json = {
        **(payment_attempt.metadata_json or {}),
        "credit_wallet_id": wallet.wallet_id,
        "reserved_credits": amount,
        "credit_reservation_reason": reason,
    }


def _release_reserved_credits(session: Session, payment_attempt: PaymentAttempt) -> float:
    metadata = dict(payment_attempt.metadata_json or {})
    reserved_credits = round(float(metadata.get("reserved_credits") or 0.0), 2)
    wallet_id = metadata.get("credit_wallet_id")
    if reserved_credits <= 0 or not wallet_id or metadata.get("credits_released_at"):
        return 0.0
    wallet = session.get(CreditWallet, wallet_id)
    if wallet is None:
        return 0.0
    wallet.balance = round(wallet.balance + reserved_credits, 2)
    session.add(
        CreditLedgerEntry(
            entry_id=str(uuid4()),
            wallet_id=wallet.wallet_id,
            job_id=payment_attempt.job_id,
            payment_id=payment_attempt.payment_id,
            entry_type="release",
            amount=reserved_credits,
            balance_after=wallet.balance,
            metadata_json={"reason": "checkout_release"},
        )
    )
    metadata["credits_released_at"] = now_utc().isoformat()
    payment_attempt.metadata_json = metadata
    return reserved_credits


def _assets_for_job(session: Session, job_id: str) -> list[MediaAsset]:
    return session.scalars(select(MediaAsset).where(MediaAsset.job_id == job_id)).all()


def _segment_audio_asset(assets: list[MediaAsset], segment_id: str) -> MediaAsset | None:
    matching = [
        asset
        for asset in assets
        if asset.kind == AssetKind.SEGMENT_AUDIO.value and asset.metadata_json.get("segment_id") == segment_id
    ]
    if not matching:
        return None
    return sorted(matching, key=lambda asset: asset.created_at)[-1]


def _aligned_audio_asset(assets: list[MediaAsset], segment_id: str) -> MediaAsset | None:
    matching = [
        asset
        for asset in assets
        if asset.kind == AssetKind.ALIGNED_AUDIO.value and asset.metadata_json.get("segment_id") == segment_id
    ]
    if not matching:
        return None
    return sorted(matching, key=lambda asset: asset.created_at)[-1]


def _tts_asset_for_segment(assets: list[MediaAsset], segment: Segment) -> MediaAsset | None:
    if segment.tts_result is None:
        return None
    return next((asset for asset in assets if asset.asset_id == segment.tts_result.audio_asset_id), None)


def _append_workbench_history_entry(
    workbench: dict,
    *,
    action: str,
    label: str,
    draft: SegmentWorkbenchDraft,
    segment: Segment,
    assets: list[MediaAsset],
) -> None:
    history = list(workbench.get("history") or [])
    tts_asset = _tts_asset_for_segment(assets, segment)
    aligned_audio_asset = _aligned_audio_asset(assets, segment.segment_id)
    source_audio_asset = _segment_audio_asset(assets, segment.segment_id)
    history.append(
        {
            "entry_id": str(uuid4()),
            "created_at": now_utc().isoformat(),
            "action": action,
            "label": label,
            "draft": draft.model_dump(),
            "review_status": _segment_review_status(segment),
            "corrected_text_current": (
                segment.transcript_correction_result.corrected_text
                if segment.transcript_correction_result
                else None
            ),
            "translated_text_current": (
                segment.translation_result.translated_text
                if segment.translation_result
                else None
            ),
            "source_audio": {
                "asset_id": source_audio_asset.asset_id if source_audio_asset else None,
                "uri": source_audio_asset.uri if source_audio_asset else None,
            },
            "tts_audio": {
                "asset_id": tts_asset.asset_id if tts_asset else None,
                "uri": tts_asset.uri if tts_asset else None,
            },
            "aligned_audio": {
                "asset_id": aligned_audio_asset.asset_id if aligned_audio_asset else None,
                "uri": aligned_audio_asset.uri if aligned_audio_asset else None,
            },
        }
    )
    workbench["history"] = history[-12:]


def _materialize_workbench_history_entry(entry: dict) -> SegmentWorkbenchHistoryEntry:
    return SegmentWorkbenchHistoryEntry.model_validate(entry)


def _segment_review_status(segment: Segment) -> SegmentReviewStatus:
    raw_value = str((segment.metadata_json or {}).get("workbench", {}).get("review_status") or "").strip()
    try:
        return SegmentReviewStatus(raw_value)
    except ValueError:
        return SegmentReviewStatus.UNREVIEWED


def _pipeline_stage_for_workbench(start_stage: str) -> PipelineStage:
    if start_stage == "transcript":
        return PipelineStage.TRANSCRIPT_CORRECT
    if start_stage == "translation":
        return PipelineStage.TRANSLATE
    return PipelineStage.TTS


def _resolve_apply_start_stage(segment: Segment, draft: SegmentWorkbenchDraft) -> str:
    if draft.translated_text.strip():
        return "tts"
    if draft.corrected_text.strip():
        return "translation"
    if segment.translation_result is not None or segment.transcript_correction_result is not None:
        return "tts"
    return "translation"


def _apply_workbench_text_overrides(session: Session, segment: Segment, draft: SegmentWorkbenchDraft) -> None:
    if draft.corrected_text.strip():
        session.merge(
            SegmentTranscriptCorrection(
                segment_id=segment.segment_id,
                corrected_text=draft.corrected_text.strip(),
                notes_json={
                    "provider": "workbench-override",
                    "notes": draft.notes,
                },
                model_name="workbench-override",
            )
        )
    if draft.translated_text.strip():
        session.merge(
            SegmentTranslation(
                segment_id=segment.segment_id,
                translated_text=draft.translated_text.strip(),
                notes_json={
                    "provider": "workbench-override",
                    "notes": draft.notes,
                },
                model_name="workbench-override",
            )
        )


def _job_uses_studio_checkpoint_orchestration(job: Job) -> bool:
    return bool(job.presentation_state and job.presentation_state.mode == JobMode.STUDIO.value)


def _apply_transcript_review_drafts(session: Session, job: Job) -> None:
    for segment in job.segments:
        review_payload = dict(_segment_studio_review(segment).get("transcription") or {})
        draft_text = str(review_payload.get("draft_text") or "").strip()
        if not draft_text:
            continue
        session.merge(
            SegmentTranscriptCorrection(
                segment_id=segment.segment_id,
                corrected_text=draft_text,
                notes_json={
                    "provider": "studio-review",
                    "updated_at": review_payload.get("updated_at"),
                },
                model_name="studio-review",
            )
        )


def _apply_translation_review_drafts(session: Session, job: Job) -> None:
    for segment in job.segments:
        review_payload = dict(_segment_studio_review(segment).get("translation") or {})
        draft_text = str(review_payload.get("draft_text") or "").strip()
        if not draft_text:
            continue
        session.merge(
            SegmentTranslation(
                segment_id=segment.segment_id,
                translated_text=draft_text,
                notes_json={
                    "provider": "studio-review",
                    "updated_at": review_payload.get("updated_at"),
                },
                model_name="studio-review",
            )
        )


def _apply_voice_review_drafts(session: Session, job: Job) -> None:
    speakers_by_id = {speaker.speaker_id: speaker for speaker in job.speakers}
    for segment in job.segments:
        review_payload = dict(_segment_studio_review(segment).get("voice") or {})
        draft_expression_summary = dict(review_payload.get("draft_expression_summary") or {})
        if draft_expression_summary:
            current_features = (
                dict(segment.expression_result.features_json or {})
                if segment.expression_result is not None
                else {}
            )
            session.merge(
                SegmentExpression(
                    segment_id=segment.segment_id,
                    features_json={**current_features, **draft_expression_summary},
                    model_name="studio-review",
                )
            )
        draft_voice_assignment = dict(review_payload.get("draft_voice_assignment") or {})
        if draft_voice_assignment and segment.speaker_id in speakers_by_id:
            speaker = speakers_by_id[segment.speaker_id]
            speaker.metadata_json = {
                **speaker.metadata_json,
                "voice_assignment": draft_voice_assignment,
            }


def _invalidate_studio_job_from_stage(session: Session, job: Job, *, start_stage: str) -> None:
    for segment in job.segments:
        _invalidate_segment_outputs_for_stage(session, job_id=job.job_id, segment=segment, start_stage=start_stage)
    _invalidate_job_preview_outputs(session, job)
    _invalidate_job_dialogue_outputs(session, job)
    if job.presentation_state is not None:
        job.presentation_state.preview_status = PreviewStatus.PENDING.value


def _stage_has_active_tasks(session: Session, job_id: str, stage: PipelineStage) -> bool:
    active_count = session.scalar(
        select(func.count(Task.task_id)).where(
            Task.job_id == job_id,
            Task.stage == stage.value,
            Task.status.in_([ProcessingStatus.PENDING.value, ProcessingStatus.PROCESSING.value]),
        )
    ) or 0
    return active_count > 0


def _clear_pending_tasks_for_stages(session: Session, job_id: str, stages: set[PipelineStage]) -> None:
    if not stages:
        return
    stage_values = [stage.value for stage in stages]
    for task in session.scalars(
        select(Task).where(
            Task.job_id == job_id,
            Task.status == ProcessingStatus.PENDING.value,
            Task.stage.in_(stage_values),
        )
    ).all():
        session.delete(task)


def _queue_studio_speaker_review_handoff(session: Session, job: Job) -> None:
    if _stage_has_active_tasks(session, job.job_id, PipelineStage.SPEAKER_REFINE):
        return
    run = create_pipeline_run(session, job)
    ensure_task(session, run, PipelineStage.SPEAKER_REFINE, payload={"trigger": "user_review", "revisit": True})


def _queue_studio_translation_review_handoff(session: Session, job: Job) -> None:
    if _stage_has_active_tasks(session, job.job_id, PipelineStage.TRANSLATE):
        return
    run = create_pipeline_run(session, job)
    ensure_task(session, run, PipelineStage.TRANSLATE, payload={"scope": "full_conversation"})


def _queue_studio_voice_review_handoff(session: Session, job: Job) -> None:
    if _stage_has_active_tasks(session, job.job_id, PipelineStage.VOICE_ONBOARD):
        return
    run = create_pipeline_run(session, job)
    ensure_task(session, run, PipelineStage.VOICE_ONBOARD)


def _queue_studio_tts_review_handoff(
    session: Session,
    job: Job,
    *,
    settings: Settings | None = None,
) -> None:
    if _stage_has_active_tasks(session, job.job_id, PipelineStage.TTS):
        return
    resolved_settings = settings
    run = create_pipeline_run(session, job)
    if resolved_settings is not None and resolved_settings.tts_synthesis_mode == "dialogue":
        canonical_job = load_job_with_pipeline_context(session, job.job_id)
        if canonical_job is not None:
            enriched = enrich_canonical_job_understanding(build_canonical_job_understanding(canonical_job))
            dialogue_batches = build_dialogue_tts_batches(enriched, settings=resolved_settings)
            if dialogue_batches:
                covered_segment_ids = {
                    segment_id
                    for batch in dialogue_batches
                    for segment_id in batch.segment_ids
                }
                for batch in dialogue_batches:
                    for segment in job.segments:
                        if segment.segment_id not in set(batch.segment_ids):
                            continue
                        segment.metadata_json = {
                            **segment.metadata_json,
                            "tts_dialogue_window": {
                                "window_id": batch.window_id,
                                "anchor_segment_id": batch.anchor_segment_id,
                                "segment_ids": batch.segment_ids,
                                "start_seconds": batch.start_seconds,
                                "end_seconds": batch.end_seconds,
                            },
                        }
                    ensure_task(
                        session,
                        run,
                        PipelineStage.TTS,
                        segment_id=batch.anchor_segment_id,
                        payload={
                            "tts_mode": "dialogue",
                            "window_id": batch.window_id,
                            "segment_ids": batch.segment_ids,
                            "start_seconds": batch.start_seconds,
                            "end_seconds": batch.end_seconds,
                        },
                    )
                for segment in job.segments:
                    if segment.segment_id in covered_segment_ids:
                        continue
                    ensure_task(session, run, PipelineStage.TTS, segment_id=segment.segment_id)
                return
    for segment in job.segments:
        ensure_task(session, run, PipelineStage.TTS, segment_id=segment.segment_id)


def _invalidate_segment_outputs_for_stage(
    session: Session,
    *,
    job_id: str,
    segment: Segment,
    start_stage: str,
) -> None:
    segment.status = ProcessingStatus.PENDING.value

    if start_stage == "asr":
        _delete_segment_audio_assets(session, job_id=job_id, segment_id=segment.segment_id)
        if segment.asr_result is not None:
            session.delete(segment.asr_result)
        if segment.expression_result is not None:
            session.delete(segment.expression_result)
        if segment.transcript_correction_result is not None:
            session.delete(segment.transcript_correction_result)
        if segment.translation_result is not None:
            session.delete(segment.translation_result)
        _delete_segment_tts_asset(session, job_id=job_id, segment=segment)
        if segment.tts_result is not None:
            session.delete(segment.tts_result)
        _delete_segment_aligned_audio_assets(session, job_id=job_id, segment_id=segment.segment_id)
        if segment.alignment_result is not None:
            session.delete(segment.alignment_result)
        return

    if start_stage in {"transcript", "translation", "tts"}:
        _delete_segment_aligned_audio_assets(session, job_id=job_id, segment_id=segment.segment_id)
        if segment.alignment_result is not None:
            session.delete(segment.alignment_result)

    if start_stage in {"translation", "tts"}:
        _delete_segment_tts_asset(session, job_id=job_id, segment=segment)
        if segment.tts_result is not None:
            session.delete(segment.tts_result)

    if start_stage == "transcript":
        if segment.transcript_correction_result is not None:
            session.delete(segment.transcript_correction_result)
        if segment.translation_result is not None:
            session.delete(segment.translation_result)
    elif start_stage == "translation":
        if segment.translation_result is not None:
            session.delete(segment.translation_result)


def _delete_segment_tts_asset(session: Session, *, job_id: str, segment: Segment) -> None:
    if segment.tts_result is None:
        return
    asset = session.get(MediaAsset, segment.tts_result.audio_asset_id)
    if asset is not None and asset.job_id == job_id:
        session.delete(asset)


def _delete_segment_aligned_audio_assets(session: Session, *, job_id: str, segment_id: str) -> None:
    for asset in session.scalars(
        select(MediaAsset).where(
            MediaAsset.job_id == job_id,
            MediaAsset.kind == AssetKind.ALIGNED_AUDIO.value,
        )
    ).all():
        if asset.metadata_json.get("segment_id") == segment_id:
            session.delete(asset)


def _delete_segment_audio_assets(session: Session, *, job_id: str, segment_id: str) -> None:
    for asset in session.scalars(
        select(MediaAsset).where(
            MediaAsset.job_id == job_id,
            MediaAsset.kind == AssetKind.SEGMENT_AUDIO.value,
        )
    ).all():
        if asset.metadata_json.get("segment_id") == segment_id:
            session.delete(asset)


def _delete_segment_records(session: Session, *, job_id: str, segment: Segment) -> None:
    _delete_segment_audio_assets(session, job_id=job_id, segment_id=segment.segment_id)
    _delete_segment_tts_asset(session, job_id=job_id, segment=segment)
    _delete_segment_aligned_audio_assets(session, job_id=job_id, segment_id=segment.segment_id)
    if segment.asr_result is not None:
        session.delete(segment.asr_result)
    if segment.expression_result is not None:
        session.delete(segment.expression_result)
    if segment.transcript_correction_result is not None:
        session.delete(segment.transcript_correction_result)
    if segment.translation_result is not None:
        session.delete(segment.translation_result)
    if segment.tts_result is not None:
        session.delete(segment.tts_result)
    if segment.alignment_result is not None:
        session.delete(segment.alignment_result)
    session.delete(segment)


def _invalidate_job_preview_outputs(session: Session, job: Job) -> None:
    for asset in session.scalars(
        select(MediaAsset).where(
            MediaAsset.job_id == job.job_id,
            MediaAsset.kind.in_([AssetKind.MIXED_AUDIO.value, AssetKind.FINAL_VIDEO.value, AssetKind.PREVIEW_VIDEO.value]),
        )
    ).all():
        session.delete(asset)


def _invalidate_job_dialogue_outputs(session: Session, job: Job) -> None:
    for asset in session.scalars(
        select(MediaAsset).where(
            MediaAsset.job_id == job.job_id,
            MediaAsset.kind.in_([AssetKind.DIALOGUE_TTS_AUDIO.value, AssetKind.DIALOGUE_ALIGNED_AUDIO.value]),
        )
    ).all():
        session.delete(asset)


def _build_progress_state(job_status: str, tasks: list) -> dict:
    if not tasks:
        return {
            "current_stage": None,
            "current_status": None,
            "current_action": "Waiting to start",
            "completed_stages": [],
            "pending_stage": None,
            "requires_review": False,
        }

    ordered_tasks = sorted(tasks, key=lambda task: task.created_at)
    completed_stages: list[str] = []
    current_stage = None
    current_status = None
    pending_stage = None

    for task in ordered_tasks:
        if task.status == ProcessingStatus.DONE.value and task.stage not in completed_stages:
            completed_stages.append(task.stage)
        elif current_stage is None and task.status in {ProcessingStatus.PENDING.value, ProcessingStatus.PROCESSING.value}:
            current_stage = task.stage
            current_status = task.status
        elif pending_stage is None and task.status == ProcessingStatus.PENDING.value:
            pending_stage = task.stage

    current_action = "Processing"
    if job_status == ProcessingStatus.FAILED.value:
        current_action = "Attention required"
    elif current_stage == PipelineStage.SPEAKER_REFINE.value:
        current_action = "Review speakers"
    elif current_stage:
        current_action = f"Running {current_stage.replace('_', ' ').title()}"
    elif job_status == ProcessingStatus.DONE.value:
        current_action = "Preview available"

    return {
        "current_stage": current_stage,
        "current_status": current_status,
        "current_action": current_action,
        "completed_stages": completed_stages,
        "pending_stage": pending_stage,
        "requires_review": current_stage == PipelineStage.SPEAKER_REFINE.value,
    }


def _build_workspace_progress_state(job: Job, tasks: list, *, session: Session | None = None) -> dict:
    progress = _build_progress_state(job.status, tasks)
    if job.presentation_state is None or job.presentation_state.mode != JobMode.STUDIO.value:
        return progress
    return _build_studio_checkpoint_progress_state(job, progress, session=session)


def _build_studio_checkpoint_progress_state(
    job: Job,
    progress: dict,
    *,
    session: Session | None = None,
) -> dict:
    if job.status == ProcessingStatus.FAILED.value:
        return progress
    if progress.get("current_stage") == PipelineStage.SPEAKER_REFINE.value:
        if _studio_diarization_review_confirmed(job):
            return {
                **progress,
                "current_action": "Applying speaker review",
                "requires_review": False,
            }
        return progress
    if progress.get("requires_review"):
        return progress

    transcription_approved, _ = _checkpoint_approval_state(job, "transcription", session=session)
    translation_approved, _ = _checkpoint_approval_state(job, "translation", session=session)
    voice_approved, _ = _checkpoint_approval_state(job, "voice", session=session)

    if _studio_transcription_review_ready(job) and not transcription_approved:
        return _studio_review_progress(progress, PipelineStage.TRANSCRIPT_CORRECT, "Review transcription")
    if transcription_approved and _studio_translation_review_ready(job) and not translation_approved:
        return _studio_review_progress(progress, PipelineStage.TRANSLATE, "Review translation")
    if transcription_approved and translation_approved and _studio_voice_review_ready(job) and not voice_approved:
        return _studio_review_progress(progress, PipelineStage.VOICE_ONBOARD, "Review voice and TTS")
    return progress


def _studio_review_progress(progress: dict, stage: PipelineStage, action: str) -> dict:
    return {
        **progress,
        "current_stage": stage.value,
        "current_status": ProcessingStatus.DONE.value,
        "current_action": action,
        "requires_review": True,
    }


def _studio_transcription_review_ready(job: Job) -> bool:
    if not job.segments:
        return False
    return all(_preferred_source_text(segment) for segment in job.segments)


def _studio_translation_review_ready(job: Job) -> bool:
    if not job.segments:
        return False
    return all(
        segment.translation_result is not None and bool(segment.translation_result.translated_text)
        for segment in job.segments
    )


def _studio_voice_review_ready(job: Job) -> bool:
    if not job.segments:
        return False
    return all(segment.expression_result is not None for segment in job.segments)
