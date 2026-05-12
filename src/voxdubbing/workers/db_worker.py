from __future__ import annotations

import argparse
import json
import logging
import time
import wave
from array import array
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from voxdubbing.application.pipeline import ensure_task
from voxdubbing.domain.enums import AssetKind, JobMode, PipelineStage, ProcessingStatus
from voxdubbing.infrastructure.assemblyai import (
    AssemblyAISpeechAnalyzer,
    AssemblyAISpeechResult,
    AssemblyAITranscriber,
    _parse_transcript_payload,
    project_speech_result_to_segment_asr,
)
from voxdubbing.infrastructure.asr import WhisperXTranscriber
from voxdubbing.infrastructure.background_audio import BackgroundAudioProvider, build_background_audio_provider
from voxdubbing.infrastructure.canonical import build_canonical_job_understanding, load_job_with_pipeline_context
from voxdubbing.infrastructure.database import init_database
from voxdubbing.infrastructure.diarization import (
    PyannoteSpeakerDiarizer,
    SpeakerRefineCandidate,
    SpeakerRefiner,
    SpeakerSegmentBuilder,
)
from voxdubbing.infrastructure.diarization_review import (
    build_diarization_preview_payload,
    default_diarization_review_payload,
    load_latest_json_asset,
)
from voxdubbing.infrastructure.expression import LocalExpressionAnalyzer
from voxdubbing.infrastructure.fish_audio_models import FishAudioModelCatalogClient
from voxdubbing.infrastructure.fish_audio_speech import FishAudioSpeechAnalyzer
from voxdubbing.infrastructure.enrichment import enrich_canonical_job_understanding
from voxdubbing.infrastructure.media import FFmpegAudioExtractor, build_stub_wav_bytes
from voxdubbing.infrastructure.rendering import FFmpegMediaComposer, build_overlap_aware_mix_inputs
from voxdubbing.infrastructure.segmentation import (
    SegmentationInputSegment,
    SegmentOptimizer,
)
from voxdubbing.infrastructure.models import (
    Job,
    MediaAsset,
    PipelineRun,
    Segment,
    SegmentASR,
    SegmentAlignment,
    SegmentExpression,
    SegmentTranscriptCorrection,
    SegmentTTS,
    SegmentTranslation,
    Speaker,
    Task,
)
from voxdubbing.infrastructure.reconciliation import reconcile_speaker_views
from voxdubbing.infrastructure.settings import Settings, load_settings
from voxdubbing.infrastructure.storage import LocalObjectStorage
from voxdubbing.infrastructure.transcript_correction import TranscriptCorrector, build_transcript_corrector
from voxdubbing.infrastructure.tts import (
    TTSProvider,
    assign_speaker_voice_profiles,
    build_dialogue_tts_batches,
    build_tts_context_package,
    build_tts_provider,
    merge_speaker_profile_with_tts_plan,
)
from voxdubbing.infrastructure.translation import (
    TranslationProvider,
    build_translation_conversation_context_package,
    build_translation_context_package,
    build_translator,
)
from voxdubbing.infrastructure.voice_onboarding import VoiceOnboarder, build_voice_onboarder
from voxdubbing.infrastructure.voice_engines import resolve_tts_engine_name


LOGGER = logging.getLogger(__name__)


class DemoPipelineWorker:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        audio_extractor: FFmpegAudioExtractor | None = None,
        diarizer: PyannoteSpeakerDiarizer | None = None,
        transcriber: WhisperXTranscriber | None = None,
        speech_analyzer: AssemblyAISpeechAnalyzer | FishAudioSpeechAnalyzer | None = None,
        expression_analyzer: LocalExpressionAnalyzer | None = None,
        transcript_corrector: TranscriptCorrector | None = None,
        translator: TranslationProvider | None = None,
        voice_onboarder: VoiceOnboarder | None = None,
        tts_provider: TTSProvider | None = None,
        background_audio_provider: BackgroundAudioProvider | None = None,
        media_composer: FFmpegMediaComposer | None = None,
    ) -> None:
        self.settings = settings or load_settings()
        self.session_factory = init_database(self.settings)
        self.storage = LocalObjectStorage(self.settings.storage_root)
        self.audio_extractor = audio_extractor or FFmpegAudioExtractor(self.settings, self.storage)
        self.media_composer = media_composer or FFmpegMediaComposer(self.settings, self.storage)
        self.diarizer = diarizer or PyannoteSpeakerDiarizer(self.settings)
        self.segment_builder = SpeakerSegmentBuilder(self.settings)
        self.speaker_refiner = SpeakerRefiner(self.settings)
        self.segment_optimizer = SegmentOptimizer(self.settings)
        self.transcriber = transcriber or (
            None if self.settings.asr_provider in {"assemblyai", "fish_audio"} else self._build_transcriber()
        )
        self.speech_analyzer = speech_analyzer or self._build_speech_analyzer()
        self.expression_analyzer = expression_analyzer or LocalExpressionAnalyzer()
        self.transcript_corrector = transcript_corrector or build_transcript_corrector(self.settings)
        self.translator = translator or build_translator(self.settings)
        self.voice_onboarder = voice_onboarder or build_voice_onboarder(self.settings)
        self.tts_provider = tts_provider or build_tts_provider(self.settings)
        self.background_audio_provider = background_audio_provider or build_background_audio_provider(
            self.settings,
            self.storage,
            self.media_composer,
        )

    def _normalize_requested_source_language(self, value: str | None) -> str | None:
        normalized = str(value or "").strip().lower()
        if not normalized or normalized == "auto":
            return None
        return normalized

    def _extract_detected_source_language(self, payload: dict | None) -> str | None:
        if not payload:
            return None
        return self._normalize_requested_source_language(
            str(payload.get("language_code") or payload.get("language") or "").strip() or None
        )

    def _load_detected_source_language(self, session: Session, job_id: str) -> str | None:
        speech_asset = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == job_id, MediaAsset.kind == AssetKind.SPEECH_METADATA.value)
        )
        if speech_asset is None:
            return None
        return self._normalize_requested_source_language(
            speech_asset.metadata_json.get("detected_language") if speech_asset.metadata_json else None
        )

    def _effective_source_language_for_review(self, session: Session, job: Job) -> str:
        return (
            self._normalize_requested_source_language(job.source_language)
            or self._load_detected_source_language(session, job.job_id)
            or str(job.source_language)
        )

    def run_once(self) -> bool:
        with self.session_factory() as session:
            task = self._select_next_pending_task(session)
            if task is None:
                return False

            LOGGER.info(
                "Starting task %s stage=%s job=%s segment=%s attempt=%s",
                task.task_id,
                task.stage,
                task.job_id,
                task.segment_id,
                task.attempts + 1,
            )
            task.status = ProcessingStatus.PROCESSING.value
            task.attempts += 1
            session.commit()

            try:
                with self.session_factory() as processing_session:
                    processing_task = processing_session.get(Task, task.task_id)
                    assert processing_task is not None
                    self._process_task(processing_session, processing_task)
                    processing_task.status = ProcessingStatus.DONE.value
                    processing_task.error_message = None
                    processing_session.commit()
                LOGGER.info(
                    "Completed task %s stage=%s job=%s",
                    task.task_id,
                    task.stage,
                    task.job_id,
                )
                self._refresh_job_terminal_state(task.job_id)
                return True
            except Exception as exc:  # pragma: no cover - surfaced in logs during manual runs
                with self.session_factory() as failed_session:
                    failed_task = failed_session.get(Task, task.task_id)
                    assert failed_task is not None
                    failed_task.status = ProcessingStatus.FAILED.value
                    failed_task.error_message = str(exc)
                    if failed_task.stage == PipelineStage.TRANSCRIPT_CORRECT.value:
                        failed_run = failed_session.get(PipelineRun, failed_task.run_id)
                        assert failed_run is not None
                        self._maybe_enqueue_translation_after_correction_phase(
                            failed_session,
                            failed_run,
                            failed_task.job_id,
                        )
                    elif failed_task.stage == PipelineStage.TRANSLATE.value:
                        failed_run = failed_session.get(PipelineRun, failed_task.run_id)
                        assert failed_run is not None
                        self._maybe_enqueue_voice_onboard_after_translation_phase(
                            failed_session,
                            failed_run,
                            failed_task.job_id,
                        )
                    failed_session.commit()
                self._refresh_job_terminal_state(task.job_id)
                LOGGER.exception(
                    "Task failed %s stage=%s job=%s: %s",
                    task.task_id,
                    task.stage,
                    task.job_id,
                    exc,
                )
                self._refresh_job_terminal_state(task.job_id)
                return True

    def run_forever(self, poll_interval: float) -> None:
        while True:
            did_work = self.run_once()
            if not did_work:
                LOGGER.info("No pending tasks. Sleeping for %.1fs", poll_interval)
                time.sleep(poll_interval)

    def run_job_until_idle(self, job_id: str, *, max_tasks: int = 500) -> int:
        processed = 0
        while processed < max_tasks:
            with self.session_factory() as session:
                task = self._select_next_pending_task(session, job_id=job_id)
                if task is None:
                    self._refresh_job_terminal_state(job_id)
                    return processed

                LOGGER.info(
                    "Starting task %s stage=%s job=%s segment=%s attempt=%s",
                    task.task_id,
                    task.stage,
                    task.job_id,
                    task.segment_id,
                    task.attempts + 1,
                )
                task.status = ProcessingStatus.PROCESSING.value
                task.attempts += 1
                session.commit()

            try:
                with self.session_factory() as processing_session:
                    processing_task = processing_session.get(Task, task.task_id)
                    assert processing_task is not None
                    self._process_task(processing_session, processing_task)
                    processing_task.status = ProcessingStatus.DONE.value
                    processing_task.error_message = None
                    processing_session.commit()
                processed += 1
            except Exception as exc:  # pragma: no cover - same failure path as run_once
                with self.session_factory() as failed_session:
                    failed_task = failed_session.get(Task, task.task_id)
                    assert failed_task is not None
                    failed_task.status = ProcessingStatus.FAILED.value
                    failed_task.error_message = str(exc)
                    if failed_task.stage == PipelineStage.TRANSCRIPT_CORRECT.value:
                        failed_run = failed_session.get(PipelineRun, failed_task.run_id)
                        assert failed_run is not None
                        self._maybe_enqueue_translation_after_correction_phase(
                            failed_session,
                            failed_run,
                            failed_task.job_id,
                        )
                    elif failed_task.stage == PipelineStage.TRANSLATE.value:
                        failed_run = failed_session.get(PipelineRun, failed_task.run_id)
                        assert failed_run is not None
                        self._maybe_enqueue_voice_onboard_after_translation_phase(
                            failed_session,
                            failed_run,
                            failed_task.job_id,
                        )
                    failed_session.commit()
                self._refresh_job_terminal_state(task.job_id)
                LOGGER.exception(
                    "Task failed %s stage=%s job=%s: %s",
                    task.task_id,
                    task.stage,
                    task.job_id,
                    exc,
                )
                processed += 1
        self._refresh_job_terminal_state(job_id)
        return processed

    def run_job_stages_until_idle(
        self,
        job_id: str,
        *,
        allowed_stages: set[PipelineStage],
        max_tasks: int = 500,
    ) -> int:
        allowed_values = {stage.value for stage in allowed_stages}
        processed = 0
        while processed < max_tasks:
            with self.session_factory() as session:
                task = self._select_next_pending_task(session, job_id=job_id, allowed_stages=allowed_values)
                if task is None:
                    self._refresh_job_terminal_state(job_id)
                    return processed

                LOGGER.info(
                    "Starting task %s stage=%s job=%s segment=%s attempt=%s",
                    task.task_id,
                    task.stage,
                    task.job_id,
                    task.segment_id,
                    task.attempts + 1,
                )
                task.status = ProcessingStatus.PROCESSING.value
                task.attempts += 1
                session.commit()

            try:
                with self.session_factory() as processing_session:
                    processing_task = processing_session.get(Task, task.task_id)
                    assert processing_task is not None
                    self._process_task(processing_session, processing_task)
                    processing_task.status = ProcessingStatus.DONE.value
                    processing_task.error_message = None
                    processing_session.commit()
                processed += 1
            except Exception as exc:  # pragma: no cover - same failure path as run_once
                with self.session_factory() as failed_session:
                    failed_task = failed_session.get(Task, task.task_id)
                    assert failed_task is not None
                    failed_task.status = ProcessingStatus.FAILED.value
                    failed_task.error_message = str(exc)
                    if failed_task.stage == PipelineStage.TRANSCRIPT_CORRECT.value:
                        failed_run = failed_session.get(PipelineRun, failed_task.run_id)
                        assert failed_run is not None
                        self._maybe_enqueue_translation_after_correction_phase(
                            failed_session,
                            failed_run,
                            failed_task.job_id,
                        )
                    elif failed_task.stage == PipelineStage.TRANSLATE.value:
                        failed_run = failed_session.get(PipelineRun, failed_task.run_id)
                        assert failed_run is not None
                        self._maybe_enqueue_voice_onboard_after_translation_phase(
                            failed_session,
                            failed_run,
                            failed_task.job_id,
                        )
                    failed_session.commit()
                LOGGER.exception(
                    "Task failed %s stage=%s job=%s: %s",
                    task.task_id,
                    task.stage,
                    task.job_id,
                    exc,
                )
                processed += 1
        self._refresh_job_terminal_state(job_id)
        return processed

    def _process_task(self, session: Session, task: Task) -> None:
        stage = PipelineStage(task.stage)
        match stage:
            case PipelineStage.AUDIO_EXTRACT:
                self._handle_audio_extract(session, task)
            case PipelineStage.SPEECH_ANALYZE:
                self._handle_speech_analyze(session, task)
            case PipelineStage.DIARIZE:
                self._handle_diarize(session, task)
            case PipelineStage.SPEAKER_REFINE:
                self._handle_speaker_refine(session, task)
            case PipelineStage.SEGMENT_OPTIMIZE:
                self._handle_segment_optimize(session, task)
            case PipelineStage.CANONICAL_RECONCILE:
                self._handle_canonical_reconcile(session, task)
            case PipelineStage.ASR:
                self._handle_asr(session, task)
            case PipelineStage.EXPRESSION_ANALYZE:
                self._handle_expression_analyze(session, task)
            case PipelineStage.TRANSCRIPT_CORRECT:
                self._handle_transcript_correct(session, task)
            case PipelineStage.TRANSLATE:
                self._handle_translate(session, task)
            case PipelineStage.VOICE_ONBOARD:
                self._handle_voice_onboard(session, task)
            case PipelineStage.TTS:
                self._handle_tts(session, task)
            case PipelineStage.ALIGN:
                self._handle_align(session, task)
            case PipelineStage.MIX:
                self._handle_mix(session, task)
            case PipelineStage.RENDER:
                self._handle_render(session, task)

    def _use_provider_native_speech_flow(self) -> bool:
        return (
            self.settings.diarization_provider == self.settings.asr_provider
            and self.settings.asr_provider in {"assemblyai", "fish_audio"}
        )

    def _build_transcriber(self):
        if self.settings.asr_provider == "assemblyai":
            return AssemblyAITranscriber(self.settings)
        return WhisperXTranscriber(self.settings)

    def _build_speech_analyzer(self):
        if self.settings.asr_provider == "assemblyai":
            return AssemblyAISpeechAnalyzer(self.settings)
        if self.settings.asr_provider == "fish_audio":
            return FishAudioSpeechAnalyzer(self.settings)
        return None

    def _is_studio_job(self, job: Job | None) -> bool:
        return bool(job and job.presentation_state and job.presentation_state.mode == JobMode.STUDIO.value)

    def _select_next_pending_task(
        self,
        session: Session,
        *,
        job_id: str | None = None,
        allowed_stages: set[str] | None = None,
    ) -> Task | None:
        stmt = select(Task).where(Task.status == ProcessingStatus.PENDING.value).order_by(Task.created_at.asc())
        if job_id is not None:
            stmt = stmt.where(Task.job_id == job_id)
        if allowed_stages is not None:
            stmt = stmt.where(Task.stage.in_(allowed_stages))
        pending_tasks = session.scalars(stmt).all()
        for task in pending_tasks:
            if not self._is_blocked_by_studio_review(session, task):
                return task
        return None

    def _is_blocked_by_studio_review(self, session: Session, task: Task) -> bool:
        if task.stage != PipelineStage.SPEAKER_REFINE.value:
            return False
        job = session.get(Job, task.job_id)
        if not self._is_studio_job(job):
            return False
        review_payload = self._load_diarization_review_payload(session, task.job_id)
        return not bool(review_payload.get("user_confirmed"))

    def _handle_audio_extract(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        input_asset = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == task.job_id, MediaAsset.kind == AssetKind.INPUT_VIDEO.value)
        )
        assert run is not None
        assert input_asset is not None
        artifact = self.audio_extractor.extract_job_audio(job_id=task.job_id, input_uri=input_asset.uri)
        session.add(
            MediaAsset(
                asset_id=str(uuid4()),
                job_id=task.job_id,
                kind=AssetKind.SOURCE_AUDIO.value,
                uri=artifact.uri,
                metadata_json={
                    "duration_seconds": artifact.duration_seconds,
                    "sample_rate_hz": 16000,
                    "channels": 1,
                },
            )
        )
        next_stage = PipelineStage.SPEECH_ANALYZE if self.settings.asr_provider in {"assemblyai", "fish_audio"} else PipelineStage.DIARIZE
        ensure_task(session, run, next_stage)

    def _handle_speech_analyze(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        job = session.get(Job, task.job_id)
        source_audio = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == task.job_id, MediaAsset.kind == AssetKind.SOURCE_AUDIO.value)
        )
        assert run is not None
        assert job is not None
        assert source_audio is not None
        assert self.speech_analyzer is not None

        analysis = self.speech_analyzer.analyze(
            self.storage.uri_to_path(source_audio.uri),
            language_code=self._normalize_requested_source_language(job.source_language),
        )
        detected_source_language = self._extract_detected_source_language(analysis.raw_response)
        if self._normalize_requested_source_language(job.source_language) is None and detected_source_language:
            job.source_language = detected_source_language
        self._persist_speech_metadata_asset(
            session,
            job_id=task.job_id,
            analysis=analysis,
        )
        if not self._use_provider_native_speech_flow():
            ensure_task(session, run, PipelineStage.DIARIZE)
            return

        utterances = analysis.utterances or [SimpleNamespace()]
        if not analysis.utterances:
            utterances[0].speaker_label = None
            utterances[0].start_seconds = 0.0
            utterances[0].end_seconds = float(source_audio.metadata_json.get("duration_seconds", 0.05))
            utterances[0].text = ""
            utterances[0].confidence = 0.0
            utterances[0].words = []
            utterances[0].metadata = {
                "provider": str(analysis.raw_response.get("provider") or "speech_analyzer"),
                "fallback_reason": "no_utterances_detected",
            }
        rttm_uri = self.storage.write_text_artifact(
            task.job_id,
            "artifacts/diarization/output.rttm",
            _utterances_to_rttm(utterances, self.storage.uri_to_path(source_audio.uri).stem),
        )
        session.add(
            MediaAsset(
                asset_id=str(uuid4()),
                job_id=task.job_id,
                kind=AssetKind.DIARIZATION_RTTM.value,
                uri=rttm_uri,
                metadata_json={
                    "model_name": analysis.model_name,
                    "provider": str(analysis.raw_response.get("provider") or "speech_analyzer"),
                },
            )
        )

        speaker_ids: dict[str, str] = {}
        for index, utterance in enumerate(utterances):
            speaker_id = self._get_or_create_speaker(
                session,
                job_id=job.job_id,
                speaker_cache=speaker_ids,
                speaker_label=utterance.speaker_label,
                mode=str(analysis.raw_response.get("provider") or "speech_analyzer"),
            )
            segment = Segment(
                segment_id=str(uuid4()),
                job_id=job.job_id,
                speaker_id=speaker_id,
                start_seconds=utterance.start_seconds,
                end_seconds=utterance.end_seconds,
                overlap=False,
                status=ProcessingStatus.PENDING.value,
                metadata_json={
                    "segment_index": index,
                    "speaker_label": utterance.speaker_label,
                    **utterance.metadata,
                },
            )
            session.add(segment)
            session.flush()
            segment_audio = self._create_segment_audio_asset(
                session,
                job_id=task.job_id,
                source_audio_uri=source_audio.uri,
                segment_id=segment.segment_id,
                start_seconds=segment.start_seconds,
                end_seconds=segment.end_seconds,
            )
            session.merge(
                SegmentASR(
                    segment_id=segment.segment_id,
                    source_text=utterance.text,
                    confidence=utterance.confidence,
                    words_json=utterance.words,
                    model_name=f"{str(analysis.raw_response.get('provider') or 'speech')}:{analysis.model_name}",
                )
            )
            segment.metadata_json = {
                **segment.metadata_json,
                "segment_audio_duration_seconds": segment_audio.duration_seconds,
            }
        if self.settings.speaker_refine_enabled:
            self._write_diarization_state_asset(
                session,
                job_id=task.job_id,
                kind=AssetKind.DIARIZATION_PREVIEW,
                relative_name="artifacts/diarization/preview.json",
                origin="initial",
            )
            ensure_task(session, run, PipelineStage.SPEAKER_REFINE)
        else:
            self._write_diarization_state_asset(
                session,
                job_id=task.job_id,
                kind=AssetKind.DIARIZATION_PREVIEW,
                relative_name="artifacts/diarization/preview.json",
                origin="initial",
            )
            ensure_task(session, run, PipelineStage.SEGMENT_OPTIMIZE)

    def _handle_diarize(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        job = session.get(Job, task.job_id)
        source_audio = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == task.job_id, MediaAsset.kind == AssetKind.SOURCE_AUDIO.value)
        )
        assert run is not None
        assert job is not None
        assert source_audio is not None

        total_duration = float(source_audio.metadata_json.get("duration_seconds", 0.0))
        if self.settings.diarization_provider != "pyannote":
            raise RuntimeError(
                f"Independent DIARIZE stage does not support provider `{self.settings.diarization_provider}`. "
                "Use `VOXDUBBING_DIARIZATION_PROVIDER=pyannote` or pair a provider-native speech stack such as "
                "`VOXDUBBING_DIARIZATION_PROVIDER=fish_audio` with `VOXDUBBING_ASR_PROVIDER=fish_audio`."
            )
        diarization_result = self.diarizer.diarize(self.storage.uri_to_path(source_audio.uri))
        rttm_uri = self.storage.write_text_artifact(task.job_id, "artifacts/diarization/output.rttm", diarization_result.rttm_text)
        session.add(
            MediaAsset(
                asset_id=str(uuid4()),
                job_id=task.job_id,
                kind=AssetKind.DIARIZATION_RTTM.value,
                uri=rttm_uri,
                metadata_json={"model_name": diarization_result.model_name},
            )
        )

        speaker_ids: dict[str, str] = {}
        built_segments = self.segment_builder.build_segments(
            diarization_result.turns,
            source_duration_seconds=total_duration,
        )

        for index, built_segment in enumerate(built_segments):
            speaker_id = self._get_or_create_speaker(
                session,
                job_id=job.job_id,
                speaker_cache=speaker_ids,
                speaker_label=built_segment.speaker_label,
                mode="pyannote",
            )

            segment = Segment(
                segment_id=str(uuid4()),
                job_id=job.job_id,
                speaker_id=speaker_id,
                start_seconds=built_segment.start_seconds,
                end_seconds=built_segment.end_seconds,
                overlap=built_segment.overlap,
                status=ProcessingStatus.PENDING.value,
                metadata_json={
                    "segment_index": index,
                    "speaker_label": built_segment.speaker_label,
                    **built_segment.metadata,
                },
            )
            session.add(segment)
            session.flush()
            segment_audio = self._create_segment_audio_asset(
                session,
                job_id=task.job_id,
                source_audio_uri=source_audio.uri,
                segment_id=segment.segment_id,
                start_seconds=segment.start_seconds,
                end_seconds=segment.end_seconds,
            )
            segment.metadata_json = {
                **segment.metadata_json,
                "segment_audio_duration_seconds": segment_audio.duration_seconds,
            }

        if self.settings.speaker_refine_enabled:
            self._write_diarization_state_asset(
                session,
                job_id=task.job_id,
                kind=AssetKind.DIARIZATION_PREVIEW,
                relative_name="artifacts/diarization/preview.json",
                origin="initial",
            )
            ensure_task(session, run, PipelineStage.SPEAKER_REFINE)
        else:
            self._write_diarization_state_asset(
                session,
                job_id=task.job_id,
                kind=AssetKind.DIARIZATION_PREVIEW,
                relative_name="artifacts/diarization/preview.json",
                origin="initial",
            )
            ensure_task(session, run, PipelineStage.SEGMENT_OPTIMIZE)

    def _handle_speaker_refine(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        job = session.get(Job, task.job_id)
        assert run is not None
        assert job is not None

        segments = session.scalars(
            select(Segment).where(Segment.job_id == task.job_id).order_by(Segment.start_seconds.asc())
        ).all()
        speakers = session.scalars(select(Speaker).where(Speaker.job_id == task.job_id)).all()
        speaker_by_id = {speaker.speaker_id: speaker for speaker in speakers}

        candidates: list[SpeakerRefineCandidate] = []
        for segment in segments:
            if segment.speaker_id is None:
                continue
            asset = self._find_segment_audio_asset(session, task.job_id, segment.segment_id)
            if asset is None:
                continue
            speaker = speaker_by_id.get(segment.speaker_id)
            label = speaker.label if speaker is not None else segment.metadata_json.get("speaker_label")
            candidates.append(
                SpeakerRefineCandidate(
                    segment_id=segment.segment_id,
                    speaker_label=label,
                    audio_path=self.storage.uri_to_path(asset.uri),
                    duration_seconds=float(asset.metadata_json.get("duration_seconds") or 0.0),
                )
            )

        review_payload = self._load_diarization_review_payload(session, task.job_id)
        refinement = self.speaker_refiner.refine_segments(
            candidates,
            target_speaker_count=self._review_expected_speaker_count(review_payload),
        )
        speaker_cache = {speaker.label: speaker.speaker_id for speaker in speakers if speaker.label}
        for segment in segments:
            refined_label = refinement.speaker_labels_by_segment.get(segment.segment_id)
            if refined_label:
                speaker_id = self._get_or_create_speaker(
                    session,
                    job_id=task.job_id,
                    speaker_cache=speaker_cache,
                    speaker_label=refined_label,
                    mode="refined",
                )
                segment.speaker_id = speaker_id
                segment.metadata_json = {
                    **segment.metadata_json,
                    "speaker_label": refined_label,
                    "speaker_refinement": refinement.metadata_by_segment.get(segment.segment_id, {}),
                }
            elif segment.segment_id in refinement.metadata_by_segment:
                segment.metadata_json = {
                    **segment.metadata_json,
                    "speaker_refinement": refinement.metadata_by_segment[segment.segment_id],
                }

        segments, requires_asr_refresh = self._apply_diarization_review_hints(
            session,
            job_id=task.job_id,
            segments=segments,
            review_payload=review_payload,
        )
        self._write_diarization_state_asset(
            session,
            job_id=task.job_id,
            kind=AssetKind.DIARIZATION_REFINED,
            relative_name="artifacts/diarization/refined.json",
            origin="refined",
            review_payload=review_payload,
        )

        ensure_task(
            session,
            run,
            PipelineStage.SEGMENT_OPTIMIZE,
            payload={"requires_asr_refresh": requires_asr_refresh},
        )

    def _handle_segment_optimize(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        job = session.get(Job, task.job_id)
        source_audio = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == task.job_id, MediaAsset.kind == AssetKind.SOURCE_AUDIO.value)
        )
        assert run is not None
        assert job is not None
        assert source_audio is not None

        segments = session.scalars(
            select(Segment).where(Segment.job_id == task.job_id).order_by(Segment.start_seconds.asc())
        ).all()
        speakers = session.scalars(select(Speaker).where(Speaker.job_id == task.job_id)).all()
        speaker_lookup = {speaker.speaker_id: speaker for speaker in speakers}
        speech_result = self._load_full_audio_assemblyai_result(session, task.job_id)

        current_segments = [
            SegmentationInputSegment(
                speaker_id=segment.speaker_id,
                speaker_label=(
                    speaker_lookup[segment.speaker_id].label
                    if segment.speaker_id and segment.speaker_id in speaker_lookup
                    else segment.metadata_json.get("speaker_label")
                ),
                start_seconds=segment.start_seconds,
                end_seconds=segment.end_seconds,
                overlap=segment.overlap,
                metadata=dict(segment.metadata_json or {}),
            )
            for segment in segments
        ]
        optimization = self.segment_optimizer.optimize(
            current_segments=current_segments,
            speech_result=speech_result,
            source_duration_seconds=float(source_audio.metadata_json.get("duration_seconds") or 0.0),
        )
        rebuilt_segments = self._replace_segments_with_optimized_segments(
            session,
            job_id=task.job_id,
            source_audio_uri=source_audio.uri,
            optimized_segments=optimization.segments,
        )
        self._create_asset(
            session,
            job_id=task.job_id,
            kind=AssetKind.SEGMENTATION_METADATA,
            relative_name="artifacts/segmentation/optimized_segments.json",
            content=json.dumps(
                {
                    "report": optimization.report,
                    "segments": [
                        {
                            "segment_id": segment.segment_id,
                            "speaker_id": segment.speaker_id,
                            "speaker_label": segment.metadata_json.get("speaker_label"),
                            "start_seconds": segment.start_seconds,
                            "end_seconds": segment.end_seconds,
                            "duration_seconds": round(segment.end_seconds - segment.start_seconds, 3),
                            "metadata": segment.metadata_json,
                        }
                        for segment in rebuilt_segments
                    ],
                },
                indent=2,
                ensure_ascii=False,
            ),
        )

        if self._should_reconcile_speaker_views(session, task.job_id):
            ensure_task(session, run, PipelineStage.CANONICAL_RECONCILE)
        else:
            for segment in rebuilt_segments:
                ensure_task(session, run, PipelineStage.ASR, segment_id=segment.segment_id)

    def _handle_canonical_reconcile(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        assert run is not None
        speech_result = self._load_full_audio_assemblyai_result(session, task.job_id)
        segments = session.scalars(
            select(Segment).where(Segment.job_id == task.job_id).order_by(Segment.start_seconds.asc())
        ).all()
        speakers = session.scalars(select(Speaker).where(Speaker.job_id == task.job_id).order_by(Speaker.label.asc())).all()
        if speech_result is None or not segments or not speakers:
            for segment in segments:
                ensure_task(session, run, PipelineStage.ASR, segment_id=segment.segment_id)
            return

        reconciliation = reconcile_speaker_views(
            speakers=speakers,
            segments=segments,
            speech_result=speech_result,
        )
        for speaker in speakers:
            diagnostics = reconciliation.speaker_diagnostics_by_id.get(speaker.speaker_id)
            if not diagnostics:
                continue
            source_labels = dict(speaker.metadata_json.get("source_labels") or {})
            if diagnostics.get("assemblyai_label"):
                source_labels["assemblyai"] = diagnostics["assemblyai_label"]
            speaker.metadata_json = {
                **speaker.metadata_json,
                "source_labels": source_labels,
                "speaker_reconciliation": diagnostics,
            }
        for segment in segments:
            diagnostics = reconciliation.segment_diagnostics_by_id.get(segment.segment_id)
            if not diagnostics:
                continue
            segment.metadata_json = {
                **segment.metadata_json,
                "speaker_reconciliation": diagnostics,
            }

        uri = self.storage.write_text_artifact(
            task.job_id,
            "artifacts/reconciliation/speaker_reconciliation.json",
            json.dumps(
                {
                    "provider_pair": ["pyannote", "assemblyai"],
                    "summary": reconciliation.summary,
                    "pyannote_to_assembly_label": reconciliation.pyannote_to_assembly_label,
                    "assembly_to_pyannote_label": reconciliation.assembly_to_pyannote_label,
                    "speaker_diagnostics_by_id": reconciliation.speaker_diagnostics_by_id,
                    "segment_diagnostics_by_id": reconciliation.segment_diagnostics_by_id,
                },
                indent=2,
            ),
        )
        session.add(
            MediaAsset(
                asset_id=str(uuid4()),
                job_id=task.job_id,
                kind=AssetKind.RECONCILIATION_METADATA.value,
                uri=uri,
                metadata_json={
                    "provider_pair": ["pyannote", "assemblyai"],
                    **reconciliation.summary,
                },
            )
        )
        for segment in segments:
            ensure_task(session, run, PipelineStage.ASR, segment_id=segment.segment_id)

    def _handle_asr(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        segment = session.get(Segment, task.segment_id)
        source_audio = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == task.job_id, MediaAsset.kind == AssetKind.SOURCE_AUDIO.value)
        )
        job = session.get(Job, task.job_id)
        assert run is not None
        assert segment is not None
        assert source_audio is not None
        assert job is not None
        segment.status = ProcessingStatus.PROCESSING.value
        existing_segment_audio = self._find_segment_audio_asset(session, task.job_id, segment.segment_id)
        if existing_segment_audio is None:
            segment_audio = self._create_segment_audio_asset(
                session,
                job_id=task.job_id,
                source_audio_uri=source_audio.uri,
                segment_id=segment.segment_id,
                start_seconds=segment.start_seconds,
                end_seconds=segment.end_seconds,
            )
        else:
            segment_audio = SimpleNamespace(
                uri=existing_segment_audio.uri,
                path=self.storage.uri_to_path(existing_segment_audio.uri),
                duration_seconds=float(existing_segment_audio.metadata_json.get("duration_seconds") or 0.0),
            )
        if self.settings.asr_provider in {"assemblyai", "fish_audio"}:
            speech_result = self._load_full_audio_assemblyai_result(session, task.job_id)
            if speech_result is None:
                raise RuntimeError(
                    f"{self.settings.asr_provider} ASR is configured, but no full-audio speech metadata artifact was found."
                )
            asr_result = project_speech_result_to_segment_asr(
                speech_result,
                segment_start_seconds=segment.start_seconds,
                segment_end_seconds=segment.end_seconds,
            )
        else:
            assert self.transcriber is not None
            asr_result = self.transcriber.transcribe(
                segment_audio.path,
                language=self._normalize_requested_source_language(job.source_language),
            )
        detected_source_language = self._normalize_requested_source_language(asr_result.language)
        if self._normalize_requested_source_language(job.source_language) is None and detected_source_language:
            job.source_language = detected_source_language
        session.merge(
            SegmentASR(
                segment_id=segment.segment_id,
                source_text=asr_result.source_text,
                confidence=asr_result.confidence,
                words_json=asr_result.words,
                model_name=asr_result.model_name,
            )
        )
        ensure_task(session, run, PipelineStage.EXPRESSION_ANALYZE, segment_id=segment.segment_id)

    def _handle_expression_analyze(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        segment = session.get(Segment, task.segment_id)
        assert run is not None
        assert segment is not None
        assert segment.asr_result is not None
        segment_audio_asset = self._find_segment_audio_asset(session, task.job_id, segment.segment_id)
        if segment_audio_asset is None:
            raise RuntimeError(f"Missing segment audio asset for segment {segment.segment_id}")
        expression = self.expression_analyzer.analyze(
            self.storage.uri_to_path(segment_audio_asset.uri),
            words=segment.asr_result.words_json,
            transcript_text=segment.asr_result.source_text,
            sentiment_hint=segment.metadata_json.get("sentiment"),
        )
        session.merge(
            SegmentExpression(
                segment_id=segment.segment_id,
                features_json=expression.features,
                model_name=expression.model_name,
            )
        )
        self._maybe_enqueue_transcript_correction_after_expression_phase(
            session,
            run,
            task.job_id,
            current_task_id=task.task_id,
        )

    def _handle_transcript_correct(self, session: Session, task: Task) -> None:
        if task.segment_id is None or task.payload_json.get("scope") == "full_conversation":
            self._handle_full_conversation_transcript_correct(session, task)
            return
        run = session.get(PipelineRun, task.run_id)
        segment = session.get(Segment, task.segment_id)
        job = session.get(Job, task.job_id)
        assert run is not None
        assert segment is not None
        assert job is not None
        assert segment.asr_result is not None
        source_language = self._effective_source_language_for_review(session, job)
        correction = self.transcript_corrector.correct(
            source_text=segment.asr_result.source_text,
            source_language=source_language,
            segment_duration_seconds=max(segment.end_seconds - segment.start_seconds, 0.05),
            speaker_label=segment.metadata_json.get("speaker_label"),
        )
        session.merge(
            SegmentTranscriptCorrection(
                segment_id=segment.segment_id,
                corrected_text=correction.corrected_text,
                notes_json=correction.notes,
                model_name=correction.model_name,
            )
        )
        if task.payload_json.get("workbench_preview"):
            ensure_task(
                session,
                run,
                PipelineStage.TRANSLATE,
                segment_id=segment.segment_id,
                payload={"workbench_preview": True},
            )
            return
        self._maybe_enqueue_translation_after_correction_phase(
            session,
            run,
            task.job_id,
            current_task_id=task.task_id,
        )

    def _handle_translate(self, session: Session, task: Task) -> None:
        if task.segment_id is None or task.payload_json.get("scope") == "full_conversation":
            self._handle_full_conversation_translate(session, task)
            return
        run = session.get(PipelineRun, task.run_id)
        segment = session.get(Segment, task.segment_id)
        job = session.get(Job, task.job_id)
        assert run is not None
        assert segment is not None
        assert job is not None
        assert segment.asr_result is not None
        source_language = self._effective_source_language_for_review(session, job)
        source_text = (
            segment.transcript_correction_result.corrected_text
            if segment.transcript_correction_result
            else segment.asr_result.source_text
        )
        canonical_job = load_job_with_pipeline_context(session, task.job_id)
        translation_context = None
        if canonical_job is not None:
            translation_context = build_translation_context_package(
                enrich_canonical_job_understanding(build_canonical_job_understanding(canonical_job)),
                segment_id=segment.segment_id,
            )
        translation_result = self.translator.translate(
            source_text=source_text,
            source_language=source_language,
            target_language=job.target_language,
            segment_duration_seconds=max(segment.end_seconds - segment.start_seconds, 0.05),
            source_words=segment.asr_result.words_json if segment.asr_result else [],
            expression_features=segment.expression_result.features_json if segment.expression_result else {},
            context_package=translation_context,
        )
        session.merge(
            SegmentTranslation(
                segment_id=segment.segment_id,
                translated_text=translation_result.translated_text,
                notes_json=translation_result.notes,
                model_name=translation_result.model_name,
            )
        )
        if task.payload_json.get("workbench_preview"):
            ensure_task(
                session,
                run,
                PipelineStage.TTS,
                segment_id=segment.segment_id,
                payload={"workbench_preview": True},
            )
            return
        translated_count = session.scalar(
            select(func.count(SegmentTranslation.segment_id)).join(Segment).where(Segment.job_id == task.job_id)
        )
        segment_count = session.scalar(select(func.count(Segment.segment_id)).where(Segment.job_id == task.job_id))
        if segment_count and translated_count == segment_count:
            ensure_task(session, run, PipelineStage.VOICE_ONBOARD)
            return
        self._maybe_enqueue_voice_onboard_after_translation_phase(
            session,
            run,
            task.job_id,
            current_task_id=task.task_id,
        )

    def _handle_full_conversation_transcript_correct(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        job = session.get(Job, task.job_id)
        assert run is not None
        assert job is not None
        source_language = self._effective_source_language_for_review(session, job)
        canonical_job = load_job_with_pipeline_context(session, task.job_id)
        if canonical_job is None:
            raise RuntimeError("Unable to build canonical context for full-conversation transcript correction.")
        enriched = enrich_canonical_job_understanding(build_canonical_job_understanding(canonical_job))
        segment_entries = self._build_conversation_segment_entries(enriched, prefer_corrected_text=False)
        context_package = build_translation_conversation_context_package(enriched)
        correction_result = self._correct_full_conversation(
            source_language=source_language,
            segment_entries=segment_entries,
            context_package=context_package,
        )
        for item in correction_result["segments"]:
            session.merge(
                SegmentTranscriptCorrection(
                    segment_id=str(item["segment_id"]),
                    corrected_text=str(item["corrected_text"]),
                    notes_json=dict(item.get("notes") or {}),
                    model_name=str(correction_result["model_name"]),
                )
            )
        self._create_asset(
            session,
            job_id=task.job_id,
            kind=AssetKind.TRANSCRIPT_CORRECTION_METADATA,
            relative_name="artifacts/transcript_correction/full_conversation_correction.json",
            content=json.dumps(
                {
                    "mode": "full-conversation-correction",
                    "source_language": source_language,
                    "conversation_text": self._render_plain_conversation_text(correction_result["segments"], text_key="corrected_text"),
                    "tagged_conversation_text": self._render_tagged_conversation_text(correction_result["segments"], text_key="corrected_text"),
                    "segments": correction_result["segments"],
                    "context": context_package,
                    "provider_notes": correction_result["notes"],
                    "model_name": correction_result["model_name"],
                },
                indent=2,
                ensure_ascii=False,
            ),
        )
        self._maybe_enqueue_translation_after_correction_phase(
            session,
            run,
            task.job_id,
            current_task_id=task.task_id,
        )

    def _handle_full_conversation_translate(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        job = session.get(Job, task.job_id)
        assert run is not None
        assert job is not None
        source_language = self._effective_source_language_for_review(session, job)
        canonical_job = load_job_with_pipeline_context(session, task.job_id)
        if canonical_job is None:
            raise RuntimeError("Unable to build canonical context for full-conversation translation.")
        enriched = enrich_canonical_job_understanding(build_canonical_job_understanding(canonical_job))
        segment_entries = self._build_conversation_segment_entries(enriched, prefer_corrected_text=True)
        context_package = build_translation_conversation_context_package(enriched)
        translation_result = self._translate_full_conversation(
            source_language=source_language,
            target_language=job.target_language,
            segment_entries=segment_entries,
            context_package=context_package,
        )
        for item in translation_result["segments"]:
            session.merge(
                SegmentTranslation(
                    segment_id=str(item["segment_id"]),
                    translated_text=str(item["translated_text"]),
                    notes_json=dict(item.get("notes") or {}),
                    model_name=str(translation_result["model_name"]),
                )
            )
        self._create_asset(
            session,
            job_id=task.job_id,
            kind=AssetKind.TRANSLATION_METADATA,
            relative_name="artifacts/translation/full_conversation_translation.json",
            content=json.dumps(
                {
                    "mode": "full-conversation-translation",
                    "source_language": source_language,
                    "target_language": job.target_language,
                    "conversation_text": self._render_plain_conversation_text(translation_result["segments"], text_key="translated_text"),
                    "tagged_conversation_text": self._render_tagged_conversation_text(translation_result["segments"], text_key="translated_text"),
                    "segments": translation_result["segments"],
                    "context": context_package,
                    "provider_notes": translation_result["notes"],
                    "model_name": translation_result["model_name"],
                },
                indent=2,
                ensure_ascii=False,
            ),
        )
        self._maybe_enqueue_voice_onboard_after_translation_phase(
            session,
            run,
            task.job_id,
            current_task_id=task.task_id,
        )

    def _handle_voice_onboard(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        job = session.get(Job, task.job_id)
        speakers = session.scalars(select(Speaker).where(Speaker.job_id == task.job_id).order_by(Speaker.label.asc())).all()
        segments = session.scalars(select(Segment).where(Segment.job_id == task.job_id).order_by(Segment.start_seconds.asc())).all()
        assert run is not None
        assert job is not None

        canonical_job = load_job_with_pipeline_context(session, task.job_id)
        if canonical_job is not None:
            enriched = enrich_canonical_job_understanding(build_canonical_job_understanding(canonical_job))
            fish_model_catalog = None
            if resolve_tts_engine_name(self.settings) == "fish_audio" and not self.settings.fish_audio_reference_ids:
                try:
                    fish_model_catalog = FishAudioModelCatalogClient(self.settings).list_models(
                        target_language=job.target_language,
                    )
                except Exception as exc:
                    fish_model_catalog = None
                    task.payload_json = {
                        **dict(task.payload_json or {}),
                        "fish_audio_catalog_warning": str(exc),
                    }
                    LOGGER.warning("Fish Audio model catalog unavailable for job %s: %s", task.job_id, exc)
            planned_assignments = assign_speaker_voice_profiles(
                enriched,
                settings=self.settings,
                existing_profiles={
                    speaker.speaker_id: dict(speaker.metadata_json.get("voice_profile") or {})
                    for speaker in speakers
                },
                fish_model_catalog=fish_model_catalog,
            )
            for speaker in speakers:
                assignment = planned_assignments.get(speaker.speaker_id)
                if assignment is None:
                    continue
                speaker.metadata_json = {
                    **speaker.metadata_json,
                    "voice_profile": assignment.speaker_profile,
                    "recommended_voice_profile": assignment.speaker_profile,
                    "voice_assignment": assignment.assignment_notes,
                }

        for speaker in speakers:
            speaker_segments = [segment for segment in segments if segment.speaker_id == speaker.speaker_id]
            existing_profile = dict(speaker.metadata_json.get("voice_profile") or {})
            reference_artifact = self._build_speaker_reference_audio(
                session,
                job_id=task.job_id,
                speaker=speaker,
                segments=speaker_segments,
            )
            preview_text = self._speaker_preview_text(speaker_segments, job.target_language)
            onboarding = self.voice_onboarder.onboard_speaker(
                speaker_id=speaker.speaker_id,
                speaker_label=speaker.label,
                reference_audio_path=(
                    self.storage.uri_to_path(reference_artifact.uri)
                    if reference_artifact is not None
                    else None
                ),
                reference_duration_seconds=(
                    float(reference_artifact.metadata_json["duration_seconds"]) if reference_artifact else 0.0
                ),
                preview_text=preview_text,
                existing_profile=existing_profile,
            )
            speaker.metadata_json = {
                **speaker.metadata_json,
                "voice_profile": {
                    **existing_profile,
                    "voice_id": onboarding.voice_id,
                    "voice_origin": onboarding.provider,
                    "onboarding_status": onboarding.status,
                    "reference_audio_uri": (reference_artifact.uri if reference_artifact else None),
                    **onboarding.metadata,
                },
                "recommended_voice_profile": {
                    **dict(speaker.metadata_json.get("recommended_voice_profile") or {}),
                    "voice_id": onboarding.voice_id,
                    "voice_origin": onboarding.provider,
                    "onboarding_status": onboarding.status,
                    "reference_audio_uri": (reference_artifact.uri if reference_artifact else None),
                    **onboarding.metadata,
                },
            }

        if self._is_studio_job(job):
            return

        if self.settings.tts_synthesis_mode == "dialogue":
            session.flush()
            canonical_job = load_job_with_pipeline_context(session, task.job_id)
            if canonical_job is None:
                raise RuntimeError("Unable to build canonical context for dialogue TTS mode.")
            enriched = enrich_canonical_job_understanding(build_canonical_job_understanding(canonical_job))
            dialogue_batches = build_dialogue_tts_batches(enriched, settings=self.settings)
            if not dialogue_batches:
                for segment in segments:
                    ensure_task(session, run, PipelineStage.TTS, segment_id=segment.segment_id)
                return
            covered_segment_ids = {
                segment_id
                for batch in dialogue_batches
                for segment_id in batch.segment_ids
            }
            for segment in segments:
                if segment.segment_id in covered_segment_ids:
                    continue
                translated_text = (
                    segment.translation_result.translated_text
                    if segment.translation_result is not None
                    else ""
                ).strip()
                if translated_text:
                    ensure_task(session, run, PipelineStage.TTS, segment_id=segment.segment_id)
                    continue
                segment.status = ProcessingStatus.DONE.value
                segment.metadata_json = {
                    **segment.metadata_json,
                    "tts_skipped": {
                        "reason": "empty_translated_text",
                        "mode": "dialogue",
                    },
                }
            for batch in dialogue_batches:
                for segment in segments:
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
            return

        for segment in segments:
            ensure_task(session, run, PipelineStage.TTS, segment_id=segment.segment_id)

    def _maybe_enqueue_translation_after_correction_phase(
        self,
        session: Session,
        run: PipelineRun,
        job_id: str,
        current_task_id: str | None = None,
    ) -> None:
        job = session.get(Job, job_id)
        if self._is_studio_job(job):
            return
        correction_tasks = session.scalars(
            select(Task).where(Task.job_id == job_id, Task.stage == PipelineStage.TRANSCRIPT_CORRECT.value)
        ).all()
        if not correction_tasks:
            return
        if any(
            task.status == ProcessingStatus.PENDING.value
            or (task.status == ProcessingStatus.PROCESSING.value and task.task_id != current_task_id)
            for task in correction_tasks
        ):
            return
        ensure_task(
            session,
            run,
            PipelineStage.TRANSLATE,
            payload={"scope": "full_conversation"},
        )

    def _maybe_enqueue_transcript_correction_after_expression_phase(
        self,
        session: Session,
        run: PipelineRun,
        job_id: str,
        current_task_id: str | None = None,
    ) -> None:
        expression_tasks = session.scalars(
            select(Task).where(Task.job_id == job_id, Task.stage == PipelineStage.EXPRESSION_ANALYZE.value)
        ).all()
        if not expression_tasks:
            return
        if any(
            task.status == ProcessingStatus.PENDING.value
            or (task.status == ProcessingStatus.PROCESSING.value and task.task_id != current_task_id)
            for task in expression_tasks
        ):
            return
        ensure_task(
            session,
            run,
            PipelineStage.TRANSCRIPT_CORRECT,
            payload={"scope": "full_conversation"},
        )

    def _maybe_enqueue_voice_onboard_after_translation_phase(
        self,
        session: Session,
        run: PipelineRun,
        job_id: str,
        current_task_id: str | None = None,
    ) -> None:
        job = session.get(Job, job_id)
        if self._is_studio_job(job):
            return
        translation_tasks = session.scalars(
            select(Task).where(Task.job_id == job_id, Task.stage == PipelineStage.TRANSLATE.value)
        ).all()
        if not translation_tasks:
            return
        if any(
            task.status == ProcessingStatus.PENDING.value
            or (task.status == ProcessingStatus.PROCESSING.value and task.task_id != current_task_id)
            for task in translation_tasks
        ):
            return
        session.flush()
        translated_segment_ids = set(
            session.scalars(
                select(SegmentTranslation.segment_id)
                .join(Segment)
                .where(Segment.job_id == job_id)
            ).all()
        )
        for segment in session.scalars(select(Segment).where(Segment.job_id == job_id)).all():
            if segment.segment_id not in translated_segment_ids:
                source_text = (
                    segment.transcript_correction_result.corrected_text
                    if segment.transcript_correction_result
                    else (segment.asr_result.source_text if segment.asr_result else "")
                )
                session.merge(
                    SegmentTranslation(
                        segment_id=segment.segment_id,
                        translated_text=source_text,
                        notes_json={
                            "provider": "fallback",
                            "fallback_reason": "translation_task_failed",
                            "preserved_source_text": True,
                        },
                        model_name="translation-fallback",
                    )
                )
        ensure_task(session, run, PipelineStage.VOICE_ONBOARD)

    def _handle_tts(self, session: Session, task: Task) -> None:
        if task.payload_json.get("tts_mode") == "dialogue":
            self._handle_dialogue_tts(session, task)
            return
        run = session.get(PipelineRun, task.run_id)
        segment = session.get(Segment, task.segment_id)
        job = session.get(Job, task.job_id)
        assert run is not None
        assert segment is not None
        assert job is not None
        duration_seconds = max(segment.end_seconds - segment.start_seconds, 0.05)
        translated_text = segment.translation_result.translated_text if segment.translation_result else ""
        canonical_job = load_job_with_pipeline_context(session, task.job_id)
        tts_context = None
        if canonical_job is not None:
            tts_context = build_tts_context_package(
                enrich_canonical_job_understanding(build_canonical_job_understanding(canonical_job)),
                segment_id=segment.segment_id,
            )
        expression_features = self._resolve_segment_expression_features(segment)
        tts_result = self.tts_provider.synthesize(
            text=translated_text,
            target_language=job.target_language,
            expression_features=expression_features,
            speaker_profile=(segment.speaker.metadata_json.get("voice_profile") if segment.speaker else None),
            segment_duration_seconds=duration_seconds,
            context_package=tts_context,
        )
        tts_plan = dict(tts_result.metadata.get("tts_plan") or {})
        if segment.speaker is not None and tts_plan:
            existing_voice_profile = dict(segment.speaker.metadata_json.get("voice_profile") or {})
            segment.speaker.metadata_json = {
                **segment.speaker.metadata_json,
                "voice_profile": merge_speaker_profile_with_tts_plan(existing_voice_profile, tts_plan),
            }
        if tts_plan:
            segment.metadata_json = {
                **segment.metadata_json,
                "tts_plan": tts_plan,
            }
        uri, asset_id = self._create_binary_asset(
            session,
            job_id=task.job_id,
            kind=AssetKind.TTS_AUDIO,
            relative_name=f"artifacts/tts/{segment.segment_id}.{tts_result.file_extension}",
            content=tts_result.audio_bytes,
            metadata={
                "mode": "tts",
                "provider": tts_result.metadata.get("provider"),
                "duration_seconds": duration_seconds,
                **tts_result.metadata,
            },
        )
        session.merge(
            SegmentTTS(
                segment_id=segment.segment_id,
                audio_asset_id=asset_id,
                voice_profile=tts_result.voice_profile,
                duration_seconds=duration_seconds,
            )
        )
        ensure_task(
            session,
            run,
            PipelineStage.ALIGN,
            segment_id=segment.segment_id,
            payload={"workbench_preview": True} if task.payload_json.get("workbench_preview") else None,
        )

    def _handle_dialogue_tts(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        job = session.get(Job, task.job_id)
        assert run is not None
        assert job is not None
        canonical_job = load_job_with_pipeline_context(session, task.job_id)
        if canonical_job is None:
            raise RuntimeError("Missing canonical context for dialogue TTS.")
        enriched = enrich_canonical_job_understanding(build_canonical_job_understanding(canonical_job))
        dialogue_batches = build_dialogue_tts_batches(enriched, settings=self.settings)
        batch = next((item for item in dialogue_batches if item.window_id == task.payload_json.get("window_id")), None)
        if batch is None:
            raise RuntimeError(f"Dialogue TTS batch `{task.payload_json.get('window_id')}` not found.")

        tts_result = self.tts_provider.synthesize_dialogue(
            text=batch.text,
            target_language=job.target_language,
            speaker_reference_ids=batch.speaker_reference_ids,
            speaker_map=batch.speaker_map,
            duration_seconds=max(batch.end_seconds - batch.start_seconds, 0.05),
            metadata={
                "window_id": batch.window_id,
                "segment_ids": batch.segment_ids,
                "speaker_ids": [speaker["speaker_id"] for speaker in batch.speaker_map],
            },
        )
        self._create_binary_asset(
            session,
            job_id=task.job_id,
            kind=AssetKind.DIALOGUE_TTS_AUDIO,
            relative_name=f"artifacts/tts/dialogue/{batch.window_id}.{tts_result.file_extension}",
            content=tts_result.audio_bytes,
            metadata={
                "mode": "dialogue-tts",
                "provider": tts_result.metadata.get("provider"),
                "window_id": batch.window_id,
                "segment_ids": batch.segment_ids,
                "target_start_seconds": batch.start_seconds,
                "target_end_seconds": batch.end_seconds,
                **tts_result.metadata,
            },
        )
        ensure_task(
            session,
            run,
            PipelineStage.ALIGN,
            segment_id=batch.anchor_segment_id,
            payload=dict(task.payload_json),
        )

    def _handle_align(self, session: Session, task: Task) -> None:
        if task.payload_json.get("tts_mode") == "dialogue":
            self._handle_dialogue_align(session, task)
            return
        run = session.get(PipelineRun, task.run_id)
        segment = session.get(Segment, task.segment_id)
        assert run is not None
        assert segment is not None
        raw_tts_uri = self._tts_uri_for_segment(session, task.job_id, segment)
        if raw_tts_uri is None:
            raise RuntimeError(f"Missing TTS audio for segment {segment.segment_id}")
        target_duration = max(segment.end_seconds - segment.start_seconds, 0.05)
        artifact, metadata = self.media_composer.align_segment_audio(
            job_id=task.job_id,
            segment_id=segment.segment_id,
            input_audio_uri=raw_tts_uri,
            target_duration_seconds=target_duration,
            leading_pause_ms=int((segment.expression_result.features_json.get("pause_leading_ms") if segment.expression_result else 0) or 0),
            trailing_pause_ms=int((segment.expression_result.features_json.get("pause_trailing_ms") if segment.expression_result else 0) or 0),
            translated_text=segment.translation_result.translated_text if segment.translation_result else "",
            source_words=segment.asr_result.words_json if segment.asr_result else [],
        )
        session.add(
            MediaAsset(
                asset_id=str(uuid4()),
                job_id=task.job_id,
                kind=AssetKind.ALIGNED_AUDIO.value,
                uri=artifact.uri,
                metadata_json={"segment_id": segment.segment_id, **metadata},
            )
        )
        session.merge(
            SegmentAlignment(
                segment_id=segment.segment_id,
                target_start_seconds=segment.start_seconds,
                target_end_seconds=segment.end_seconds,
                stretch_ratio=float(metadata["stretch_ratio"]),
                metadata_json={
                    **metadata,
                    "aligned_audio_uri": artifact.uri,
                },
            )
        )
        segment.status = ProcessingStatus.DONE.value

        if task.payload_json.get("workbench_preview"):
            return

        aligned_count = session.scalar(
            select(func.count(SegmentAlignment.segment_id)).join(Segment).where(Segment.job_id == task.job_id)
        )
        segment_count = session.scalar(select(func.count(Segment.segment_id)).where(Segment.job_id == task.job_id))
        if segment_count and aligned_count == segment_count:
            ensure_task(session, run, PipelineStage.MIX)

    def _handle_dialogue_align(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        segment = session.get(Segment, task.segment_id)
        assert run is not None
        assert segment is not None
        window_id = str(task.payload_json.get("window_id") or "")
        dialogue_tts_asset = next(
            iter(
                session.scalars(
                    select(MediaAsset).where(
                        MediaAsset.job_id == task.job_id,
                        MediaAsset.kind == AssetKind.DIALOGUE_TTS_AUDIO.value,
                    )
                ).all()
            ),
            None,
        )
        if dialogue_tts_asset is not None and str(dialogue_tts_asset.metadata_json.get("window_id") or "") != window_id:
            dialogue_tts_asset = next(
                (
                    asset
                    for asset in session.scalars(
                        select(MediaAsset).where(
                            MediaAsset.job_id == task.job_id,
                            MediaAsset.kind == AssetKind.DIALOGUE_TTS_AUDIO.value,
                        )
                    ).all()
                    if str(asset.metadata_json.get("window_id") or "") == window_id
                ),
                None,
            )
        if dialogue_tts_asset is None:
            raise RuntimeError(f"Missing dialogue TTS audio for window `{window_id}`.")
        target_start_seconds = float(task.payload_json.get("start_seconds") or segment.start_seconds)
        target_end_seconds = float(task.payload_json.get("end_seconds") or segment.end_seconds)
        artifact, metadata = self.media_composer.align_segment_audio(
            job_id=task.job_id,
            segment_id=segment.segment_id,
            input_audio_uri=dialogue_tts_asset.uri,
            target_duration_seconds=max(target_end_seconds - target_start_seconds, 0.05),
            translated_text="",
            source_words=[],
        )
        session.add(
            MediaAsset(
                asset_id=str(uuid4()),
                job_id=task.job_id,
                kind=AssetKind.DIALOGUE_ALIGNED_AUDIO.value,
                uri=artifact.uri,
                metadata_json={
                    "window_id": window_id,
                    "segment_ids": list(task.payload_json.get("segment_ids") or []),
                    "target_start_seconds": target_start_seconds,
                    "target_end_seconds": target_end_seconds,
                    **metadata,
                },
            )
        )
        covered_segment_ids = set(task.payload_json.get("segment_ids") or [])
        if covered_segment_ids:
            for covered_segment in session.scalars(
                select(Segment).where(Segment.job_id == task.job_id, Segment.segment_id.in_(covered_segment_ids))
            ).all():
                covered_segment.status = ProcessingStatus.DONE.value
        canonical_job = load_job_with_pipeline_context(session, task.job_id)
        if canonical_job is None:
            raise RuntimeError("Missing canonical context for dialogue alignment.")
        dialogue_batch_count = len(
            build_dialogue_tts_batches(
                enrich_canonical_job_understanding(build_canonical_job_understanding(canonical_job)),
                settings=self.settings,
            )
        )
        aligned_count = session.scalar(
            select(func.count(MediaAsset.asset_id)).where(
                MediaAsset.job_id == task.job_id,
                MediaAsset.kind == AssetKind.DIALOGUE_ALIGNED_AUDIO.value,
            )
        )
        if dialogue_batch_count and aligned_count == dialogue_batch_count:
            ensure_task(session, run, PipelineStage.MIX)

    def _handle_mix(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        input_asset = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == task.job_id, MediaAsset.kind == AssetKind.INPUT_VIDEO.value)
        )
        source_audio = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == task.job_id, MediaAsset.kind == AssetKind.SOURCE_AUDIO.value)
        )
        background_audio = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == task.job_id, MediaAsset.kind == AssetKind.BACKGROUND_AUDIO.value)
        )
        segments = session.scalars(select(Segment).where(Segment.job_id == task.job_id).order_by(Segment.start_seconds.asc())).all()
        job = session.get(Job, task.job_id)
        assert run is not None
        assert job is not None
        assert input_asset is not None
        assert source_audio is not None
        if self.settings.mix_background_extraction_enabled and background_audio is None:
            background_result = self.background_audio_provider.extract_background_audio(
                job_id=task.job_id,
                input_video_uri=input_asset.uri,
                source_audio_uri=source_audio.uri,
                speech_attenuation_db=self.settings.mix_background_speech_attenuation_db,
            )
            background_audio = MediaAsset(
                asset_id=str(uuid4()),
                job_id=task.job_id,
                kind=AssetKind.BACKGROUND_AUDIO.value,
                uri=background_result.uri,
                metadata_json=background_result.metadata,
            )
            session.add(background_audio)
            session.flush()
        tts_segments: list[tuple[str, float, float]] = []
        force_segment_mix = bool(
            (job.presentation_state.metadata_json if job.presentation_state else {}).get("force_segment_mix")
        )
        if self.settings.tts_synthesis_mode == "dialogue" and not force_segment_mix:
            preferred_dialogue_kind = AssetKind.DIALOGUE_ALIGNED_AUDIO.value
            dialogue_assets = session.scalars(
                select(MediaAsset)
                .where(
                    MediaAsset.job_id == task.job_id,
                    MediaAsset.kind == preferred_dialogue_kind,
                )
                .order_by(MediaAsset.created_at.asc())
            ).all()
            if not dialogue_assets:
                dialogue_assets = session.scalars(
                    select(MediaAsset)
                    .where(
                        MediaAsset.job_id == task.job_id,
                        MediaAsset.kind == AssetKind.DIALOGUE_TTS_AUDIO.value,
                    )
                    .order_by(MediaAsset.created_at.asc())
                ).all()
            for asset in dialogue_assets:
                tts_segments.append(
                    (
                        asset.uri,
                        float(asset.metadata_json.get("target_start_seconds") or 0.0),
                        float(asset.metadata_json.get("target_end_seconds") or 0.0),
                    )
                )
        else:
            for segment in segments:
                tts_uri = self._aligned_or_raw_tts_uri_for_segment(session, task.job_id, segment)
                if not tts_uri:
                    continue
                start_seconds = (
                    segment.alignment_result.target_start_seconds
                    if segment.alignment_result
                    else segment.start_seconds
                )
                end_seconds = (
                    segment.alignment_result.target_end_seconds
                    if segment.alignment_result
                    else segment.end_seconds
                )
                tts_segments.append((tts_uri, start_seconds, end_seconds))

        mix_inputs = build_overlap_aware_mix_inputs(
            tts_segments,
            overlap_gain_reduction=self.settings.mix_overlap_gain_reduction,
        )
        mix_background_uri = background_audio.uri if background_audio is not None else source_audio.uri
        mix_background_gain = self.settings.mix_background_gain
        mix_diagnostics: dict[str, Any] = {
            "mode": "static",
            "background_gain": round(mix_background_gain, 4),
        }
        if tts_segments:
            calibration = self.media_composer.calibrate_mix_levels(
                reference_source_audio_uri=source_audio.uri,
                background_audio_uri=mix_background_uri,
                segment_audio_inputs=mix_inputs,
                background_gain=self.settings.mix_background_gain,
                tts_gain=self.settings.mix_tts_gain,
            )
            mix_inputs = calibration.segment_audio_inputs
            mix_background_gain = calibration.background_gain
            mix_diagnostics = calibration.diagnostics

        artifact = self.media_composer.mix_segment_audio(
            job_id=task.job_id,
            source_audio_uri=mix_background_uri,
            segment_audio_inputs=mix_inputs,
            background_gain=mix_background_gain,
            tts_gain=self.settings.mix_tts_gain,
            ducking_enabled=self.settings.mix_ducking_enabled,
            ducking_threshold=self.settings.mix_ducking_threshold,
            ducking_ratio=self.settings.mix_ducking_ratio,
            ducking_attack_ms=self.settings.mix_ducking_attack_ms,
            ducking_release_ms=self.settings.mix_ducking_release_ms,
        )
        overlap_segment_count = sum(1 for item in mix_inputs if item.gain < 0.9999)
        session.add(
            MediaAsset(
                asset_id=str(uuid4()),
                job_id=task.job_id,
                kind=AssetKind.MIXED_AUDIO.value,
                uri=artifact.uri,
                metadata_json={
                    "mode": "ffmpeg-mix",
                    "segment_count": len(tts_segments),
                    "overlap_segment_count": overlap_segment_count,
                    "ducking_enabled": self.settings.mix_ducking_enabled,
                    "background_source": "background_audio" if background_audio is not None else "source_audio",
                    "mix_calibration": mix_diagnostics,
                    "background_gain": round(mix_background_gain, 4),
                },
            )
        )
        ensure_task(session, run, PipelineStage.RENDER)

    def _handle_render(self, session: Session, task: Task) -> None:
        run = session.get(PipelineRun, task.run_id)
        job = session.get(Job, task.job_id)
        input_asset = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == task.job_id, MediaAsset.kind == AssetKind.INPUT_VIDEO.value)
        )
        mixed_audio = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == task.job_id, MediaAsset.kind == AssetKind.MIXED_AUDIO.value)
        )
        assert run is not None
        assert job is not None
        assert input_asset is not None
        assert mixed_audio is not None
        artifact = self.media_composer.render_video_with_audio(
            job_id=task.job_id,
            input_video_uri=input_asset.uri,
            mixed_audio_uri=mixed_audio.uri,
        )
        preview_artifact = self.media_composer.render_preview_video_with_audio(
            job_id=task.job_id,
            input_video_uri=input_asset.uri,
            mixed_audio_uri=mixed_audio.uri,
        )
        session.add(
            MediaAsset(
                asset_id=str(uuid4()),
                job_id=task.job_id,
                kind=AssetKind.FINAL_VIDEO.value,
                uri=artifact.uri,
                metadata_json={"mode": "ffmpeg-render"},
            )
        )
        session.add(
            MediaAsset(
                asset_id=str(uuid4()),
                job_id=task.job_id,
                kind=AssetKind.PREVIEW_VIDEO.value,
                uri=preview_artifact.uri,
                metadata_json={
                    "mode": "ffmpeg-preview-render",
                    "watermarked": True,
                    "watermark_kind": "vox_dubbing_png",
                },
            )
        )
        canonical_job = load_job_with_pipeline_context(session, task.job_id)
        if canonical_job is not None:
            canonical = enrich_canonical_job_understanding(build_canonical_job_understanding(canonical_job))
            canonical_uri = self.storage.write_text_artifact(
                task.job_id,
                "artifacts/understanding/canonical_job_understanding.json",
                canonical.model_dump_json(indent=2),
            )
            session.add(
                MediaAsset(
                    asset_id=str(uuid4()),
                    job_id=task.job_id,
                    kind=AssetKind.CANONICAL_METADATA.value,
                    uri=canonical_uri,
                    metadata_json={
                        "schema_version": canonical.schema_version,
                        "speaker_count": len(canonical.speakers),
                        "segment_count": len(canonical.segments),
                        "utterance_count": len(canonical.utterances),
                        "word_count": len(canonical.words),
                    },
                )
            )
        run.status = ProcessingStatus.DONE.value
        job.status = ProcessingStatus.DONE.value

    def _create_asset(
        self,
        session: Session,
        *,
        job_id: str,
        kind: AssetKind,
        relative_name: str,
        content: str,
    ) -> tuple[str, str]:
        uri = self.storage.write_text_artifact(job_id, relative_name, content)
        asset = MediaAsset(
            asset_id=str(uuid4()),
            job_id=job_id,
            kind=kind.value,
            uri=uri,
            metadata_json={"mode": "demo"},
        )
        session.add(asset)
        session.flush()
        return uri, asset.asset_id

    def _persist_speech_metadata_asset(
        self,
        session: Session,
        *,
        job_id: str,
        analysis: AssemblyAISpeechResult,
    ) -> MediaAsset:
        payload = dict(analysis.raw_response or {})
        provider = str(payload.get("provider") or "speech_analyzer")
        if not payload.get("utterances"):
            payload["id"] = analysis.transcript_id
            payload["speech_model_used"] = analysis.model_name
            payload["utterances"] = [
                {
                    "speaker": utterance.speaker_label,
                    "start": int(round(utterance.start_seconds * 1000)),
                    "end": int(round(utterance.end_seconds * 1000)),
                    "text": utterance.text,
                    "confidence": utterance.confidence,
                    "words": [
                        {
                            **word,
                            "start": int(
                                round(
                                    float(word.get("start_seconds", word.get("start", 0)))
                                    * (1000 if float(word.get("start_seconds", word.get("start", 0))) <= 100 else 1)
                                )
                            ),
                            "end": int(
                                round(
                                    float(word.get("end_seconds", word.get("end", 0)))
                                    * (1000 if float(word.get("end_seconds", word.get("end", 0))) <= 100 else 1)
                                )
                            ),
                        }
                        for word in utterance.words
                    ],
                }
                for utterance in analysis.utterances
            ]
        uri = self.storage.write_text_artifact(
            job_id,
            f"artifacts/speech/{provider}_full_transcript.json",
            json.dumps(payload, indent=2),
        )
        asset = MediaAsset(
            asset_id=str(uuid4()),
            job_id=job_id,
            kind=AssetKind.SPEECH_METADATA.value,
            uri=uri,
            metadata_json={
                "provider": provider,
                "detected_language": self._extract_detected_source_language(payload),
                "transcript_id": analysis.transcript_id,
                "model_name": analysis.model_name,
                "utterance_count": len(analysis.utterances),
                "word_count": sum(len(utterance.words) for utterance in analysis.utterances),
                "sentiment_result_count": len(payload.get("sentiment_analysis_results") or []),
            },
        )
        session.add(asset)
        session.flush()
        return asset

    def _should_reconcile_speaker_views(self, session: Session, job_id: str) -> bool:
        if self.settings.diarization_provider != "pyannote" or self.settings.asr_provider not in {"assemblyai", "fish_audio"}:
            return False
        speech_asset = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == job_id, MediaAsset.kind == AssetKind.SPEECH_METADATA.value)
        )
        return speech_asset is not None

    def _get_or_create_speaker(
        self,
        session: Session,
        *,
        job_id: str,
        speaker_cache: dict[str, str],
        speaker_label: str | None,
        mode: str,
    ) -> str | None:
        if not speaker_label:
            return None
        speaker_id = speaker_cache.get(speaker_label)
        if speaker_id is not None:
            return speaker_id
        speaker_id = str(uuid4())
        speaker_cache[speaker_label] = speaker_id
        session.add(
            Speaker(
                speaker_id=speaker_id,
                job_id=job_id,
                label=speaker_label,
                metadata_json={
                    "mode": mode,
                    "voice_profile": self._build_speaker_voice_profile(speaker_cache_index=len(speaker_cache)),
                },
            )
        )
        session.flush()
        return speaker_id

    def _replace_segments_with_optimized_segments(
        self,
        session: Session,
        *,
        job_id: str,
        source_audio_uri: str,
        optimized_segments: list,
    ) -> list[Segment]:
        speakers = session.scalars(select(Speaker).where(Speaker.job_id == job_id)).all()
        speaker_cache = {speaker.label: speaker.speaker_id for speaker in speakers if speaker.label}

        for asset in session.scalars(
            select(MediaAsset).where(MediaAsset.job_id == job_id, MediaAsset.kind == AssetKind.SEGMENT_AUDIO.value)
        ).all():
            session.delete(asset)

        for segment in session.scalars(select(Segment).where(Segment.job_id == job_id)).all():
            session.delete(segment)
        session.flush()

        rebuilt_segments: list[Segment] = []
        for index, optimized in enumerate(optimized_segments):
            speaker_id = optimized.speaker_id
            if speaker_id is None and optimized.speaker_label:
                speaker_id = self._get_or_create_speaker(
                    session,
                    job_id=job_id,
                    speaker_cache=speaker_cache,
                    speaker_label=optimized.speaker_label,
                    mode="segmentation-optimize",
                )
            segment = Segment(
                segment_id=str(uuid4()),
                job_id=job_id,
                speaker_id=speaker_id,
                start_seconds=optimized.start_seconds,
                end_seconds=optimized.end_seconds,
                overlap=optimized.overlap,
                status=ProcessingStatus.PENDING.value,
                metadata_json={
                    "segment_index": index,
                    "speaker_label": optimized.speaker_label,
                    **dict(optimized.metadata or {}),
                },
            )
            session.add(segment)
            session.flush()
            segment_audio = self._create_segment_audio_asset(
                session,
                job_id=job_id,
                source_audio_uri=source_audio_uri,
                segment_id=segment.segment_id,
                start_seconds=segment.start_seconds,
                end_seconds=segment.end_seconds,
            )
            segment.metadata_json = {
                **segment.metadata_json,
                "segment_audio_duration_seconds": segment_audio.duration_seconds,
            }
            rebuilt_segments.append(segment)
        return rebuilt_segments

    def _create_segment_audio_asset(
        self,
        session: Session,
        *,
        job_id: str,
        source_audio_uri: str,
        segment_id: str,
        start_seconds: float,
        end_seconds: float,
    ):
        segment_audio = self.audio_extractor.extract_segment_audio(
            job_id=job_id,
            source_audio_uri=source_audio_uri,
            segment_id=segment_id,
            start_seconds=start_seconds,
            end_seconds=end_seconds,
            padding_seconds=self.settings.segment_padding_seconds,
        )
        session.add(
            MediaAsset(
                asset_id=str(uuid4()),
                job_id=job_id,
                kind=AssetKind.SEGMENT_AUDIO.value,
                uri=segment_audio.uri,
                metadata_json={
                    "segment_id": segment_id,
                    "duration_seconds": segment_audio.duration_seconds,
                },
            )
        )
        return segment_audio

    def _find_segment_audio_asset(self, session: Session, job_id: str, segment_id: str) -> MediaAsset | None:
        assets = session.scalars(
            select(MediaAsset).where(MediaAsset.job_id == job_id, MediaAsset.kind == AssetKind.SEGMENT_AUDIO.value)
        ).all()
        for asset in assets:
            if asset.metadata_json.get("segment_id") == segment_id:
                return asset
        return None

    def _build_conversation_segment_entries(
        self,
        canonical,
        *,
        prefer_corrected_text: bool,
    ) -> list[dict]:
        speaker_lookup = {speaker.speaker_id: speaker for speaker in canonical.speakers}
        word_lookup = {word.word_id: word.model_dump() for word in canonical.words}
        entries: list[dict] = []
        for segment in canonical.segments:
            speaker = speaker_lookup.get(segment.speaker_id or "")
            source_text = (
                segment.text_corrected
                if prefer_corrected_text and segment.text_corrected is not None
                else segment.text_raw
            )
            entries.append(
                {
                    "segment_id": segment.segment_id,
                    "speaker_id": segment.speaker_id,
                    "speaker_label": (speaker.display_label if speaker is not None else None),
                    "start_seconds": segment.start_seconds,
                    "end_seconds": segment.end_seconds,
                    "duration_seconds": max(segment.end_seconds - segment.start_seconds, 0.05),
                    "source_text": source_text,
                    "source_words": [word_lookup[word_id] for word_id in segment.word_ids if word_id in word_lookup],
                    "expression_features": dict(segment.expression_summary or {}),
                    "review_reasons": list(segment.diagnostics.get("review_reasons", [])),
                }
            )
        return entries

    def _correct_full_conversation(
        self,
        *,
        source_language: str,
        segment_entries: list[dict],
        context_package: dict,
    ) -> dict:
        if hasattr(self.transcript_corrector, "correct_conversation"):
            try:
                result = self.transcript_corrector.correct_conversation(
                    source_language=source_language,
                    segment_entries=segment_entries,
                    context_package=context_package,
                )
                return {
                    "segments": result.corrected_segments,
                    "notes": result.notes,
                    "model_name": result.model_name,
                }
            except Exception as exc:
                LOGGER.warning("Full-conversation transcript correction fell back to iterative mode: %s", exc)
        corrected_segments: list[dict] = []
        fallback_errors: list[dict] = []
        model_name = "transcript-correction-fallback"
        for entry in segment_entries:
            try:
                result = self.transcript_corrector.correct(
                    source_text=str(entry.get("source_text") or ""),
                    source_language=source_language,
                    segment_duration_seconds=float(entry.get("duration_seconds") or 0.05),
                    speaker_label=entry.get("speaker_label"),
                )
                corrected_text = result.corrected_text
                notes = result.notes
                model_name = result.model_name
            except Exception as exc:
                corrected_text = str(entry.get("source_text") or "")
                notes = {
                    "provider": "fallback",
                    "fallback_reason": "transcript_correction_segment_failed",
                    "error": str(exc),
                }
                fallback_errors.append({"segment_id": entry.get("segment_id"), "error": str(exc)})
            corrected_segments.append(
                {
                    **entry,
                    "corrected_text": corrected_text,
                    "notes": notes,
                }
            )
        return {
            "segments": corrected_segments,
            "notes": {
                "provider": "fallback-iterative",
                "context_used": bool(context_package),
                "errors": fallback_errors,
            },
            "model_name": model_name,
        }

    def _translate_full_conversation(
        self,
        *,
        source_language: str,
        target_language: str,
        segment_entries: list[dict],
        context_package: dict,
    ) -> dict:
        if hasattr(self.translator, "translate_conversation"):
            try:
                result = self.translator.translate_conversation(
                    source_language=source_language,
                    target_language=target_language,
                    segment_entries=segment_entries,
                    context_package=context_package,
                )
                return {
                    "segments": result.translated_segments,
                    "notes": result.notes,
                    "model_name": result.model_name,
                }
            except Exception as exc:
                LOGGER.warning("Full-conversation translation fell back to iterative mode: %s", exc)
        translated_segments: list[dict] = []
        fallback_errors: list[dict] = []
        model_name = "translation-fallback"
        for entry in segment_entries:
            try:
                result = self.translator.translate(
                    source_text=str(entry.get("source_text") or ""),
                    source_language=source_language,
                    target_language=target_language,
                    segment_duration_seconds=float(entry.get("duration_seconds") or 0.05),
                    source_words=list(entry.get("source_words") or []),
                    expression_features=dict(entry.get("expression_features") or {}),
                    context_package=context_package,
                )
                translated_text = result.translated_text
                notes = result.notes
                model_name = result.model_name
            except Exception as exc:
                translated_text = str(entry.get("source_text") or "")
                notes = {
                    "provider": "fallback",
                    "fallback_reason": "translation_segment_failed",
                    "error": str(exc),
                    "preserved_source_text": True,
                }
                fallback_errors.append({"segment_id": entry.get("segment_id"), "error": str(exc)})
            translated_segments.append(
                {
                    **entry,
                    "translated_text": translated_text,
                    "notes": notes,
                }
            )
        return {
            "segments": translated_segments,
            "notes": {
                "provider": "fallback-iterative",
                "context_used": bool(context_package),
                "errors": fallback_errors,
            },
            "model_name": model_name,
        }

    def _render_plain_conversation_text(self, entries: list[dict], *, text_key: str) -> str:
        return "\n".join(
            str(entry.get(text_key) or "").strip()
            for entry in entries
            if str(entry.get(text_key) or "").strip()
        )

    def _render_tagged_conversation_text(self, entries: list[dict], *, text_key: str) -> str:
        lines: list[str] = []
        for entry in entries:
            text = str(entry.get(text_key) or "").strip()
            if not text:
                continue
            lines.append(
                f'<turn segment_id="{str(entry.get("segment_id") or "")}" '
                f'speaker_id="{str(entry.get("speaker_id") or "unknown")}" '
                f'speaker_label="{str(entry.get("speaker_label") or "unknown")}" '
                f'start_seconds="{float(entry.get("start_seconds") or 0.0):.2f}" '
                f'end_seconds="{float(entry.get("end_seconds") or 0.0):.2f}">{text}</turn>'
            )
        return "\n".join(lines)

    def _tts_uri_for_segment(self, session: Session, job_id: str, segment: Segment) -> str | None:
        if not segment.tts_result:
            return None
        assets = session.scalars(select(MediaAsset).where(MediaAsset.job_id == job_id)).all()
        for asset in assets:
            if asset.asset_id == segment.tts_result.audio_asset_id:
                return asset.uri
        return None

    def _load_full_audio_assemblyai_result(self, session: Session, job_id: str) -> AssemblyAISpeechResult | None:
        assets = session.scalars(
            select(MediaAsset).where(MediaAsset.job_id == job_id, MediaAsset.kind == AssetKind.SPEECH_METADATA.value)
        ).all()
        if not assets:
            return None
        asset = sorted(assets, key=lambda item: item.created_at)[-1]
        payload = json.loads(self.storage.uri_to_path(asset.uri).read_text(encoding="utf-8"))
        return _parse_transcript_payload(payload)

    def _load_diarization_review_payload(self, session: Session, job_id: str) -> dict:
        assets = session.scalars(
            select(MediaAsset).where(MediaAsset.job_id == job_id, MediaAsset.kind == AssetKind.DIARIZATION_REVIEW.value)
        ).all()
        payload = load_latest_json_asset(self.storage, assets) if assets else None
        return payload or default_diarization_review_payload()

    def _review_expected_speaker_count(self, review_payload: dict | None) -> int | None:
        if not review_payload:
            return None
        value = review_payload.get("expected_speaker_count")
        if value in {None, "", 0}:
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    def _apply_diarization_review_hints(
        self,
        session: Session,
        *,
        job_id: str,
        segments: list[Segment],
        review_payload: dict | None,
    ) -> tuple[list[Segment], bool]:
        if not review_payload:
            return segments, False
        speaker_hints = list(review_payload.get("speaker_hints") or [])
        boundary_hints = list(review_payload.get("boundary_hints") or [])
        if not speaker_hints and not boundary_hints:
            return segments, False

        anchor_boundaries: list[float] = []
        for hint in speaker_hints:
            sample_region = dict(hint.get("sample_region") or {})
            start_seconds = float(sample_region.get("start_seconds") or 0.0)
            end_seconds = float(sample_region.get("end_seconds") or start_seconds)
            if end_seconds > start_seconds:
                anchor_boundaries.extend([start_seconds, end_seconds])

        segments, split_happened = self._split_segments_for_review_boundaries(
            session,
            job_id=job_id,
            segments=segments,
            boundaries=anchor_boundaries,
        )

        speakers = session.scalars(select(Speaker).where(Speaker.job_id == job_id)).all()
        speaker_cache = {speaker.label: speaker.speaker_id for speaker in speakers if speaker.label}
        hinted_labels: dict[str, str] = {}

        for hint in speaker_hints:
            speaker_ref = str(hint.get("speaker_ref") or "").strip()
            sample_region = dict(hint.get("sample_region") or {})
            start_seconds = float(sample_region.get("start_seconds") or 0.0)
            end_seconds = float(sample_region.get("end_seconds") or start_seconds)
            target_label = str(hint.get("label") or f"Speaker {speaker_ref or 'Hint'}").strip()
            if not speaker_ref or end_seconds <= start_seconds:
                continue
            hinted_labels[speaker_ref] = target_label
            target_speaker_id = self._get_or_create_speaker(
                session,
                job_id=job_id,
                speaker_cache=speaker_cache,
                speaker_label=target_label,
                mode="user-review",
            )
            overlapping = [
                segment
                for segment in segments
                if min(segment.end_seconds, end_seconds) - max(segment.start_seconds, start_seconds) > 0
            ]
            if not overlapping:
                continue
            for segment in overlapping:
                segment.speaker_id = target_speaker_id
                segment.metadata_json = {
                    **segment.metadata_json,
                    "speaker_label": target_label,
                    "user_review": {
                        **dict(segment.metadata_json.get("user_review") or {}),
                        "speaker_ref": speaker_ref,
                        "target_label": target_label,
                        "applied_from_anchor": True,
                    },
                }

        for hint in boundary_hints:
            speaker_ref = str(hint.get("speaker_ref") or "").strip()
            if not speaker_ref:
                continue
            target_label = hinted_labels.get(speaker_ref) or str(hint.get("label") or f"Speaker {speaker_ref}").strip()
            target_speaker_id = self._get_or_create_speaker(
                session,
                job_id=job_id,
                speaker_cache=speaker_cache,
                speaker_label=target_label,
                mode="user-review",
            )
            time_seconds = float(hint.get("time_seconds") or 0.0)
            candidate = next((segment for segment in segments if segment.start_seconds <= time_seconds <= segment.end_seconds), None)
            if candidate is None:
                candidate = min(
                    segments,
                    key=lambda segment: abs(segment.start_seconds - time_seconds),
                    default=None,
                )
            if candidate is None:
                continue
            candidate.speaker_id = target_speaker_id
            candidate.metadata_json = {
                **candidate.metadata_json,
                "speaker_label": target_label,
                "user_review": {
                    **dict(candidate.metadata_json.get("user_review") or {}),
                    "speaker_ref": speaker_ref,
                    "target_label": target_label,
                    "boundary_hint_seconds": round(time_seconds, 3),
                    "applied_from_boundary_hint": True,
                },
            }
        return sorted(segments, key=lambda segment: (segment.start_seconds, segment.end_seconds, segment.segment_id)), split_happened

    def _split_segments_for_review_boundaries(
        self,
        session: Session,
        *,
        job_id: str,
        segments: list[Segment],
        boundaries: list[float],
    ) -> tuple[list[Segment], bool]:
        epsilon = 1e-3
        valid_boundaries = sorted({round(float(boundary), 3) for boundary in boundaries if float(boundary) > 0.0})
        if not valid_boundaries:
            return segments, False

        split_happened = False
        current_segments = sorted(segments, key=lambda segment: (segment.start_seconds, segment.end_seconds, segment.segment_id))
        for boundary in valid_boundaries:
            updated_segments: list[Segment] = []
            for segment in current_segments:
                if boundary <= segment.start_seconds + epsilon or boundary >= segment.end_seconds - epsilon:
                    updated_segments.append(segment)
                    continue
                left_duration = boundary - segment.start_seconds
                right_duration = segment.end_seconds - boundary
                minimum_duration = max(self.settings.diarization_min_segment_seconds, 0.05)
                if left_duration < minimum_duration or right_duration < minimum_duration:
                    updated_segments.append(segment)
                    continue
                split_happened = True
                right_segment = self._split_segment_at_boundary(
                    session,
                    job_id=job_id,
                    segment=segment,
                    boundary_seconds=boundary,
                )
                updated_segments.append(segment)
                updated_segments.append(right_segment)
            current_segments = sorted(
                updated_segments,
                key=lambda segment: (segment.start_seconds, segment.end_seconds, segment.segment_id),
            )
        return current_segments, split_happened

    def _split_segment_at_boundary(
        self,
        session: Session,
        *,
        job_id: str,
        segment: Segment,
        boundary_seconds: float,
    ) -> Segment:
        original_end = segment.end_seconds
        split_note = {
            "boundary_seconds": round(boundary_seconds, 3),
            "source_segment_id": segment.segment_id,
        }

        segment.end_seconds = boundary_seconds
        segment.status = ProcessingStatus.PENDING.value
        segment.metadata_json = {
            **dict(segment.metadata_json or {}),
            "user_review_split": split_note,
        }
        self._invalidate_segment_for_review(session, job_id=job_id, segment=segment)

        right_segment = Segment(
            segment_id=str(uuid4()),
            job_id=segment.job_id,
            speaker_id=segment.speaker_id,
            start_seconds=boundary_seconds,
            end_seconds=original_end,
            overlap=segment.overlap,
            status=ProcessingStatus.PENDING.value,
            metadata_json={
                **dict(segment.metadata_json or {}),
                "user_review_split": split_note,
            },
        )
        session.add(right_segment)
        session.flush()
        return right_segment

    def _invalidate_segment_for_review(self, session: Session, *, job_id: str, segment: Segment) -> None:
        segment.status = ProcessingStatus.PENDING.value
        for asset in session.scalars(
            select(MediaAsset).where(MediaAsset.job_id == job_id, MediaAsset.kind == AssetKind.SEGMENT_AUDIO.value)
        ).all():
            if asset.metadata_json.get("segment_id") == segment.segment_id:
                session.delete(asset)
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

    def _refresh_job_terminal_state(self, job_id: str) -> None:
        with self.session_factory() as session:
            active_task_count = session.scalar(
                select(func.count(Task.task_id)).where(
                    Task.job_id == job_id,
                    Task.status.in_([ProcessingStatus.PENDING.value, ProcessingStatus.PROCESSING.value]),
                )
            ) or 0
            if active_task_count:
                return

            runs = session.scalars(select(PipelineRun).where(PipelineRun.job_id == job_id)).all()
            for run in runs:
                tasks = session.scalars(select(Task).where(Task.run_id == run.run_id)).all()
                if not tasks:
                    continue
                if any(task.status in {ProcessingStatus.PENDING.value, ProcessingStatus.PROCESSING.value} for task in tasks):
                    continue
                run.status = (
                    ProcessingStatus.FAILED.value
                    if any(task.status == ProcessingStatus.FAILED.value for task in tasks)
                    else ProcessingStatus.DONE.value
                )

            job = session.get(Job, job_id)
            if job is None:
                session.commit()
                return
            any_failed_tasks = any(
                task.status == ProcessingStatus.FAILED.value
                for run in runs
                for task in run.tasks
            )
            final_video_exists = session.scalar(
                select(func.count(MediaAsset.asset_id)).where(
                    MediaAsset.job_id == job_id,
                    MediaAsset.kind == AssetKind.FINAL_VIDEO.value,
                )
            ) or 0
            if final_video_exists:
                job.status = ProcessingStatus.DONE.value
                for segment in session.scalars(select(Segment).where(Segment.job_id == job_id)).all():
                    if segment.status != ProcessingStatus.DONE.value:
                        segment.status = ProcessingStatus.DONE.value
            elif any_failed_tasks:
                job.status = ProcessingStatus.FAILED.value
            session.commit()

    def _write_diarization_state_asset(
        self,
        session: Session,
        *,
        job_id: str,
        kind: AssetKind,
        relative_name: str,
        origin: str,
        review_payload: dict | None = None,
    ) -> MediaAsset | None:
        source_audio = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == job_id, MediaAsset.kind == AssetKind.SOURCE_AUDIO.value)
        )
        if source_audio is None:
            return None
        speakers = session.scalars(select(Speaker).where(Speaker.job_id == job_id).order_by(Speaker.label.asc())).all()
        segments = session.scalars(
            select(Segment).where(Segment.job_id == job_id).order_by(Segment.start_seconds.asc())
        ).all()
        payload = build_diarization_preview_payload(
            job_id=job_id,
            source_audio_uri=source_audio.uri,
            source_audio_path=self.storage.uri_to_path(source_audio.uri),
            source_duration_seconds=float(source_audio.metadata_json.get("duration_seconds") or 0.0),
            speakers=speakers,
            segments=segments,
            origin=origin,
            review_payload=review_payload,
        )
        uri = self.storage.write_text_artifact(job_id, relative_name, json.dumps(payload, indent=2))
        asset = MediaAsset(
            asset_id=str(uuid4()),
            job_id=job_id,
            kind=kind.value,
            uri=uri,
            metadata_json={
                "origin": origin,
                "speaker_count": payload["summary"]["speaker_count"],
                "segment_count": payload["summary"]["segment_count"],
                "review_applied": bool(review_payload and ((review_payload.get("speaker_hints") or []) or (review_payload.get("boundary_hints") or []))),
            },
        )
        session.add(asset)
        session.flush()
        return asset

    def _aligned_or_raw_tts_uri_for_segment(self, session: Session, job_id: str, segment: Segment) -> str | None:
        if segment.alignment_result:
            aligned_audio_uri = segment.alignment_result.metadata_json.get("aligned_audio_uri")
            if aligned_audio_uri:
                return str(aligned_audio_uri)
        return self._tts_uri_for_segment(session, job_id, segment)

    def _resolve_segment_expression_features(self, segment: Segment) -> dict[str, Any] | None:
        features = dict(segment.expression_result.features_json or {}) if segment.expression_result else {}
        workbench_draft = dict((segment.metadata_json or {}).get("workbench", {}).get("draft") or {})
        emotion_hint = str(workbench_draft.get("tts_emotion_hint") or "").strip()
        tone_hint = str(workbench_draft.get("tts_tone_hint") or "").strip()
        if emotion_hint:
            features["fish_emotion_hint"] = emotion_hint
            features["emotion_hint"] = emotion_hint
        if tone_hint:
            features["tone_hint"] = tone_hint
        return features or None

    def _build_speaker_voice_profile(self, *, speaker_cache_index: int) -> dict[str, str | float | int]:
        catalog = self.settings.tts_voice_catalog or (self.settings.tts_voice_id,)
        voice_id = catalog[speaker_cache_index % len(catalog)] if catalog else self.settings.tts_voice_id
        pattern = (
            (0, 0.00, 0.00),
            (self.settings.tts_speaker_pitch_step, self.settings.tts_speaker_speed_step, self.settings.tts_speaker_volume_step),
            (-self.settings.tts_speaker_pitch_step, -self.settings.tts_speaker_speed_step, -self.settings.tts_speaker_volume_step),
            (self.settings.tts_speaker_pitch_step * 2, self.settings.tts_speaker_speed_step * 0.5, 0.0),
            (-self.settings.tts_speaker_pitch_step * 2, -self.settings.tts_speaker_speed_step * 0.5, 0.0),
        )
        pitch_bias, speed_bias, volume_bias = pattern[speaker_cache_index % len(pattern)]
        return {
            "voice_id": voice_id,
            "voice_index": speaker_cache_index,
            "voice_origin": "catalog",
            "onboarding_status": "catalog-ready",
            "pitch_bias": int(pitch_bias),
            "speed_bias": round(float(speed_bias), 3),
            "volume_bias": round(float(volume_bias), 3),
        }

    def _build_speaker_reference_audio(
        self,
        session: Session,
        *,
        job_id: str,
        speaker: Speaker,
        segments: list[Segment],
    ) -> MediaAsset | None:
        existing = session.scalars(
            select(MediaAsset).where(MediaAsset.job_id == job_id, MediaAsset.kind == AssetKind.SPEAKER_REFERENCE_AUDIO.value)
        ).all()
        for asset in existing:
            if asset.metadata_json.get("speaker_id") == speaker.speaker_id:
                return asset

        eligible: list[tuple[Segment, MediaAsset, float]] = []
        for segment in segments:
            segment_audio = self._find_segment_audio_asset(session, job_id, segment.segment_id)
            if segment_audio is None:
                continue
            duration_seconds = float(segment_audio.metadata_json.get("duration_seconds") or 0.0)
            if duration_seconds < 0.6:
                continue
            text = ""
            if segment.transcript_correction_result:
                text = segment.transcript_correction_result.corrected_text
            elif segment.asr_result:
                text = segment.asr_result.source_text
            if not text.strip():
                continue
            eligible.append((segment, segment_audio, duration_seconds))
        if not eligible:
            return None

        eligible.sort(key=lambda item: item[2], reverse=True)
        selected_assets: list[MediaAsset] = []
        total_duration = 0.0
        for _, asset, duration_seconds in eligible:
            selected_assets.append(asset)
            total_duration += duration_seconds
            if total_duration >= self.settings.tts_clone_max_reference_seconds:
                break
        if not selected_assets:
            return None

        output_path = self.storage.build_job_path(job_id, f"artifacts/speaker_reference/{speaker.speaker_id}.wav")
        written_duration = _concatenate_reference_wavs(
            [self.storage.uri_to_path(asset.uri) for asset in selected_assets],
            output_path=output_path,
            max_duration_seconds=self.settings.tts_clone_max_reference_seconds,
        )
        asset = MediaAsset(
            asset_id=str(uuid4()),
            job_id=job_id,
            kind=AssetKind.SPEAKER_REFERENCE_AUDIO.value,
            uri=self.storage.path_to_uri(output_path),
            metadata_json={
                "speaker_id": speaker.speaker_id,
                "duration_seconds": round(written_duration, 3),
                "segment_count": len(selected_assets),
            },
        )
        session.add(asset)
        session.flush()
        return asset

    def _speaker_preview_text(self, segments: list[Segment], target_language: str) -> str:
        for segment in segments:
            if segment.translation_result and segment.translation_result.translated_text.strip():
                return segment.translation_result.translated_text
        for segment in segments:
            if segment.transcript_correction_result and segment.transcript_correction_result.corrected_text.strip():
                return segment.transcript_correction_result.corrected_text
            if segment.asr_result and segment.asr_result.source_text.strip():
                return segment.asr_result.source_text
        return (
            "This is a localized dubbing voice preview."
            if target_language.lower().startswith("en")
            else self.settings.tts_clone_preview_text
        )

    def _create_wav_asset(
        self,
        session: Session,
        *,
        job_id: str,
        kind: AssetKind,
        relative_name: str,
        duration_seconds: float,
        frequency_hz: float,
    ) -> tuple[str, str]:
        wav_bytes = build_stub_wav_bytes(duration_seconds=duration_seconds, frequency_hz=frequency_hz)
        uri = self.storage.write_binary_artifact(job_id, relative_name, wav_bytes)
        asset = MediaAsset(
            asset_id=str(uuid4()),
            job_id=job_id,
            kind=kind.value,
            uri=uri,
            metadata_json={
                "mode": "demo",
                "duration_seconds": duration_seconds,
                "sample_rate_hz": 16000,
                "channels": 1,
            },
        )
        session.add(asset)
        session.flush()
        return uri, asset.asset_id

    def _create_binary_asset(
        self,
        session: Session,
        *,
        job_id: str,
        kind: AssetKind,
        relative_name: str,
        content: bytes,
        metadata: dict,
    ) -> tuple[str, str]:
        uri = self.storage.write_binary_artifact(job_id, relative_name, content)
        asset = MediaAsset(
            asset_id=str(uuid4()),
            job_id=job_id,
            kind=kind.value,
            uri=uri,
            metadata_json=metadata,
        )
        session.add(asset)
        session.flush()
        return uri, asset.asset_id


def _concatenate_reference_wavs(
    paths: list,
    *,
    output_path,
    max_duration_seconds: float,
) -> float:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    combined = array("h")
    sample_rate = 16000
    remaining_frames = int(round(max_duration_seconds * sample_rate))

    for path in paths:
        with wave.open(str(path), "rb") as handle:
            sample_rate = handle.getframerate()
            if handle.getnchannels() != 1 or handle.getsampwidth() != 2:
                raise RuntimeError("Speaker reference audio must be mono 16-bit PCM WAV.")
            frames = handle.readframes(min(handle.getnframes(), remaining_frames))
        samples = array("h")
        samples.frombytes(frames)
        if len(samples) > remaining_frames:
            samples = array("h", samples[:remaining_frames])
        combined.extend(samples)
        remaining_frames -= len(samples)
        if remaining_frames <= 0:
            break

    with wave.open(str(output_path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(combined.tobytes())
    return len(combined) / sample_rate if sample_rate else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the demo DB-backed VoxDubbing worker.")
    parser.add_argument("--until-empty", action="store_true", help="Exit when there are no pending tasks left.")
    parser.add_argument("--poll-interval", type=float, default=2.0, help="Polling interval in seconds.")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )

    worker = DemoPipelineWorker()
    LOGGER.info(
        "Worker ready. diarization_provider=%s asr_provider=%s translation_provider=%s tts_engine=%s until_empty=%s",
        worker.settings.diarization_provider,
        worker.settings.asr_provider,
        worker.settings.translation_provider,
        worker.settings.tts_engine,
        args.until_empty,
    )
    if args.until_empty:
        while worker.run_once():
            pass
        LOGGER.info("Worker exiting because the queue is empty.")
    else:
        worker.run_forever(args.poll_interval)


def _utterances_to_rttm(utterances, uri: str) -> str:
    lines: list[str] = []
    for utterance in utterances:
        if not utterance.speaker_label:
            continue
        duration = max(0.0, utterance.end_seconds - utterance.start_seconds)
        lines.append(
            "SPEAKER {uri} 1 {start:.3f} {duration:.3f} <NA> <NA> {speaker} <NA> <NA>".format(
                uri=uri,
                start=utterance.start_seconds,
                duration=duration,
                speaker=utterance.speaker_label,
            )
        )
    return "\n".join(lines) + ("\n" if lines else "")


if __name__ == "__main__":
    main()
