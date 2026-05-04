from __future__ import annotations

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from voxdubbing.domain.enums import PipelineStage, ProcessingStatus
from voxdubbing.infrastructure.models import Job, PipelineRun, Task


def create_pipeline_run(session: Session, job: Job) -> PipelineRun:
    run = PipelineRun(
        run_id=str(uuid4()),
        job_id=job.job_id,
        status=ProcessingStatus.PENDING.value,
    )
    session.add(run)
    session.flush()
    return run


def ensure_task(
    session: Session,
    run: PipelineRun,
    stage: PipelineStage,
    *,
    segment_id: str | None = None,
    payload: dict | None = None,
) -> Task:
    dedupe_key = f"{run.run_id}:{stage.value}:{segment_id or 'job'}"
    existing = session.scalar(select(Task).where(Task.dedupe_key == dedupe_key))
    if existing:
        return existing
    task = Task(
        task_id=str(uuid4()),
        run_id=run.run_id,
        job_id=run.job_id,
        segment_id=segment_id,
        dedupe_key=dedupe_key,
        stage=stage.value,
        status=ProcessingStatus.PENDING.value,
        payload_json=payload or {},
    )
    session.add(task)
    run.status = ProcessingStatus.PROCESSING.value
    run.job.status = ProcessingStatus.PROCESSING.value
    session.flush()
    return task
