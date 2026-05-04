from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from voxdubbing.domain.enums import AssetKind, PipelineStage, ProcessingStatus


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Job(Base):
    __tablename__ = "jobs"

    job_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default=ProcessingStatus.PENDING.value)
    source_language: Mapped[str] = mapped_column(String(16))
    target_language: Mapped[str] = mapped_column(String(16))
    profile: Mapped[str] = mapped_column(String(32), default="demo")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)

    configs: Mapped[list["JobConfig"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    assets: Mapped[list["MediaAsset"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    speakers: Mapped[list["Speaker"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    segments: Mapped[list["Segment"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    pipeline_runs: Mapped[list["PipelineRun"]] = relationship(back_populates="job", cascade="all, delete-orphan")


class JobConfig(Base):
    __tablename__ = "job_configs"

    config_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.job_id"))
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

    job: Mapped[Job] = relationship(back_populates="configs")


class MediaAsset(Base):
    __tablename__ = "media_assets"

    asset_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.job_id"))
    kind: Mapped[str] = mapped_column(String(32))
    uri: Mapped[str] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

    job: Mapped[Job] = relationship(back_populates="assets")


class Speaker(Base):
    __tablename__ = "speakers"

    speaker_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.job_id"))
    label: Mapped[str] = mapped_column(String(64))
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    job: Mapped[Job] = relationship(back_populates="speakers")
    segments: Mapped[list["Segment"]] = relationship(back_populates="speaker")


class Segment(Base):
    __tablename__ = "segments"

    segment_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.job_id"))
    speaker_id: Mapped[str | None] = mapped_column(ForeignKey("speakers.speaker_id"), nullable=True)
    start_seconds: Mapped[float] = mapped_column(Float)
    end_seconds: Mapped[float] = mapped_column(Float)
    overlap: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(16), default=ProcessingStatus.PENDING.value)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    job: Mapped[Job] = relationship(back_populates="segments")
    speaker: Mapped[Speaker | None] = relationship(back_populates="segments")
    asr_result: Mapped["SegmentASR | None"] = relationship(back_populates="segment", cascade="all, delete-orphan", uselist=False)
    transcript_correction_result: Mapped["SegmentTranscriptCorrection | None"] = relationship(back_populates="segment", cascade="all, delete-orphan", uselist=False)
    translation_result: Mapped["SegmentTranslation | None"] = relationship(back_populates="segment", cascade="all, delete-orphan", uselist=False)
    expression_result: Mapped["SegmentExpression | None"] = relationship(back_populates="segment", cascade="all, delete-orphan", uselist=False)
    tts_result: Mapped["SegmentTTS | None"] = relationship(back_populates="segment", cascade="all, delete-orphan", uselist=False)
    alignment_result: Mapped["SegmentAlignment | None"] = relationship(back_populates="segment", cascade="all, delete-orphan", uselist=False)


class SegmentASR(Base):
    __tablename__ = "segment_asr"

    segment_id: Mapped[str] = mapped_column(ForeignKey("segments.segment_id"), primary_key=True)
    source_text: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    words_json: Mapped[list] = mapped_column(JSON, default=list)
    model_name: Mapped[str] = mapped_column(String(64), default="stub-asr")

    segment: Mapped[Segment] = relationship(back_populates="asr_result")


class SegmentTranslation(Base):
    __tablename__ = "segment_translation"

    segment_id: Mapped[str] = mapped_column(ForeignKey("segments.segment_id"), primary_key=True)
    translated_text: Mapped[str] = mapped_column(Text)
    notes_json: Mapped[dict] = mapped_column(JSON, default=dict)
    model_name: Mapped[str] = mapped_column(String(64), default="stub-translation")

    segment: Mapped[Segment] = relationship(back_populates="translation_result")


class SegmentExpression(Base):
    __tablename__ = "segment_expression"

    segment_id: Mapped[str] = mapped_column(ForeignKey("segments.segment_id"), primary_key=True)
    features_json: Mapped[dict] = mapped_column(JSON, default=dict)
    model_name: Mapped[str] = mapped_column(String(64), default="local-expression-analyzer")

    segment: Mapped[Segment] = relationship(back_populates="expression_result")


class SegmentTranscriptCorrection(Base):
    __tablename__ = "segment_transcript_correction"

    segment_id: Mapped[str] = mapped_column(ForeignKey("segments.segment_id"), primary_key=True)
    corrected_text: Mapped[str] = mapped_column(Text)
    notes_json: Mapped[dict] = mapped_column(JSON, default=dict)
    model_name: Mapped[str] = mapped_column(String(64), default="stub-transcript-correction")

    segment: Mapped[Segment] = relationship(back_populates="transcript_correction_result")


class SegmentTTS(Base):
    __tablename__ = "segment_tts"

    segment_id: Mapped[str] = mapped_column(ForeignKey("segments.segment_id"), primary_key=True)
    audio_asset_id: Mapped[str] = mapped_column(ForeignKey("media_assets.asset_id"))
    voice_profile: Mapped[str] = mapped_column(String(64), default="demo-voice")
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)

    segment: Mapped[Segment] = relationship(back_populates="tts_result")


class SegmentAlignment(Base):
    __tablename__ = "segment_alignment"

    segment_id: Mapped[str] = mapped_column(ForeignKey("segments.segment_id"), primary_key=True)
    target_start_seconds: Mapped[float] = mapped_column(Float)
    target_end_seconds: Mapped[float] = mapped_column(Float)
    stretch_ratio: Mapped[float] = mapped_column(Float, default=1.0)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    segment: Mapped[Segment] = relationship(back_populates="alignment_result")


class PipelineRun(Base):
    __tablename__ = "pipeline_runs"

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.job_id"))
    status: Mapped[str] = mapped_column(String(16), default=ProcessingStatus.PENDING.value)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)

    job: Mapped[Job] = relationship(back_populates="pipeline_runs")
    tasks: Mapped[list["Task"]] = relationship(back_populates="pipeline_run", cascade="all, delete-orphan")


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (UniqueConstraint("dedupe_key", name="uq_tasks_dedupe_key"),)

    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("pipeline_runs.run_id"))
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.job_id"))
    segment_id: Mapped[str | None] = mapped_column(ForeignKey("segments.segment_id"), nullable=True)
    dedupe_key: Mapped[str] = mapped_column(String(128))
    stage: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default=ProcessingStatus.PENDING.value)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)

    pipeline_run: Mapped[PipelineRun] = relationship(back_populates="tasks")
