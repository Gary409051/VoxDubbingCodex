import io
import wave
import subprocess
import json
import hashlib
import hmac
from array import array
from dataclasses import replace
from pathlib import Path
from urllib import request

from fastapi import BackgroundTasks
import pytest
from sqlalchemy import select
from voxdubbing.application.jobs import (
    apply_recommended_voice_to_workspace_speaker,
    apply_source_speaker_voice_to_workspace_speaker,
    apply_uploaded_voice_sample_to_workspace_speaker,
    apply_saved_voice_to_workspace_speaker,
    apply_workspace_payment_event,
    apply_workspace_segment_to_final_mix,
    approve_workspace_diarization_review,
    complete_workspace_job_checkout,
    confirm_workspace_job_checkout,
    get_account_workspace_view,
    create_saved_voice_from_upload,
    create_job,
    delete_account_saved_voice,
    get_credit_wallet_view,
    get_job_detail,
    approve_workspace_transcript_review,
    approve_workspace_translation_review,
    approve_workspace_voice_review,
    get_workspace_transcript_review,
    get_workspace_translation_review,
    get_workspace_voice_review,
    get_workspace_segment_workbench,
    get_workspace_job_settings,
    get_workspace_job_view,
    list_credit_packs,
    merge_workspace_segment,
    regenerate_workspace_segment,
    save_workspace_speaker_voice,
    split_workspace_segment,
    start_credit_pack_checkout,
    start_workspace_job_checkout,
    top_up_credit_wallet,
    complete_credit_pack_checkout,
    save_workspace_transcript_review,
    save_workspace_translation_review,
    save_workspace_voice_review,
    update_account_saved_voice,
    update_account_profile,
    update_workspace_segment_review_status,
    update_workspace_segment_workbench_draft,
    update_workspace_job_summary,
    update_workspace_job_settings,
)
from voxdubbing.application.pipeline import create_pipeline_run, ensure_task
from voxdubbing.infrastructure.assemblyai import (
    AssemblyAISpeechResult,
    AssemblyAIUtterance,
    _parse_transcript_payload,
    project_speech_result_to_segment_asr,
)
from voxdubbing.infrastructure.asr import ASRResult, _wav_is_effectively_silent
from voxdubbing.infrastructure.background_audio import (
    DemucsBackgroundAudioProvider,
    FFmpegBackgroundAudioProvider,
    _resolve_demucs_background_path,
    _resolve_demucs_command,
    build_background_audio_provider,
)
from voxdubbing.infrastructure.canonical import build_canonical_job_understanding, load_job_with_pipeline_context
from voxdubbing.infrastructure.diarization import (
    DiarizationResult,
    DiarizationTurn,
    PyannoteSpeakerDiarizer,
    SpeakerRefineCandidate,
    SpeakerRefiner,
)
from voxdubbing.infrastructure.diarization_review import build_diarization_preview_payload
from voxdubbing.infrastructure.enrichment import enrich_canonical_job_understanding
from voxdubbing.infrastructure.expression import LocalExpressionAnalyzer
from voxdubbing.infrastructure.fish_audio_models import FishAudioModelCatalogClient, FishAudioModelSummary
from voxdubbing.infrastructure.reconciliation import reconcile_speaker_views
from voxdubbing.domain.contracts import (
    AccountProfileUpdate,
    ApplySavedVoiceRequest,
    CreditWalletTopUpRequest,
    JobCreateRequest,
    SaveSpeakerVoiceRequest,
    TranscriptReviewSaveRequest,
    TranslationReviewSaveRequest,
    UpdateSavedVoiceRequest,
    VoiceReviewSaveRequest,
    WorkspaceCheckoutConfirmRequest,
    SegmentMergeRequest,
    SegmentSplitRequest,
    SegmentWorkbenchDraft,
    SegmentWorkbenchRegenerateRequest,
    SegmentReviewStatusUpdate,
    WorkspaceJobSummaryUpdate,
    WorkspaceJobSettings,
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
from voxdubbing.infrastructure.database import init_database
from voxdubbing.infrastructure.media import FFmpegAudioExtractor, build_stub_wav_bytes
from voxdubbing.infrastructure.minimaxi import MiniMaxiChatClient, parse_json_object_from_text
from voxdubbing.infrastructure.models import (
    CreditLedgerEntry,
    CreditWallet,
    Job,
    MediaAsset,
    PaymentAttempt,
    Segment,
    SegmentASR,
    SegmentAlignment,
    SegmentExpression,
    SegmentTTS,
    SegmentTranscriptCorrection,
    SegmentTranslation,
    Speaker,
    Task,
)
from voxdubbing.infrastructure.payments import build_payment_provider
from voxdubbing.infrastructure.rendering import (
    FFmpegMediaComposer,
    SegmentMixInput,
    build_phrase_timing_plan,
    build_overlap_aware_mix_inputs,
    probe_duration_seconds,
    probe_stream_types,
    _safe_probe_chunk_duration,
)
from voxdubbing.infrastructure.segmentation import SegmentationInputSegment, SegmentOptimizer
from voxdubbing.infrastructure.settings import Settings, load_settings
from voxdubbing.infrastructure.storage import LocalObjectStorage
from voxdubbing.infrastructure.transcript_correction import (
    TranscriptCorrectionResult,
    StubTranscriptCorrector,
    build_transcript_corrector,
    _apply_conservative_correction_guard,
)
from voxdubbing.infrastructure.tts import (
    StubTTSProvider,
    _build_voice_setting,
    assign_speaker_voice_profiles,
    build_dialogue_tts_batches,
    build_tts_context_package,
    build_tts_plan,
    merge_speaker_profile_with_tts_plan,
)
from voxdubbing.infrastructure.translation import (
    ConversationTranslationResult,
    StubTranslator,
    TranslationResult,
    build_translator,
    build_translation_context_package,
    _build_translation_guidance,
)
from voxdubbing.infrastructure.voice_onboarding import EngineBackedVoiceOnboarder, VoiceOnboardingResult
from voxdubbing.infrastructure.voice_engines import (
    VoiceEngine,
    build_voice_engine,
    resolve_tts_engine_name,
    resolve_voice_clone_engine_name,
)
from voxdubbing.infrastructure.voice_engines import build_fish_expression_prefix
from voxdubbing.workers.db_worker import DemoPipelineWorker


class StubTranscriber:
    def transcribe(self, audio_path: Path, *, language: str | None = None) -> ASRResult:
        return ASRResult(
            source_text=f"stub transcript for {audio_path.stem}",
            language=language,
            confidence=0.99,
            words=[],
            raw_segments=[],
            model_name="stub-transcriber",
        )


def build_piecewise_stub_wav_bytes(parts: list[tuple[float, float]], *, sample_rate_hz: int = 16000) -> bytes:
    combined = array("h")
    for duration_seconds, frequency_hz in parts:
        with wave.open(io.BytesIO(build_stub_wav_bytes(
            duration_seconds=duration_seconds,
            sample_rate_hz=sample_rate_hz,
            frequency_hz=frequency_hz,
        )), "rb") as handle:
            frames = handle.readframes(handle.getnframes())
        samples = array("h")
        samples.frombytes(frames)
        combined.extend(samples)

    with io.BytesIO() as buffer:
        with wave.open(buffer, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate_hz)
            wav_file.writeframes(combined.tobytes())
        return buffer.getvalue()


def mix_stub_wav_bytes(
    base_wav_bytes: bytes,
    overlay_wav_bytes: bytes,
    *,
    offset_seconds: float = 0.0,
) -> bytes:
    with wave.open(io.BytesIO(base_wav_bytes), "rb") as base_handle:
        sample_rate = base_handle.getframerate()
        base_samples = array("h", base_handle.readframes(base_handle.getnframes()))
    with wave.open(io.BytesIO(overlay_wav_bytes), "rb") as overlay_handle:
        overlay_rate = overlay_handle.getframerate()
        overlay_samples = array("h", overlay_handle.readframes(overlay_handle.getnframes()))
    if overlay_rate != sample_rate:
        raise AssertionError("sample rates must match for test mixing")

    mixed = array("h", base_samples)
    offset_frames = max(0, int(round(offset_seconds * sample_rate)))
    required_length = offset_frames + len(overlay_samples)
    if len(mixed) < required_length:
        mixed.extend([0] * (required_length - len(mixed)))
    for index, sample in enumerate(overlay_samples):
        mixed_value = mixed[offset_frames + index] + sample
        mixed[offset_frames + index] = max(-32768, min(32767, mixed_value))

    with io.BytesIO() as buffer:
        with wave.open(buffer, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            wav_file.writeframes(mixed.tobytes())
        return buffer.getvalue()


class StubDiarizer:
    def diarize(self, audio_path: Path) -> DiarizationResult:
        return DiarizationResult(
            turns=[
                DiarizationTurn(speaker_label="SPEAKER_00", start_seconds=0.0, end_seconds=0.9),
                DiarizationTurn(speaker_label="SPEAKER_00", start_seconds=1.0, end_seconds=1.8),
                DiarizationTurn(speaker_label="SPEAKER_01", start_seconds=1.6, end_seconds=2.7),
            ],
            rttm_text=(
                "SPEAKER sample 1 0.000 0.900 <NA> <NA> SPEAKER_00 <NA> <NA>\n"
                "SPEAKER sample 1 1.000 0.800 <NA> <NA> SPEAKER_00 <NA> <NA>\n"
                "SPEAKER sample 1 1.600 1.100 <NA> <NA> SPEAKER_01 <NA> <NA>\n"
            ),
            model_name="stub-diarizer",
        )


class StubSpeechAnalyzer:
    def analyze(self, audio_path: Path, *, language_code: str | None = None) -> AssemblyAISpeechResult:
        return AssemblyAISpeechResult(
            transcript_id="assemblyai-test-1",
            model_name="universal-3-pro",
            utterances=[
                AssemblyAIUtterance(
                    speaker_label="A",
                    start_seconds=0.0,
                    end_seconds=0.9,
                    text="assembly first line",
                    confidence=0.94,
                    words=[{"text": "assembly", "start_seconds": 0.0, "end_seconds": 0.3}],
                    metadata={"provider": "assemblyai", "sentiment": {"label": "POSITIVE", "confidence": 0.9}},
                ),
                AssemblyAIUtterance(
                    speaker_label="B",
                    start_seconds=1.0,
                    end_seconds=1.7,
                    text="assembly second line",
                    confidence=0.88,
                    words=[{"text": "second", "start_seconds": 1.0, "end_seconds": 1.2}],
                    metadata={"provider": "assemblyai", "sentiment": {"label": "NEGATIVE", "confidence": 0.7}},
                ),
            ],
            raw_response={"provider": "assemblyai", "language_code": "en"},
        )


class StubFishSpeechAnalyzer:
    def analyze(self, audio_path: Path, *, language_code: str | None = None) -> AssemblyAISpeechResult:
        return AssemblyAISpeechResult(
            transcript_id="fish-audio-test-1",
            model_name="fish-audio-asr",
            utterances=[
                AssemblyAIUtterance(
                    speaker_label="FISH_0",
                    start_seconds=0.0,
                    end_seconds=0.9,
                    text="fish first line",
                    confidence=0.95,
                    words=[],
                    metadata={
                        "provider": "fish_audio",
                        "event_tags": ["laughter"],
                        "emotion": "warm",
                    },
                ),
                AssemblyAIUtterance(
                    speaker_label="FISH_1",
                    start_seconds=1.0,
                    end_seconds=1.7,
                    text="fish second line",
                    confidence=0.91,
                    words=[],
                    metadata={
                        "provider": "fish_audio",
                        "event_tags": ["breath"],
                        "emotion": "tense",
                    },
                ),
            ],
            raw_response={
                "provider": "fish_audio",
                "text": "fish first line fish second line",
                "duration": 1.7,
                "segments": [
                    {
                        "text": "fish first line",
                        "start": 0.0,
                        "end": 0.9,
                        "speaker": "FISH_0",
                        "emotion": "warm",
                        "paralanguage_events": ["laughter"],
                    },
                    {
                        "text": "fish second line",
                        "start": 1.0,
                        "end": 1.7,
                        "speaker": "FISH_1",
                        "emotion": "tense",
                        "paralanguage_events": ["breath"],
                    },
                ],
                "utterances": [
                    {
                        "speaker": "FISH_0",
                        "start": 0,
                        "end": 900,
                        "text": "fish first line",
                        "confidence": 0.95,
                        "words": [],
                        "event_tags": ["laughter"],
                        "emotion": "warm",
                    },
                    {
                        "speaker": "FISH_1",
                        "start": 1000,
                        "end": 1700,
                        "text": "fish second line",
                        "confidence": 0.91,
                        "words": [],
                        "event_tags": ["breath"],
                        "emotion": "tense",
                    },
                ],
            },
        )


class StubVoiceOnboarder:
    def onboard_speaker(
        self,
        *,
        speaker_id: str,
        speaker_label: str,
        reference_audio_path: Path | None,
        reference_duration_seconds: float,
        preview_text: str,
        existing_profile: dict,
    ) -> VoiceOnboardingResult:
        clone_voice_id = f"clone-{speaker_id[:8]}"
        return VoiceOnboardingResult(
            provider="stub-clone",
            status="ready",
            voice_id=clone_voice_id,
            metadata={
                "reference_duration_seconds": round(reference_duration_seconds, 3),
                "preview_text": preview_text,
                "base_voice_id": existing_profile.get("voice_id"),
            },
        )


class FailingCloneEngine(VoiceEngine):
    engine_name = "failing-clone"

    def synthesize(self, **kwargs):  # pragma: no cover - not used in this test helper
        raise NotImplementedError

    def clone_voice(self, **kwargs) -> VoiceOnboardingResult:
        raise RuntimeError("provider balance exhausted")


class FailingTranscriptCorrector:
    def correct(self, **kwargs) -> TranscriptCorrectionResult:
        raise TimeoutError("upstream read timed out")


class FailingTranslator:
    def __init__(self):
        self._calls = 0

    def translate(self, **kwargs) -> TranslationResult:
        self._calls += 1
        if self._calls == 1:
            raise RuntimeError("model response was not valid json")
        source_text = kwargs["source_text"]
        target_language = kwargs["target_language"]
        return TranslationResult(
            translated_text=f"[{target_language}] {source_text}",
            notes={"provider": "stub"},
            model_name="failing-then-stub",
        )


class ConversationOnlyTranslator:
    def translate(self, **kwargs) -> TranslationResult:
        return TranslationResult(
            translated_text=f"fallback::{kwargs['source_text']}",
            notes={"provider": "fallback-segment"},
            model_name="fallback-segment",
        )

    def translate_conversation(self, **kwargs) -> ConversationTranslationResult:
        translated_segments = []
        for entry in kwargs["segment_entries"]:
            translated_segments.append(
                {
                    "segment_id": entry["segment_id"],
                    "speaker_id": entry.get("speaker_id"),
                    "speaker_label": entry.get("speaker_label"),
                    "start_seconds": entry.get("start_seconds"),
                    "end_seconds": entry.get("end_seconds"),
                    "source_text": entry.get("source_text", ""),
                    "translated_text": f"conversation::{entry.get('source_text', '')}",
                    "notes": {"provider": "conversation"},
                }
            )
        return ConversationTranslationResult(
            translated_segments=translated_segments,
            notes={"provider": "conversation"},
            model_name="conversation-model",
        )


def build_test_settings(db_path: Path, storage_root: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{db_path}",
        storage_root=storage_root,
        default_segments=3,
        ffmpeg_path="ffmpeg",
        ffprobe_path="ffprobe",
        segment_padding_seconds=0.15,
        speech_provider="local",
        diarization_provider="pyannote",
        asr_provider="whisperx",
        whisperx_model="small",
        whisperx_device="cpu",
        whisperx_compute_type="int8",
        whisperx_batch_size=4,
        huggingface_token="test-token",
        diarization_model="stub-model",
        diarization_device="cpu",
        diarization_speakers_expected=None,
        diarization_min_speakers=None,
        diarization_max_speakers=None,
        diarization_merge_gap_seconds=0.35,
        diarization_max_segment_seconds=12.0,
        diarization_min_segment_seconds=0.8,
        speaker_refine_enabled=True,
        speaker_refine_min_segment_count=3,
        speaker_refine_min_duration_seconds=0.9,
        speaker_refine_distance_threshold=1.35,
        assemblyai_api_key=None,
        assemblyai_api_base_url="https://api.assemblyai.com",
        assemblyai_speech_models=("universal-3-pro", "universal-2"),
        assemblyai_language_detection=False,
        assemblyai_enable_sentiment_analysis=True,
        assemblyai_poll_interval_seconds=0.01,
        assemblyai_speakers_expected=None,
        assemblyai_prompt="Test AssemblyAI prompt",
        translation_provider="stub",
        translation_model="gpt-5.4-mini",
        translation_reasoning_effort="low",
        translation_timeout_seconds=60.0,
        translation_pause_aware=True,
        translation_pause_boundary_ms=320,
        translation_max_phrase_words=8,
        tts_engine="stub",
        tts_provider="stub",
        tts_model="speech-2.8-hd",
        tts_timeout_seconds=120.0,
        tts_synthesis_mode="segment",
        tts_dialogue_max_segments=8,
        tts_dialogue_max_characters=1200,
        voice_clone_provider="inherit",
        voice_clone_hard_fail=False,
        tts_voice_mode="catalog",
        tts_voice_id="male-qn-qingse",
        tts_voice_catalog=("male-qn-qingse", "female-yujie", "male-qn-jingying"),
        tts_output_format="wav",
        tts_sample_rate_hz=32000,
        tts_bitrate=128000,
        tts_emotion_enabled=True,
        tts_language_boost=None,
        tts_speed_base=1.0,
        tts_volume_base=1.0,
        tts_pitch_base=0,
        tts_speaker_speed_step=0.03,
        tts_speaker_volume_step=0.02,
        tts_speaker_pitch_step=2,
        tts_clone_min_reference_seconds=10.0,
        tts_clone_max_reference_seconds=45.0,
        tts_clone_preview_text="This is a voice clone preview for localized dubbing.",
        tts_clone_noise_reduction=False,
        tts_clone_volume_normalization=False,
        background_provider="ffmpeg",
        demucs_command="python -m demucs.separate",
        demucs_model="htdemucs",
        demucs_device=None,
        demucs_shifts=1,
        mix_background_gain=0.22,
        mix_tts_gain=1.0,
        mix_ducking_enabled=True,
        mix_ducking_threshold=0.08,
        mix_ducking_ratio=8.0,
        mix_ducking_attack_ms=15,
        mix_ducking_release_ms=180,
        mix_overlap_gain_reduction=0.22,
        mix_background_extraction_enabled=True,
        mix_background_speech_attenuation_db=10.0,
        openai_api_key=None,
        openai_api_base_url="https://api.openai.com/v1",
        fish_audio_api_key=None,
        fish_audio_api_base_url="https://api.fish.audio",
        fish_audio_tts_model="s2-pro",
        fish_audio_reference_ids=("fish-speaker-a", "fish-speaker-b"),
        fish_audio_catalog_page_size=100,
        fish_audio_catalog_self_only=False,
        fish_audio_clone_train_mode="fast",
        fish_audio_clone_visibility="private",
        fish_audio_clone_enhance_audio_quality=False,
        minimaxi_api_key=None,
        minimaxi_api_base_url="https://api.minimaxi.com/v1",
        minimaxi_model="MiniMax-M2.7",
        google_cloud_translate_api_key=None,
        google_cloud_translate_api_base_url="https://translation.googleapis.com",
        billing_currency="USD",
        billing_dubbing_rate_per_minute=2.4,
        billing_clone_rate_per_speaker=4.0,
        billing_minimum_charge=0.5,
        billing_credit_packs=(
            "starter|10|10|Starter pack",
            "creator|25|24|Creator pack",
        ),
        payment_provider="mock_stripe",
        app_base_url="http://127.0.0.1:5173",
        stripe_api_key=None,
        stripe_api_base_url="https://api.stripe.com",
        stripe_webhook_secret=None,
        stripe_webhook_tolerance_seconds=300,
    )


def test_init_database_creates_missing_sqlite_parent_directory(tmp_path):
    db_path = tmp_path / "nested" / "data" / "voxdubbing.db"
    settings = build_test_settings(db_path, tmp_path / "object_store")

    session_factory = init_database(settings)

    assert db_path.parent.exists()
    with session_factory() as session:
        assert session is not None


def test_load_settings_reads_repo_local_dotenv(tmp_path, monkeypatch):
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(
        "\n".join(
            [
                "VOXDUBBING_DATABASE_URL=sqlite:///./custom/data.db",
                "VOXDUBBING_STORAGE_ROOT=./custom/object_store",
                "VOXDUBBING_SPEECH_PROVIDER=assemblyai",
                "VOXDUBBING_DIARIZATION_PROVIDER=pyannote",
                "VOXDUBBING_ASR_PROVIDER=assemblyai",
                "VOXDUBBING_DIARIZATION_SPEAKERS_EXPECTED=3",
                "VOXDUBBING_DIARIZATION_MIN_SPEAKERS=2",
                "VOXDUBBING_DIARIZATION_MAX_SPEAKERS=4",
                "VOXDUBBING_SPEAKER_REFINE_ENABLED=true",
                "VOXDUBBING_SPEAKER_REFINE_MIN_SEGMENT_COUNT=4",
                "VOXDUBBING_SPEAKER_REFINE_MIN_DURATION_SECONDS=1.2",
                "VOXDUBBING_SPEAKER_REFINE_DISTANCE_THRESHOLD=1.8",
                "VOXDUBBING_ASSEMBLYAI_API_KEY=test-assembly-key",
                "VOXDUBBING_TRANSLATION_PROVIDER=minimaxi",
                "VOXDUBBING_MINIMAXI_API_KEY=test-minimaxi-key",
                "VOXDUBBING_GOOGLE_CLOUD_TRANSLATE_API_KEY=test-google-key",
                "VOXDUBBING_GOOGLE_CLOUD_TRANSLATE_API_BASE_URL=https://translation.googleapis.com",
                "VOXDUBBING_TRANSLATION_PAUSE_AWARE=false",
                "VOXDUBBING_TRANSLATION_PAUSE_BOUNDARY_MS=410",
                "VOXDUBBING_TRANSLATION_MAX_PHRASE_WORDS=6",
                "VOXDUBBING_TTS_ENGINE=minimaxi",
                "VOXDUBBING_VOICE_CLONE_PROVIDER=none",
                "VOXDUBBING_BACKGROUND_PROVIDER=demucs",
                "VOXDUBBING_DEMUCS_COMMAND=python -m demucs.separate",
                "VOXDUBBING_DEMUCS_MODEL=htdemucs_ft",
                "VOXDUBBING_DEMUCS_DEVICE=cpu",
                "VOXDUBBING_DEMUCS_SHIFTS=3",
                "VOXDUBBING_FISH_AUDIO_API_KEY=test-fish-key",
                "VOXDUBBING_FISH_AUDIO_TTS_MODEL=s2-pro",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    for key in [
        "VOXDUBBING_DATABASE_URL",
        "VOXDUBBING_STORAGE_ROOT",
        "VOXDUBBING_SPEECH_PROVIDER",
        "VOXDUBBING_ASSEMBLYAI_API_KEY",
        "VOXDUBBING_TRANSLATION_PROVIDER",
        "VOXDUBBING_MINIMAXI_API_KEY",
        "VOXDUBBING_GOOGLE_CLOUD_TRANSLATE_API_KEY",
        "VOXDUBBING_GOOGLE_CLOUD_TRANSLATE_API_BASE_URL",
        "VOXDUBBING_TRANSLATION_PAUSE_AWARE",
        "VOXDUBBING_TRANSLATION_PAUSE_BOUNDARY_MS",
        "VOXDUBBING_TRANSLATION_MAX_PHRASE_WORDS",
        "VOXDUBBING_TTS_ENGINE",
        "VOXDUBBING_VOICE_CLONE_PROVIDER",
        "VOXDUBBING_FISH_AUDIO_API_KEY",
        "VOXDUBBING_FISH_AUDIO_TTS_MODEL",
    ]:
        monkeypatch.delenv(key, raising=False)

    settings = load_settings()

    assert settings.database_url == "sqlite:///./custom/data.db"
    assert settings.storage_root == (tmp_path / "custom" / "object_store").resolve()
    assert settings.speech_provider == "assemblyai"
    assert settings.diarization_provider == "pyannote"
    assert settings.asr_provider == "assemblyai"
    assert settings.diarization_speakers_expected == 3
    assert settings.diarization_min_speakers == 2
    assert settings.diarization_max_speakers == 4
    assert settings.speaker_refine_enabled is True
    assert settings.speaker_refine_min_segment_count == 4
    assert settings.speaker_refine_min_duration_seconds == 1.2
    assert settings.speaker_refine_distance_threshold == 1.8
    assert settings.assemblyai_api_key == "test-assembly-key"
    assert settings.translation_provider == "minimaxi"
    assert settings.minimaxi_api_key == "test-minimaxi-key"
    assert getattr(settings, "google_cloud_translate_api_key", None) == "test-google-key"
    assert getattr(settings, "google_cloud_translate_api_base_url", None) == "https://translation.googleapis.com"
    assert settings.translation_pause_aware is False
    assert settings.translation_pause_boundary_ms == 410
    assert settings.translation_max_phrase_words == 6
    assert settings.tts_engine == "minimaxi"
    assert settings.voice_clone_provider == "none"
    assert settings.background_provider == "demucs"
    assert settings.demucs_command == "python -m demucs.separate"
    assert settings.demucs_model == "htdemucs_ft"
    assert settings.demucs_device == "cpu"
    assert settings.demucs_shifts == 3
    assert settings.fish_audio_api_key == "test-fish-key"
    assert settings.fish_audio_tts_model == "s2-pro"


def test_voice_engine_resolution_supports_separate_tts_and_clone_selection():
    settings = replace(
        build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store")),
        tts_engine="minimaxi",
        voice_clone_provider="none",
        minimaxi_api_key="test-minimaxi-key",
    )

    assert resolve_tts_engine_name(settings) == "minimaxi"
    assert resolve_voice_clone_engine_name(settings) == "stub"


def test_voice_engine_resolution_supports_fish_audio_aliases():
    settings = replace(
        build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store")),
        tts_engine="fish",
        voice_clone_provider="fish-audio",
        fish_audio_api_key="test-fish-key",
    )

    assert resolve_tts_engine_name(settings) == "fish_audio"
    assert resolve_voice_clone_engine_name(settings) == "fish_audio"


def test_pyannote_diarizer_uses_explicit_speaker_hints():
    settings = replace(
        build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store")),
        diarization_speakers_expected=3,
        diarization_min_speakers=2,
        diarization_max_speakers=5,
    )

    diarizer = PyannoteSpeakerDiarizer(settings)

    assert diarizer._build_diarization_kwargs() == {"num_speakers": 3}


def test_speaker_refiner_splits_merged_label_when_target_count_is_higher(tmp_path):
    settings = replace(
        build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store"),
        diarization_speakers_expected=2,
        speaker_refine_enabled=True,
        speaker_refine_min_segment_count=2,
        speaker_refine_min_duration_seconds=0.4,
        speaker_refine_distance_threshold=0.6,
    )
    refiner = SpeakerRefiner(settings)

    candidate_paths = []
    for index, frequency_hz in enumerate((160.0, 170.0, 260.0, 280.0), start=1):
        path = tmp_path / f"segment_{index}.wav"
        path.write_bytes(build_stub_wav_bytes(duration_seconds=0.6, frequency_hz=frequency_hz))
        candidate_paths.append(path)

    result = refiner.refine_segments(
        [
            SpeakerRefineCandidate(
                segment_id=f"segment-{index}",
                speaker_label="SPEAKER_00",
                audio_path=path,
                duration_seconds=0.6,
            )
            for index, path in enumerate(candidate_paths, start=1)
        ]
    )

    refined_labels = {label for label in result.speaker_labels_by_segment.values() if label}
    assert result.refined_speaker_count == 2
    assert result.applied_splits == 1
    assert len(refined_labels) == 2
    assert any(
        metadata.get("refinement_applied") is True
        for metadata in result.metadata_by_segment.values()
    )


def test_segment_optimizer_rebuilds_short_units_into_dubbing_sized_segments():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    optimizer = SegmentOptimizer(settings)
    current_segments = [
        SegmentationInputSegment(
            speaker_id="speaker-1",
            speaker_label="SPEAKER_00",
            start_seconds=0.0,
            end_seconds=1.4,
            overlap=False,
            metadata={},
        ),
        SegmentationInputSegment(
            speaker_id="speaker-1",
            speaker_label="SPEAKER_00",
            start_seconds=1.4,
            end_seconds=2.4,
            overlap=False,
            metadata={},
        ),
    ]
    speech_result = AssemblyAISpeechResult(
        transcript_id="speech-1",
        model_name="assemblyai:test",
        utterances=[
            AssemblyAIUtterance(
                speaker_label="A",
                start_seconds=0.0,
                end_seconds=2.35,
                text="Actually matters whether somebody's a good person. So how much?",
                confidence=0.9,
                words=[
                    {"text": "Actually", "start_seconds": 0.0, "end_seconds": 0.24},
                    {"text": "matters", "start_seconds": 0.24, "end_seconds": 0.72},
                    {"text": "whether", "start_seconds": 0.72, "end_seconds": 0.88},
                    {"text": "somebody's", "start_seconds": 0.88, "end_seconds": 1.12},
                    {"text": "a", "start_seconds": 1.12, "end_seconds": 1.18},
                    {"text": "good", "start_seconds": 1.18, "end_seconds": 1.28},
                    {"text": "person.", "start_seconds": 1.28, "end_seconds": 1.36},
                    {"text": "So", "start_seconds": 1.52, "end_seconds": 1.70},
                    {"text": "how", "start_seconds": 1.70, "end_seconds": 1.94},
                    {"text": "much?", "start_seconds": 1.94, "end_seconds": 2.35},
                ],
                metadata={},
            ),
        ],
        raw_response={},
    )

    result = optimizer.optimize(
        current_segments=current_segments,
        speech_result=speech_result,
        source_duration_seconds=2.4,
    )

    assert result.report["mode"] == "speech-guided"
    assert len(result.segments) <= 2
    assert all(
        (segment.end_seconds - segment.start_seconds) >= settings.diarization_min_segment_seconds
        for segment in result.segments
    )
    assert result.report["micro_segment_count"] == 0


def test_segment_optimizer_merges_cross_utterance_continuations():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    optimizer = SegmentOptimizer(settings)
    current_segments = [
        SegmentationInputSegment(
            speaker_id="speaker-1",
            speaker_label="A",
            start_seconds=0.0,
            end_seconds=5.0,
            overlap=False,
            metadata={},
        ),
    ]
    speech_result = AssemblyAISpeechResult(
        transcript_id="speech-2",
        model_name="assemblyai:test",
        utterances=[
            AssemblyAIUtterance(
                speaker_label="A",
                start_seconds=0.0,
                end_seconds=1.0,
                text="I thought he'd say",
                confidence=0.9,
                words=[
                    {"text": "I", "start_seconds": 0.0, "end_seconds": 0.1},
                    {"text": "thought", "start_seconds": 0.1, "end_seconds": 0.35},
                    {"text": "he'd", "start_seconds": 0.35, "end_seconds": 0.55},
                    {"text": "say", "start_seconds": 0.55, "end_seconds": 1.0},
                ],
                metadata={},
            ),
            AssemblyAIUtterance(
                speaker_label="A",
                start_seconds=1.2,
                end_seconds=2.8,
                text="maybe the Macintosh or",
                confidence=0.9,
                words=[
                    {"text": "maybe", "start_seconds": 1.2, "end_seconds": 1.5},
                    {"text": "the", "start_seconds": 1.5, "end_seconds": 1.65},
                    {"text": "Macintosh", "start_seconds": 1.65, "end_seconds": 2.35},
                    {"text": "or", "start_seconds": 2.35, "end_seconds": 2.8},
                ],
                metadata={},
            ),
            AssemblyAIUtterance(
                speaker_label="A",
                start_seconds=3.45,
                end_seconds=4.7,
                text="or maybe the iPhone.",
                confidence=0.9,
                words=[
                    {"text": "or", "start_seconds": 3.45, "end_seconds": 3.7},
                    {"text": "maybe", "start_seconds": 3.7, "end_seconds": 4.0},
                    {"text": "the", "start_seconds": 4.0, "end_seconds": 4.15},
                    {"text": "iPhone.", "start_seconds": 4.15, "end_seconds": 4.7},
                ],
                metadata={},
            ),
        ],
        raw_response={},
    )

    result = optimizer.optimize(
        current_segments=current_segments,
        speech_result=speech_result,
        source_duration_seconds=5.0,
    )

    assert result.report["mode"] == "speech-guided"
    assert result.report["micro_segment_count"] == 0
    assert any(segment.start_seconds <= 1.2 and segment.end_seconds >= 4.7 for segment in result.segments)
    assert all(abs(segment.end_seconds - 2.8) > 1e-6 for segment in result.segments)


def test_segment_optimizer_keeps_relative_clause_after_long_pause_with_head():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    optimizer = SegmentOptimizer(settings)
    current_segments = [
        SegmentationInputSegment(
            speaker_id="speaker-1",
            speaker_label="B",
            start_seconds=21.0,
            end_seconds=28.0,
            overlap=False,
            metadata={},
        ),
    ]
    speech_result = AssemblyAISpeechResult(
        transcript_id="speech-3",
        model_name="assemblyai:test",
        utterances=[
            AssemblyAIUtterance(
                speaker_label="B",
                start_seconds=23.364,
                end_seconds=27.935,
                text="The best thing I ever created was the team that made those products.",
                confidence=0.97,
                words=[
                    {"text": "The", "start_seconds": 23.364, "end_seconds": 23.461},
                    {"text": "best", "start_seconds": 23.525, "end_seconds": 23.765},
                    {"text": "thing", "start_seconds": 23.765, "end_seconds": 23.894},
                    {"text": "I", "start_seconds": 24.006, "end_seconds": 24.166},
                    {"text": "ever", "start_seconds": 24.166, "end_seconds": 24.503},
                    {"text": "created", "start_seconds": 24.631, "end_seconds": 24.936},
                    {"text": "was", "start_seconds": 24.952, "end_seconds": 25.016},
                    {"text": "the", "start_seconds": 25.128, "end_seconds": 25.241},
                    {"text": "team", "start_seconds": 25.353, "end_seconds": 25.513},
                    {"text": "that", "start_seconds": 26.572, "end_seconds": 26.812},
                    {"text": "made", "start_seconds": 26.812, "end_seconds": 27.053},
                    {"text": "those", "start_seconds": 27.053, "end_seconds": 27.261},
                    {"text": "products.", "start_seconds": 27.438, "end_seconds": 27.935},
                ],
                metadata={},
            ),
        ],
        raw_response={},
    )

    result = optimizer.optimize(
        current_segments=current_segments,
        speech_result=speech_result,
        source_duration_seconds=28.0,
    )

    assert result.report["mode"] == "speech-guided"
    assert len(result.segments) == 1
    assert result.segments[0].start_seconds == 23.364
    assert result.segments[0].end_seconds == 27.935


def test_segment_optimizer_merges_short_multilingual_tail_after_pause():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    optimizer = SegmentOptimizer(settings)
    current_segments = [
        SegmentationInputSegment(
            speaker_id="speaker-1",
            speaker_label="B",
            start_seconds=0.0,
            end_seconds=6.0,
            overlap=False,
            metadata={},
        ),
    ]
    speech_result = AssemblyAISpeechResult(
        transcript_id="speech-4",
        model_name="assemblyai:test",
        utterances=[
            AssemblyAIUtterance(
                speaker_label="B",
                start_seconds=0.0,
                end_seconds=3.8,
                text="我做过最好的东西是那个团队打造",
                confidence=0.97,
                words=[
                    {"text": "我", "start_seconds": 0.0, "end_seconds": 0.2},
                    {"text": "做过", "start_seconds": 0.2, "end_seconds": 0.6},
                    {"text": "最好", "start_seconds": 0.6, "end_seconds": 1.0},
                    {"text": "的", "start_seconds": 1.0, "end_seconds": 1.2},
                    {"text": "东西", "start_seconds": 1.2, "end_seconds": 1.6},
                    {"text": "是", "start_seconds": 1.6, "end_seconds": 1.8},
                    {"text": "那个", "start_seconds": 1.8, "end_seconds": 2.2},
                    {"text": "团队", "start_seconds": 2.2, "end_seconds": 2.6},
                    {"text": "打造", "start_seconds": 2.6, "end_seconds": 3.8},
                    {"text": "的", "start_seconds": 4.85, "end_seconds": 5.0},
                    {"text": "产品", "start_seconds": 5.0, "end_seconds": 5.5},
                ],
                metadata={},
            ),
        ],
        raw_response={},
    )

    result = optimizer.optimize(
        current_segments=current_segments,
        speech_result=speech_result,
        source_duration_seconds=6.0,
    )

    assert result.report["mode"] == "speech-guided"
    assert len(result.segments) == 1
    assert result.segments[0].start_seconds == 0.0
    assert result.segments[0].end_seconds == 5.5


def test_segment_optimizer_keeps_pre_normalized_word_timestamps_beyond_100_seconds():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    optimizer = SegmentOptimizer(settings)
    current_segments = [
        SegmentationInputSegment(
            speaker_id="speaker-1",
            speaker_label="SPEAKER_01",
            start_seconds=98.0,
            end_seconds=113.0,
            overlap=False,
            metadata={},
        ),
    ]
    speech_result = AssemblyAISpeechResult(
        transcript_id="speech-pre-normalized-100s",
        model_name="assemblyai:test",
        utterances=[
            AssemblyAIUtterance(
                speaker_label="A",
                start_seconds=98.043,
                end_seconds=112.49,
                text='Or looked at your friends\' lives and thought, "Why do they have all the luck?" But that way of thinking is eating away at your mental strength.',
                confidence=0.95,
                words=[
                    {"text": "Or", "start_seconds": 98.043, "end_seconds": 98.22},
                    {"text": "looked", "start_seconds": 98.22, "end_seconds": 98.604},
                    {"text": "at", "start_seconds": 98.604, "end_seconds": 98.86},
                    {"text": "your", "start_seconds": 98.86, "end_seconds": 99.005},
                    {"text": "friends'", "start_seconds": 99.005, "end_seconds": 99.421},
                    {"text": "But", "start_seconds": 109.923, "end_seconds": 110.003},
                    {"text": "that", "start_seconds": 110.003, "end_seconds": 110.179},
                    {"text": "way", "start_seconds": 110.179, "end_seconds": 110.276},
                    {"text": "of", "start_seconds": 110.388, "end_seconds": 110.468},
                    {"text": "thinking", "start_seconds": 110.468, "end_seconds": 110.853},
                    {"text": "is", "start_seconds": 111.046, "end_seconds": 111.094},
                    {"text": "eating", "start_seconds": 111.351, "end_seconds": 111.495},
                    {"text": "away", "start_seconds": 111.591, "end_seconds": 111.848},
                    {"text": "at", "start_seconds": 111.848, "end_seconds": 111.993},
                    {"text": "your", "start_seconds": 111.993, "end_seconds": 112.105},
                    {"text": "mental", "start_seconds": 112.153, "end_seconds": 112.49},
                ],
                metadata={},
            ),
        ],
        raw_response={},
    )

    result = optimizer.optimize(
        current_segments=current_segments,
        speech_result=speech_result,
        source_duration_seconds=113.0,
    )

    assert result.report["mode"] == "speech-guided"
    assert result.segments
    assert max(segment.end_seconds for segment in result.segments) > 110.0
    assert all(segment.end_seconds > segment.start_seconds for segment in result.segments)


def test_segment_optimizer_normalize_word_preserves_existing_second_offsets_past_100_seconds():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    optimizer = SegmentOptimizer(settings)

    normalized = optimizer._normalize_word(  # type: ignore[attr-defined]
        {"text": "thinking", "start_seconds": 110.468, "end_seconds": 110.853}
    )

    assert normalized is not None
    assert normalized["start_seconds"] == 110.468
    assert normalized["end_seconds"] == 110.853


def test_segment_optimizer_splits_long_chinese_utterance_and_rejoins_short_tail_continuation():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    optimizer = SegmentOptimizer(settings)
    current_segments = [
        SegmentationInputSegment(
            speaker_id="speaker-1",
            speaker_label="SPEAKER_01",
            start_seconds=0.228,
            end_seconds=9.333,
            overlap=False,
            metadata={},
        ),
        SegmentationInputSegment(
            speaker_id="speaker-2",
            speaker_label="SPEAKER_02",
            start_seconds=9.333,
            end_seconds=11.375,
            overlap=False,
            metadata={},
        ),
    ]
    speech_result = AssemblyAISpeechResult(
        transcript_id="speech-zh-case",
        model_name="assemblyai:test",
        utterances=[
            AssemblyAIUtterance(
                speaker_label="A",
                start_seconds=0.228,
                end_seconds=9.333,
                text="考试 结束 耶过 了 终于 过 了 你 知道 吗 考官 我 这 是 第六次 考试 了 这次",
                confidence=0.95,
                words=[
                    {"text": "考试", "start_seconds": 0.23, "end_seconds": 0.75},
                    {"text": "结束", "start_seconds": 0.75, "end_seconds": 1.47},
                    {"text": "耶过", "start_seconds": 1.47, "end_seconds": 2.89},
                    {"text": "了", "start_seconds": 2.89, "end_seconds": 3.57},
                    {"text": "终于", "start_seconds": 3.57, "end_seconds": 4.09},
                    {"text": "过", "start_seconds": 4.09, "end_seconds": 4.29},
                    {"text": "了", "start_seconds": 4.29, "end_seconds": 4.83},
                    {"text": "你", "start_seconds": 4.83, "end_seconds": 4.97},
                    {"text": "知道", "start_seconds": 4.97, "end_seconds": 5.19},
                    {"text": "吗", "start_seconds": 5.19, "end_seconds": 5.37},
                    {"text": "考官", "start_seconds": 5.37, "end_seconds": 6.13},
                    {"text": "我", "start_seconds": 6.13, "end_seconds": 6.29},
                    {"text": "这", "start_seconds": 6.29, "end_seconds": 6.41},
                    {"text": "是", "start_seconds": 6.41, "end_seconds": 6.57},
                    {"text": "第六次", "start_seconds": 6.57, "end_seconds": 7.17},
                    {"text": "考试", "start_seconds": 7.17, "end_seconds": 7.69},
                    {"text": "了", "start_seconds": 7.69, "end_seconds": 9.05},
                    {"text": "这次", "start_seconds": 9.05, "end_seconds": 9.33},
                ],
                metadata={},
            ),
            AssemblyAIUtterance(
                speaker_label="B",
                start_seconds=9.333,
                end_seconds=11.375,
                text="不过 我 就 不 知道 哪一年 再考 了",
                confidence=0.95,
                words=[
                    {"text": "不过", "start_seconds": 9.33, "end_seconds": 9.85},
                    {"text": "我", "start_seconds": 9.85, "end_seconds": 9.95},
                    {"text": "就", "start_seconds": 9.95, "end_seconds": 10.31},
                    {"text": "不", "start_seconds": 10.31, "end_seconds": 10.39},
                    {"text": "知道", "start_seconds": 10.39, "end_seconds": 10.71},
                    {"text": "哪一年", "start_seconds": 10.71, "end_seconds": 10.99},
                    {"text": "再考", "start_seconds": 10.99, "end_seconds": 11.36},
                    {"text": "了", "start_seconds": 11.36, "end_seconds": 11.38},
                ],
                metadata={},
            ),
        ],
        raw_response={},
    )

    result = optimizer.optimize(
        current_segments=current_segments,
        speech_result=speech_result,
        source_duration_seconds=11.375,
    )

    spans = [(segment.start_seconds, segment.end_seconds, segment.speaker_id) for segment in result.segments]
    assert len(result.segments) >= 4
    assert any(abs(start - 0.23) < 0.02 and abs(end - 1.47) < 0.02 for start, end, _ in spans)
    assert any(abs(start - 1.47) < 0.02 and abs(end - 4.83) < 0.02 for start, end, _ in spans)
    assert any(abs(start - 4.83) < 0.02 and abs(end - 9.05) < 0.02 for start, end, _ in spans)
    assert any(abs(start - 9.05) < 0.02 and abs(end - 11.38) < 0.03 for start, end, _ in spans)


def test_segment_optimizer_prefers_clean_non_overlap_support_for_speaker_mapping():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    optimizer = SegmentOptimizer(settings)
    current_segments = [
        SegmentationInputSegment(
            speaker_id="speaker-main",
            speaker_label="SPEAKER_01",
            start_seconds=9.008,
            end_seconds=9.808,
            overlap=False,
            metadata={},
        ),
        SegmentationInputSegment(
            speaker_id="speaker-main",
            speaker_label="SPEAKER_01",
            start_seconds=9.481,
            end_seconds=10.281,
            overlap=True,
            metadata={},
        ),
        SegmentationInputSegment(
            speaker_id="speaker-main",
            speaker_label="SPEAKER_01",
            start_seconds=9.616,
            end_seconds=10.416,
            overlap=True,
            metadata={},
        ),
        SegmentationInputSegment(
            speaker_id="speaker-interjection",
            speaker_label="SPEAKER_02",
            start_seconds=9.447,
            end_seconds=10.247,
            overlap=True,
            metadata={},
        ),
        SegmentationInputSegment(
            speaker_id="speaker-interjection",
            speaker_label="SPEAKER_02",
            start_seconds=9.498,
            end_seconds=10.298,
            overlap=True,
            metadata={},
        ),
        SegmentationInputSegment(
            speaker_id="speaker-interjection",
            speaker_label="SPEAKER_02",
            start_seconds=9.903,
            end_seconds=11.59,
            overlap=True,
            metadata={},
        ),
    ]
    speech_result = AssemblyAISpeechResult(
        transcript_id="speech-overlap-map",
        model_name="assemblyai:test",
        utterances=[
            AssemblyAIUtterance(
                speaker_label=None,
                start_seconds=9.053,
                end_seconds=11.375,
                text="这次 不过 我 就 不 知道 哪一年 再考 了",
                confidence=0.95,
                words=[
                    {"text": "这次", "start_seconds": 9.05, "end_seconds": 9.33},
                    {"text": "不过", "start_seconds": 9.33, "end_seconds": 9.85},
                    {"text": "我", "start_seconds": 9.85, "end_seconds": 9.95},
                    {"text": "就", "start_seconds": 9.95, "end_seconds": 10.31},
                    {"text": "不", "start_seconds": 10.31, "end_seconds": 10.39},
                    {"text": "知道", "start_seconds": 10.39, "end_seconds": 10.71},
                    {"text": "哪一年", "start_seconds": 10.71, "end_seconds": 10.99},
                    {"text": "再考", "start_seconds": 10.99, "end_seconds": 11.36},
                    {"text": "了", "start_seconds": 11.36, "end_seconds": 11.38},
                ],
                metadata={},
            ),
        ],
        raw_response={},
    )

    result = optimizer.optimize(
        current_segments=current_segments,
        speech_result=speech_result,
        source_duration_seconds=11.375,
    )

    assert len(result.segments) == 1
    assert result.segments[0].speaker_id == "speaker-main"


def test_conservative_correction_guard_reverts_low_overlap_rewrite():
    corrected_text, notes = _apply_conservative_correction_guard(
        source_text="请 回 中心 打印 成绩单 下车时 请 注意 最后 方来车",
        corrected_text="请 回 中心 打印 成绩单 下车时 请 注意 右边 来车",
        confidence_note="high_confidence_change",
        notes="standard safety phrase",
    )

    assert corrected_text == "请 回 中心 打印 成绩单 下车时 请 注意 最后 方来车"
    assert notes["accepted"] is False
    assert notes["reason"] == "low_overlap_rewrite_reverted"


def test_voice_clone_can_fallback_without_changing_tts_engine():
    settings = replace(
        build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store")),
        tts_engine="minimaxi",
        voice_clone_provider="inherit",
        minimaxi_api_key="test-minimaxi-key",
    )

    assert resolve_tts_engine_name(settings) == "minimaxi"
    assert resolve_voice_clone_engine_name(settings) == "minimaxi"


def test_engine_backed_voice_onboarder_falls_back_on_clone_error():
    settings = replace(
        build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store")),
        voice_clone_hard_fail=False,
    )
    onboarder = EngineBackedVoiceOnboarder(settings, FailingCloneEngine())

    result = onboarder.onboard_speaker(
        speaker_id="speaker-12345678",
        speaker_label="SPEAKER_00",
        reference_audio_path=Path("/tmp/reference.wav"),
        reference_duration_seconds=12.0,
        preview_text="hello there",
        existing_profile={"voice_id": "male-qn-qingse"},
    )

    assert result.provider == "catalog"
    assert result.status == "fallback"
    assert result.voice_id == "male-qn-qingse"
    assert result.metadata["fallback_from_engine"] == "failing-clone"
    assert "balance" in result.metadata["fallback_error"]


def test_parse_json_object_from_text_handles_reasoning_and_fenced_json():
    response = """
<think>
some reasoning here
</think>

```json
{
  "corrected_text": "过了，终于过了，你知道吗，这科我这是第六次考试了",
  "confidence_note": "high",
  "notes": ["one", "two"]
}
```
""".strip()

    parsed = parse_json_object_from_text(response)

    assert parsed["corrected_text"].startswith("过了")
    assert parsed["confidence_note"] == "high"
    assert parsed["notes"] == ["one", "two"]


def test_parse_json_object_from_text_handles_bare_keys_inside_reasoning():
    response = """
<think>
reasoning

{
  translated_text: "World's Art",
  timing_strategy: "Single impact phrase delivered with slight pause at end",
  notes: "Likely a mystical or fantasy term."
}
</think>
""".strip()

    parsed = parse_json_object_from_text(response)

    assert parsed["translated_text"] == "World's Art"
    assert parsed["timing_strategy"].startswith("Single impact phrase")
    assert parsed["notes"].startswith("Likely")


def test_parse_json_object_from_text_repairs_unescaped_quotes_inside_value():
    response = """
<think>
reasoning
</think>

```json
{
  "translated_text": "我曾问史蒂夫·乔布斯，你创造过最好的产品是什么。他说："不，那些产品很难做。我创造过的最好的东西，是做出那些产品的团队。"",
  "timing_strategy": "Keep the contrast between products and team clear.",
  "notes": "Direct quote includes raw double quotes from the model."
}
```
""".strip()

    parsed = parse_json_object_from_text(response)

    assert '他说："不，那些产品很难做。' in parsed["translated_text"]
    assert parsed["translated_text"].endswith("团队。\"")
    assert parsed["timing_strategy"].startswith("Keep the contrast")


def test_parse_json_object_from_text_repairs_numeric_value_with_trailing_prose():
    response = """
```json
{
  "translated_text": "也许是Macintosh或",
  "timing_strategy": "Keep the phrase clipped and unfinished.",
  "phrase_count_hint": 1 short phrase, 4 words total.,
  "notes": "Trailing prose leaked into a numeric field."
}
```
""".strip()

    parsed = parse_json_object_from_text(response)

    assert parsed["translated_text"] == "也许是Macintosh或"
    assert parsed["phrase_count_hint"] == 1
    assert parsed["notes"].startswith("Trailing prose")


def test_blank_segment_short_circuits_correction_and_translation():
    corrector = StubTranscriptCorrector()
    translator = StubTranslator()

    correction = corrector.correct(
        source_text="",
        source_language="zh",
        segment_duration_seconds=3.65,
        speaker_label="SPEAKER_00",
    )
    translation = translator.translate(
        source_text=correction.corrected_text,
        source_language="zh",
        target_language="en",
        segment_duration_seconds=3.65,
    )

    assert correction.corrected_text == ""
    assert correction.notes["skip_reason"] == "empty_source_text"
    assert translation.translated_text == ""
    assert translation.notes["skip_reason"] == "empty_source_text"


def test_translation_guidance_uses_source_pauses_and_expression_features():
    guidance = _build_translation_guidance(
        pause_aware=True,
        pause_boundary_ms=320,
        max_phrase_words=7,
        source_words=[
            {"word": "hello", "start_seconds": 0.0, "end_seconds": 0.2},
            {"word": "there", "start_seconds": 0.22, "end_seconds": 0.45},
            {"word": "again", "start_seconds": 0.9, "end_seconds": 1.15},
        ],
        expression_features={"pause_leading_ms": 120, "pause_trailing_ms": 210, "speaking_rate_wps": 2.8},
        segment_duration_seconds=1.6,
    )

    assert guidance["phrase_count_hint"] == 2
    assert guidance["pause_count_hint"] == 1
    assert guidance["pause_durations_ms"] == [450]
    assert guidance["leading_pause_ms"] == 120
    assert guidance["trailing_pause_ms"] == 210
    assert guidance["max_phrase_words"] == 7


def test_stub_translation_carries_pause_shaping_notes():
    translator = StubTranslator()

    result = translator.translate(
        source_text="hello there again",
        source_language="en",
        target_language="zh",
        segment_duration_seconds=1.6,
        source_words=[
            {"word": "hello", "start_seconds": 0.0, "end_seconds": 0.2},
            {"word": "there", "start_seconds": 0.22, "end_seconds": 0.45},
            {"word": "again", "start_seconds": 0.9, "end_seconds": 1.15},
        ],
        expression_features={"pause_leading_ms": 100, "pause_trailing_ms": 180},
    )

    assert result.translated_text.startswith("[zh] hello there again")
    assert result.notes["pause_strategy"] == "follow-source-punctuation"
    assert result.notes["phrase_count_hint"] == 2
    assert result.notes["pause_durations_ms"] == [450]


def test_build_translation_context_package_uses_canonical_scene_context():
    from voxdubbing.infrastructure.canonical import (
        CanonicalJobUnderstanding,
        CanonicalMedia,
        CanonicalSegment,
        CanonicalSpeaker,
        CanonicalUtterance,
    )

    canonical = CanonicalJobUnderstanding(
        job_id="job-2",
        source_language="en",
        target_language="zh",
        profile="demo",
        media=CanonicalMedia(duration_seconds=8.0),
        speakers=[
            CanonicalSpeaker(
                speaker_id="speaker-1",
                display_label="SPEAKER_00",
                demographic_hints={"voice_family_hint": "low_male_like", "delivery_hint": "warm"},
            ),
            CanonicalSpeaker(
                speaker_id="speaker-2",
                display_label="SPEAKER_01",
                demographic_hints={"voice_family_hint": "mid_female_like", "delivery_hint": "emphatic"},
            ),
        ],
        words=[],
        utterances=[
            CanonicalUtterance(
                utterance_id="utt-1",
                speaker_id="speaker-1",
                start_seconds=0.0,
                end_seconds=1.0,
                text="Hello there.",
            ),
            CanonicalUtterance(
                utterance_id="utt-2",
                speaker_id="speaker-2",
                start_seconds=1.1,
                end_seconds=2.0,
                text="Nice to meet you.",
            ),
        ],
        segments=[
            CanonicalSegment(
                segment_id="seg-1",
                speaker_id="speaker-1",
                start_seconds=0.0,
                end_seconds=1.0,
                utterance_ids=["utt-1"],
                text_raw="Hello there.",
                text_corrected="Hello there.",
            ),
            CanonicalSegment(
                segment_id="seg-2",
                speaker_id="speaker-2",
                start_seconds=1.1,
                end_seconds=2.0,
                utterance_ids=["utt-2"],
                text_raw="Nice to meet you.",
                text_corrected="Nice to meet you.",
            ),
        ],
        paragraphs=[
            {
                "paragraph_id": "paragraph:0",
                "start_seconds": 0.0,
                "end_seconds": 2.0,
                "speaker_ids": ["speaker-1", "speaker-2"],
                "utterance_ids": ["utt-1", "utt-2"],
                "text": "Hello there. Nice to meet you.",
            }
        ],
        conversation_windows=[
            {
                "window_id": "conversation:0",
                "start_seconds": 0.0,
                "end_seconds": 2.0,
                "paragraph_ids": ["paragraph:0"],
                "speaker_ids": ["speaker-1", "speaker-2"],
                "paragraph_count": 1,
            }
        ],
        entities=[{"text": "Alice"}],
    )

    context = build_translation_context_package(canonical, segment_id="seg-2")

    assert context["scene"]["speaker_count"] == 2
    assert context["target_segment"]["segment_id"] == "seg-2"
    assert context["target_speaker"]["voice_family_hint"] == "mid_female_like"
    assert len(context["local_context_segments"]) == 2
    assert context["paragraph_context"]["text"] == "Hello there. Nice to meet you."
    assert context["scene_entities"][0]["text"] == "Alice"


def test_stub_translation_marks_context_usage_when_context_package_is_present():
    translator = StubTranslator()

    result = translator.translate(
        source_text="hello there again",
        source_language="en",
        target_language="zh",
        segment_duration_seconds=1.6,
        source_words=[
            {"word": "hello", "start_seconds": 0.0, "end_seconds": 0.2},
            {"word": "there", "start_seconds": 0.22, "end_seconds": 0.45},
            {"word": "again", "start_seconds": 0.9, "end_seconds": 1.15},
        ],
        expression_features={"pause_leading_ms": 100, "pause_trailing_ms": 180},
        context_package={"scene": {"speaker_count": 2}, "target_speaker": {"voice_family_hint": "low_male_like"}},
    )

    assert result.notes["context_used"] is True
    assert result.notes["context_summary"]["available"] is True
    assert result.notes["context_summary"]["speaker_count"] == 2


def test_concatenate_reference_audio_asset_is_created_and_voice_profile_is_onboarded(tmp_path, monkeypatch):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"

    monkeypatch.setenv("VOXDUBBING_DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VOXDUBBING_STORAGE_ROOT", str(storage_root))
    monkeypatch.setenv("VOXDUBBING_FFMPEG_PATH", "ffmpeg")
    monkeypatch.setenv("VOXDUBBING_FFPROBE_PATH", "ffprobe")
    monkeypatch.setenv("VOXDUBBING_SPEECH_PROVIDER", "local")

    settings = replace(
        build_test_settings(db_path, storage_root),
        tts_voice_mode="clone",
        tts_clone_min_reference_seconds=1.0,
        tts_clone_max_reference_seconds=6.0,
    )
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        voice_onboarder=StubVoiceOnboarder(),
        tts_provider=StubTTSProvider(),
    )
    while worker.run_once():
        pass

    with session_factory() as session:
        detail = get_job_detail(session, job_id)
        assert detail is not None
        assert any(asset.kind == "SPEAKER_REFERENCE_AUDIO" for asset in detail.assets)
        assert all(speaker.voice_profile is not None for speaker in detail.speakers)
        assert all(speaker.voice_profile["voice_origin"] == "stub-clone" for speaker in detail.speakers)
        assert all(speaker.voice_profile["onboarding_status"] == "ready" for speaker in detail.speakers)
        assert all(speaker.voice_profile["voice_id"].startswith("clone-") for speaker in detail.speakers)


def test_tts_voice_setting_uses_expression_features():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))

    voice_setting = _build_voice_setting(
        settings,
        {
            "speaking_rate_wps": 3.8,
            "intensity_hint": "strong",
            "emotion_hint": "excited",
            "pitch_range_hz": 120.0,
        },
        {
            "voice_id": "female-yujie",
            "speed_bias": 0.03,
            "volume_bias": 0.02,
            "pitch_bias": 2,
        },
    )

    assert voice_setting["voice_id"] == "female-yujie"
    assert voice_setting["speed"] > 1.0
    assert voice_setting["vol"] > 1.0
    assert voice_setting["pitch"] >= 3
    assert voice_setting["emotion"] == "happy"


def test_tts_voice_setting_applies_style_adjustment_deltas():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))

    voice_setting = _build_voice_setting(
        settings,
        {
            "emotion_hint": "somber",
            "intensity_hint": "quiet",
            "style_speed_delta": -0.04,
            "style_volume_delta": -0.03,
            "style_pitch_delta": -1,
        },
        {
            "voice_id": "male-qn-qingse",
            "speed_bias": 0.02,
            "volume_bias": 0.01,
            "pitch_bias": 2,
        },
    )

    assert voice_setting["voice_id"] == "male-qn-qingse"
    assert voice_setting["speed"] == 0.98
    assert voice_setting["vol"] == 0.93
    assert voice_setting["pitch"] == 1
    assert voice_setting["emotion"] == "sad"


def test_stub_tts_provider_returns_playable_wav_for_nonempty_text():
    provider = StubTTSProvider()

    result = provider.synthesize(
        text="hello world",
        target_language="en",
        expression_features={"emotion_hint": "warm"},
        speaker_profile={"voice_id": "female-yujie"},
        segment_duration_seconds=0.6,
    )

    assert result.file_extension == "wav"
    assert result.voice_profile == "demo:female-yujie:warm"
    assert len(result.audio_bytes) > 44


def test_build_tts_context_package_uses_canonical_scene_context():
    from voxdubbing.infrastructure.canonical import (
        CanonicalJobUnderstanding,
        CanonicalMedia,
        CanonicalSegment,
        CanonicalSpeaker,
        CanonicalUtterance,
    )

    canonical = CanonicalJobUnderstanding(
        job_id="job-3",
        source_language="en",
        target_language="zh",
        profile="demo",
        media=CanonicalMedia(duration_seconds=8.0),
        speakers=[
            CanonicalSpeaker(
                speaker_id="speaker-1",
                display_label="SPEAKER_00",
                demographic_hints={"voice_family_hint": "low_male_like", "delivery_hint": "warm"},
            ),
            CanonicalSpeaker(
                speaker_id="speaker-2",
                display_label="SPEAKER_01",
                demographic_hints={"voice_family_hint": "mid_female_like", "delivery_hint": "emphatic"},
            ),
        ],
        words=[],
        utterances=[
            CanonicalUtterance(
                utterance_id="utt-1",
                speaker_id="speaker-1",
                start_seconds=0.0,
                end_seconds=1.0,
                text="Hello there.",
            ),
            CanonicalUtterance(
                utterance_id="utt-2",
                speaker_id="speaker-2",
                start_seconds=1.1,
                end_seconds=2.0,
                text="Nice to meet you.",
            ),
        ],
        segments=[
            CanonicalSegment(
                segment_id="seg-1",
                speaker_id="speaker-1",
                start_seconds=0.0,
                end_seconds=1.0,
                utterance_ids=["utt-1"],
                translated_text="[zh] Hello there.",
            ),
            CanonicalSegment(
                segment_id="seg-2",
                speaker_id="speaker-2",
                start_seconds=1.1,
                end_seconds=2.0,
                utterance_ids=["utt-2"],
                translated_text="[zh] Nice to meet you.",
                diagnostics={"review_reasons": ["segment_overlap"]},
            ),
        ],
        paragraphs=[
            {
                "paragraph_id": "paragraph:0",
                "start_seconds": 0.0,
                "end_seconds": 2.0,
                "speaker_ids": ["speaker-1", "speaker-2"],
                "utterance_ids": ["utt-1", "utt-2"],
                "text": "Hello there. Nice to meet you.",
            }
        ],
        conversation_windows=[
            {
                "window_id": "conversation:0",
                "start_seconds": 0.0,
                "end_seconds": 2.0,
                "paragraph_ids": ["paragraph:0"],
                "speaker_ids": ["speaker-1", "speaker-2"],
                "paragraph_count": 1,
            }
        ],
    )

    context = build_tts_context_package(canonical, segment_id="seg-2")

    assert context["scene"]["speaker_count"] == 2
    assert context["target_speaker"]["voice_family_hint"] == "mid_female_like"
    assert context["target_segment"]["review_reasons"] == ["segment_overlap"]
    assert len(context["nearby_segments"]) == 2


def test_build_dialogue_tts_batches_creates_fish_dialogue_payloads():
    from voxdubbing.infrastructure.canonical import CanonicalJobUnderstanding, CanonicalMedia, CanonicalSegment, CanonicalSpeaker

    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    settings = replace(settings, tts_synthesis_mode="dialogue")
    canonical = CanonicalJobUnderstanding(
        job_id="job-dialogue",
        source_language="en",
        target_language="zh",
        profile="demo",
        media=CanonicalMedia(duration_seconds=6.0),
        speakers=[
            CanonicalSpeaker(
                speaker_id="speaker-1",
                display_label="SPEAKER_00",
                voice_profile={"voice_id": "male-qn-qingse"},
            ),
            CanonicalSpeaker(
                speaker_id="speaker-2",
                display_label="SPEAKER_01",
                voice_profile={"voice_id": "female-yujie"},
            ),
        ],
        words=[],
        utterances=[],
        segments=[
            CanonicalSegment(
                segment_id="seg-1",
                speaker_id="speaker-1",
                start_seconds=0.0,
                end_seconds=1.0,
                translated_text="Hello there.",
                expression_summary={"emotion_hint": "warm", "fish_emotion_hint": "empathetic", "tone_hint": "soft tone"},
            ),
            CanonicalSegment(
                segment_id="seg-2",
                speaker_id="speaker-2",
                start_seconds=1.1,
                end_seconds=2.0,
                translated_text="Nice to meet you.",
                expression_summary={"emotion_hint": "emphatic", "fish_emotion_hint": "confident"},
            ),
        ],
        paragraphs=[{"paragraph_id": "paragraph:0", "utterance_ids": [], "speaker_ids": ["speaker-1", "speaker-2"], "start_seconds": 0.0, "end_seconds": 2.0, "text": "Hello there. Nice to meet you."}],
        conversation_windows=[{"window_id": "conversation:0", "paragraph_ids": ["paragraph:0"], "speaker_ids": ["speaker-1", "speaker-2"], "start_seconds": 0.0, "end_seconds": 2.0, "paragraph_count": 1}],
    )

    batches = build_dialogue_tts_batches(canonical, settings=settings)

    assert len(batches) == 1
    assert batches[0].speaker_reference_ids == ["fish-speaker-a", "fish-speaker-b"]
    assert "<|speaker:0|>" in batches[0].text
    assert "<|speaker:1|>" in batches[0].text
    assert "[empathetic]" in batches[0].text
    assert "[soft tone]" in batches[0].text
    assert "[confident]" in batches[0].text


def test_build_dialogue_tts_batches_allows_blank_fish_reference_ids():
    from voxdubbing.infrastructure.canonical import CanonicalJobUnderstanding, CanonicalMedia, CanonicalSegment, CanonicalSpeaker

    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    settings = replace(settings, tts_synthesis_mode="dialogue", fish_audio_reference_ids=())
    canonical = CanonicalJobUnderstanding(
        job_id="job-dialogue-blank-refs",
        source_language="en",
        target_language="zh",
        profile="demo",
        media=CanonicalMedia(duration_seconds=4.0),
        speakers=[
            CanonicalSpeaker(
                speaker_id="speaker-1",
                display_label="SPEAKER_00",
                voice_profile={"voice_id": "male-qn-qingse", "voice_origin": "catalog"},
            ),
            CanonicalSpeaker(
                speaker_id="speaker-2",
                display_label="SPEAKER_01",
                voice_profile={"voice_id": "female-yujie", "voice_origin": "catalog"},
            ),
        ],
        words=[],
        utterances=[],
        segments=[
            CanonicalSegment(
                segment_id="seg-1",
                speaker_id="speaker-1",
                start_seconds=0.0,
                end_seconds=1.0,
                translated_text="Hello there.",
                expression_summary={"emotion_hint": "warm"},
            ),
            CanonicalSegment(
                segment_id="seg-2",
                speaker_id="speaker-2",
                start_seconds=1.1,
                end_seconds=2.0,
                translated_text="Nice to meet you.",
                expression_summary={"emotion_hint": "emphatic"},
            ),
        ],
        paragraphs=[{"paragraph_id": "paragraph:0", "utterance_ids": [], "speaker_ids": ["speaker-1", "speaker-2"], "start_seconds": 0.0, "end_seconds": 2.0, "text": "Hello there. Nice to meet you."}],
        conversation_windows=[{"window_id": "conversation:0", "paragraph_ids": ["paragraph:0"], "speaker_ids": ["speaker-1", "speaker-2"], "start_seconds": 0.0, "end_seconds": 2.0, "paragraph_count": 1}],
    )

    batches = build_dialogue_tts_batches(canonical, settings=settings)

    assert len(batches) == 1
    assert batches[0].speaker_reference_ids == []
    assert all(speaker["reference_id"] is None for speaker in batches[0].speaker_map)


def test_build_dialogue_tts_batches_creates_orphan_fallback_batch():
    from voxdubbing.infrastructure.canonical import CanonicalJobUnderstanding, CanonicalMedia, CanonicalSegment, CanonicalSpeaker

    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    settings = replace(settings, tts_synthesis_mode="dialogue", fish_audio_reference_ids=())
    canonical = CanonicalJobUnderstanding(
        job_id="job-dialogue-orphan",
        source_language="en",
        target_language="zh",
        profile="demo",
        media=CanonicalMedia(duration_seconds=6.0),
        speakers=[
            CanonicalSpeaker(
                speaker_id="speaker-1",
                display_label="SPEAKER_00",
                voice_profile={"voice_id": "male-qn-qingse", "voice_origin": "catalog"},
            ),
        ],
        words=[],
        utterances=[],
        segments=[
            CanonicalSegment(
                segment_id="seg-covered",
                speaker_id="speaker-1",
                start_seconds=0.0,
                end_seconds=1.0,
                utterance_ids=["utt-1"],
                translated_text="Hello there.",
                expression_summary={"emotion_hint": "warm"},
            ),
            CanonicalSegment(
                segment_id="seg-orphan",
                speaker_id="speaker-1",
                start_seconds=5.0,
                end_seconds=6.0,
                translated_text="Goodbye now.",
                expression_summary={"emotion_hint": "neutral"},
            ),
        ],
        paragraphs=[{"paragraph_id": "paragraph:0", "utterance_ids": ["utt-1"], "speaker_ids": ["speaker-1"], "start_seconds": 0.0, "end_seconds": 1.0, "text": "Hello there."}],
        conversation_windows=[{"window_id": "conversation:0", "paragraph_ids": ["paragraph:0"], "speaker_ids": ["speaker-1"], "start_seconds": 0.0, "end_seconds": 1.0, "paragraph_count": 1}],
    )

    batches = build_dialogue_tts_batches(canonical, settings=settings)

    covered_ids = {segment_id for batch in batches for segment_id in batch.segment_ids}
    assert "seg-covered" in covered_ids
    assert "seg-orphan" in covered_ids
    assert any(batch.window_id.startswith("orphan:seg-orphan") for batch in batches)


def test_build_tts_plan_adjusts_voice_id_from_context_voice_family_hint():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))

    plan = build_tts_plan(
        text="hello world",
        target_language="en",
        expression_features={"emotion_hint": "warm"},
        speaker_profile={"voice_id": "female-yujie", "volume_bias": 0.02},
        context_package={
            "target_speaker": {"voice_family_hint": "low_male_like", "delivery_hint": "warm"},
            "target_segment": {"review_reasons": []},
        },
        settings=settings,
    )

    assert plan.speaker_profile["voice_id"].startswith("male")
    assert plan.expression_features["emotion_hint"] == "warm"
    assert plan.plan_notes["voice_family_hint"] == "low_male_like"


def test_build_tts_plan_adds_conservative_style_adjustments_from_context():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))

    plan = build_tts_plan(
        text="this line needs a little urgency",
        target_language="en",
        expression_features={
            "emotion_hint": "neutral",
            "intensity_hint": "quiet",
            "pause_leading_ms": 60,
            "pause_trailing_ms": 70,
        },
        speaker_profile={"voice_id": "male-qn-qingse"},
        context_package={
            "target_speaker": {"voice_family_hint": "mid_female_like", "delivery_hint": "emphatic", "pitch_band_hint": "high"},
            "target_segment": {"review_reasons": ["fit_too_long", "segment_overlap"]},
        },
        settings=settings,
    )

    assert plan.expression_features["emotion_hint"] == "emphatic"
    assert plan.expression_features["style_speed_delta"] > 0.0
    assert plan.expression_features["style_volume_delta"] < 0.0
    assert plan.expression_features["style_pitch_delta"] >= 1
    assert "fit:too_long" in plan.plan_notes["style_adjustments"]["sources"]
    assert "scene:overlap" in plan.plan_notes["style_adjustments"]["sources"]


def test_build_tts_plan_uses_tone_hint_for_style_adjustments():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))

    plan = build_tts_plan(
        text="keep this secret",
        target_language="en",
        expression_features={
            "emotion_hint": "warm",
            "intensity_hint": "quiet",
            "tone_hint": "whispering",
        },
        speaker_profile={"voice_id": "female-yujie"},
        context_package={
            "target_speaker": {"voice_family_hint": "mid_female_like", "delivery_hint": "warm"},
            "target_segment": {"review_reasons": []},
        },
        settings=settings,
    )

    assert plan.expression_features["style_volume_delta"] < 0.0
    assert "tone:whispering" in plan.plan_notes["style_adjustments"]["sources"]


def test_build_fish_expression_prefix_uses_documented_emotion_tone_and_effect_tags():
    prefix = build_fish_expression_prefix(
        {
            "fish_emotion_hint": "excited",
            "tone_hint": "in a hurry tone",
            "audio_effect_hint": "laughing",
        },
        model="s2-pro",
    )

    assert prefix == "[excited][in a hurry tone][laughing]"


def test_stub_tts_provider_marks_context_usage_and_tts_plan():
    provider = StubTTSProvider()

    result = provider.synthesize(
        text="hello world",
        target_language="en",
        expression_features={"emotion_hint": "warm"},
        speaker_profile={"voice_id": "female-yujie"},
        segment_duration_seconds=0.6,
        context_package={
            "target_speaker": {"voice_family_hint": "low_male_like", "delivery_hint": "warm"},
            "target_segment": {"review_reasons": ["segment_overlap"]},
        },
    )

    assert result.metadata["context_used"] is True
    assert result.metadata["tts_plan"]["voice_family_hint"] == "low_male_like"
    assert result.metadata["tts_plan"]["resolved_voice_id"].startswith("female") or result.metadata["tts_plan"]["resolved_voice_id"].startswith("male")


def test_merge_speaker_profile_with_tts_plan_persists_resolved_voice_decision():
    merged = merge_speaker_profile_with_tts_plan(
        {"voice_id": "female-yujie", "voice_origin": "catalog"},
        {
            "resolved_voice_id": "male-qn-qingse",
            "voice_family_hint": "low_male_like",
            "delivery_hint": "warm",
        },
    )

    assert merged["voice_id"] == "male-qn-qingse"
    assert merged["resolved_voice_family_hint"] == "low_male_like"
    assert merged["resolved_delivery_hint"] == "warm"
    assert merged["planning_source"] == "canonical-tts-plan"
    assert merged["last_tts_plan"]["resolved_voice_id"] == "male-qn-qingse"


def test_assign_speaker_voice_profiles_uses_canonical_voice_family_hints():
    from voxdubbing.infrastructure.canonical import CanonicalJobUnderstanding, CanonicalMedia, CanonicalSpeaker

    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    canonical = CanonicalJobUnderstanding(
        job_id="job-4",
        source_language="en",
        target_language="zh",
        profile="demo",
        media=CanonicalMedia(duration_seconds=5.0),
        speakers=[
            CanonicalSpeaker(
                speaker_id="speaker-1",
                display_label="SPEAKER_00",
                demographic_hints={"voice_family_hint": "low_male_like", "delivery_hint": "warm"},
            ),
            CanonicalSpeaker(
                speaker_id="speaker-2",
                display_label="SPEAKER_01",
                demographic_hints={"voice_family_hint": "mid_female_like", "delivery_hint": "emphatic"},
            ),
        ],
        words=[],
        utterances=[],
        segments=[],
    )

    assignments = assign_speaker_voice_profiles(canonical, settings=settings)

    assert assignments["speaker-1"].speaker_profile["voice_id"].startswith("male")
    assert assignments["speaker-2"].speaker_profile["voice_id"].startswith("female")
    assert assignments["speaker-1"].assignment_notes["assignment_strategy"] == "canonical-speaker-hints"


def test_assign_speaker_voice_profiles_casts_fish_catalog_models_from_speaker_hints():
    from voxdubbing.infrastructure.canonical import CanonicalJobUnderstanding, CanonicalMedia, CanonicalSpeaker

    settings = replace(
        build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store")),
        tts_engine="fish_audio",
        fish_audio_reference_ids=(),
    )
    canonical = CanonicalJobUnderstanding(
        job_id="job-fish-cast",
        source_language="en",
        target_language="zh",
        profile="demo",
        media=CanonicalMedia(duration_seconds=5.0),
        speakers=[
            CanonicalSpeaker(
                speaker_id="speaker-1",
                display_label="SPEAKER_00",
                demographic_hints={"voice_family_hint": "low_male_like", "delivery_hint": "calm"},
            ),
            CanonicalSpeaker(
                speaker_id="speaker-2",
                display_label="SPEAKER_01",
                demographic_hints={"voice_family_hint": "mid_female_like", "delivery_hint": "warm"},
            ),
        ],
        words=[],
        utterances=[],
        segments=[],
    )
    fish_catalog = [
        FishAudioModelSummary(
            model_id="fish-model-male-1",
            title="Deep Calm Male Mandarin",
            description="A calm deep male Chinese voice",
            tags=("male", "calm", "deep"),
            languages=("zh",),
            visibility="public",
            state="trained",
            task_count=320,
            like_count=810,
        ),
        FishAudioModelSummary(
            model_id="fish-model-female-1",
            title="Warm Female Mandarin",
            description="A warm expressive female Chinese voice",
            tags=("female", "warm", "bright"),
            languages=("zh",),
            visibility="public",
            state="trained",
            task_count=250,
            like_count=600,
        ),
    ]

    assignments = assign_speaker_voice_profiles(
        canonical,
        settings=settings,
        fish_model_catalog=fish_catalog,
    )

    assert assignments["speaker-1"].speaker_profile["voice_id"] == "fish-model-male-1"
    assert assignments["speaker-1"].speaker_profile["voice_origin"] == "fish_audio_catalog"
    assert assignments["speaker-1"].assignment_notes["assignment_strategy"] == "fish-model-casting"
    assert assignments["speaker-2"].speaker_profile["voice_id"] == "fish-model-female-1"
    assert assignments["speaker-2"].speaker_profile["voice_origin"] == "fish_audio_catalog"


def test_assign_speaker_voice_profiles_distinguishes_same_family_speakers_with_richer_hints():
    from voxdubbing.infrastructure.canonical import CanonicalJobUnderstanding, CanonicalMedia, CanonicalSpeaker

    settings = replace(
        build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store")),
        tts_engine="fish_audio",
        fish_audio_reference_ids=(),
    )
    canonical = CanonicalJobUnderstanding(
        job_id="job-fish-three-men",
        source_language="en",
        target_language="zh",
        profile="demo",
        media=CanonicalMedia(duration_seconds=8.0),
        speakers=[
            CanonicalSpeaker(
                speaker_id="speaker-deep",
                display_label="SPEAKER_00",
                acoustic_profile={"pitch_median_hz": 128.0, "speaking_rate_wps": 2.0},
                demographic_hints={
                    "voice_family_hint": "low_male_like",
                    "delivery_hint": "calm",
                    "pace_hint": "measured",
                    "energy_hint": "medium",
                    "resonance_hint": "deep",
                    "expressiveness_hint": "steady",
                    "relative_pitch_hint": "deepest",
                    "relative_pace_hint": "most_measured",
                },
            ),
            CanonicalSpeaker(
                speaker_id="speaker-bright",
                display_label="SPEAKER_01",
                acoustic_profile={"pitch_median_hz": 214.0, "speaking_rate_wps": 3.6},
                demographic_hints={
                    "voice_family_hint": "mid_male_like",
                    "delivery_hint": "excited",
                    "pace_hint": "quick",
                    "energy_hint": "strong",
                    "resonance_hint": "bright",
                    "expressiveness_hint": "dynamic",
                    "relative_pitch_hint": "brightest",
                    "relative_pace_hint": "quickest",
                    "relative_energy_hint": "strongest",
                },
            ),
            CanonicalSpeaker(
                speaker_id="speaker-neutral",
                display_label="SPEAKER_02",
                acoustic_profile={"pitch_median_hz": 165.0, "speaking_rate_wps": 2.8},
                demographic_hints={
                    "voice_family_hint": "mid_male_like",
                    "delivery_hint": "warm",
                    "pace_hint": "balanced",
                    "energy_hint": "medium",
                    "resonance_hint": "neutral",
                    "expressiveness_hint": "moderate",
                },
            ),
        ],
        words=[],
        utterances=[],
        segments=[],
    )
    fish_catalog = [
        FishAudioModelSummary(
            model_id="fish-model-deep-male",
            title="Deep Calm Male Mandarin",
            description="A deep rich calm male Chinese voice",
            tags=("male", "deep", "calm", "rich"),
            languages=("zh",),
            visibility="public",
            state="trained",
            task_count=280,
            like_count=760,
        ),
        FishAudioModelSummary(
            model_id="fish-model-bright-male",
            title="Bright Energetic Male Mandarin",
            description="A bright energetic expressive male Chinese voice",
            tags=("male", "bright", "energetic", "expressive"),
            languages=("zh",),
            visibility="public",
            state="trained",
            task_count=310,
            like_count=790,
        ),
        FishAudioModelSummary(
            model_id="fish-model-neutral-male",
            title="Natural Warm Male Mandarin",
            description="A natural warm conversational male Chinese voice",
            tags=("male", "natural", "warm", "conversational"),
            languages=("zh",),
            visibility="public",
            state="trained",
            task_count=295,
            like_count=720,
        ),
    ]

    assignments = assign_speaker_voice_profiles(
        canonical,
        settings=settings,
        fish_model_catalog=fish_catalog,
    )

    assert assignments["speaker-deep"].speaker_profile["voice_id"] == "fish-model-deep-male"
    assert assignments["speaker-bright"].speaker_profile["voice_id"] == "fish-model-bright-male"
    assert assignments["speaker-neutral"].speaker_profile["voice_id"] == "fish-model-neutral-male"


def test_engine_backed_voice_onboarder_keeps_preassigned_fish_catalog_voice():
    settings = build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store"))
    onboarder = EngineBackedVoiceOnboarder(settings, FailingCloneEngine())

    result = onboarder.onboard_speaker(
        speaker_id="speaker-12345678",
        speaker_label="SPEAKER_00",
        reference_audio_path=Path("/tmp/reference.wav"),
        reference_duration_seconds=12.0,
        preview_text="hello there",
        existing_profile={"voice_id": "fish-model-123", "voice_origin": "fish_audio_catalog"},
    )

    assert result.provider == "fish_audio_catalog"
    assert result.status == "ready"
    assert result.voice_id == "fish-model-123"
    assert result.metadata["reason"] == "preassigned_catalog_voice"


def test_align_segment_audio_fits_overlong_tts_to_target_duration(tmp_path):
    settings = build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store")
    storage = LocalObjectStorage(tmp_path / "object_store")
    composer = FFmpegMediaComposer(settings, storage)

    raw_path = storage.build_job_path("job1", "artifacts/tts/raw.wav")
    raw_path.write_bytes(build_stub_wav_bytes(duration_seconds=1.0, frequency_hz=440.0))

    artifact, metadata = composer.align_segment_audio(
        job_id="job1",
        segment_id="seg1",
        input_audio_uri=storage.path_to_uri(raw_path),
        target_duration_seconds=0.5,
    )

    assert artifact.path.exists()
    assert metadata["tempo_adjusted"] is True
    assert metadata["stretch_ratio"] > 1.5
    assert metadata["alignment_strategy"] == "fit-correct-overrun"
    assert metadata["content_preserved"] is False
    assert abs(probe_duration_seconds(artifact.path) - 0.5) < 0.06
    assert metadata["fit_status"] in {"good", "acceptable"}


def test_align_segment_audio_preserves_pause_budget(tmp_path):
    settings = build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store")
    storage = LocalObjectStorage(tmp_path / "object_store")
    composer = FFmpegMediaComposer(settings, storage)

    raw_path = storage.build_job_path("job1", "artifacts/tts/raw2.wav")
    raw_path.write_bytes(build_stub_wav_bytes(duration_seconds=0.4, frequency_hz=440.0))

    artifact, metadata = composer.align_segment_audio(
        job_id="job1",
        segment_id="seg2",
        input_audio_uri=storage.path_to_uri(raw_path),
        target_duration_seconds=1.0,
        leading_pause_ms=150,
        trailing_pause_ms=250,
    )

    assert artifact.path.exists()
    assert metadata["leading_pause_seconds"] >= 0.14
    assert metadata["trailing_pause_seconds"] >= 0.24
    assert abs(probe_duration_seconds(artifact.path) - 1.0) < 0.06
    assert metadata["alignment_strategy"] == "fit-correct-phrase-plan"


def test_build_phrase_timing_plan_uses_source_pauses_and_translation_phrases():
    plan = build_phrase_timing_plan(
        source_words=[
            {"word": "hello", "start_seconds": 0.0, "end_seconds": 0.25},
            {"word": "there,", "start_seconds": 0.26, "end_seconds": 0.5},
            {"word": "friend", "start_seconds": 0.95, "end_seconds": 1.2},
            {"word": "again", "start_seconds": 1.22, "end_seconds": 1.45},
        ],
        translated_text="Hi there, my friend again.",
        speech_target_duration=1.4,
    )

    assert len(plan) == 2
    assert plan[0].text == "Hi there,"
    assert plan[0].pause_after_seconds > 0.0
    assert abs(sum(chunk.target_speech_seconds + chunk.pause_after_seconds for chunk in plan) - 1.4) < 0.03


def test_align_segment_audio_uses_phrase_mode_when_multiple_phrases_exist(tmp_path):
    settings = build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store")
    storage = LocalObjectStorage(tmp_path / "object_store")
    composer = FFmpegMediaComposer(settings, storage)

    raw_path = storage.build_job_path("job1", "artifacts/tts/raw_phrase.wav")
    raw_path.write_bytes(build_stub_wav_bytes(duration_seconds=1.2, frequency_hz=440.0))

    artifact, metadata = composer.align_segment_audio(
        job_id="job1",
        segment_id="seg-phrase",
        input_audio_uri=storage.path_to_uri(raw_path),
        target_duration_seconds=1.5,
        translated_text="First thought, second thought.",
        source_words=[
            {"word": "first", "start_seconds": 0.0, "end_seconds": 0.2},
            {"word": "thought", "start_seconds": 0.21, "end_seconds": 0.45},
            {"word": "second", "start_seconds": 0.82, "end_seconds": 1.0},
            {"word": "thought", "start_seconds": 1.01, "end_seconds": 1.18},
        ],
    )

    assert artifact.path.exists()
    assert metadata["phrase_mode"] == "multi"
    assert metadata["phrase_count"] == 2
    assert abs(probe_duration_seconds(artifact.path) - 1.2) < 0.05
    assert metadata["fit_status"] in {"good", "acceptable", "review"}


def test_align_segment_audio_prefers_detected_tts_pauses_for_phrase_boundaries(tmp_path):
    settings = build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store")
    storage = LocalObjectStorage(tmp_path / "object_store")
    composer = FFmpegMediaComposer(settings, storage)

    raw_path = storage.build_job_path("job1", "artifacts/tts/raw_detected.wav")
    raw_path.write_bytes(
        build_piecewise_stub_wav_bytes(
            [
                (0.12, 0.0),
                (0.22, 440.0),
                (0.12, 0.0),
                (0.26, 660.0),
                (0.15, 0.0),
            ]
        )
    )

    artifact, metadata = composer.align_segment_audio(
        job_id="job1",
        segment_id="seg-detected",
        input_audio_uri=storage.path_to_uri(raw_path),
        target_duration_seconds=0.7,
        translated_text="First thought, second thought.",
        source_words=[
            {"word": "first", "start_seconds": 0.0, "end_seconds": 0.18},
            {"word": "thought", "start_seconds": 0.19, "end_seconds": 0.42},
            {"word": "second", "start_seconds": 0.78, "end_seconds": 0.96},
            {"word": "thought", "start_seconds": 0.97, "end_seconds": 1.16},
        ],
    )

    assert artifact.path.exists()
    assert metadata["phrase_mode"] == "multi"
    assert metadata["phrase_chunk_strategy"] == "tts-silence-detected-exact"
    assert abs(probe_duration_seconds(artifact.path) - 0.7) < 0.06


def test_align_segment_audio_merges_extra_detected_tts_spans_by_phrase_targets(tmp_path):
    settings = build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store")
    storage = LocalObjectStorage(tmp_path / "object_store")
    composer = FFmpegMediaComposer(settings, storage)

    raw_path = storage.build_job_path("job1", "artifacts/tts/raw_detected_merge.wav")
    raw_path.write_bytes(
        build_piecewise_stub_wav_bytes(
            [
                (0.10, 0.0),
                (0.16, 440.0),
                (0.10, 0.0),
                (0.13, 520.0),
                (0.10, 0.0),
                (0.20, 680.0),
                (0.14, 0.0),
            ]
        )
    )

    artifact, metadata = composer.align_segment_audio(
        job_id="job1",
        segment_id="seg-detected-merge",
        input_audio_uri=storage.path_to_uri(raw_path),
        target_duration_seconds=0.62,
        translated_text="Short setup, longer payoff.",
        source_words=[
            {"word": "short", "start_seconds": 0.0, "end_seconds": 0.16},
            {"word": "setup", "start_seconds": 0.17, "end_seconds": 0.34},
            {"word": "longer", "start_seconds": 0.82, "end_seconds": 1.02},
            {"word": "payoff", "start_seconds": 1.03, "end_seconds": 1.28},
        ],
    )

    assert artifact.path.exists()
    assert metadata["phrase_mode"] == "multi"
    assert metadata["phrase_chunk_strategy"] == "tts-silence-detected-merged"
    assert abs(probe_duration_seconds(artifact.path) - 0.62) < 0.06


def test_mix_segment_audio_does_not_extend_past_background_when_aligned_clip_fits_slot(tmp_path):
    settings = build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store")
    storage = LocalObjectStorage(tmp_path / "object_store")
    composer = FFmpegMediaComposer(settings, storage)

    background_path = storage.build_job_path("job2", "artifacts/background.wav")
    raw_tts_path = storage.build_job_path("job2", "artifacts/tts/raw.wav")
    background_path.write_bytes(build_stub_wav_bytes(duration_seconds=2.0, frequency_hz=220.0))
    raw_tts_path.write_bytes(build_stub_wav_bytes(duration_seconds=1.2, frequency_hz=880.0))

    aligned_artifact, _ = composer.align_segment_audio(
        job_id="job2",
        segment_id="seg-overrun",
        input_audio_uri=storage.path_to_uri(raw_tts_path),
        target_duration_seconds=0.6,
    )
    mixed_artifact = composer.mix_segment_audio(
        job_id="job2",
        source_audio_uri=storage.path_to_uri(background_path),
        segment_audio_inputs=[SegmentMixInput(uri=aligned_artifact.uri, offset_seconds=1.3, gain=1.0)],
        background_gain=0.22,
        tts_gain=1.0,
        ducking_enabled=True,
    )

    assert abs(probe_duration_seconds(mixed_artifact.path) - 2.0) < 0.06


def test_safe_probe_chunk_duration_falls_back_to_wav_frames(tmp_path, monkeypatch):
    wav_path = tmp_path / "tiny.wav"
    wav_path.write_bytes(build_stub_wav_bytes(duration_seconds=0.08, frequency_hz=440.0))

    def fail_probe(*args, **kwargs):
        raise KeyError("duration")

    monkeypatch.setattr("voxdubbing.infrastructure.rendering.probe_duration_seconds", fail_probe)

    duration = _safe_probe_chunk_duration(wav_path)

    assert 0.05 <= duration <= 0.09


def test_build_overlap_aware_mix_inputs_reduces_gain_for_overlaps():
    inputs = build_overlap_aware_mix_inputs(
        [
            ("file:///a.wav", 0.0, 1.0),
            ("file:///b.wav", 0.8, 1.4),
            ("file:///c.wav", 1.5, 2.0),
        ],
        overlap_gain_reduction=0.22,
    )

    assert inputs[0].gain < 1.0
    assert inputs[1].gain < 1.0
    assert inputs[2].gain == 1.0


def test_calibrate_mix_levels_matches_original_foreground_and_background_strength(tmp_path):
    settings = build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store")
    storage = LocalObjectStorage(tmp_path / "object_store")
    composer = FFmpegMediaComposer(settings, storage)

    background_path = storage.build_job_path("job-cal", "artifacts/background.wav")
    source_path = storage.build_job_path("job-cal", "artifacts/source.wav")
    dubbed_path = storage.build_job_path("job-cal", "artifacts/aligned_tts/tts.wav")

    background_bytes = build_stub_wav_bytes(duration_seconds=2.0, frequency_hz=220.0, amplitude=0.05)
    original_speech_bytes = build_stub_wav_bytes(duration_seconds=0.7, frequency_hz=660.0, amplitude=0.16)
    dubbed_bytes = build_stub_wav_bytes(duration_seconds=0.7, frequency_hz=880.0, amplitude=0.08)

    background_path.write_bytes(background_bytes)
    source_path.write_bytes(mix_stub_wav_bytes(background_bytes, original_speech_bytes, offset_seconds=0.4))
    dubbed_path.write_bytes(dubbed_bytes)

    calibration = composer.calibrate_mix_levels(
        reference_source_audio_uri=storage.path_to_uri(source_path),
        background_audio_uri=storage.path_to_uri(background_path),
        segment_audio_inputs=[
            SegmentMixInput(
                uri=storage.path_to_uri(dubbed_path),
                offset_seconds=0.4,
                gain=1.0,
                reference_end_seconds=1.1,
            )
        ],
        background_gain=0.22,
        tts_gain=1.0,
    )

    assert calibration.background_gain > 0.85
    assert calibration.background_gain < 1.15
    assert calibration.segment_audio_inputs[0].gain > 1.5
    assert calibration.diagnostics["background"]["mode"] == "measured-nonspeech"


def test_build_background_audio_provider_selects_expected_adapter(tmp_path):
    settings = build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store")
    storage = LocalObjectStorage(tmp_path / "object_store")
    composer = FFmpegMediaComposer(settings, storage)

    ffmpeg_provider = build_background_audio_provider(settings, storage, composer)
    demucs_provider = build_background_audio_provider(
        replace(settings, background_provider="demucs"),
        storage,
        composer,
    )

    assert isinstance(ffmpeg_provider, FFmpegBackgroundAudioProvider)
    assert isinstance(demucs_provider, DemucsBackgroundAudioProvider)


def test_resolve_demucs_background_path_prefers_no_vocals(tmp_path):
    candidate_dir = tmp_path / "output" / "htdemucs" / "source_program"
    candidate_dir.mkdir(parents=True, exist_ok=True)
    instrumental_path = candidate_dir / "instrumental.wav"
    no_vocals_path = candidate_dir / "no_vocals.wav"
    instrumental_path.write_bytes(b"instrumental")
    no_vocals_path.write_bytes(b"no-vocals")

    resolved = _resolve_demucs_background_path(
        demucs_output_root=tmp_path / "output",
        model_name="htdemucs",
        input_stem="source_program",
    )

    assert resolved == no_vocals_path


def test_resolve_demucs_command_uses_current_interpreter_for_python_prefix():
    command = _resolve_demucs_command("python -m demucs.separate")

    assert command[0] != "python"
    assert command[1:] == ["-m", "demucs.separate"]


def test_mix_segment_audio_preserves_audible_tts_content(tmp_path):
    settings = build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store")
    storage = LocalObjectStorage(tmp_path / "object_store")
    composer = FFmpegMediaComposer(settings, storage)

    background_path = storage.build_job_path("job1", "artifacts/background.wav")
    tts_path = storage.build_job_path("job1", "artifacts/aligned_tts/tts.wav")
    background_path.write_bytes(build_stub_wav_bytes(duration_seconds=1.2, frequency_hz=220.0))
    tts_path.write_bytes(build_stub_wav_bytes(duration_seconds=0.7, frequency_hz=880.0))

    artifact = composer.mix_segment_audio(
        job_id="job1",
        source_audio_uri=storage.path_to_uri(background_path),
        segment_audio_inputs=[SegmentMixInput(uri=storage.path_to_uri(tts_path), offset_seconds=0.1, gain=1.0)],
        background_gain=0.22,
        tts_gain=1.0,
        ducking_enabled=True,
    )

    with wave.open(str(background_path), "rb") as background_wav:
        background_samples = array("h", background_wav.readframes(background_wav.getnframes()))
    with wave.open(str(artifact.path), "rb") as mixed_wav:
        mixed_samples = array("h", mixed_wav.readframes(mixed_wav.getnframes()))

    diff_peak = max(abs(mixed - background) for mixed, background in zip(mixed_samples, background_samples, strict=False))
    assert diff_peak > 2000


def test_parse_assemblyai_transcript_payload_maps_utterances_and_sentiments():
    payload = {
        "id": "tr_123",
        "speech_model_used": "universal-3-pro",
        "confidence": 0.91,
        "utterances": [
            {
                "speaker": "A",
                "start": 100,
                "end": 900,
                "text": "Hello there",
                "confidence": 0.95,
                "words": [{"text": "Hello", "start": 100, "end": 300}],
            }
        ],
        "sentiment_analysis_results": [
            {
                "text": "Hello there",
                "start": 100,
                "end": 900,
                "sentiment": "POSITIVE",
                "confidence": 0.98,
                "speaker": "A",
            }
        ],
    }

    result = _parse_transcript_payload(payload)

    assert result.transcript_id == "tr_123"
    assert result.model_name == "universal-3-pro"
    assert len(result.utterances) == 1
    assert result.utterances[0].speaker_label == "A"
    assert result.utterances[0].metadata["sentiment"]["label"] == "POSITIVE"
    assert result.utterances[0].words[0]["start_seconds"] == 0.1


def test_project_speech_result_to_segment_asr_reuses_full_audio_words_with_segment_local_timing():
    speech_result = AssemblyAISpeechResult(
        transcript_id="assemblyai-transcript-1",
        model_name="universal-3-pro",
        utterances=[
            AssemblyAIUtterance(
                speaker_label="A",
                start_seconds=0.0,
                end_seconds=1.5,
                text="hello there world",
                confidence=0.91,
                words=[
                    {"text": "hello", "start_seconds": 0.1, "end_seconds": 0.3, "confidence": 0.9},
                    {"text": "there", "start_seconds": 0.5, "end_seconds": 0.7, "confidence": 0.8},
                    {"text": "world", "start_seconds": 1.1, "end_seconds": 1.4, "confidence": 0.95},
                ],
                metadata={"provider": "assemblyai"},
            )
        ],
        raw_response={"language_code": "en"},
    )

    asr = project_speech_result_to_segment_asr(
        speech_result,
        segment_start_seconds=0.4,
        segment_end_seconds=1.2,
    )

    assert asr.source_text == "there world"
    assert asr.language == "en"
    assert asr.model_name == "assemblyai:universal-3-pro"
    assert asr.words[0]["start_seconds"] == 0.1
    assert asr.words[1]["start_seconds"] == 0.7


def test_project_speech_result_to_segment_asr_preserves_pre_normalized_second_offsets_after_100_seconds():
    speech_result = AssemblyAISpeechResult(
        transcript_id="assemblyai-transcript-100s",
        model_name="universal-3-pro",
        utterances=[
            AssemblyAIUtterance(
                speaker_label="A",
                start_seconds=98.043,
                end_seconds=112.49,
                text="Or looked at your friends' lives and thought, why do they have all the luck? But that way of thinking is eating away at your mental strength.",
                confidence=0.95,
                words=[
                    {"text": "Or", "start_seconds": 98.043, "end_seconds": 98.22, "confidence": 0.9},
                    {"text": "looked", "start_seconds": 98.22, "end_seconds": 98.604, "confidence": 0.9},
                    {"text": "thinking", "start_seconds": 110.468, "end_seconds": 110.853, "confidence": 0.95},
                    {"text": "mental", "start_seconds": 112.153, "end_seconds": 112.49, "confidence": 0.96},
                ],
                metadata={"provider": "assemblyai"},
            )
        ],
        raw_response={"language_code": "en"},
    )

    asr = project_speech_result_to_segment_asr(
        speech_result,
        segment_start_seconds=109.923,
        segment_end_seconds=113.035,
    )

    assert asr.source_text == "thinking mental"
    assert asr.words[0]["start_seconds"] == 0.545
    assert asr.words[0]["end_seconds"] == 0.93
    assert asr.words[1]["start_seconds"] == 2.23
    assert asr.words[1]["end_seconds"] == 2.567


def test_reconcile_speaker_views_reports_alignment_and_conflict():
    speakers = [
        type("SpeakerStub", (), {"speaker_id": "speaker-1", "label": "SPEAKER_00", "metadata_json": {}})(),
        type("SpeakerStub", (), {"speaker_id": "speaker-2", "label": "SPEAKER_01", "metadata_json": {}})(),
    ]
    segments = [
        type(
            "SegmentStub",
            (),
            {
                "segment_id": "segment-1",
                "speaker_id": "speaker-1",
                "start_seconds": 0.0,
                "end_seconds": 1.0,
                "metadata_json": {"speaker_label": "SPEAKER_00"},
            },
        )(),
        type(
            "SegmentStub",
            (),
            {
                "segment_id": "segment-2",
                "speaker_id": "speaker-2",
                "start_seconds": 1.0,
                "end_seconds": 2.0,
                "metadata_json": {"speaker_label": "SPEAKER_01"},
            },
        )(),
    ]
    speech_result = AssemblyAISpeechResult(
        transcript_id="assemblyai-transcript-2",
        model_name="universal-3-pro",
        utterances=[
            AssemblyAIUtterance(
                speaker_label="A",
                start_seconds=0.0,
                end_seconds=1.0,
                text="first line",
                confidence=0.9,
                words=[],
                metadata={},
            ),
            AssemblyAIUtterance(
                speaker_label="A",
                start_seconds=1.0,
                end_seconds=2.0,
                text="second line",
                confidence=0.9,
                words=[],
                metadata={},
            ),
        ],
        raw_response={},
    )

    reconciliation = reconcile_speaker_views(
        speakers=speakers,
        segments=segments,
        speech_result=speech_result,
    )

    assert reconciliation.pyannote_to_assembly_label["SPEAKER_00"] == "A"
    assert reconciliation.segment_diagnostics_by_id["segment-1"]["status"] == "aligned"
    assert reconciliation.segment_diagnostics_by_id["segment-2"]["status"] == "aligned"
    assert reconciliation.summary["segment_status_counts"]["aligned"] == 2


def test_enrich_canonical_job_understanding_adds_voice_hints_paragraphs_and_review_flags():
    from voxdubbing.infrastructure.canonical import (
        CanonicalJobUnderstanding,
        CanonicalMedia,
        CanonicalSegment,
        CanonicalSpeaker,
        CanonicalUtterance,
    )

    canonical = CanonicalJobUnderstanding(
        job_id="job-1",
        source_language="en",
        target_language="zh",
        profile="demo",
        media=CanonicalMedia(duration_seconds=6.0),
        speakers=[
            CanonicalSpeaker(
                speaker_id="speaker-1",
                display_label="SPEAKER_00",
            ),
            CanonicalSpeaker(
                speaker_id="speaker-2",
                display_label="SPEAKER_01",
            ),
        ],
        words=[],
        utterances=[
            CanonicalUtterance(
                utterance_id="utt-1",
                speaker_id="speaker-1",
                start_seconds=0.0,
                end_seconds=1.0,
                text="Hello there.",
            ),
            CanonicalUtterance(
                utterance_id="utt-2",
                speaker_id="speaker-1",
                start_seconds=1.1,
                end_seconds=2.0,
                text="How are you?",
            ),
            CanonicalUtterance(
                utterance_id="utt-3",
                speaker_id="speaker-2",
                start_seconds=3.8,
                end_seconds=4.5,
                text="I am good.",
            ),
        ],
        segments=[
            CanonicalSegment(
                segment_id="seg-1",
                speaker_id="speaker-1",
                start_seconds=0.0,
                end_seconds=2.0,
                text_raw="Hello there. How are you?",
                expression_summary={
                    "pitch_median_hz": 132.0,
                    "speaking_rate_wps": 2.7,
                    "emotion_hint": "warm",
                    "intensity_hint": "medium",
                },
                diagnostics={"speaker_reconciliation": {"status": "aligned"}},
            ),
            CanonicalSegment(
                segment_id="seg-2",
                speaker_id="speaker-2",
                start_seconds=3.8,
                end_seconds=4.5,
                overlap=True,
                text_raw="",
                expression_summary={
                    "pitch_median_hz": 228.0,
                    "speaking_rate_wps": 3.1,
                    "emotion_hint": "emphatic",
                    "intensity_hint": "strong",
                },
                fit_constraints={"fit_status": "too_short"},
                diagnostics={"speaker_reconciliation": {"status": "ambiguous"}},
            ),
        ],
    )

    enriched = enrich_canonical_job_understanding(canonical)

    assert enriched.schema_version == 3
    assert enriched.speakers[0].demographic_hints["voice_family_hint"] == "low_male_like"
    assert enriched.speakers[1].demographic_hints["voice_family_hint"] == "mid_female_like"
    assert len(enriched.paragraphs) == 2
    assert len(enriched.conversation_windows) == 1
    assert enriched.utterances[0].style_hints["emotion_hint"] == "warm"
    assert enriched.segments[1].diagnostics["needs_review"] is True
    assert "speaker_ambiguous" in enriched.segments[1].diagnostics["review_reasons"]
    assert "segment_overlap" in enriched.segments[1].diagnostics["review_reasons"]
    assert "fit_too_short" in enriched.segments[1].diagnostics["review_reasons"]


def test_local_expression_analyzer_emits_fish_relevant_tone_and_effect_hints(tmp_path):
    analyzer = LocalExpressionAnalyzer()
    audio_path = tmp_path / "laughing.wav"
    audio_path.write_bytes(
        build_piecewise_stub_wav_bytes(
            [
                (0.08, 0.0),
                (0.18, 480.0),
                (0.08, 0.0),
                (0.18, 520.0),
            ]
        )
    )

    result = analyzer.analyze(
        audio_path,
        transcript_text="Ha ha, we made it!",
        sentiment_hint={"label": "POSITIVE"},
    )

    assert result.features["fish_emotion_hint"] in {"relaxed", "excited", "confident"}
    assert result.features["audio_effect_hint"] == "laughing"
    assert result.features["tone_hint"] in {None, "soft tone", "in a hurry tone", "whispering"}


def test_assemblyai_submit_retries_with_universal_2_on_universal_3_pro_sentiment_error(tmp_path, monkeypatch):
    settings = replace(
        build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store"),
        assemblyai_api_key="test-assembly-key",
    )
    from voxdubbing.infrastructure.assemblyai import AssemblyAISpeechAnalyzer

    analyzer = AssemblyAISpeechAnalyzer(settings)
    seen_payloads: list[dict] = []

    def fake_submit(payload):
        seen_payloads.append(dict(payload))
        if payload["speech_models"] == ["universal-3-pro", "universal-2"] and payload.get("sentiment_analysis") is True:
            raise RuntimeError(
                'AssemblyAI request failed: HTTP 400 {"error": "The following models are not available in this language: sentiment_analysis"}'
            )
        return {"id": "tr_fallback"}

    monkeypatch.setattr(analyzer, "_submit_transcript_payload", fake_submit)

    transcript_id = analyzer._submit_transcript("https://example.test/audio.wav", language_code="zh")

    assert transcript_id == "tr_fallback"
    assert seen_payloads == [
        {
            "audio_url": "https://example.test/audio.wav",
            "speech_models": ["universal-3-pro", "universal-2"],
            "speaker_labels": True,
            "sentiment_analysis": True,
            "prompt": "Test AssemblyAI prompt",
            "language_code": "zh",
        },
        {
            "audio_url": "https://example.test/audio.wav",
            "speech_models": ["universal-3-pro", "universal-2"],
            "speaker_labels": True,
            "sentiment_analysis": False,
            "prompt": "Test AssemblyAI prompt",
            "language_code": "zh",
        },
    ]


def test_assemblyai_submit_retries_without_sentiment_when_language_rejects_it(tmp_path, monkeypatch):
    settings = replace(
        build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store"),
        assemblyai_api_key="test-assembly-key",
        assemblyai_speech_models=("universal-2",),
        assemblyai_enable_sentiment_analysis=True,
    )
    from voxdubbing.infrastructure.assemblyai import AssemblyAISpeechAnalyzer

    analyzer = AssemblyAISpeechAnalyzer(settings)
    seen_payloads: list[dict] = []

    def fake_submit(payload):
        seen_payloads.append(dict(payload))
        if payload.get("sentiment_analysis") is True:
            raise RuntimeError(
                'AssemblyAI request failed: HTTP 400 {"error": "The following models are not available in this language: sentiment_analysis"}'
            )
        return {"id": "tr_no_sentiment"}

    monkeypatch.setattr(analyzer, "_submit_transcript_payload", fake_submit)

    transcript_id = analyzer._submit_transcript("https://example.test/audio.wav", language_code="zh")

    assert transcript_id == "tr_no_sentiment"
    assert seen_payloads == [
        {
            "audio_url": "https://example.test/audio.wav",
            "speech_models": ["universal-2"],
            "speaker_labels": True,
            "sentiment_analysis": True,
            "prompt": "Test AssemblyAI prompt",
            "language_code": "zh",
        },
        {
            "audio_url": "https://example.test/audio.wav",
            "speech_models": ["universal-2"],
            "speaker_labels": True,
            "sentiment_analysis": False,
            "prompt": "Test AssemblyAI prompt",
            "language_code": "zh",
        },
    ]


def test_assemblyai_transcriber_submit_includes_prompt(tmp_path, monkeypatch):
    settings = replace(
        build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store"),
        assemblyai_api_key="test-assembly-key",
    )
    from voxdubbing.infrastructure.assemblyai import AssemblyAITranscriber

    transcriber = AssemblyAITranscriber(settings)
    seen_payloads: list[dict] = []

    def fake_submit(payload):
        seen_payloads.append(dict(payload))
        return {"id": "tr_asr"}

    monkeypatch.setattr(transcriber, "_submit_transcript_payload", fake_submit)

    transcript_id = transcriber._submit_transcript("https://example.test/audio.wav", language_code="zh")

    assert transcript_id == "tr_asr"
    assert seen_payloads == [
        {
            "audio_url": "https://example.test/audio.wav",
            "speech_models": ["universal-3-pro", "universal-2"],
            "speaker_labels": False,
            "sentiment_analysis": False,
            "prompt": "Test AssemblyAI prompt",
            "language_code": "zh",
        }
    ]


def test_wav_is_effectively_silent_distinguishes_silence_from_signal(tmp_path):
    silent_path = tmp_path / "silent.wav"
    tone_path = tmp_path / "tone.wav"

    silent_path.write_bytes(build_stub_wav_bytes(duration_seconds=0.5, frequency_hz=0.0))
    tone_path.write_bytes(build_stub_wav_bytes(duration_seconds=0.5, frequency_hz=440.0))

    assert _wav_is_effectively_silent(silent_path) is True
    assert _wav_is_effectively_silent(tone_path) is False


def test_failed_task_error_message_is_exposed_in_job_detail(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("not a real video, just enough for job creation", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        task = session.query(Task).filter(Task.job_id == job.job_id).one()
        task.status = ProcessingStatus.FAILED.value
        task.error_message = "example diarization failure"
        session.commit()

    with session_factory() as session:
        detail = get_job_detail(session, job.job_id)
        assert detail is not None
        failed_task = next(task for task in detail.tasks if task.status == ProcessingStatus.FAILED)
        assert failed_task.error_message == "example diarization failure"


def test_create_job_initializes_product_presentation_state_and_workspace_view(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="zh",
                mode=JobMode.STUDIO,
                ui_locale="zh-Hans",
                is_anonymous=True,
            ),
            upload_path=source_video,
            upload_filename="source.mp4",
        )

    with session_factory() as session:
        presentation = session.get(Job, job.job_id).presentation_state  # type: ignore[union-attr]
        assert presentation is not None
        view = get_workspace_job_view(session, job.job_id, access_token=presentation.access_token)
        assert view is not None
        assert view.mode == JobMode.STUDIO
        assert view.ui_locale == "zh-Hans"
        assert view.is_anonymous is True
        assert view.access_token is not None
        assert view.expires_at is not None
        assert view.preview.status == PreviewStatus.PENDING
        assert view.unlock.payment_status == PaymentStatus.PENDING
        assert view.unlock.unlock_status == UnlockStatus.LOCKED
        assert view.unlock.full_result_locked is True
        assert view.job_alias is None
        assert view.original_video_duration_seconds is None
        assert view.estimated_dubbed_duration_seconds == 0.0


def test_workspace_view_exposes_job_alias_and_original_video_duration(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", is_anonymous=True),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        input_video = session.scalar(
            select(MediaAsset).where(MediaAsset.job_id == job.job_id, MediaAsset.kind == AssetKind.INPUT_VIDEO.value)
        )
        assert input_video is not None
        input_video.metadata_json = {
            **dict(input_video.metadata_json or {}),
            "duration_seconds": 95.25,
        }
        presentation = session.get(Job, job.job_id).presentation_state  # type: ignore[union-attr]
        assert presentation is not None
        presentation.metadata_json = {
            **dict(presentation.metadata_json or {}),
            "job_alias": "Client demo",
        }
        session.commit()
        token = presentation.access_token
        job_id = job.job_id

    with session_factory() as session:
        view = get_workspace_job_view(session, job_id, access_token=token, settings=settings)
        assert view is not None
        assert view.job_alias == "Client demo"
        assert view.original_video_duration_seconds == 95.25


def test_workspace_job_summary_update_persists_and_clears_job_alias(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", is_anonymous=True),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        token = job.presentation_state.access_token  # type: ignore[union-attr]
        job_id = job.job_id

    with session_factory() as session:
        updated = update_workspace_job_summary(
            session,
            job_id,
            WorkspaceJobSummaryUpdate(job_alias="  Launch reel  "),
            settings=settings,
        )
        assert updated is not None
        assert updated.job_alias == "Launch reel"

        cleared = update_workspace_job_summary(
            session,
            job_id,
            WorkspaceJobSummaryUpdate(job_alias="   "),
            settings=settings,
        )
        assert cleared is not None
        assert cleared.job_alias is None
        reloaded = get_workspace_job_view(session, job_id, access_token=token, settings=settings)
        assert reloaded is not None
        assert reloaded.job_alias is None


def test_workspace_view_uses_studio_checkpoint_approvals_for_step_progression(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", mode=JobMode.STUDIO),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        speaker = Speaker(
            speaker_id="speaker-studio-progress-1",
            job_id=job.job_id,
            label="Speaker A",
            metadata_json={"voice_assignment": {"voice_id": "voice-1", "source": "auto-cast"}},
        )
        segment = Segment(
            segment_id="segment-studio-progress-1",
            job_id=job.job_id,
            speaker_id=speaker.speaker_id,
            start_seconds=0.0,
            end_seconds=2.5,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={},
        )
        session.add_all(
            [
                speaker,
                segment,
                SegmentASR(
                    segment_id=segment.segment_id,
                    source_text="raw transcript",
                    confidence=0.98,
                    words_json=[],
                ),
                SegmentTranscriptCorrection(
                    segment_id=segment.segment_id,
                    corrected_text="corrected transcript",
                    notes_json={},
                    model_name="stub-corrector",
                ),
                SegmentTranslation(
                    segment_id=segment.segment_id,
                    translated_text="translated line",
                    notes_json={},
                    model_name="stub-translator",
                ),
                SegmentExpression(
                    segment_id=segment.segment_id,
                    features_json={"emotion": "warm", "tone": "steady"},
                    model_name="stub-expression",
                ),
            ]
        )
        run = create_pipeline_run(session, job)
        for stage in [
            PipelineStage.AUDIO_EXTRACT,
            PipelineStage.SPEECH_ANALYZE,
            PipelineStage.DIARIZE,
            PipelineStage.SPEAKER_REFINE,
            PipelineStage.SEGMENT_OPTIMIZE,
            PipelineStage.CANONICAL_RECONCILE,
            PipelineStage.ASR,
            PipelineStage.EXPRESSION_ANALYZE,
            PipelineStage.TRANSCRIPT_CORRECT,
            PipelineStage.TRANSLATE,
            PipelineStage.VOICE_ONBOARD,
            PipelineStage.TTS,
        ]:
            task = ensure_task(session, run, stage, segment_id=segment.segment_id if stage not in {
                PipelineStage.AUDIO_EXTRACT,
                PipelineStage.SPEECH_ANALYZE,
                PipelineStage.DIARIZE,
                PipelineStage.SPEAKER_REFINE,
                PipelineStage.SEGMENT_OPTIMIZE,
                PipelineStage.CANONICAL_RECONCILE,
            } else None)
            task.status = ProcessingStatus.DONE.value
        pending_task = ensure_task(session, run, PipelineStage.ALIGN, segment_id=segment.segment_id)
        pending_task.status = ProcessingStatus.PENDING.value
        session.commit()
        token = job.presentation_state.access_token  # type: ignore[union-attr]
        job_id = job.job_id

    with session_factory() as session:
        transcript_view = get_workspace_job_view(session, job_id, access_token=token)
        assert transcript_view is not None
        assert transcript_view.progress.current_stage == PipelineStage.TRANSCRIPT_CORRECT
        assert transcript_view.progress.current_status == ProcessingStatus.DONE
        assert transcript_view.progress.current_action == "Review transcription"
        assert transcript_view.progress.requires_review is True

        approval = approve_workspace_transcript_review(session, job_id)
        assert approval is not None

        translation_view = get_workspace_job_view(session, job_id, access_token=token)
        assert translation_view is not None
        assert translation_view.progress.current_stage == PipelineStage.TRANSLATE
        assert translation_view.progress.current_status == ProcessingStatus.DONE
        assert translation_view.progress.current_action == "Review translation"
        assert translation_view.progress.requires_review is True

        approval = approve_workspace_translation_review(session, job_id)
        assert approval is not None

        voice_view = get_workspace_job_view(session, job_id, access_token=token)
        assert voice_view is not None
        assert voice_view.progress.current_stage == PipelineStage.VOICE_ONBOARD
        assert voice_view.progress.current_status == ProcessingStatus.DONE
        assert voice_view.progress.current_action == "Review voice and TTS"
        assert voice_view.progress.requires_review is True

        approval = approve_workspace_voice_review(session, job_id, settings=settings)
        assert approval is not None

        post_approval_view = get_workspace_job_view(session, job_id, access_token=token)
        assert post_approval_view is not None
        assert post_approval_view.progress.current_stage == PipelineStage.TTS
        assert post_approval_view.progress.current_status == ProcessingStatus.PENDING
        assert post_approval_view.progress.requires_review is False


def test_workspace_view_keeps_step_one_review_priority_for_studio_jobs(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", mode=JobMode.STUDIO),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        segment = Segment(
            segment_id="segment-studio-step-one-priority",
            job_id=job.job_id,
            speaker_id=None,
            start_seconds=0.0,
            end_seconds=2.0,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={},
        )
        session.add_all(
            [
                segment,
                SegmentASR(
                    segment_id=segment.segment_id,
                    source_text="raw transcript",
                    confidence=0.95,
                    words_json=[],
                ),
                SegmentTranscriptCorrection(
                    segment_id=segment.segment_id,
                    corrected_text="corrected transcript",
                    notes_json={},
                    model_name="stub-corrector",
                ),
            ]
        )
        run = create_pipeline_run(session, job)
        speaker_refine = ensure_task(session, run, PipelineStage.SPEAKER_REFINE)
        speaker_refine.status = ProcessingStatus.PENDING.value
        session.commit()
        token = job.presentation_state.access_token  # type: ignore[union-attr]
        job_id = job.job_id

    with session_factory() as session:
        view = get_workspace_job_view(session, job_id, access_token=token)
        assert view is not None
        assert view.progress.current_stage == PipelineStage.SPEAKER_REFINE
        assert view.progress.current_action == "Review speakers"
        assert view.progress.requires_review is True


def test_workspace_view_can_expose_ready_preview_state(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            MediaAsset(
                asset_id="preview-video-sample",
                job_id=job.job_id,
                kind=AssetKind.PREVIEW_VIDEO.value,
                uri="file:///tmp/preview-sample.mp4",
                metadata_json={"watermarked": True},
            )
        )
        session.add(
            MediaAsset(
                asset_id="final-video-preview",
                job_id=job.job_id,
                kind=AssetKind.FINAL_VIDEO.value,
                uri="file:///tmp/final-preview.mp4",
                metadata_json={},
            )
        )
        session.commit()
        job_id = job.job_id

    with session_factory() as session:
        presentation = session.get(Job, job_id).presentation_state  # type: ignore[union-attr]
        assert presentation is not None
        view = get_workspace_job_view(session, job_id, access_token=presentation.access_token)
        assert view is not None
        assert view.preview.status == PreviewStatus.READY
        assert view.preview.uri == "file:///tmp/preview-sample.mp4"
        assert view.preview.is_watermarked is True

        presentation.unlock_status = UnlockStatus.UNLOCKED.value
        session.commit()
        unlocked_view = get_workspace_job_view(session, job_id, access_token=presentation.access_token)
        assert unlocked_view is not None
        assert unlocked_view.preview.uri == "file:///tmp/final-preview.mp4"
        assert unlocked_view.preview.is_watermarked is False


def test_workspace_view_requires_access_token_for_anonymous_jobs(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", is_anonymous=True),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        token = job.presentation_state.access_token  # type: ignore[union-attr]
        job_id = job.job_id

    with session_factory() as session:
        assert get_workspace_job_view(session, job_id) is None
        assert get_workspace_job_view(session, job_id, access_token="wrong-token") is None
        assert get_workspace_job_view(session, job_id, access_token=token) is not None


def test_workspace_job_settings_can_persist_selective_dub_scope(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        updated = update_workspace_job_settings(
            session,
            job.job_id,
            WorkspaceJobSettings(
                dub_scope_mode="selected",
                dubbed_segment_ids=["seg-1", "seg-2"],
                keep_original_segment_ids=["seg-3"],
            ),
        )
        assert updated.dub_scope_mode == "selected"

    with session_factory() as session:
        loaded = get_workspace_job_settings(session, job.job_id)
        assert loaded is not None
        assert loaded.dub_scope_mode == "selected"
        assert loaded.dubbed_segment_ids == ["seg-1", "seg-2"]
        assert loaded.keep_original_segment_ids == ["seg-3"]


def test_workspace_job_view_quote_uses_selected_dub_scope_and_clone_counts(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="zh",
                is_anonymous=False,
                account_key="acct-quote-1",
            ),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            CreditWallet(
                wallet_id="wallet-quote-1",
                account_key="acct-quote-1",
                currency="USD",
                balance=2.0,
                metadata_json={},
            )
        )
        speaker = Speaker(
            speaker_id="speaker-quote-1",
            job_id=job.job_id,
            label="Speaker A",
            metadata_json={"voice_profile": {"voice_origin": "minimaxi-voice-clone"}},
        )
        session.add(speaker)
        session.add_all(
            [
                Segment(
                    segment_id="quote-seg-1",
                    job_id=job.job_id,
                    speaker_id=speaker.speaker_id,
                    start_seconds=0.0,
                    end_seconds=12.0,
                    overlap=False,
                    status=ProcessingStatus.DONE.value,
                    metadata_json={},
                ),
                Segment(
                    segment_id="quote-seg-2",
                    job_id=job.job_id,
                    speaker_id=speaker.speaker_id,
                    start_seconds=12.0,
                    end_seconds=24.0,
                    overlap=False,
                    status=ProcessingStatus.DONE.value,
                    metadata_json={},
                ),
            ]
        )
        update_workspace_job_settings(
            session,
            job.job_id,
            WorkspaceJobSettings(
                dub_scope_mode="selected",
                dubbed_segment_ids=["quote-seg-2"],
                keep_original_segment_ids=["quote-seg-1"],
            ),
        )
        token = job.presentation_state.access_token  # type: ignore[union-attr]
        job_id = job.job_id

    with session_factory() as session:
        view = get_workspace_job_view(session, job_id, access_token=token, settings=settings)
        assert view is not None
        assert view.quote.currency == "USD"
        assert view.quote.pricing_stage == "refined"
        assert view.quote.dubbed_duration_seconds == 12.0
        assert view.quote.cloned_speaker_count == 1
        assert view.quote.available_credits == 2.0
        assert view.quote.dubbing_charge == 0.48
        assert view.quote.cloning_charge == 4.0
        assert view.quote.credits_applied == 2.0
        assert view.quote.total_charge == 4.48
        assert view.quote.amount_due == 2.48


def test_workspace_job_view_quote_applies_minimum_charge_for_small_jobs(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            Segment(
                segment_id="tiny-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=12.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        token = job.presentation_state.access_token  # type: ignore[union-attr]
        job_id = job.job_id
        session.commit()

    with session_factory() as session:
        view = get_workspace_job_view(session, job_id, access_token=token, settings=settings)
        assert view is not None
        assert view.quote.dubbing_charge == 0.5
        assert view.quote.cloning_charge == 0.0
        assert view.quote.total_charge == 0.5
        assert view.quote.amount_due == 0.5


def test_workspace_job_view_quote_stabilizes_small_dubbing_only_amounts(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(build_test_settings(db_path, storage_root), billing_dubbing_rate_per_minute=1.79)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    job_ids: list[tuple[str, str | None]] = []
    for index, end_seconds in enumerate((22.868, 24.021), start=1):
        with session_factory() as session:
            job = create_job(
                session,
                storage,
                JobCreateRequest(source_language="en", target_language="zh"),
                upload_path=source_video,
                upload_filename=f"source-{index}.mp4",
            )
            session.add(
                Segment(
                    segment_id=f"stable-quote-seg-{index}",
                    job_id=job.job_id,
                    speaker_id=None,
                    start_seconds=0.0,
                    end_seconds=end_seconds,
                    overlap=False,
                    status=ProcessingStatus.DONE.value,
                    metadata_json={},
                )
            )
            token = job.presentation_state.access_token  # type: ignore[union-attr]
            job_ids.append((job.job_id, token))
            session.commit()

    observed_amounts: list[float] = []
    observed_dubbing_charges: list[float] = []
    for job_id, token in job_ids:
        with session_factory() as session:
            view = get_workspace_job_view(session, job_id, access_token=token, settings=settings)
            assert view is not None
            observed_amounts.append(view.quote.amount_due)
            observed_dubbing_charges.append(view.quote.dubbing_charge)

    assert observed_dubbing_charges == [0.7, 0.7]
    assert observed_amounts == [0.7, 0.7]


def test_workspace_job_view_freezes_first_refined_instant_quote(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(build_test_settings(db_path, storage_root), billing_dubbing_rate_per_minute=1.79)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            Segment(
                segment_id="freeze-quote-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=24.021,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        token = job.presentation_state.access_token  # type: ignore[union-attr]
        job_id = job.job_id
        session.commit()

    with session_factory() as session:
        first_view = get_workspace_job_view(session, job_id, access_token=token, settings=settings)
        assert first_view is not None
        assert first_view.quote.dubbing_charge == 0.7
        refreshed_job = session.get(Job, job_id)
        snapshot = dict((refreshed_job.presentation_state.metadata_json if refreshed_job and refreshed_job.presentation_state else {}).get("billing_quote_snapshot") or {})
        assert snapshot["quote"]["dubbing_charge"] == 0.7
        assert snapshot["quote"]["total_charge"] == 0.7

    with session_factory() as session:
        segment = session.get(Segment, "freeze-quote-seg-1")
        assert segment is not None
        segment.end_seconds = 30.0
        session.commit()

    with session_factory() as session:
        second_view = get_workspace_job_view(session, job_id, access_token=token, settings=settings)
        assert second_view is not None
        assert second_view.quote.dubbed_duration_seconds == 24.021
        assert second_view.quote.dubbing_charge == 0.7
        assert second_view.quote.total_charge == 0.7
        assert second_view.quote.amount_due == 0.7


def test_credit_wallet_top_up_creates_wallet_and_history(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)

    with session_factory() as session:
        wallet = top_up_credit_wallet(
            session,
            "acct-wallet-1",
            CreditWalletTopUpRequest(amount=15.0, currency="usd", note="initial top-up"),
        )
        assert wallet.account_key == "acct-wallet-1"
        assert wallet.currency == "USD"
        assert wallet.balance == 15.0
        assert len(wallet.ledger_entries) == 1
        assert wallet.ledger_entries[0].entry_type == "top_up"
        assert wallet.ledger_entries[0].amount == 15.0
        loaded = get_credit_wallet_view(session, "acct-wallet-1", currency="USD")
        assert loaded is not None
        assert loaded.balance == 15.0


def test_credit_pack_checkout_can_start_and_complete(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)

    packs = list_credit_packs(settings)
    assert packs[0].pack_id == "starter"

    with session_factory() as session:
        checkout = start_credit_pack_checkout(
            session,
            "acct-pack-1",
            "starter",
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert checkout.pack.pack_id == "starter"
        assert checkout.payment_status == PaymentStatus.PROCESSING
        wallet = get_credit_wallet_view(session, "acct-pack-1", currency="USD")
        assert wallet is not None
        assert wallet.balance == 0.0

        completed_wallet = complete_credit_pack_checkout(session, "acct-pack-1", checkout.payment_id, settings=settings)
        assert completed_wallet is not None
        assert completed_wallet.balance == 10.0
        assert any(entry.entry_type == "credit_pack_purchase" for entry in completed_wallet.ledger_entries)


def test_account_workspace_view_lists_recent_jobs_and_profile_defaults(tmp_path):
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(tmp_path / "voxdubbing.db", storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)
    upload_path = tmp_path / "sample.mp4"
    upload_path.write_bytes(b"fake-video")

    with session_factory() as session:
        create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="ja",
                mode=JobMode.STUDIO,
                ui_locale="zh-Hans",
                is_anonymous=False,
                account_key="acct-home-1",
                auto_start=False,
            ),
            upload_path=upload_path,
            upload_filename="sample.mp4",
        )
        create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="fr",
                mode=JobMode.STUDIO,
                ui_locale="en",
                is_anonymous=True,
                account_key="acct-home-1",
                auto_start=False,
            ),
            upload_path=upload_path,
            upload_filename="sample.mp4",
        )

        account = get_account_workspace_view(session, "acct-home-1")

        assert account.profile.account_key == "acct-home-1"
        assert account.profile.preferred_ui_locale == "zh-Hans"
        assert account.profile.default_target_language == "ja"
        assert account.profile.default_mode == JobMode.STUDIO
        assert len(account.recent_jobs) == 2
        assert account.recent_jobs[0].target_language == "fr"
        assert account.recent_jobs[0].mode == JobMode.STUDIO
        assert account.recent_jobs[0].is_anonymous is True
        assert account.recent_jobs[0].access_token is not None
        assert account.recent_jobs[1].target_language == "ja"
        assert account.recent_jobs[1].mode == JobMode.STUDIO
        assert account.recent_jobs[1].is_anonymous is False
        assert account.recent_jobs[1].access_token is None


def test_update_account_profile_persists_preferences(tmp_path):
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(tmp_path / "voxdubbing.db", storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)
    upload_path = tmp_path / "sample.mp4"
    upload_path.write_bytes(b"fake-video")

    with session_factory() as session:
        create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="fr",
                mode=JobMode.INSTANT,
                ui_locale="en",
                is_anonymous=False,
                account_key="acct-home-2",
                auto_start=False,
            ),
            upload_path=upload_path,
            upload_filename="sample.mp4",
        )

        profile = update_account_profile(
            session,
            "acct-home-2",
            AccountProfileUpdate(
                display_name="Gary",
                preferred_ui_locale="zh-Hans",
                default_target_language="de",
                default_mode=JobMode.STUDIO,
            ),
        )

        assert profile.display_name == "Gary"
        assert profile.preferred_ui_locale == "zh-Hans"
        assert profile.default_target_language == "de"
        assert profile.default_mode == JobMode.STUDIO

        refreshed = get_account_workspace_view(session, "acct-home-2")
        assert refreshed.profile.display_name == "Gary"
        assert refreshed.profile.preferred_ui_locale == "zh-Hans"
        assert refreshed.profile.default_target_language == "de"
        assert refreshed.profile.default_mode == JobMode.STUDIO


def test_account_saved_voice_can_be_saved_applied_and_deleted(tmp_path):
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(tmp_path / "voxdubbing.db", storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)
    upload_path = tmp_path / "sample.mp4"
    upload_path.write_bytes(b"fake-video")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="fr",
                mode=JobMode.STUDIO,
                ui_locale="en",
                is_anonymous=False,
                account_key="acct-voice-1",
                auto_start=False,
            ),
            upload_path=upload_path,
            upload_filename="sample.mp4",
        )

        speaker_a = Speaker(
            speaker_id="speaker-a",
            job_id=job.job_id,
            label="Speaker A",
            metadata_json={"voice_profile": {"voice_id": "clone-speaker-a", "voice_origin": "stub-clone"}},
        )
        speaker_b = Speaker(
            speaker_id="speaker-b",
            job_id=job.job_id,
            label="Speaker B",
            metadata_json={"voice_profile": {"voice_id": "catalog-b", "voice_origin": "catalog"}},
        )
        session.add_all(
            [
                speaker_a,
                speaker_b,
                Segment(
                    segment_id="segment-b-1",
                    job_id=job.job_id,
                    speaker_id="speaker-b",
                    start_seconds=0.0,
                    end_seconds=1.2,
                    overlap=False,
                    status=ProcessingStatus.PENDING.value,
                    metadata_json={},
                ),
            ]
        )
        session.commit()

        saved_voice = save_workspace_speaker_voice(
            session,
            job.job_id,
            "speaker-a",
            SaveSpeakerVoiceRequest(label="Narrator Clone"),
        )
        assert saved_voice.account_key == "acct-voice-1"
        assert saved_voice.voice_id == "clone-speaker-a"

        account_view = get_account_workspace_view(session, "acct-voice-1")
        assert len(account_view.saved_voices) == 1
        assert account_view.saved_voices[0].label == "Narrator Clone"

        apply_result = apply_saved_voice_to_workspace_speaker(
            session,
            job.job_id,
            "speaker-b",
            ApplySavedVoiceRequest(saved_voice_id=saved_voice.saved_voice_id),
        )
        assert apply_result.queued_segment_count == 1
        assert apply_result.queued_task_count == 1

        refreshed_speaker_b = session.get(Speaker, "speaker-b")
        assert refreshed_speaker_b is not None
        voice_profile = dict(refreshed_speaker_b.metadata_json.get("voice_profile") or {})
        assert voice_profile["voice_id"] == "clone-speaker-a"
        assert voice_profile["voice_origin"] == "account_saved_voice"
        assert voice_profile["saved_voice_id"] == saved_voice.saved_voice_id

        deleted = delete_account_saved_voice(session, "acct-voice-1", saved_voice.saved_voice_id)
        assert deleted is True
        assert get_account_workspace_view(session, "acct-voice-1").saved_voices == []

        renamed = update_account_saved_voice(
            session,
            "acct-voice-1",
            saved_voice.saved_voice_id,
            UpdateSavedVoiceRequest(label="Renamed voice"),
        )
        assert renamed is None


def test_account_saved_voice_can_be_renamed(tmp_path):
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(tmp_path / "voxdubbing.db", storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)
    upload_path = tmp_path / "sample.mp4"
    upload_path.write_bytes(b"fake-video")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="fr",
                mode=JobMode.STUDIO,
                ui_locale="en",
                is_anonymous=False,
                account_key="acct-voice-rename-1",
                auto_start=False,
            ),
            upload_path=upload_path,
            upload_filename="sample.mp4",
        )
        speaker = Speaker(
            speaker_id="speaker-rename",
            job_id=job.job_id,
            label="Speaker Rename",
            metadata_json={"voice_profile": {"voice_id": "clone-rename", "voice_origin": "stub-clone"}},
        )
        session.add(speaker)
        session.commit()
        saved_voice = save_workspace_speaker_voice(
            session,
            job.job_id,
            "speaker-rename",
            SaveSpeakerVoiceRequest(label="Before rename"),
        )

        renamed = update_account_saved_voice(
            session,
            "acct-voice-rename-1",
            saved_voice.saved_voice_id,
            UpdateSavedVoiceRequest(
                label="After rename",
                preferred_language="ja",
                tags=["warm", "narration"],
                notes="Best for calm reflective scenes.",
            ),
        )
        assert renamed is not None
        assert renamed.label == "After rename"
        assert renamed.preferred_language == "ja"
        assert renamed.tags == ["warm", "narration"]
        assert renamed.notes == "Best for calm reflective scenes."
        saved_voice_view = get_account_workspace_view(session, "acct-voice-rename-1").saved_voices[0]
        assert saved_voice_view.label == "After rename"
        assert saved_voice_view.preferred_language == "ja"
        assert saved_voice_view.tags == ["warm", "narration"]
        assert saved_voice_view.notes == "Best for calm reflective scenes."


def test_account_saved_voice_can_be_created_from_uploaded_sample(tmp_path):
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(tmp_path / "voxdubbing.db", storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)
    sample_path = tmp_path / "reference.wav"
    sample_path.write_bytes(build_stub_wav_bytes(duration_seconds=12.0, frequency_hz=440.0))

    with session_factory() as session:
        saved_voice = create_saved_voice_from_upload(
            session,
            storage,
            settings,
            StubVoiceOnboarder(),
            "acct-upload-voice-1",
            source_path=sample_path,
            filename="reference.wav",
            label="Uploaded Clone",
            preview_text="Hello from the uploaded clone.",
        )

        assert saved_voice.account_key == "acct-upload-voice-1"
        assert saved_voice.label == "Uploaded Clone"
        assert saved_voice.voice_origin == "stub-clone"
        assert saved_voice.source_type == "uploaded_sample"
        assert saved_voice.reference_audio_uri is not None
        assert saved_voice.reference_audio_uri.endswith("/workspace/accounts/acct-upload-voice-1/saved-voices/" + saved_voice.saved_voice_id + "/reference")

        account = get_account_workspace_view(session, "acct-upload-voice-1")
        assert len(account.saved_voices) == 1
        assert account.saved_voices[0].saved_voice_id == saved_voice.saved_voice_id


def test_source_speaker_voice_can_be_applied_directly_to_job_speaker(tmp_path):
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(tmp_path / "voxdubbing.db", storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)
    upload_path = tmp_path / "sample.mp4"
    upload_path.write_bytes(b"fake-video")
    reference_path = tmp_path / "reference.wav"
    reference_path.write_bytes(build_stub_wav_bytes(duration_seconds=6.0, frequency_hz=330.0))
    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="fr",
                mode=JobMode.STUDIO,
                ui_locale="en",
                is_anonymous=True,
                auto_start=False,
            ),
            upload_path=upload_path,
            upload_filename="sample.mp4",
        )
        reference_uri = storage.store_upload(job.job_id, reference_path, "speaker-ref.wav")
        speaker = Speaker(
            speaker_id="speaker-source",
            job_id=job.job_id,
            label="Speaker Source",
            metadata_json={
                "voice_profile": {
                    "voice_id": "catalog-voice",
                    "voice_origin": "catalog",
                    "reference_audio_uri": reference_uri,
                    "reference_duration_seconds": 6.0,
                    "preview_text": "Hello from source.",
                }
            },
        )
        segment = Segment(
            segment_id="segment-source-1",
            job_id=job.job_id,
            speaker_id="speaker-source",
            start_seconds=0.0,
            end_seconds=1.0,
            overlap=False,
            status=ProcessingStatus.PENDING.value,
            metadata_json={},
        )
        session.add_all([speaker, segment])
        session.commit()

        result = apply_source_speaker_voice_to_workspace_speaker(
            session,
            storage,
            settings,
            StubVoiceOnboarder(),
            job.job_id,
            "speaker-source",
        )

        refreshed_speaker = session.get(Speaker, "speaker-source")
        assert refreshed_speaker is not None
        voice_profile = dict(refreshed_speaker.metadata_json.get("voice_profile") or {})
        assert result.queued_segment_count == 1
        assert voice_profile["voice_origin"] == "stub-clone"
        assert voice_profile["source_type"] == "source_speaker"
        assert voice_profile["reference_audio_uri"] == reference_uri


def test_uploaded_voice_sample_can_be_applied_directly_to_job_speaker(tmp_path):
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(tmp_path / "voxdubbing.db", storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)
    upload_path = tmp_path / "sample.mp4"
    upload_path.write_bytes(b"fake-video")
    reference_path = tmp_path / "uploaded-reference.wav"
    reference_path.write_bytes(build_stub_wav_bytes(duration_seconds=8.0, frequency_hz=550.0))

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="fr",
                mode=JobMode.STUDIO,
                ui_locale="en",
                is_anonymous=True,
                auto_start=False,
            ),
            upload_path=upload_path,
            upload_filename="sample.mp4",
        )
        speaker = Speaker(
            speaker_id="speaker-upload",
            job_id=job.job_id,
            label="Speaker Upload",
            metadata_json={"voice_profile": {"voice_id": "catalog-base", "voice_origin": "catalog"}},
        )
        segment = Segment(
            segment_id="segment-upload-1",
            job_id=job.job_id,
            speaker_id="speaker-upload",
            start_seconds=0.0,
            end_seconds=1.0,
            overlap=False,
            status=ProcessingStatus.PENDING.value,
            metadata_json={},
        )
        session.add_all([speaker, segment])
        session.commit()

        result = apply_uploaded_voice_sample_to_workspace_speaker(
            session,
            storage,
            settings,
            StubVoiceOnboarder(),
            job.job_id,
            "speaker-upload",
            source_path=reference_path,
            filename="uploaded-reference.wav",
            label="Uploaded voice",
            preview_text="Hello from uploaded sample.",
        )

        refreshed_speaker = session.get(Speaker, "speaker-upload")
        assert refreshed_speaker is not None
        voice_profile = dict(refreshed_speaker.metadata_json.get("voice_profile") or {})
        assert result.queued_segment_count == 1
        assert voice_profile["voice_origin"] == "stub-clone"
        assert voice_profile["source_type"] == "uploaded_sample"
        assert str(voice_profile["reference_audio_uri"]).endswith(".wav")


def test_recommended_voice_can_reset_speaker_after_override(tmp_path):
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(tmp_path / "voxdubbing.db", storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)
    upload_path = tmp_path / "sample.mp4"
    upload_path.write_bytes(b"fake-video")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="fr",
                mode=JobMode.STUDIO,
                ui_locale="en",
                is_anonymous=False,
                account_key="acct-recommended-1",
                auto_start=False,
            ),
            upload_path=upload_path,
            upload_filename="sample.mp4",
        )
        speaker = Speaker(
            speaker_id="speaker-recommended",
            job_id=job.job_id,
            label="Speaker Recommended",
            metadata_json={
                "voice_profile": {
                    "voice_id": "override-voice",
                    "voice_origin": "account_saved_voice",
                    "saved_voice_id": "saved-123",
                    "source_type": "uploaded_sample",
                },
                "recommended_voice_profile": {
                    "voice_id": "fish-catalog-1",
                    "voice_origin": "fish_audio_catalog",
                    "source_type": "source_speaker",
                },
            },
        )
        segment = Segment(
            segment_id="segment-recommended-1",
            job_id=job.job_id,
            speaker_id="speaker-recommended",
            start_seconds=0.0,
            end_seconds=1.0,
            overlap=False,
            status=ProcessingStatus.PENDING.value,
            metadata_json={},
        )
        session.add_all([speaker, segment])
        session.commit()

        result = apply_recommended_voice_to_workspace_speaker(session, job.job_id, "speaker-recommended")

        refreshed_speaker = session.get(Speaker, "speaker-recommended")
        assert refreshed_speaker is not None
        voice_profile = dict(refreshed_speaker.metadata_json.get("voice_profile") or {})
        assert result.queued_segment_count == 1
        assert voice_profile["voice_id"] == "fish-catalog-1"
        assert voice_profile["voice_origin"] == "fish_audio_catalog"
        assert voice_profile["source_type"] == "source_speaker"


def test_workspace_checkout_can_start_and_complete_payment(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            Segment(
                segment_id="checkout-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=30.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()
        job_id = job.job_id

    with session_factory() as session:
        checkout = start_workspace_job_checkout(
            session,
            job_id,
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert checkout is not None
        assert checkout.payment_status == PaymentStatus.PENDING
        assert checkout.unlock_status == UnlockStatus.LOCKED
        assert checkout.checkout_state == "confirmation_required"
        assert checkout.checkout_reference is None
        assert checkout.checkout_url is None
        payment_attempt = session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job_id))
        assert payment_attempt is None

        confirmed = confirm_workspace_job_checkout(
            session,
            job_id,
            WorkspaceCheckoutConfirmRequest(use_credits=True),
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert confirmed is not None
        assert confirmed.payment_status == PaymentStatus.PROCESSING
        assert confirmed.unlock_status == UnlockStatus.LOCKED
        assert confirmed.checkout_state == "awaiting_payment"
        assert confirmed.checkout_reference is not None

        payment_attempt = session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job_id))
        assert payment_attempt is not None
        assert payment_attempt.provider == "stripe_checkout"
        assert payment_attempt.provider_reference == confirmed.checkout_reference
        assert payment_attempt.status == PaymentStatus.PROCESSING

        completed = complete_workspace_job_checkout(session, job_id, settings=settings)
        assert completed is not None
        assert completed.payment_status == PaymentStatus.PAID
        assert completed.unlock_status == UnlockStatus.UNLOCKED
        assert completed.checkout_state == "unlocked"
        session.refresh(payment_attempt)
        assert payment_attempt.status == PaymentStatus.PAID
        assert payment_attempt.settled_at is not None

        refreshed_job = get_workspace_job_view(session, job_id, access_token=session.get(Job, job_id).presentation_state.access_token, settings=settings)  # type: ignore[union-attr]
        assert refreshed_job is not None
        assert refreshed_job.unlock.payment_status == PaymentStatus.PAID
        assert refreshed_job.unlock.unlock_status == UnlockStatus.UNLOCKED
        assert refreshed_job.unlock.full_result_locked is False


def test_workspace_checkout_unlocks_immediately_when_amount_due_is_zero(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        update_workspace_job_settings(
            session,
            job.job_id,
            WorkspaceJobSettings(
                dub_scope_mode="selected",
                dubbed_segment_ids=[],
                keep_original_segment_ids=[],
            ),
        )
        preview = start_workspace_job_checkout(
            session,
            job.job_id,
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert preview is not None
        assert preview.payment_status == PaymentStatus.PENDING
        assert preview.unlock_status == UnlockStatus.LOCKED
        assert preview.checkout_state == "confirmation_required"
        result = confirm_workspace_job_checkout(
            session,
            job.job_id,
            WorkspaceCheckoutConfirmRequest(use_credits=True),
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert result is not None
        assert result.payment_status == PaymentStatus.PAID
        assert result.unlock_status == UnlockStatus.UNLOCKED
        assert result.checkout_state == "unlocked"
        payment_attempt = session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job.job_id))
        assert payment_attempt is not None
        assert payment_attempt.provider == "internal_zero_due"


def test_workspace_checkout_backfills_legacy_presentation_state(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            Segment(
                segment_id="legacy-checkout-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=15.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()
        session.delete(job.presentation_state)  # type: ignore[arg-type]
        session.commit()
        job_id = job.job_id

    with session_factory() as session:
        checkout = start_workspace_job_checkout(
            session,
            job_id,
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert checkout is not None
        assert checkout.payment_status == PaymentStatus.PENDING
        refreshed = session.get(Job, job_id)
        assert refreshed is not None
        assert refreshed.presentation_state is not None
        assert refreshed.presentation_state.mode == JobMode.INSTANT
        assert refreshed.presentation_state.unlock_status == UnlockStatus.LOCKED


def test_workspace_checkout_return_urls_preserve_access_token_for_anonymous_jobs(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", is_anonymous=True),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            Segment(
                segment_id="anonymous-checkout-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=12.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()
        job_id = job.job_id
        access_token = job.presentation_state.access_token  # type: ignore[union-attr]

    with session_factory() as session:
        checkout = confirm_workspace_job_checkout(
            session,
            job_id,
            WorkspaceCheckoutConfirmRequest(use_credits=True),
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert checkout is not None
        payment_attempt = session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job_id))
        assert payment_attempt is not None
        success_url = str((payment_attempt.metadata_json or {}).get("success_url") or "")
        cancel_url = str((payment_attempt.metadata_json or {}).get("cancel_url") or "")
        assert access_token is not None
        assert f"access_token={access_token}" in success_url
        assert f"access_token={access_token}" in cancel_url


def test_workspace_checkout_confirmation_returns_wallet_only_mode(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(build_test_settings(db_path, storage_root), payment_provider="mock_stripe")
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="zh",
                is_anonymous=False,
                account_key="acct-checkout-wallet-only-1",
            ),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            CreditWallet(
                wallet_id="wallet-checkout-wallet-only-1",
                account_key="acct-checkout-wallet-only-1",
                currency="USD",
                balance=5.0,
                metadata_json={},
            )
        )
        session.add(
            Segment(
                segment_id="checkout-wallet-only-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=30.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()

        checkout = start_workspace_job_checkout(
            session,
            job.job_id,
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )

        assert checkout is not None
        assert checkout.settlement_mode == "wallet_only"
        assert checkout.total_charge == 1.2
        assert checkout.credits_applied == 1.2
        assert checkout.amount_due == 0.0
        assert checkout.checkout_state == "confirmation_required"
        assert session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job.job_id)) is None


def test_workspace_checkout_confirmation_returns_wallet_plus_stripe_mode(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(build_test_settings(db_path, storage_root), payment_provider="mock_stripe")
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="zh",
                is_anonymous=False,
                account_key="acct-checkout-wallet-plus-1",
            ),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            CreditWallet(
                wallet_id="wallet-checkout-wallet-plus-1",
                account_key="acct-checkout-wallet-plus-1",
                currency="USD",
                balance=3.0,
                metadata_json={},
            )
        )
        session.add(
            Segment(
                segment_id="checkout-wallet-plus-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=120.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()

        checkout = start_workspace_job_checkout(
            session,
            job.job_id,
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )

        assert checkout is not None
        assert checkout.settlement_mode == "wallet_plus_stripe"
        assert checkout.total_charge == 4.8
        assert checkout.credits_applied == 3.0
        assert checkout.amount_due == 1.8
        assert checkout.checkout_state == "confirmation_required"
        assert session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job.job_id)) is None


def test_workspace_checkout_preserves_minimum_stripe_amount_due_when_credits_would_leave_too_small_remainder(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(build_test_settings(db_path, storage_root), payment_provider="mock_stripe")
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="zh",
                is_anonymous=False,
                account_key="acct-checkout-minimum-due-1",
            ),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            CreditWallet(
                wallet_id="wallet-checkout-minimum-due-1",
                account_key="acct-checkout-minimum-due-1",
                currency="USD",
                balance=1.0,
                metadata_json={},
            )
        )
        session.add(
            Segment(
                segment_id="checkout-minimum-due-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=30.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()

        preview = start_workspace_job_checkout(
            session,
            job.job_id,
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )

        assert preview is not None
        assert preview.total_charge == 1.2
        assert preview.credits_applied == 0.7
        assert preview.amount_due == 0.5
        assert preview.settlement_mode == "wallet_plus_stripe"

        confirmed = confirm_workspace_job_checkout(
            session,
            job.job_id,
            WorkspaceCheckoutConfirmRequest(use_credits=True),
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )

        assert confirmed is not None
        assert confirmed.credits_applied == 0.7
        assert confirmed.amount_due == 0.5
        assert confirmed.settlement_mode == "wallet_plus_stripe"
        payment_attempt = session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job.job_id))
        assert payment_attempt is not None
        assert payment_attempt.amount_due == 0.5
        assert payment_attempt.metadata_json["credits_applied"] == 0.7


def test_workspace_checkout_confirmation_returns_stripe_only_mode(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(build_test_settings(db_path, storage_root), payment_provider="mock_stripe")
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            Segment(
                segment_id="checkout-stripe-only-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=30.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()

        checkout = start_workspace_job_checkout(
            session,
            job.job_id,
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )

        assert checkout is not None
        assert checkout.settlement_mode == "stripe_only"
        assert checkout.total_charge == 1.2
        assert checkout.credits_applied == 0.0
        assert checkout.amount_due == 1.2
        assert checkout.checkout_state == "confirmation_required"
        assert session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job.job_id)) is None


def test_workspace_checkout_with_enough_credits_unlocks_only_after_confirmation(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(build_test_settings(db_path, storage_root), payment_provider="mock_stripe")
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="zh",
                is_anonymous=False,
                account_key="acct-checkout-enough-credits-1",
            ),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            CreditWallet(
                wallet_id="wallet-checkout-enough-credits-1",
                account_key="acct-checkout-enough-credits-1",
                currency="USD",
                balance=5.0,
                metadata_json={},
            )
        )
        session.add(
            Segment(
                segment_id="checkout-enough-credits-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=30.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()

        preview = start_workspace_job_checkout(
            session,
            job.job_id,
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert preview is not None
        assert preview.checkout_state == "confirmation_required"
        assert session.get(Job, job.job_id).presentation_state.unlock_status == UnlockStatus.LOCKED  # type: ignore[union-attr]

        confirmed = confirm_workspace_job_checkout(
            session,
            job.job_id,
            WorkspaceCheckoutConfirmRequest(use_credits=True),
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert confirmed is not None
        assert confirmed.checkout_state == "unlocked"
        assert confirmed.payment_status == PaymentStatus.PAID
        assert confirmed.unlock_status == UnlockStatus.UNLOCKED
        wallet = session.get(CreditWallet, "wallet-checkout-enough-credits-1")
        assert wallet is not None
        assert wallet.balance == 3.8


def test_workspace_checkout_partial_credits_create_remainder_checkout_only_after_confirmation(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(build_test_settings(db_path, storage_root), payment_provider="mock_stripe")
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="zh",
                is_anonymous=False,
                account_key="acct-checkout-partial-credits-1",
            ),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            CreditWallet(
                wallet_id="wallet-checkout-partial-credits-1",
                account_key="acct-checkout-partial-credits-1",
                currency="USD",
                balance=3.0,
                metadata_json={},
            )
        )
        session.add(
            Segment(
                segment_id="checkout-partial-credits-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=120.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()

        preview = start_workspace_job_checkout(
            session,
            job.job_id,
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert preview is not None
        assert preview.checkout_state == "confirmation_required"
        assert session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job.job_id)) is None
        wallet = session.get(CreditWallet, "wallet-checkout-partial-credits-1")
        assert wallet is not None
        assert wallet.balance == 3.0

        confirmed = confirm_workspace_job_checkout(
            session,
            job.job_id,
            WorkspaceCheckoutConfirmRequest(use_credits=True),
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert confirmed is not None
        assert confirmed.checkout_state == "awaiting_payment"
        assert confirmed.total_charge == 4.8
        assert confirmed.credits_applied == 3.0
        assert confirmed.amount_due == 1.8
        payment_attempt = session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job.job_id))
        assert payment_attempt is not None
        assert payment_attempt.amount_due == 1.8
        assert (payment_attempt.metadata_json or {}).get("reserved_credits") == 3.0
        session.refresh(wallet)
        assert wallet.balance == 0.0


def test_confirm_workspace_checkout_prevents_double_reservation_across_sessions(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(build_test_settings(db_path, storage_root), payment_provider="mock_stripe")
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        session.add(
            CreditWallet(
                wallet_id="wallet-checkout-double-reserve-1",
                account_key="acct-checkout-double-reserve-1",
                currency="USD",
                balance=1.2,
                metadata_json={},
            )
        )
        job_ids: list[str] = []
        for index in (1, 2):
            job = create_job(
                session,
                storage,
                JobCreateRequest(
                    source_language="en",
                    target_language="zh",
                    is_anonymous=False,
                    account_key="acct-checkout-double-reserve-1",
                ),
                upload_path=source_video,
                upload_filename=f"source-{index}.mp4",
            )
            session.add(
                Segment(
                    segment_id=f"checkout-double-reserve-seg-{index}",
                    job_id=job.job_id,
                    speaker_id=None,
                    start_seconds=0.0,
                    end_seconds=30.0,
                    overlap=False,
                    status=ProcessingStatus.DONE.value,
                    metadata_json={},
                )
            )
            job_ids.append(job.job_id)
        session.commit()

    session_a = session_factory()
    session_b = session_factory()
    try:
        preview_a = start_workspace_job_checkout(
            session_a,
            job_ids[0],
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        preview_b = start_workspace_job_checkout(
            session_b,
            job_ids[1],
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert preview_a is not None
        assert preview_b is not None
        assert preview_a.credits_applied == 1.2
        assert preview_b.credits_applied == 1.2

        confirmed_a = confirm_workspace_job_checkout(
            session_a,
            job_ids[0],
            WorkspaceCheckoutConfirmRequest(use_credits=True),
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert confirmed_a is not None
        assert confirmed_a.checkout_state == "unlocked"

        confirmed_b = confirm_workspace_job_checkout(
            session_b,
            job_ids[1],
            WorkspaceCheckoutConfirmRequest(use_credits=True),
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert confirmed_b is not None
        assert confirmed_b.settlement_mode == "stripe_only"
        assert confirmed_b.credits_applied == 0.0
        assert confirmed_b.amount_due == 1.2

        with session_factory() as verification_session:
            wallet = verification_session.get(CreditWallet, "wallet-checkout-double-reserve-1")
            assert wallet is not None
            assert wallet.balance == 0.0
            attempts = verification_session.scalars(
                select(PaymentAttempt).where(PaymentAttempt.job_id.in_(job_ids)).order_by(PaymentAttempt.created_at.asc())
            ).all()
            assert len(attempts) == 2
            assert attempts[0].job_id == job_ids[0]
            assert attempts[0].metadata_json.get("reserved_credits") == 1.2
            assert attempts[1].job_id == job_ids[1]
            assert attempts[1].metadata_json.get("reserved_credits") == 0.0
            assert attempts[1].metadata_json.get("settlement_mode") == "stripe_only"
    finally:
        session_a.close()
        session_b.close()


def test_wallet_top_up_during_pending_reservation_preserves_available_balance(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(build_test_settings(db_path, storage_root), payment_provider="mock_stripe")
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="zh",
                is_anonymous=False,
                account_key="acct-checkout-topup-1",
            ),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            CreditWallet(
                wallet_id="wallet-checkout-topup-1",
                account_key="acct-checkout-topup-1",
                currency="USD",
                balance=3.0,
                metadata_json={},
            )
        )
        session.add(
            Segment(
                segment_id="checkout-topup-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=120.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()
        job_id = job.job_id

        confirmed = confirm_workspace_job_checkout(
            session,
            job_id,
            WorkspaceCheckoutConfirmRequest(use_credits=True),
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert confirmed is not None
        assert confirmed.checkout_state == "awaiting_payment"
        wallet = session.get(CreditWallet, "wallet-checkout-topup-1")
        assert wallet is not None
        assert wallet.balance == 0.0

        topped_up = top_up_credit_wallet(
            session,
            "acct-checkout-topup-1",
            CreditWalletTopUpRequest(amount=5.0),
        )
        assert topped_up.balance == 5.0

    with session_factory() as verification_session:
        refreshed = start_workspace_job_checkout(
            verification_session,
            job_id,
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert refreshed is not None
        assert refreshed.checkout_state == "awaiting_payment"
        assert refreshed.total_charge == 4.8
        assert refreshed.credits_applied == 3.0
        assert refreshed.amount_due == 1.8

        job_view = get_workspace_job_view(
            verification_session,
            job_id,
            access_token=verification_session.get(Job, job_id).presentation_state.access_token,  # type: ignore[union-attr]
            settings=settings,
        )
        assert job_view is not None
        assert job_view.quote.available_credits == 5.0
        assert job_view.quote.credits_applied == 3.0
        assert job_view.quote.amount_due == 1.8


def test_failed_checkout_releases_reserved_credits_once(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(build_test_settings(db_path, storage_root), payment_provider="mock_stripe")
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="zh",
                is_anonymous=False,
                account_key="acct-checkout-release-once-1",
            ),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            CreditWallet(
                wallet_id="wallet-checkout-release-once-1",
                account_key="acct-checkout-release-once-1",
                currency="USD",
                balance=3.0,
                metadata_json={},
            )
        )
        session.add(
            Segment(
                segment_id="checkout-release-once-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=120.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()
        job_id = job.job_id

        checkout = confirm_workspace_job_checkout(
            session,
            job_id,
            WorkspaceCheckoutConfirmRequest(use_credits=True),
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert checkout is not None
        payment_attempt = session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job_id))
        wallet = session.get(CreditWallet, "wallet-checkout-release-once-1")
        assert payment_attempt is not None
        assert wallet is not None

        event = build_payment_provider(settings).parse_webhook_event(
            {
                "type": "payment_intent.payment_failed",
                "data": {"object": {"id": payment_attempt.provider_reference}},
            }
        )
        assert event is not None
        first_result = apply_workspace_payment_event(session, event=event)
        second_result = apply_workspace_payment_event(session, event=event)
        assert first_result is not None
        assert second_result is not None
        session.refresh(wallet)
        session.refresh(payment_attempt)
        assert wallet.balance == 3.0
        assert payment_attempt.metadata_json["released_credits"] == 3.0
        ledger_entries = session.scalars(
            select(CreditLedgerEntry).where(CreditLedgerEntry.wallet_id == wallet.wallet_id)
        ).all()
        assert [entry.entry_type for entry in ledger_entries] == ["reserve", "release"]


def test_workspace_checkout_reserves_and_releases_credits_on_failed_payment(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(build_test_settings(db_path, storage_root), payment_provider="mock_stripe")
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(
                source_language="en",
                target_language="zh",
                is_anonymous=False,
                account_key="acct-checkout-credits-1",
            ),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            CreditWallet(
                wallet_id="wallet-checkout-credits-1",
                account_key="acct-checkout-credits-1",
                currency="USD",
                balance=3.0,
                metadata_json={},
            )
        )
        session.add(
            Segment(
                segment_id="checkout-credit-seg-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=120.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()
        job_id = job.job_id

    with session_factory() as session:
        preview = start_workspace_job_checkout(
            session,
            job_id,
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert preview is not None
        checkout = confirm_workspace_job_checkout(
            session,
            job_id,
            WorkspaceCheckoutConfirmRequest(use_credits=True),
            settings=settings,
            payment_provider=build_payment_provider(settings),
        )
        assert checkout is not None
        payment_attempt = session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job_id))
        wallet = session.scalar(select(CreditWallet).where(CreditWallet.account_key == "acct-checkout-credits-1"))
        assert payment_attempt is not None
        assert wallet is not None
        assert payment_attempt.metadata_json["reserved_credits"] == 3.0
        assert wallet.balance == 0.0

        event = build_payment_provider(settings).parse_webhook_event(
            {
                "type": "payment_intent.payment_failed",
                "data": {"object": {"id": payment_attempt.provider_reference}},
            }
        )
        assert event is not None
        result = apply_workspace_payment_event(session, event=event)
        assert result is not None
        assert result.payment_status == PaymentStatus.FAILED
        session.refresh(wallet)
        session.refresh(payment_attempt)
        assert wallet.balance == 3.0
        assert payment_attempt.metadata_json["released_credits"] == 3.0
        ledger_entries = session.scalars(
            select(CreditLedgerEntry).where(CreditLedgerEntry.wallet_id == wallet.wallet_id)
        ).all()
        assert [entry.entry_type for entry in ledger_entries] == ["reserve", "release"]


def test_workspace_payment_event_can_settle_checkout_by_provider_reference(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")
    provider = build_payment_provider(settings)

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            Segment(
                segment_id="checkout-webhook-1",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=10.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={},
            )
        )
        session.commit()
        preview = start_workspace_job_checkout(
            session,
            job.job_id,
            settings=settings,
            payment_provider=provider,
        )
        assert preview is not None
        checkout = confirm_workspace_job_checkout(
            session,
            job.job_id,
            WorkspaceCheckoutConfirmRequest(use_credits=True),
            settings=settings,
            payment_provider=provider,
        )
        assert checkout is not None
        payload = {
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": checkout.checkout_reference,
                }
            },
        }
        event = provider.parse_webhook_event(payload)
        assert event is not None
        result = apply_workspace_payment_event(session, event=event)
        assert result is not None
        assert result.payment_status == PaymentStatus.PAID
        assert result.unlock_status == UnlockStatus.UNLOCKED


def test_stripe_payment_provider_creates_checkout_session_with_real_shape(tmp_path, monkeypatch):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(
        build_test_settings(db_path, storage_root),
        payment_provider="stripe",
        stripe_api_key="sk_test_123",
        stripe_api_base_url="https://api.stripe.test",
    )
    provider = build_payment_provider(settings)
    captured_request: request.Request | None = None

    class StubResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self) -> bytes:
            return json.dumps(
                {
                    "id": "cs_test_123",
                    "url": "https://checkout.stripe.test/c/pay/cs_test_123",
                }
            ).encode("utf-8")

    def fake_urlopen(req: request.Request, timeout: int):
        nonlocal captured_request
        captured_request = req
        assert timeout == 30
        return StubResponse()

    monkeypatch.setattr("voxdubbing.infrastructure.payments.urlopen", fake_urlopen)

    checkout = provider.create_checkout_session(
        job_id="job-123",
        amount_due=4.48,
        currency="USD",
        success_url="https://app.test/jobs/job-123?checkout=success",
        cancel_url="https://app.test/jobs/job-123?checkout=cancelled",
        metadata={"job_id": "job-123"},
    )

    assert checkout.provider == "stripe_checkout"
    assert checkout.provider_reference == "cs_test_123"
    assert checkout.checkout_url == "https://checkout.stripe.test/c/pay/cs_test_123"
    assert captured_request is not None
    assert captured_request.full_url == "https://api.stripe.test/v1/checkout/sessions"
    assert captured_request.headers["Authorization"] == "Bearer sk_test_123"
    body = captured_request.data.decode("utf-8")
    assert "mode=payment" in body
    assert "client_reference_id=job-123" in body
    assert "line_items%5B0%5D%5Bprice_data%5D%5Bunit_amount%5D=448" in body
    assert "metadata%5Bjob_id%5D=job-123" in body


def test_fish_audio_dialogue_request_sends_user_agent_headers(monkeypatch):
    settings = replace(
        build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store")),
        tts_engine="fish_audio",
        fish_audio_api_key="fish_test_key",
    )
    engine = build_voice_engine(settings, "fish_audio")
    captured_request: request.Request | None = None

    class StubResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self) -> bytes:
            return b"wav-bytes"

    def fake_urlopen(req: request.Request, timeout: int):
        nonlocal captured_request
        captured_request = req
        assert timeout == settings.tts_timeout_seconds
        return StubResponse()

    monkeypatch.setattr("voxdubbing.infrastructure.voice_engines.request.urlopen", fake_urlopen)

    result = engine.synthesize_dialogue(
        text="Hello from Vox Dubbing.",
        target_language="en",
        speaker_reference_ids=[],
        speaker_map=[],
        duration_seconds=1.2,
        metadata={},
    )

    assert result.audio_bytes == b"wav-bytes"
    assert captured_request is not None
    assert captured_request.headers["Authorization"] == "Bearer fish_test_key"
    assert captured_request.headers["User-agent"] == "VoxDubbing/0.1"
    assert captured_request.headers["Accept"] == "*/*"
    assert captured_request.headers["Model"] == settings.fish_audio_tts_model


def test_fish_audio_model_catalog_request_sends_user_agent_headers(monkeypatch):
    settings = replace(
        build_test_settings(Path("/tmp/voxdubbing.db"), Path("/tmp/object_store")),
        fish_audio_api_key="fish_test_key",
    )
    client = FishAudioModelCatalogClient(settings)
    captured_request: request.Request | None = None

    class StubResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self) -> bytes:
            return json.dumps({"items": []}).encode("utf-8")

    def fake_urlopen(req: request.Request, timeout: int):
        nonlocal captured_request
        captured_request = req
        assert timeout == settings.tts_timeout_seconds
        return StubResponse()

    monkeypatch.setattr("voxdubbing.infrastructure.fish_audio_models.request.urlopen", fake_urlopen)

    models = client.list_models(target_language="en")

    assert models == []
    assert captured_request is not None
    assert captured_request.headers["Authorization"] == "Bearer fish_test_key"
    assert captured_request.headers["User-agent"] == "VoxDubbing/0.1"
    assert captured_request.headers["Accept"] == "*/*"


def test_stripe_payment_provider_verifies_signed_webhook_and_maps_failed_payment_by_job_id(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(
        build_test_settings(db_path, storage_root),
        payment_provider="stripe",
        stripe_webhook_secret="whsec_test_123",
        stripe_webhook_tolerance_seconds=999999999,
    )
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)
    provider = build_payment_provider(settings)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            PaymentAttempt(
                payment_id="pay-1",
                job_id=job.job_id,
                provider="stripe_checkout",
                provider_reference="cs_test_existing",
                status=PaymentStatus.PROCESSING.value,
                amount_due=4.8,
                currency="USD",
                metadata_json={},
            )
        )
        job.presentation_state.payment_status = PaymentStatus.PROCESSING.value  # type: ignore[union-attr]
        session.commit()
        job_id = job.job_id

    payload = {
        "type": "payment_intent.payment_failed",
        "data": {
            "object": {
                "id": "pi_test_123",
                "metadata": {
                    "job_id": job_id,
                },
            }
        },
    }
    raw_body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    timestamp = "1710000000"
    signature = hmac.new(
        settings.stripe_webhook_secret.encode("utf-8"),  # type: ignore[union-attr]
        f"{timestamp}.{raw_body.decode('utf-8')}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    event = provider.parse_webhook_request(
        raw_body=raw_body,
        headers={"Stripe-Signature": f"t={timestamp},v1={signature}"},
    )
    assert event is not None
    assert event.event_type == "payment_intent.payment_failed"
    assert event.provider_reference == "pi_test_123"
    assert event.job_id == job_id

    with session_factory() as session:
        result = apply_workspace_payment_event(session, event=event)
        assert result is not None
        assert result.payment_status == PaymentStatus.FAILED
        assert result.unlock_status == UnlockStatus.LOCKED
        payment_attempt = session.scalar(select(PaymentAttempt).where(PaymentAttempt.job_id == job_id))
        assert payment_attempt is not None
        assert payment_attempt.status == PaymentStatus.FAILED


def test_workspace_segment_workbench_can_persist_draft_and_expose_assets(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        speaker = Speaker(speaker_id="speaker-1", job_id=job.job_id, label="Speaker A", metadata_json={})
        segment = Segment(
            segment_id="segment-1",
            job_id=job.job_id,
            speaker_id=speaker.speaker_id,
            start_seconds=1.0,
            end_seconds=3.0,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={},
        )
        session.add(speaker)
        session.add(segment)
        session.add(SegmentASR(segment_id=segment.segment_id, source_text="raw source", confidence=0.9, words_json=[]))
        session.add(
            MediaAsset(
                asset_id="segment-audio-1",
                job_id=job.job_id,
                kind=AssetKind.SEGMENT_AUDIO.value,
                uri="file:///tmp/segment.wav",
                metadata_json={"segment_id": segment.segment_id},
            )
        )
        session.commit()

        updated = update_workspace_segment_workbench_draft(
            session,
            job.job_id,
            segment.segment_id,
            SegmentWorkbenchDraft(
                corrected_text="corrected line",
                translated_text="translated line",
                tts_emotion_hint="calm",
                tts_tone_hint="soft tone",
                notes="watch the pause",
            ),
        )
        assert updated is not None
        assert updated.draft.corrected_text == "corrected line"

        loaded = get_workspace_segment_workbench(session, job.job_id, segment.segment_id)
        assert loaded is not None
        assert loaded.speaker_label == "Speaker A"
        assert loaded.source_text_raw == "raw source"
        assert loaded.source_audio.asset_id == "segment-audio-1"
        assert loaded.draft.translated_text == "translated line"
        assert len(loaded.history) == 1
        assert loaded.history[0].action == "draft_saved"


def test_workspace_segment_review_status_persists_and_flows_into_views(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        segment = Segment(
            segment_id="segment-review-1",
            job_id=job.job_id,
            speaker_id=None,
            start_seconds=0.0,
            end_seconds=1.0,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={},
        )
        session.add(segment)
        session.commit()

        updated = update_workspace_segment_review_status(
            session,
            job.job_id,
            segment.segment_id,
            SegmentReviewStatusUpdate(review_status=SegmentReviewStatus.NEEDS_WORK),
        )
        assert updated is not None
        assert updated.review_status == SegmentReviewStatus.NEEDS_WORK
        assert updated.history[-1].action == "review_status:needs_work"

        detail = get_job_detail(session, job.job_id)
        assert detail is not None
        reviewed_segment = next(item for item in detail.segments if item.segment_id == segment.segment_id)
        assert reviewed_segment.review_status == SegmentReviewStatus.NEEDS_WORK


def test_transcript_review_falls_back_to_canonical_segment_values(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        speaker = Speaker(speaker_id="speaker-transcript", job_id=job.job_id, label="Speaker Transcript", metadata_json={})
        segment = Segment(
            segment_id="segment-transcript",
            job_id=job.job_id,
            speaker_id=speaker.speaker_id,
            start_seconds=0.0,
            end_seconds=1.2,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={},
        )
        session.add_all(
            [
                speaker,
                segment,
                SegmentASR(segment_id=segment.segment_id, source_text="raw transcript", confidence=0.9, words_json=[]),
                SegmentTranscriptCorrection(
                    segment_id=segment.segment_id,
                    corrected_text="canonical corrected transcript",
                    notes_json={},
                    model_name="stub-corrector",
                ),
            ]
        )
        session.commit()

        review = get_workspace_transcript_review(session, job.job_id)

        assert review is not None
        assert review.approved is False
        assert review.lines[0].segment_id == segment.segment_id
        assert review.lines[0].source_text_raw == "raw transcript"
        assert review.lines[0].corrected_text_current == "canonical corrected transcript"
        assert review.lines[0].draft_text == "canonical corrected transcript"


def test_translation_review_falls_back_to_canonical_segment_values(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        speaker = Speaker(speaker_id="speaker-translation", job_id=job.job_id, label="Speaker Translation", metadata_json={})
        segment = Segment(
            segment_id="segment-translation",
            job_id=job.job_id,
            speaker_id=speaker.speaker_id,
            start_seconds=0.5,
            end_seconds=1.7,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={},
        )
        session.add_all(
            [
                speaker,
                segment,
                SegmentTranscriptCorrection(
                    segment_id=segment.segment_id,
                    corrected_text="canonical corrected translation source",
                    notes_json={},
                    model_name="stub-corrector",
                ),
                SegmentTranslation(
                    segment_id=segment.segment_id,
                    translated_text="canonical translated text",
                    notes_json={},
                    model_name="stub-translator",
                ),
            ]
        )
        session.commit()

        review = get_workspace_translation_review(session, job.job_id)

        assert review is not None
        assert review.approved is False
        assert review.lines[0].segment_id == segment.segment_id
        assert review.lines[0].corrected_text_current == "canonical corrected translation source"
        assert review.lines[0].translated_text_current == "canonical translated text"
        assert review.lines[0].draft_text == "canonical translated text"


def test_voice_review_falls_back_to_expression_summary(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    expression_summary = {"emotion": "warm", "energy": "steady"}

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        speaker = Speaker(
            speaker_id="speaker-voice",
            job_id=job.job_id,
            label="Speaker Voice",
            metadata_json={"voice_assignment": {"voice_id": "voice-123"}},
        )
        segment = Segment(
            segment_id="segment-voice",
            job_id=job.job_id,
            speaker_id=speaker.speaker_id,
            start_seconds=1.0,
            end_seconds=2.4,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={},
        )
        session.add_all(
            [
                speaker,
                segment,
                SegmentExpression(
                    segment_id=segment.segment_id,
                    features_json=expression_summary,
                    model_name="stub-expression",
                ),
            ]
        )
        session.commit()

        review = get_workspace_voice_review(session, job.job_id)

        assert review is not None
        assert review.approved is False
        assert len(review.speakers) == 1
        assert review.speakers[0].speaker_id == speaker.speaker_id
        assert review.speakers[0].voice_assignment == {"voice_id": "voice-123"}
        assert review.speakers[0].draft_voice_assignment == {"voice_id": "voice-123"}
        assert review.segments[0].segment_id == segment.segment_id
        assert review.segments[0].expression_summary_current == expression_summary
        assert review.segments[0].draft_expression_summary == expression_summary


def test_checkpoint_approval_defaults_to_unapproved(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )

        transcript_review = get_workspace_transcript_review(session, job.job_id)
        translation_review = get_workspace_translation_review(session, job.job_id)
        voice_review = get_workspace_voice_review(session, job.job_id)

        assert transcript_review is not None
        assert translation_review is not None
        assert voice_review is not None
        assert transcript_review.approved is False
        assert transcript_review.approved_at is None
        assert translation_review.approved is False
        assert translation_review.approved_at is None
        assert voice_review.approved is False
        assert voice_review.approved_at is None


def test_get_workspace_transcript_review_returns_lines_and_drafts(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        speaker = Speaker(speaker_id="speaker-transcript-draft", job_id=job.job_id, label="Speaker Draft", metadata_json={})
        segment = Segment(
            segment_id="segment-transcript-draft",
            job_id=job.job_id,
            speaker_id=speaker.speaker_id,
            start_seconds=0.0,
            end_seconds=1.0,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={"studio_review": {"transcription": {"draft_text": "draft overlay line"}}},
        )
        session.add_all(
            [
                speaker,
                segment,
                SegmentASR(segment_id=segment.segment_id, source_text="raw transcript", confidence=0.91, words_json=[]),
                SegmentTranscriptCorrection(
                    segment_id=segment.segment_id,
                    corrected_text="canonical corrected transcript",
                    notes_json={},
                    model_name="stub-corrector",
                ),
            ]
        )
        session.commit()

        review = get_workspace_transcript_review(session, job.job_id)

        assert review is not None
        assert review.lines[0].segment_id == segment.segment_id
        assert review.lines[0].corrected_text_current == "canonical corrected transcript"
        assert review.lines[0].draft_text == "draft overlay line"


def test_save_workspace_transcript_review_persists_studio_review_metadata(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        segment = Segment(
            segment_id="segment-transcript-save",
            job_id=job.job_id,
            speaker_id=None,
            start_seconds=0.0,
            end_seconds=1.0,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={},
        )
        session.add_all(
            [
                segment,
                SegmentASR(segment_id=segment.segment_id, source_text="raw transcript", confidence=0.95, words_json=[]),
                SegmentTranscriptCorrection(
                    segment_id=segment.segment_id,
                    corrected_text="canonical corrected transcript",
                    notes_json={},
                    model_name="stub-corrector",
                ),
            ]
        )
        session.commit()

        review = save_workspace_transcript_review(
            session,
            job.job_id,
            TranscriptReviewSaveRequest(lines=[{"segment_id": segment.segment_id, "draft_text": "saved draft line"}]),
        )

        assert review is not None
        assert review.lines[0].draft_text == "saved draft line"
        refreshed_segment = session.get(Segment, segment.segment_id)
        assert refreshed_segment is not None
        assert refreshed_segment.metadata_json["studio_review"]["transcription"]["draft_text"] == "saved draft line"


def test_approve_workspace_transcript_review_marks_checkpoint_state(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", mode=JobMode.STUDIO),
            upload_path=source_video,
            upload_filename="source.mp4",
        )

        segment = Segment(
            segment_id="segment-transcript-approve",
            job_id=job.job_id,
            speaker_id=None,
            start_seconds=0.0,
            end_seconds=1.0,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={"studio_review": {"transcription": {"draft_text": "approved transcript draft"}}},
        )
        session.add(segment)
        session.add(
            SegmentASR(segment_id=segment.segment_id, source_text="raw transcript", confidence=0.95, words_json=[])
        )
        session.commit()

        approval = approve_workspace_transcript_review(session, job.job_id)

        assert approval is not None
        assert approval.approved is True
        refreshed_job = session.get(Job, job.job_id)
        assert refreshed_job is not None
        checkpoint_state = refreshed_job.presentation_state.metadata_json["studio_checkpoint_state"]["transcription"]
        assert checkpoint_state["approved"] is True
        assert checkpoint_state["approved_at"]
        refreshed_correction = session.get(SegmentTranscriptCorrection, segment.segment_id)
        assert refreshed_correction is not None
        assert refreshed_correction.corrected_text == "approved transcript draft"
        translate_tasks = session.scalars(
            select(Task).where(Task.job_id == job.job_id, Task.stage == PipelineStage.TRANSLATE.value)
        ).all()
        assert len(translate_tasks) == 1
        assert translate_tasks[0].status == ProcessingStatus.PENDING.value


def test_save_workspace_translation_review_persists_studio_review_metadata(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        segment = Segment(
            segment_id="segment-translation-save",
            job_id=job.job_id,
            speaker_id=None,
            start_seconds=0.0,
            end_seconds=1.0,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={},
        )
        session.add_all(
            [
                segment,
                SegmentTranscriptCorrection(
                    segment_id=segment.segment_id,
                    corrected_text="canonical corrected source",
                    notes_json={},
                    model_name="stub-corrector",
                ),
                SegmentTranslation(
                    segment_id=segment.segment_id,
                    translated_text="canonical translated text",
                    notes_json={},
                    model_name="stub-translator",
                ),
            ]
        )
        session.commit()

        review = save_workspace_translation_review(
            session,
            job.job_id,
            TranslationReviewSaveRequest(lines=[{"segment_id": segment.segment_id, "draft_text": "saved translation"}]),
        )

        assert review is not None
        assert review.lines[0].draft_text == "saved translation"
        refreshed_segment = session.get(Segment, segment.segment_id)
        assert refreshed_segment is not None
        assert refreshed_segment.metadata_json["studio_review"]["translation"]["draft_text"] == "saved translation"


def test_approve_workspace_translation_review_marks_checkpoint_state(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", mode=JobMode.STUDIO),
            upload_path=source_video,
            upload_filename="source.mp4",
        )

        segment = Segment(
            segment_id="segment-translation-approve",
            job_id=job.job_id,
            speaker_id=None,
            start_seconds=0.0,
            end_seconds=1.0,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={"studio_review": {"translation": {"draft_text": "approved translation draft"}}},
        )
        session.add(segment)
        session.add(
            SegmentTranslation(
                segment_id=segment.segment_id,
                translated_text="old translation",
                notes_json={},
                model_name="stub-translator",
            )
        )
        session.commit()

        approval = approve_workspace_translation_review(session, job.job_id)

        assert approval is not None
        assert approval.approved is True
        refreshed_job = session.get(Job, job.job_id)
        assert refreshed_job is not None
        checkpoint_state = refreshed_job.presentation_state.metadata_json["studio_checkpoint_state"]["translation"]
        assert checkpoint_state["approved"] is True
        assert checkpoint_state["approved_at"]
        refreshed_segment = session.get(Segment, segment.segment_id)
        assert refreshed_segment is not None
        assert refreshed_segment.translation_result is not None
        assert refreshed_segment.translation_result.translated_text == "approved translation draft"
        voice_tasks = session.scalars(
            select(Task).where(Task.job_id == job.job_id, Task.stage == PipelineStage.VOICE_ONBOARD.value)
        ).all()
        assert len(voice_tasks) == 1
        assert voice_tasks[0].status == ProcessingStatus.PENDING.value


def test_save_workspace_voice_review_persists_speaker_and_segment_drafts(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        speaker = Speaker(
            speaker_id="speaker-voice-save",
            job_id=job.job_id,
            label="Speaker Voice Save",
            metadata_json={"voice_assignment": {"voice_id": "voice-123"}},
        )
        segment = Segment(
            segment_id="segment-voice-save",
            job_id=job.job_id,
            speaker_id=speaker.speaker_id,
            start_seconds=0.0,
            end_seconds=1.0,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={},
        )
        session.add_all(
            [
                speaker,
                segment,
                SegmentExpression(
                    segment_id=segment.segment_id,
                    features_json={"emotion": "warm"},
                    model_name="stub-expression",
                ),
            ]
        )
        session.commit()

        review = save_workspace_voice_review(
            session,
            job.job_id,
            VoiceReviewSaveRequest(
                speakers=[{"speaker_id": speaker.speaker_id, "draft_voice_assignment": {"voice_id": "voice-999"}}],
                segments=[{"segment_id": segment.segment_id, "draft_expression_summary": {"emotion": "intense"}}],
            ),
        )

        assert review is not None
        assert review.speakers[0].draft_voice_assignment == {"voice_id": "voice-999"}
        assert review.segments[0].draft_expression_summary == {"emotion": "intense"}
        refreshed_segment = session.get(Segment, segment.segment_id)
        assert refreshed_segment is not None
        assert refreshed_segment.metadata_json["studio_review"]["voice"]["draft_voice_assignment"] == {"voice_id": "voice-999"}
        assert refreshed_segment.metadata_json["studio_review"]["voice"]["draft_expression_summary"] == {"emotion": "intense"}


def test_approve_workspace_voice_review_marks_checkpoint_state(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", mode=JobMode.STUDIO),
            upload_path=source_video,
            upload_filename="source.mp4",
        )

        speaker = Speaker(
            speaker_id="speaker-voice-approve",
            job_id=job.job_id,
            label="Speaker Voice Approve",
            metadata_json={"voice_assignment": {"voice_id": "voice-123"}},
        )
        segment = Segment(
            segment_id="segment-voice-approve",
            job_id=job.job_id,
            speaker_id=speaker.speaker_id,
            start_seconds=0.0,
            end_seconds=1.0,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={
                "studio_review": {
                    "voice": {
                        "draft_expression_summary": {
                            "emotion_hint": "intense",
                            "tone_hint": "urgent",
                        }
                    }
                }
            },
        )
        session.add_all(
            [
                speaker,
                segment,
                SegmentExpression(
                    segment_id=segment.segment_id,
                    features_json={"emotion_hint": "warm", "tone_hint": "steady"},
                    model_name="stub-expression",
                ),
                SegmentTranslation(
                    segment_id=segment.segment_id,
                    translated_text="translated text",
                    notes_json={},
                    model_name="stub-translator",
                ),
            ]
        )
        session.commit()

        approval = approve_workspace_voice_review(session, job.job_id, settings=settings)

        assert approval is not None
        assert approval.approved is True
        refreshed_job = session.get(Job, job.job_id)
        assert refreshed_job is not None
        checkpoint_state = refreshed_job.presentation_state.metadata_json["studio_checkpoint_state"]["voice"]
        assert checkpoint_state["approved"] is True
        assert checkpoint_state["approved_at"]
        refreshed_segment = session.get(Segment, segment.segment_id)
        assert refreshed_segment is not None
        assert refreshed_segment.expression_result is not None
        assert refreshed_segment.expression_result.features_json["emotion_hint"] == "intense"
        assert refreshed_segment.expression_result.features_json["tone_hint"] == "urgent"
        tts_tasks = session.scalars(
            select(Task).where(Task.job_id == job.job_id, Task.stage == PipelineStage.TTS.value)
        ).all()
        assert len(tts_tasks) == 1
        assert tts_tasks[0].status == ProcessingStatus.PENDING.value


def test_split_workspace_segment_creates_new_segment_and_queues_asr(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            MediaAsset(
                asset_id="source-audio-1",
                job_id=job.job_id,
                kind=AssetKind.SOURCE_AUDIO.value,
                uri="file:///tmp/source.wav",
                metadata_json={"duration_seconds": 5.0},
            )
        )
        segment = Segment(
            segment_id="segment-split-1",
            job_id=job.job_id,
            speaker_id=None,
            start_seconds=0.0,
            end_seconds=4.0,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={"workbench": {"review_status": SegmentReviewStatus.APPROVED.value, "history": [{"entry_id": "stale"}]}},
        )
        session.add(segment)
        session.commit()

        response = split_workspace_segment(
            session,
            job.job_id,
            segment.segment_id,
            SegmentSplitRequest(boundary_seconds=2.0),
            settings=settings,
        )
        assert response is not None
        assert response.queued_stage == PipelineStage.ASR
        assert len(response.affected_segment_ids) == 2

        segments = session.scalars(select(Segment).where(Segment.job_id == job.job_id).order_by(Segment.start_seconds.asc())).all()
        assert len(segments) == 2
        assert segments[0].end_seconds == 2.0
        assert segments[1].start_seconds == 2.0
        assert "workbench" not in (segments[0].metadata_json or {})
        assert "workbench" not in (segments[1].metadata_json or {})


def test_merge_workspace_segment_merges_adjacent_segments_and_queues_asr(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        left = Segment(
            segment_id="segment-merge-left",
            job_id=job.job_id,
            speaker_id=None,
            start_seconds=0.0,
            end_seconds=1.5,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={"workbench": {"review_status": SegmentReviewStatus.NEEDS_WORK.value, "history": [{"entry_id": "stale-left"}]}},
        )
        right = Segment(
            segment_id="segment-merge-right",
            job_id=job.job_id,
            speaker_id=None,
            start_seconds=1.5,
            end_seconds=3.0,
            overlap=False,
            status=ProcessingStatus.DONE.value,
            metadata_json={},
        )
        session.add_all([left, right])
        session.commit()

        response = merge_workspace_segment(
            session,
            job.job_id,
            left.segment_id,
            SegmentMergeRequest(direction="next"),
        )
        assert response is not None
        assert response.primary_segment_id == left.segment_id
        assert response.queued_stage == PipelineStage.ASR

        segments = session.scalars(select(Segment).where(Segment.job_id == job.job_id).order_by(Segment.start_seconds.asc())).all()
        assert len(segments) == 1
        assert segments[0].start_seconds == 0.0
        assert segments[0].end_seconds == 3.0
        assert "workbench" not in (segments[0].metadata_json or {})


def test_workspace_segment_workbench_regeneration_queues_targeted_tts_preview(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            Segment(
                segment_id="segment-2",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=2.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={
                    "workbench": {
                        "draft": {
                            "corrected_text": "",
                            "translated_text": "manual translation",
                            "tts_emotion_hint": "excited",
                            "tts_tone_hint": "",
                            "notes": "manual tweak",
                        }
                    }
                },
            )
        )
        session.add(
            SegmentTTS(
                segment_id="segment-2",
                audio_asset_id="tts-asset-2",
                voice_profile="demo",
                duration_seconds=2.0,
            )
        )
        session.add(
            MediaAsset(
                asset_id="tts-asset-2",
                job_id=job.job_id,
                kind=AssetKind.TTS_AUDIO.value,
                uri="file:///tmp/tts.wav",
                metadata_json={},
            )
        )
        session.add(
            SegmentAlignment(
                segment_id="segment-2",
                target_start_seconds=0.0,
                target_end_seconds=2.0,
                stretch_ratio=1.0,
                metadata_json={"aligned_audio_uri": "file:///tmp/aligned.wav"},
            )
        )
        session.add(
            MediaAsset(
                asset_id="aligned-asset-2",
                job_id=job.job_id,
                kind=AssetKind.ALIGNED_AUDIO.value,
                uri="file:///tmp/aligned.wav",
                metadata_json={"segment_id": "segment-2"},
            )
        )
        session.add(
            MediaAsset(
                asset_id="final-video-2",
                job_id=job.job_id,
                kind=AssetKind.FINAL_VIDEO.value,
                uri="file:///tmp/final.mp4",
                metadata_json={},
            )
        )
        session.commit()

        result = regenerate_workspace_segment(
            session,
            job.job_id,
            "segment-2",
            SegmentWorkbenchRegenerateRequest(start_stage="translation"),
        )
        assert result is not None
        assert result.queued_stage == PipelineStage.TTS

        queued_task = session.scalar(select(Task).where(Task.task_id == result.task_id))
        assert queued_task is not None
        assert queued_task.payload_json.get("workbench_preview") is True

        translation = session.get(SegmentTranslation, "segment-2")
        assert translation is not None
        assert translation.translated_text == "manual translation"

        final_video = session.get(MediaAsset, "final-video-2")
        assert final_video is None


def test_apply_workspace_segment_to_final_mix_queues_segment_rerender(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            Segment(
                segment_id="segment-3",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=2.0,
                overlap=False,
                status=ProcessingStatus.DONE.value,
                metadata_json={
                    "workbench": {
                        "draft": {
                            "corrected_text": "manual corrected",
                            "translated_text": "",
                            "tts_emotion_hint": "",
                            "tts_tone_hint": "",
                            "notes": "apply this",
                        }
                    }
                },
            )
        )
        session.add(
            SegmentTranslation(
                segment_id="segment-3",
                translated_text="existing translation",
                notes_json={},
                model_name="stub",
            )
        )
        session.add(
            SegmentAlignment(
                segment_id="segment-3",
                target_start_seconds=0.0,
                target_end_seconds=2.0,
                stretch_ratio=1.0,
                metadata_json={"aligned_audio_uri": "file:///tmp/aligned-segment-3.wav"},
            )
        )
        session.add(
            MediaAsset(
                asset_id="aligned-asset-3",
                job_id=job.job_id,
                kind=AssetKind.ALIGNED_AUDIO.value,
                uri="file:///tmp/aligned-segment-3.wav",
                metadata_json={"segment_id": "segment-3"},
            )
        )
        session.add(
            MediaAsset(
                asset_id="final-video-3",
                job_id=job.job_id,
                kind=AssetKind.FINAL_VIDEO.value,
                uri="file:///tmp/final.mp4",
                metadata_json={},
            )
        )
        session.commit()

        result = apply_workspace_segment_to_final_mix(
            session,
            job.job_id,
            "segment-3",
            force_segment_remix=False,
        )
        assert result is not None
        assert result.queued_stage == PipelineStage.TRANSLATE

        refreshed = get_workspace_segment_workbench(session, job.job_id, "segment-3")
        assert refreshed is not None
        assert refreshed.approved_for_final_mix is True
        assert any(entry.action == "apply_final_mix" for entry in refreshed.history)

        final_video = session.get(MediaAsset, "final-video-3")
        assert final_video is None


def test_apply_workspace_segment_to_final_mix_dialogue_mode_forces_segment_remix(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    source_video.write_text("video placeholder", encoding="utf-8")

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add_all(
            [
                Segment(
                    segment_id="segment-a",
                    job_id=job.job_id,
                    speaker_id=None,
                    start_seconds=0.0,
                    end_seconds=1.0,
                    overlap=False,
                    status=ProcessingStatus.DONE.value,
                    metadata_json={},
                ),
                Segment(
                    segment_id="segment-b",
                    job_id=job.job_id,
                    speaker_id=None,
                    start_seconds=1.0,
                    end_seconds=2.0,
                    overlap=False,
                    status=ProcessingStatus.DONE.value,
                    metadata_json={"workbench": {"draft": {"translated_text": "override line", "corrected_text": "", "tts_emotion_hint": "", "tts_tone_hint": "", "notes": ""}}},
                ),
            ]
        )
        session.commit()

        result = apply_workspace_segment_to_final_mix(
            session,
            job.job_id,
            "segment-b",
            force_segment_remix=True,
        )
        assert result is not None
        assert result.queued_stage == PipelineStage.TTS
        assert result.queued_task_count == 2

        presentation = session.get(Job, job.job_id).presentation_state  # type: ignore[union-attr]
        assert presentation is not None
        assert presentation.metadata_json.get("force_segment_mix") is True


def test_minimaxi_client_wraps_read_timeout(monkeypatch):
    client = MiniMaxiChatClient(
        api_key="test-key",
        api_base_url="https://api.minimaxi.com/v1",
        model="MiniMax-M2.7",
        timeout_seconds=12.5,
    )

    def _raise_timeout(*args, **kwargs):
        raise TimeoutError("timed out")

    monkeypatch.setattr(request, "urlopen", _raise_timeout)

    try:
        client.complete_text(system_prompt="system", user_prompt="user")
    except RuntimeError as exc:
        assert str(exc) == "MiniMaxi request timed out after 12.5s"
    else:  # pragma: no cover - defensive assertion
        raise AssertionError("expected MiniMaxi timeout to be wrapped in RuntimeError")


def test_google_cloud_translator_uses_api_key_translate_endpoint(monkeypatch, tmp_path):
    settings = replace(
        build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store"),
        translation_provider="google_cloud",
    )
    object.__setattr__(settings, "google_cloud_translate_api_key", "test-google-key")
    object.__setattr__(settings, "google_cloud_translate_api_base_url", "https://translation.googleapis.com")

    captured: dict[str, object] = {}

    class _FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self):
            return json.dumps(
                {
                    "data": {
                        "translations": [
                            {
                                "translatedText": "Bonjour tout le monde",
                            }
                        ]
                    }
                }
            ).encode("utf-8")

    def _fake_urlopen(req, timeout):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.header_items())
        captured["body"] = json.loads(req.data.decode("utf-8"))
        captured["timeout"] = timeout
        return _FakeResponse()

    monkeypatch.setattr(request, "urlopen", _fake_urlopen)

    translator = build_translator(settings)
    result = translator.translate(
        source_text="Hello world",
        source_language="en",
        target_language="fr",
        segment_duration_seconds=1.2,
        source_words=[],
        expression_features={},
        context_package=None,
    )

    assert result.translated_text == "Bonjour tout le monde"
    assert result.notes["provider"] == "google_cloud"
    assert result.model_name == "google-cloud-translate-basic-v2"
    assert captured["url"] == "https://translation.googleapis.com/language/translate/v2?key=test-google-key"
    assert captured["headers"] == {"Content-type": "application/json"}
    assert captured["body"] == {
        "q": ["Hello world"],
        "source": "en",
        "target": "fr",
        "format": "text",
    }
    assert captured["timeout"] == 60.0


def test_google_cloud_translation_provider_falls_back_to_stub_transcript_corrector(tmp_path):
    settings = replace(
        build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store"),
        translation_provider="google_cloud",
        google_cloud_translate_api_key="test-google-key",
    )

    corrector = build_transcript_corrector(settings)

    assert isinstance(corrector, StubTranscriptCorrector)


def test_ffmpeg_audio_extractor_surfaces_stderr(monkeypatch, tmp_path):
    settings = build_test_settings(tmp_path / "voxdubbing.db", tmp_path / "object_store")
    storage = LocalObjectStorage(tmp_path / "object_store")
    extractor = FFmpegAudioExtractor(settings, storage)

    def _raise_called_process_error(*args, **kwargs):
        raise subprocess.CalledProcessError(
            returncode=254,
            cmd=["ffmpeg", "-i", "broken.mp4"],
            stderr="moov atom not found",
            output="",
        )

    monkeypatch.setattr(subprocess, "run", _raise_called_process_error)

    try:
        extractor._run_ffmpeg(["ffmpeg", "-i", "broken.mp4"])
    except RuntimeError as exc:
        message = str(exc)
        assert "exit status 254" in message
        assert "moov atom not found" in message
        assert "ffmpeg -i broken.mp4" in message
    else:  # pragma: no cover - defensive assertion
        raise AssertionError("expected ffmpeg failure to be wrapped in RuntimeError")


def test_worker_marks_failed_task_without_aborting_process(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=FailingTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )

    while worker.run_once():
        pass

    with session_factory() as session:
        detail = get_job_detail(session, job_id)
        assert detail is not None
        failed_task = next(task for task in detail.tasks if task.stage == "TRANSCRIPT_CORRECT")
        assert failed_task.status == ProcessingStatus.DONE
        assert any(task.stage == "TRANSLATE" and task.status == ProcessingStatus.DONE for task in detail.tasks)
        assert any(segment.translated_text for segment in detail.segments)


def test_demo_pipeline_runs_to_completion(tmp_path, monkeypatch):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"

    monkeypatch.setenv("VOXDUBBING_DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VOXDUBBING_STORAGE_ROOT", str(storage_root))
    monkeypatch.setenv("VOXDUBBING_DEFAULT_SEGMENTS", "3")
    monkeypatch.setenv("VOXDUBBING_FFMPEG_PATH", "ffmpeg")
    monkeypatch.setenv("VOXDUBBING_FFPROBE_PATH", "ffprobe")
    monkeypatch.setenv("VOXDUBBING_SPEECH_PROVIDER", "local")

    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    while worker.run_once():
        pass

    with session_factory() as session:
        detail = get_job_detail(session, job_id)
        assert detail is not None
        assert detail.status == ProcessingStatus.DONE
        assert len(detail.speakers) == 2
        assert len(detail.segments) == 2
        assert any(asset.kind == "FINAL_VIDEO" for asset in detail.assets)
        assert any(asset.kind == "SOURCE_AUDIO" for asset in detail.assets)
        assert any(asset.kind == "DIARIZATION_RTTM" for asset in detail.assets)
        assert any(asset.kind == "CANONICAL_METADATA" for asset in detail.assets)
        assert any(asset.kind == "TRANSCRIPT_CORRECTION_METADATA" for asset in detail.assets)
        assert any(asset.kind == "TRANSLATION_METADATA" for asset in detail.assets)
        assert any(asset.kind == "SEGMENT_AUDIO" for asset in detail.assets)
        assert any(asset.kind == "ALIGNED_AUDIO" for asset in detail.assets)
        assert any(asset.kind == "BACKGROUND_AUDIO" for asset in detail.assets)
        assert len([task for task in detail.tasks if task.stage == "TRANSCRIPT_CORRECT"]) == 1
        assert len([task for task in detail.tasks if task.stage == "TRANSLATE"]) == 1
        assert all(segment.translated_text for segment in detail.segments)
        assert all(segment.source_text.startswith("stub transcript for ") for segment in detail.segments)
        assert all(segment.source_text_raw.startswith("stub transcript for ") for segment in detail.segments)
        assert all(segment.expression_summary is not None for segment in detail.segments)
        assert all("stub transcript for " in segment.translated_text for segment in detail.segments)
        assert detail.segments[0].speaker_id is not None
        assert detail.segments[1].speaker_id is not None
        assert detail.speakers[0].voice_profile is not None
        assert detail.speakers[1].voice_profile is not None
        assert detail.speakers[0].voice_profile["voice_id"] != detail.speakers[1].voice_profile["voice_id"]
        assert detail.speakers[0].voice_profile.get("assignment_notes") is not None
        assert all(segment.alignment_summary is not None for segment in detail.segments)
        assert all("aligned_audio_uri" in segment.alignment_summary for segment in detail.segments)


def test_translation_failure_falls_back_and_pipeline_continues(tmp_path, monkeypatch):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"

    monkeypatch.setenv("VOXDUBBING_DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VOXDUBBING_STORAGE_ROOT", str(storage_root))
    monkeypatch.setenv("VOXDUBBING_DEFAULT_SEGMENTS", "3")
    monkeypatch.setenv("VOXDUBBING_FFMPEG_PATH", "ffmpeg")
    monkeypatch.setenv("VOXDUBBING_FFPROBE_PATH", "ffprobe")
    monkeypatch.setenv("VOXDUBBING_SPEECH_PROVIDER", "local")

    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=FailingTranslator(),
        tts_provider=StubTTSProvider(),
    )
    while worker.run_once():
        pass

    with session_factory() as session:
        detail = get_job_detail(session, job_id)
        assert detail is not None
        assert detail.status == ProcessingStatus.DONE
        translate_tasks = [task for task in detail.tasks if task.stage == "TRANSLATE"]
        assert len(translate_tasks) == 1
        assert translate_tasks[0].status == ProcessingStatus.DONE
        assert any(segment.translated_text for segment in detail.segments)

        tts_asset = next(asset for asset in detail.assets if asset.kind == "TTS_AUDIO")
        mixed_asset = next(asset for asset in detail.assets if asset.kind == "MIXED_AUDIO")
        final_video_asset = next(asset for asset in detail.assets if asset.kind == "FINAL_VIDEO")

        for asset in (tts_asset, mixed_asset):
            wav_path = storage.uri_to_path(asset.uri)
            with wave.open(str(wav_path), "rb") as wav_file:
                assert wav_file.getnchannels() == 1
                assert wav_file.getframerate() == 16000
                assert wav_file.getnframes() > 0

        final_video_path = storage.uri_to_path(final_video_asset.uri)
        assert probe_stream_types(final_video_path) == {"audio", "video"}
        canonical_asset = next(asset for asset in detail.assets if asset.kind == "CANONICAL_METADATA")
        canonical_payload = json.loads(storage.uri_to_path(canonical_asset.uri).read_text(encoding="utf-8"))
        assert canonical_payload["job_id"] == job_id
        assert len(canonical_payload["segments"]) == 2
        assert len(canonical_payload["speakers"]) == 2
        assert "paragraphs" in canonical_payload
        assert "conversation_windows" in canonical_payload
        assert canonical_payload["schema_version"] == 3
        assert canonical_payload["segments"][0]["tts_plan"]["resolved_plan"] is not None
        translation_asset = next(asset for asset in detail.assets if asset.kind == "TRANSLATION_METADATA")
        translation_payload = json.loads(storage.uri_to_path(translation_asset.uri).read_text(encoding="utf-8"))
        assert "<turn " in translation_payload["tagged_conversation_text"]

        mixed_asset_row = session.query(MediaAsset).filter(MediaAsset.job_id == job_id, MediaAsset.kind == "MIXED_AUDIO").one()
        assert mixed_asset_row.metadata_json["ducking_enabled"] is True
        assert mixed_asset_row.metadata_json["overlap_segment_count"] >= 1
        assert mixed_asset_row.metadata_json["background_source"] == "background_audio"


def test_full_conversation_translation_is_not_overwritten_by_segment_fallback(tmp_path, monkeypatch):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"

    monkeypatch.setenv("VOXDUBBING_DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VOXDUBBING_STORAGE_ROOT", str(storage_root))
    monkeypatch.setenv("VOXDUBBING_DEFAULT_SEGMENTS", "3")
    monkeypatch.setenv("VOXDUBBING_FFMPEG_PATH", "ffmpeg")
    monkeypatch.setenv("VOXDUBBING_FFPROBE_PATH", "ffprobe")
    monkeypatch.setenv("VOXDUBBING_SPEECH_PROVIDER", "local")

    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=ConversationOnlyTranslator(),
        tts_provider=StubTTSProvider(),
    )
    while worker.run_once():
        pass

    with session_factory() as session:
        detail = get_job_detail(session, job_id)
        assert detail is not None
        assert detail.status == ProcessingStatus.DONE
        assert all(segment.translated_text.startswith("conversation::") for segment in detail.segments)


def test_assemblyai_speech_provider_runs_to_completion(tmp_path, monkeypatch):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"

    monkeypatch.setenv("VOXDUBBING_DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VOXDUBBING_STORAGE_ROOT", str(storage_root))
    monkeypatch.setenv("VOXDUBBING_FFMPEG_PATH", "ffmpeg")
    monkeypatch.setenv("VOXDUBBING_FFPROBE_PATH", "ffprobe")
    monkeypatch.setenv("VOXDUBBING_SPEECH_PROVIDER", "assemblyai")

    settings = replace(
        build_test_settings(db_path, storage_root),
        speech_provider="assemblyai",
        diarization_provider="assemblyai",
        asr_provider="assemblyai",
    )
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="zh", target_language="en"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        speech_analyzer=StubSpeechAnalyzer(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    while worker.run_once():
        pass

    with session_factory() as session:
        detail = get_job_detail(session, job_id)
        assert detail is not None
        assert detail.status == ProcessingStatus.DONE
        assert len(detail.speakers) == 2
        assert len(detail.segments) == 2
        assert any(asset.kind == "SPEECH_METADATA" for asset in detail.assets)
        assert not any(asset.kind == "RECONCILIATION_METADATA" for asset in detail.assets)
        assert any(asset.kind == "BACKGROUND_AUDIO" for asset in detail.assets)
        assert all(
            segment.source_text.startswith("assembly") or segment.source_text.startswith("second")
            for segment in detail.segments
        )
        assert all(segment.expression_summary is not None for segment in detail.segments)
        assert detail.segments[0].expression_summary["emotion_hint"] in {"warm", "excited", "emphatic"}
        assert detail.segments[1].expression_summary["emotion_hint"] in {"somber", "tense", "emphatic"}
        assert all(segment.alignment_summary is not None for segment in detail.segments)
        assert detail.speakers[0].voice_profile is not None
        assert detail.speakers[1].voice_profile is not None
        assert detail.speakers[0].voice_profile["voice_id"] != detail.speakers[1].voice_profile["voice_id"]
        assert detail.speakers[0].voice_profile.get("assignment_notes") is not None
        assert any(asset.kind == "PREVIEW_VIDEO" for asset in detail.assets)
        canonical_asset = next(asset for asset in detail.assets if asset.kind == "CANONICAL_METADATA")
        canonical_payload = json.loads(storage.uri_to_path(canonical_asset.uri).read_text(encoding="utf-8"))
        assert canonical_payload["media"]["speech_metadata_uri"] is not None
        assert canonical_payload["media"]["reconciliation_metadata_uri"] is None
        assert len(canonical_payload["utterances"]) == 2
        assert len(canonical_payload["words"]) == 2
        assert "paragraphs" in canonical_payload
        assert "conversation_windows" in canonical_payload
        assert canonical_payload["segments"][0]["tts_plan"]["resolved_plan"] is not None
        final_video_asset = next(asset for asset in detail.assets if asset.kind == "FINAL_VIDEO")
        assert probe_stream_types(storage.uri_to_path(final_video_asset.uri)) == {"audio", "video"}


def test_assemblyai_speech_provider_detects_auto_source_language(tmp_path, monkeypatch):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"

    monkeypatch.setenv("VOXDUBBING_DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VOXDUBBING_STORAGE_ROOT", str(storage_root))
    monkeypatch.setenv("VOXDUBBING_FFMPEG_PATH", "ffmpeg")
    monkeypatch.setenv("VOXDUBBING_FFPROBE_PATH", "ffprobe")
    monkeypatch.setenv("VOXDUBBING_SPEECH_PROVIDER", "assemblyai")

    settings = replace(
        build_test_settings(db_path, storage_root),
        speech_provider="assemblyai",
        diarization_provider="assemblyai",
        asr_provider="assemblyai",
    )
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source-auto.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="auto", target_language="en"),
            upload_path=source_video,
            upload_filename="source-auto.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        speech_analyzer=StubSpeechAnalyzer(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    while worker.run_once():
        pass

    with session_factory() as session:
        persisted_job = session.get(Job, job_id)
        assert persisted_job is not None
        assert persisted_job.source_language == "en"
        speech_asset = session.scalar(
            select(MediaAsset).where(
                MediaAsset.job_id == job_id,
                MediaAsset.kind == AssetKind.SPEECH_METADATA.value,
            )
        )
        assert speech_asset is not None
        assert speech_asset.metadata_json["detected_language"] == "en"
        detail = get_job_detail(session, job_id)
        assert detail is not None
        assert detail.status == ProcessingStatus.DONE


def test_fish_audio_native_speech_provider_runs_to_completion(tmp_path, monkeypatch):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"

    monkeypatch.setenv("VOXDUBBING_DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("VOXDUBBING_STORAGE_ROOT", str(storage_root))
    monkeypatch.setenv("VOXDUBBING_FFMPEG_PATH", "ffmpeg")
    monkeypatch.setenv("VOXDUBBING_FFPROBE_PATH", "ffprobe")
    monkeypatch.setenv("VOXDUBBING_SPEECH_PROVIDER", "fish_audio")

    settings = replace(
        build_test_settings(db_path, storage_root),
        speech_provider="fish_audio",
        diarization_provider="fish_audio",
        asr_provider="fish_audio",
    )
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="zh", target_language="en"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        speech_analyzer=StubFishSpeechAnalyzer(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    while worker.run_once():
        pass

    with session_factory() as session:
        detail = get_job_detail(session, job_id)
        assert detail is not None
        assert detail.status == ProcessingStatus.DONE
        assert len(detail.speakers) == 2
        assert len(detail.segments) == 2
        assert any(asset.kind == "SPEECH_METADATA" for asset in detail.assets)
        assert any(asset.kind == "DIARIZATION_RTTM" for asset in detail.assets)
        assert not any(asset.kind == "RECONCILIATION_METADATA" for asset in detail.assets)
        assert all(segment.source_text.startswith("fish ") for segment in detail.segments)
        canonical_asset = next(asset for asset in detail.assets if asset.kind == "CANONICAL_METADATA")
        canonical_payload = json.loads(storage.uri_to_path(canonical_asset.uri).read_text(encoding="utf-8"))
        assert canonical_payload["diagnostics"]["speech_understanding_provider"] == "fish_audio"
        assert len(canonical_payload["utterances"]) == 2


def test_pyannote_diarization_with_assemblyai_full_audio_asr_reuses_speech_metadata(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(
        build_test_settings(db_path, storage_root),
        asr_provider="assemblyai",
        diarization_provider="pyannote",
    )
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        speech_analyzer=StubSpeechAnalyzer(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    while worker.run_once():
        pass

    with session_factory() as session:
        detail = get_job_detail(session, job_id)
        assert detail is not None
        assert detail.status == ProcessingStatus.DONE
        assert any(asset.kind == "SPEECH_METADATA" for asset in detail.assets)
        assert any(asset.kind == "RECONCILIATION_METADATA" for asset in detail.assets)
        assert all(segment.source_text.startswith("assembly") or segment.source_text.startswith("second") for segment in detail.segments)
        canonical_asset = next(asset for asset in detail.assets if asset.kind == "CANONICAL_METADATA")
        canonical_payload = json.loads(storage.uri_to_path(canonical_asset.uri).read_text(encoding="utf-8"))
        assert canonical_payload["media"]["speech_metadata_uri"] is not None
        assert canonical_payload["media"]["reconciliation_metadata_uri"] is not None
        assert canonical_payload["diagnostics"]["reconciliation_summary"] is not None
        assert canonical_payload["diagnostics"]["enrichment_summary"] is not None
        assert any(
            segment["diagnostics"].get("speaker_reconciliation") is not None
            for segment in canonical_payload["segments"]
        )
        assert len(canonical_payload["utterances"]) == 2
        assert len(canonical_payload["segments"]) == 2
        assert "paragraphs" in canonical_payload
        assert "conversation_windows" in canonical_payload
        assert all(segment["tts_plan"]["resolved_plan"] is not None for segment in canonical_payload["segments"])


def test_pyannote_diarization_with_fish_audio_full_audio_asr_reuses_speech_metadata(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(
        build_test_settings(db_path, storage_root),
        asr_provider="fish_audio",
        diarization_provider="pyannote",
    )
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        speech_analyzer=StubFishSpeechAnalyzer(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    while worker.run_once():
        pass

    with session_factory() as session:
        detail = get_job_detail(session, job_id)
        assert detail is not None
        assert detail.status == ProcessingStatus.DONE
        assert any(asset.kind == "SPEECH_METADATA" for asset in detail.assets)
        assert any(asset.kind == "RECONCILIATION_METADATA" for asset in detail.assets)
        canonical_asset = next(asset for asset in detail.assets if asset.kind == "CANONICAL_METADATA")
        canonical_payload = json.loads(storage.uri_to_path(canonical_asset.uri).read_text(encoding="utf-8"))
        assert canonical_payload["media"]["speech_metadata_uri"] is not None
        assert canonical_payload["diagnostics"]["speech_understanding_provider"] == "fish_audio"
        assert any(utterance["event_tags"] for utterance in canonical_payload["utterances"])
        assert any("fish first line" in segment["text_raw"] or "fish second line" in segment["text_raw"] for segment in canonical_payload["segments"])


def test_build_canonical_job_understanding_normalizes_current_job_state(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    while worker.run_once():
        pass

    with session_factory() as session:
        loaded_job = load_job_with_pipeline_context(session, job_id)
        assert loaded_job is not None
        canonical = build_canonical_job_understanding(loaded_job)

    assert canonical.job_id == job_id
    assert canonical.media.input_video_uri is not None
    assert canonical.media.source_audio_uri is not None
    assert canonical.media.speech_metadata_uri is None
    assert canonical.media.reconciliation_metadata_uri is None
    assert canonical.media.final_video_uri is not None
    assert len(canonical.speakers) == 2
    assert len(canonical.segments) == 2
    assert len(canonical.utterances) == 2
    assert canonical.segments[0].text_raw.startswith("stub transcript for ")


def test_build_diarization_preview_payload_includes_waveform_and_review(tmp_path):
    audio_path = tmp_path / "source.wav"
    audio_path.write_bytes(build_stub_wav_bytes(duration_seconds=1.2, frequency_hz=330))
    speakers = [
        Speaker(speaker_id="speaker-1", job_id="job-1", label="SPEAKER_00", metadata_json={}),
        Speaker(speaker_id="speaker-2", job_id="job-1", label="SPEAKER_01", metadata_json={}),
    ]
    segments = [
        Segment(
            segment_id="segment-1",
            job_id="job-1",
            speaker_id="speaker-1",
            start_seconds=0.0,
            end_seconds=0.6,
            overlap=False,
            metadata_json={"speaker_label": "SPEAKER_00"},
        ),
        Segment(
            segment_id="segment-2",
            job_id="job-1",
            speaker_id="speaker-2",
            start_seconds=0.6,
            end_seconds=1.2,
            overlap=False,
            metadata_json={"speaker_label": "SPEAKER_01"},
        ),
    ]
    review = {
        "expected_speaker_count": 2,
        "user_confirmed": False,
        "speaker_hints": [{"speaker_ref": "A", "label": "Host", "sample_region": {"start_seconds": 0.0, "end_seconds": 0.6}}],
        "boundary_hints": [{"time_seconds": 0.6, "speaker_ref": "B"}],
        "optional_tags": {"scene_type": "dialogue"},
        "notes": "",
    }

    payload = build_diarization_preview_payload(
        job_id="job-1",
        source_audio_uri=audio_path.resolve().as_uri(),
        source_audio_path=audio_path,
        source_duration_seconds=1.2,
        speakers=speakers,
        segments=segments,
        origin="initial",
        review_payload=review,
    )

    assert payload["summary"]["speaker_count"] == 2
    assert payload["summary"]["segment_count"] == 2
    assert payload["waveform"]["bucket_count"] == 640
    assert len(payload["waveform"]["points"]) == 640
    assert payload["review"]["speaker_hints"][0]["label"] == "Host"
    assert payload["segments"][0]["color"]


def test_speaker_refine_applies_user_review_hints_and_writes_refined_asset(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    assert worker.run_once() is True  # AUDIO_EXTRACT
    assert worker.run_once() is True  # DIARIZE

    with session_factory() as session:
        review_payload = {
            "expected_speaker_count": 2,
            "user_confirmed": False,
            "speaker_hints": [
                {
                    "speaker_ref": "A",
                    "label": "Host",
                    "sample_region": {"start_seconds": 0.0, "end_seconds": 0.95},
                }
            ],
            "boundary_hints": [],
            "optional_tags": {},
            "notes": "",
        }
        review_uri = storage.write_text_artifact(
            job_id,
            "artifacts/diarization/review.json",
            json.dumps(review_payload, indent=2),
        )
        session.add(
            MediaAsset(
                asset_id="review-asset-1",
                job_id=job_id,
                kind=AssetKind.DIARIZATION_REVIEW.value,
                uri=review_uri,
                metadata_json={"speaker_hint_count": 1},
            )
        )
        session.commit()

    assert worker.run_once() is True  # SPEAKER_REFINE

    with session_factory() as session:
        segments = session.scalars(
            select(Segment).where(Segment.job_id == job_id).order_by(Segment.start_seconds.asc())
        ).all()
        host_segments = [segment for segment in segments if segment.metadata_json.get("speaker_label") == "Host"]
        assert host_segments
        assert any(abs(segment.end_seconds - 0.95) < 1e-6 for segment in host_segments)
        assert any(abs(segment.start_seconds - 0.95) < 1e-6 for segment in segments)
        assert any(
            abs(segment.start_seconds - 0.95) < 1e-6 and segment.metadata_json.get("speaker_label") != "Host"
            for segment in segments
        )
        refined_assets = session.scalars(
            select(MediaAsset).where(
                MediaAsset.job_id == job_id,
                MediaAsset.kind == AssetKind.DIARIZATION_REFINED.value,
            )
        ).all()
        assert refined_assets


def test_review_anchor_near_edge_does_not_create_tiny_sliver_segment(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    assert worker.run_once() is True  # AUDIO_EXTRACT
    assert worker.run_once() is True  # DIARIZE

    with session_factory() as session:
        review_payload = {
            "expected_speaker_count": 2,
            "user_confirmed": False,
            "speaker_hints": [
                {
                    "speaker_ref": "A",
                    "label": "Host",
                    "sample_region": {"start_seconds": 0.1, "end_seconds": 1.0},
                }
            ],
            "boundary_hints": [],
            "optional_tags": {},
            "notes": "",
        }
        review_uri = storage.write_text_artifact(
            job_id,
            "artifacts/diarization/review.json",
            json.dumps(review_payload, indent=2),
        )
        session.add(
            MediaAsset(
                asset_id="review-asset-2",
                job_id=job_id,
                kind=AssetKind.DIARIZATION_REVIEW.value,
                uri=review_uri,
                metadata_json={"speaker_hint_count": 1},
            )
        )
        session.commit()

    assert worker.run_once() is True  # SPEAKER_REFINE

    with session_factory() as session:
        segments = session.scalars(
            select(Segment).where(Segment.job_id == job_id).order_by(Segment.start_seconds.asc())
        ).all()
        assert all(abs(segment.end_seconds - 0.1) > 1e-6 for segment in segments)
        assert any(abs(segment.end_seconds - 1.0) < 1e-6 for segment in segments)


def test_worker_run_job_until_idle_processes_target_job(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    processed = worker.run_job_until_idle(job_id)

    assert processed > 0
    with session_factory() as session:
        detail = get_job_detail(session, job_id)
        assert detail is not None
        assert detail.status == ProcessingStatus.DONE


def test_worker_run_job_until_idle_pauses_at_speaker_review_for_studio_jobs(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", mode=JobMode.STUDIO),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        token = job.presentation_state.access_token  # type: ignore[union-attr]
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    processed = worker.run_job_until_idle(job_id)

    assert processed > 0
    with session_factory() as session:
        view = get_workspace_job_view(session, job_id, access_token=token)
        assert view is not None
        assert view.progress.current_stage == PipelineStage.SPEAKER_REFINE
        assert view.progress.requires_review is True
        pending_stages = session.scalars(
            select(Task.stage).where(Task.job_id == job_id, Task.status == ProcessingStatus.PENDING.value)
        ).all()
        assert PipelineStage.SEGMENT_OPTIMIZE.value not in pending_stages
        assert PipelineStage.ASR.value not in pending_stages


def test_confirmed_diarization_review_advances_studio_job_to_transcript_review(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", mode=JobMode.STUDIO),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        token = job.presentation_state.access_token  # type: ignore[union-attr]
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    paused_processed = worker.run_job_until_idle(job_id)
    assert paused_processed > 0

    with session_factory() as session:
        review_payload = {
            "expected_speaker_count": 2,
            "user_confirmed": True,
            "speaker_hints": [],
            "boundary_hints": [],
            "optional_tags": {},
            "notes": "",
        }
        review_uri = storage.write_text_artifact(
            job_id,
            "artifacts/diarization/review.json",
            json.dumps(review_payload, indent=2),
        )
        session.add(
            MediaAsset(
                asset_id="review-asset-confirmed",
                job_id=job_id,
                kind=AssetKind.DIARIZATION_REVIEW.value,
                uri=review_uri,
                metadata_json={"user_confirmed": True},
            )
        )
        session.commit()

    resumed_processed = worker.run_job_until_idle(job_id)
    assert resumed_processed > 0

    with session_factory() as session:
        view = get_workspace_job_view(session, job_id, access_token=token)
        assert view is not None
        assert view.progress.current_stage == PipelineStage.TRANSCRIPT_CORRECT
        assert view.progress.requires_review is True
        pending_stages = session.scalars(
            select(Task.stage).where(Task.job_id == job_id, Task.status == ProcessingStatus.PENDING.value)
        ).all()
        assert PipelineStage.SPEAKER_REFINE.value not in pending_stages
        assert PipelineStage.SEGMENT_OPTIMIZE.value not in pending_stages
        assert PipelineStage.TRANSLATE.value not in pending_stages


def test_worker_run_job_until_idle_pauses_at_transcript_review_for_studio_jobs(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", mode=JobMode.STUDIO),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        token = job.presentation_state.access_token  # type: ignore[union-attr]
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    processed = worker.run_job_until_idle(job_id)
    assert processed > 0

    with session_factory() as session:
        review_payload = {
            "expected_speaker_count": 2,
            "user_confirmed": True,
            "speaker_hints": [],
            "boundary_hints": [],
            "optional_tags": {},
            "notes": "",
        }
        review_uri = storage.write_text_artifact(
            job_id,
            "artifacts/diarization/review.json",
            json.dumps(review_payload, indent=2),
        )
        session.add(
            MediaAsset(
                asset_id="review-asset-transcript-checkpoint",
                job_id=job_id,
                kind=AssetKind.DIARIZATION_REVIEW.value,
                uri=review_uri,
                metadata_json={"user_confirmed": True},
            )
        )
        session.commit()

    resumed_processed = worker.run_job_until_idle(job_id)
    assert resumed_processed > 0

    with session_factory() as session:
        view = get_workspace_job_view(session, job_id, access_token=token)
        assert view is not None
        assert view.progress.current_stage == PipelineStage.TRANSCRIPT_CORRECT
        assert view.progress.requires_review is True
        pending_stages = session.scalars(
            select(Task.stage).where(Task.job_id == job_id, Task.status == ProcessingStatus.PENDING.value)
        ).all()
        assert PipelineStage.TRANSLATE.value not in pending_stages
        assert PipelineStage.VOICE_ONBOARD.value not in pending_stages


def test_reapproving_diarization_review_requeues_studio_flow_and_clears_transcript_approval(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh", mode=JobMode.STUDIO),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        token = job.presentation_state.access_token  # type: ignore[union-attr]
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    assert worker.run_job_until_idle(job_id) > 0

    with session_factory() as session:
        review_payload = {
            "expected_speaker_count": 2,
            "user_confirmed": True,
            "speaker_hints": [],
            "boundary_hints": [],
            "optional_tags": {},
            "notes": "",
        }
        review_uri = storage.write_text_artifact(
            job_id,
            "artifacts/diarization/review.json",
            json.dumps(review_payload, indent=2),
        )
        session.add(
            MediaAsset(
                asset_id="review-asset-revisit-initial",
                job_id=job_id,
                kind=AssetKind.DIARIZATION_REVIEW.value,
                uri=review_uri,
                metadata_json={"user_confirmed": True},
            )
        )
        session.commit()

    assert worker.run_job_until_idle(job_id) > 0

    with session_factory() as session:
        response = approve_workspace_transcript_review(session, job_id)
        assert response is not None
        session.commit()

        reapprove_response = approve_workspace_diarization_review(session, job_id)
        assert reapprove_response is not None
        session.commit()

    with session_factory() as session:
        view = get_workspace_job_view(session, job_id, access_token=token)
        assert view is not None
        assert view.progress.current_stage == PipelineStage.SPEAKER_REFINE
        assert view.progress.current_action == "Applying speaker review"
        assert view.progress.requires_review is False

        pending_stages = session.scalars(
            select(Task.stage).where(Task.job_id == job_id, Task.status == ProcessingStatus.PENDING.value)
        ).all()
        assert PipelineStage.SPEAKER_REFINE.value in pending_stages
        assert PipelineStage.TRANSLATE.value not in pending_stages

        job = session.get(Job, job_id)
        assert job is not None
        checkpoint_state = dict((job.presentation_state.metadata_json if job.presentation_state else {}).get("studio_checkpoint_state") or {})
        assert "transcription" not in checkpoint_state


def test_worker_run_job_stages_until_idle_stops_at_review_gate(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    processed = worker.run_job_stages_until_idle(
        job_id,
        allowed_stages={PipelineStage.AUDIO_EXTRACT, PipelineStage.DIARIZE},
    )

    assert processed == 2
    with session_factory() as session:
        pending_stages = session.scalars(
            select(Task.stage).where(Task.job_id == job_id, Task.status == ProcessingStatus.PENDING.value)
        ).all()
        assert PipelineStage.SPEAKER_REFINE.value in pending_stages
        assert PipelineStage.ASR.value not in pending_stages


def test_refresh_job_terminal_state_marks_lingering_segments_done_after_final_video(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        session.add(
            Segment(
                segment_id="segment-lingering",
                job_id=job.job_id,
                speaker_id=None,
                start_seconds=0.0,
                end_seconds=0.5,
                overlap=False,
                status=ProcessingStatus.PROCESSING.value,
                metadata_json={},
            )
        )
        session.add(
            MediaAsset(
                asset_id="final-video-asset",
                job_id=job.job_id,
                kind=AssetKind.FINAL_VIDEO.value,
                uri="file:///tmp/final.mp4",
                metadata_json={},
            )
        )
        for task in session.scalars(select(Task).where(Task.job_id == job.job_id)).all():
            task.status = ProcessingStatus.DONE.value
        session.commit()
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    worker._refresh_job_terminal_state(job_id)

    with session_factory() as session:
        detail = get_job_detail(session, job_id)
        segment = session.get(Segment, "segment-lingering")
        assert detail is not None
        assert segment is not None
        assert detail.status == ProcessingStatus.DONE
        assert segment.status == ProcessingStatus.DONE.value


def test_refresh_job_terminal_state_marks_job_failed_when_terminal_task_failed(tmp_path):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = build_test_settings(db_path, storage_root)
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        task = session.scalar(select(Task).where(Task.job_id == job.job_id))
        assert task is not None
        task.status = ProcessingStatus.FAILED.value
        task.error_message = "voice onboarding crashed"
        session.commit()
        job_id = job.job_id

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    worker._refresh_job_terminal_state(job_id)

    with session_factory() as session:
        detail = get_job_detail(session, job_id)
        assert detail is not None
        assert detail.status == ProcessingStatus.FAILED


def test_voice_onboard_survives_fish_catalog_lookup_failure(tmp_path, monkeypatch):
    db_path = tmp_path / "voxdubbing.db"
    storage_root = tmp_path / "object_store"
    settings = replace(
        build_test_settings(db_path, storage_root),
        tts_engine="fish_audio",
        fish_audio_reference_ids=(),
    )
    session_factory = init_database(settings)
    storage = LocalObjectStorage(storage_root)

    source_video = tmp_path / "source.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-shortest",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(source_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    with session_factory() as session:
        job = create_job(
            session,
            storage,
            JobCreateRequest(source_language="en", target_language="zh"),
            upload_path=source_video,
            upload_filename="source.mp4",
        )
        job_id = job.job_id

    def failing_list_models(self, *, target_language=None):
        raise RuntimeError("catalog unavailable")

    monkeypatch.setattr(
        "voxdubbing.workers.db_worker.FishAudioModelCatalogClient.list_models",
        failing_list_models,
    )

    worker = DemoPipelineWorker(
        settings=settings,
        audio_extractor=FFmpegAudioExtractor(settings, storage),
        diarizer=StubDiarizer(),
        transcriber=StubTranscriber(),
        transcript_corrector=StubTranscriptCorrector(),
        translator=StubTranslator(),
        tts_provider=StubTTSProvider(),
    )
    processed = worker.run_job_until_idle(job_id, max_tasks=200)

    assert processed > 0
    with session_factory() as session:
        failed_tasks = session.scalars(
            select(Task).where(Task.job_id == job_id, Task.status == ProcessingStatus.FAILED.value)
        ).all()
        detail = get_job_detail(session, job_id)
        assert detail is not None
        assert not failed_tasks
        assert detail.status == ProcessingStatus.DONE


def test_schedule_job_processing_deduplicates_background_runs():
    import voxdubbing.api.main as api_main

    background_tasks = BackgroundTasks()
    api_main._RUNNING_WORKSPACE_JOBS.clear()
    try:
        assert api_main._schedule_job_processing("job-auto", background_tasks=background_tasks, mode="continue") is True
        assert len(background_tasks.tasks) == 1
        assert api_main._schedule_job_processing("job-auto", background_tasks=background_tasks, mode="continue") is False
        assert len(background_tasks.tasks) == 1
    finally:
        api_main._RUNNING_WORKSPACE_JOBS.clear()


def test_run_job_in_background_clears_running_job_lock(monkeypatch):
    import voxdubbing.api.main as api_main

    calls: list[tuple[str, int]] = []

    class StubWorker:
        def __init__(self, *, settings=None):
            self.settings = settings

        def run_job_until_idle(self, job_id: str, *, max_tasks: int = 500) -> int:
            calls.append((job_id, max_tasks))
            return 3

    monkeypatch.setattr(api_main, "DemoPipelineWorker", StubWorker)
    api_main._RUNNING_WORKSPACE_JOBS.clear()
    api_main._RUNNING_WORKSPACE_JOBS.add("job-auto")

    api_main._run_job_in_background("job-auto", "continue", 25)

    assert calls == [("job-auto", 25)]
    assert "job-auto" not in api_main._RUNNING_WORKSPACE_JOBS
