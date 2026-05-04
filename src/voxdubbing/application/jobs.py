from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from voxdubbing.application.pipeline import create_pipeline_run, ensure_task
from voxdubbing.domain.contracts import JobCreateRequest, JobDetail
from voxdubbing.domain.enums import AssetKind, PipelineStage, ProcessingStatus
from voxdubbing.infrastructure.models import (
    Job,
    JobConfig,
    MediaAsset,
    PipelineRun,
    Segment,
)
from voxdubbing.infrastructure.storage import LocalObjectStorage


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

    return JobDetail.model_validate(
        {
            "job_id": job.job_id,
            "status": job.status,
            "source_language": job.source_language,
            "target_language": job.target_language,
            "profile": job.profile,
            "assets": [
                {"asset_id": asset.asset_id, "kind": asset.kind, "uri": asset.uri}
                for asset in sorted(job.assets, key=lambda asset: asset.created_at)
            ],
            "speakers": [
                {
                    "speaker_id": speaker.speaker_id,
                    "label": speaker.label,
                    "voice_profile": speaker.metadata_json.get("voice_profile"),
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
