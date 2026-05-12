from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


_DEFAULT_ASSEMBLYAI_PROMPT = (
    "Required: Preserve the original language(s) and script as spoken, "
    "including code-switching and mixed-language phrases.\n\n"
    "Mandatory: Preserve linguistic speech patterns including disfluencies, "
    "filler words, hesitations, repetitions, stutters, false starts, and "
    "colloquialisms in the spoken language.\n\n"
    "Always: Transcribe speech exactly as heard. If uncertain or audio is "
    "unclear, mark as [unclear]. After the first output, review the transcript "
    "again. Pay close attention to hallucinations, misspellings, or errors, "
    "and revise them like a computer performing spell and grammar checks. "
    "Ensure words and phrases make grammatical sense in sentences."
)


@dataclass(frozen=True)
class Settings:
    database_url: str
    storage_root: Path
    default_segments: int
    ffmpeg_path: str
    ffprobe_path: str
    segment_padding_seconds: float
    speech_provider: str
    diarization_provider: str
    asr_provider: str
    whisperx_model: str
    whisperx_device: str
    whisperx_compute_type: str
    whisperx_batch_size: int
    huggingface_token: str | None
    diarization_model: str
    diarization_device: str
    diarization_speakers_expected: int | None
    diarization_min_speakers: int | None
    diarization_max_speakers: int | None
    diarization_merge_gap_seconds: float
    diarization_max_segment_seconds: float
    diarization_min_segment_seconds: float
    speaker_refine_enabled: bool
    speaker_refine_min_segment_count: int
    speaker_refine_min_duration_seconds: float
    speaker_refine_distance_threshold: float
    assemblyai_api_key: str | None
    assemblyai_api_base_url: str
    assemblyai_speech_models: tuple[str, ...]
    assemblyai_language_detection: bool
    assemblyai_enable_sentiment_analysis: bool
    assemblyai_poll_interval_seconds: float
    assemblyai_speakers_expected: int | None
    assemblyai_prompt: str | None
    translation_provider: str
    translation_model: str
    translation_reasoning_effort: str | None
    translation_timeout_seconds: float
    translation_pause_aware: bool
    translation_pause_boundary_ms: int
    translation_max_phrase_words: int
    tts_engine: str
    tts_provider: str
    tts_model: str
    tts_timeout_seconds: float
    tts_synthesis_mode: str
    tts_dialogue_max_segments: int
    tts_dialogue_max_characters: int
    voice_clone_provider: str
    voice_clone_hard_fail: bool
    tts_voice_mode: str
    tts_voice_id: str
    tts_voice_catalog: tuple[str, ...]
    tts_output_format: str
    tts_sample_rate_hz: int
    tts_bitrate: int
    tts_emotion_enabled: bool
    tts_language_boost: str | None
    tts_speed_base: float
    tts_volume_base: float
    tts_pitch_base: int
    tts_speaker_speed_step: float
    tts_speaker_volume_step: float
    tts_speaker_pitch_step: int
    tts_clone_min_reference_seconds: float
    tts_clone_max_reference_seconds: float
    tts_clone_preview_text: str
    tts_clone_noise_reduction: bool
    tts_clone_volume_normalization: bool
    background_provider: str
    demucs_command: str
    demucs_model: str
    demucs_device: str | None
    demucs_shifts: int
    mix_background_gain: float
    mix_tts_gain: float
    mix_ducking_enabled: bool
    mix_ducking_threshold: float
    mix_ducking_ratio: float
    mix_ducking_attack_ms: int
    mix_ducking_release_ms: int
    mix_overlap_gain_reduction: float
    mix_background_extraction_enabled: bool
    mix_background_speech_attenuation_db: float
    openai_api_key: str | None
    openai_api_base_url: str
    fish_audio_api_key: str | None
    fish_audio_api_base_url: str
    fish_audio_tts_model: str
    fish_audio_reference_ids: tuple[str, ...]
    fish_audio_catalog_page_size: int
    fish_audio_catalog_self_only: bool
    fish_audio_clone_train_mode: str
    fish_audio_clone_visibility: str
    fish_audio_clone_enhance_audio_quality: bool
    minimaxi_api_key: str | None
    minimaxi_api_base_url: str
    minimaxi_model: str
    google_cloud_translate_api_key: str | None
    google_cloud_translate_api_base_url: str
    billing_currency: str
    billing_dubbing_rate_per_minute: float
    billing_clone_rate_per_speaker: float
    billing_minimum_charge: float
    billing_credit_packs: tuple[str, ...]
    payment_provider: str
    app_base_url: str
    stripe_api_key: str | None
    stripe_api_base_url: str
    stripe_webhook_secret: str | None
    stripe_webhook_tolerance_seconds: int


def load_settings() -> Settings:
    _load_local_dotenv()
    database_url = os.getenv("VOXDUBBING_DATABASE_URL", "sqlite:///./data/voxdubbing.db")
    storage_root = Path(os.getenv("VOXDUBBING_STORAGE_ROOT", "./data/object_store")).resolve()
    default_segments = int(os.getenv("VOXDUBBING_DEFAULT_SEGMENTS", "2"))
    ffmpeg_path = os.getenv("VOXDUBBING_FFMPEG_PATH", "ffmpeg")
    ffprobe_path = os.getenv("VOXDUBBING_FFPROBE_PATH", "ffprobe")
    segment_padding_seconds = float(os.getenv("VOXDUBBING_SEGMENT_PADDING_SECONDS", "0.15"))
    speech_provider = os.getenv("VOXDUBBING_SPEECH_PROVIDER", "local")
    diarization_provider = os.getenv("VOXDUBBING_DIARIZATION_PROVIDER") or (
        "assemblyai" if speech_provider == "assemblyai" else "pyannote"
    )
    asr_provider = os.getenv("VOXDUBBING_ASR_PROVIDER") or (
        "assemblyai" if speech_provider == "assemblyai" else ("fish_audio" if speech_provider == "fish_audio" else "whisperx")
    )
    whisperx_model = os.getenv("VOXDUBBING_WHISPERX_MODEL", "small")
    whisperx_device = os.getenv("VOXDUBBING_WHISPERX_DEVICE", "cpu")
    whisperx_compute_type = os.getenv("VOXDUBBING_WHISPERX_COMPUTE_TYPE", "int8")
    whisperx_batch_size = int(os.getenv("VOXDUBBING_WHISPERX_BATCH_SIZE", "4"))
    huggingface_token = (
        os.getenv("VOXDUBBING_HUGGINGFACE_TOKEN")
        or os.getenv("HUGGINGFACE_TOKEN")
        or os.getenv("HF_TOKEN")
    )
    diarization_model = os.getenv(
        "VOXDUBBING_DIARIZATION_MODEL",
        "pyannote/speaker-diarization-community-1",
    )
    diarization_device = os.getenv("VOXDUBBING_DIARIZATION_DEVICE", "cpu")
    diarization_speakers_expected = _parse_optional_int(os.getenv("VOXDUBBING_DIARIZATION_SPEAKERS_EXPECTED"))
    diarization_min_speakers = _parse_optional_int(os.getenv("VOXDUBBING_DIARIZATION_MIN_SPEAKERS"))
    diarization_max_speakers = _parse_optional_int(os.getenv("VOXDUBBING_DIARIZATION_MAX_SPEAKERS"))
    diarization_merge_gap_seconds = float(os.getenv("VOXDUBBING_DIARIZATION_MERGE_GAP_SECONDS", "0.35"))
    diarization_max_segment_seconds = float(os.getenv("VOXDUBBING_DIARIZATION_MAX_SEGMENT_SECONDS", "12.0"))
    diarization_min_segment_seconds = float(os.getenv("VOXDUBBING_DIARIZATION_MIN_SEGMENT_SECONDS", "0.8"))
    speaker_refine_enabled = _parse_bool_env(os.getenv("VOXDUBBING_SPEAKER_REFINE_ENABLED"), True)
    speaker_refine_min_segment_count = int(os.getenv("VOXDUBBING_SPEAKER_REFINE_MIN_SEGMENT_COUNT", "3"))
    speaker_refine_min_duration_seconds = float(
        os.getenv("VOXDUBBING_SPEAKER_REFINE_MIN_DURATION_SECONDS", "0.9")
    )
    speaker_refine_distance_threshold = float(
        os.getenv("VOXDUBBING_SPEAKER_REFINE_DISTANCE_THRESHOLD", "1.35")
    )
    assemblyai_api_key = os.getenv("VOXDUBBING_ASSEMBLYAI_API_KEY") or os.getenv("ASSEMBLYAI_API_KEY")
    assemblyai_api_base_url = os.getenv("VOXDUBBING_ASSEMBLYAI_API_BASE_URL", "https://api.assemblyai.com")
    assemblyai_speech_models = _parse_csv_env(
        os.getenv("VOXDUBBING_ASSEMBLYAI_SPEECH_MODELS", "universal-3-pro,universal-2")
    )
    assemblyai_language_detection = _parse_bool_env(os.getenv("VOXDUBBING_ASSEMBLYAI_LANGUAGE_DETECTION"), False)
    assemblyai_enable_sentiment_analysis = _parse_bool_env(
        os.getenv("VOXDUBBING_ASSEMBLYAI_ENABLE_SENTIMENT_ANALYSIS"),
        True,
    )
    assemblyai_poll_interval_seconds = float(os.getenv("VOXDUBBING_ASSEMBLYAI_POLL_INTERVAL_SECONDS", "3.0"))
    assemblyai_speakers_expected = _parse_optional_int(os.getenv("VOXDUBBING_ASSEMBLYAI_SPEAKERS_EXPECTED"))
    assemblyai_prompt = os.getenv("VOXDUBBING_ASSEMBLYAI_PROMPT", _DEFAULT_ASSEMBLYAI_PROMPT).strip() or None
    translation_provider = os.getenv("VOXDUBBING_TRANSLATION_PROVIDER", "auto")
    translation_model = os.getenv("VOXDUBBING_TRANSLATION_MODEL", "gpt-5.4-mini")
    translation_reasoning_effort = os.getenv("VOXDUBBING_TRANSLATION_REASONING_EFFORT", "low") or None
    translation_timeout_seconds = float(os.getenv("VOXDUBBING_TRANSLATION_TIMEOUT_SECONDS", "60"))
    translation_pause_aware = _parse_bool_env(os.getenv("VOXDUBBING_TRANSLATION_PAUSE_AWARE"), True)
    translation_pause_boundary_ms = int(os.getenv("VOXDUBBING_TRANSLATION_PAUSE_BOUNDARY_MS", "320"))
    translation_max_phrase_words = int(os.getenv("VOXDUBBING_TRANSLATION_MAX_PHRASE_WORDS", "8"))
    tts_engine = os.getenv("VOXDUBBING_TTS_ENGINE") or os.getenv("VOXDUBBING_TTS_PROVIDER", "auto")
    tts_provider = os.getenv("VOXDUBBING_TTS_PROVIDER", "auto")
    tts_model = os.getenv("VOXDUBBING_TTS_MODEL", "speech-2.8-hd")
    tts_timeout_seconds = float(os.getenv("VOXDUBBING_TTS_TIMEOUT_SECONDS", "120"))
    tts_synthesis_mode = os.getenv("VOXDUBBING_TTS_SYNTHESIS_MODE", "segment")
    tts_dialogue_max_segments = int(os.getenv("VOXDUBBING_TTS_DIALOGUE_MAX_SEGMENTS", "8"))
    tts_dialogue_max_characters = int(os.getenv("VOXDUBBING_TTS_DIALOGUE_MAX_CHARACTERS", "1200"))
    voice_clone_provider = os.getenv("VOXDUBBING_VOICE_CLONE_PROVIDER", "inherit")
    voice_clone_hard_fail = _parse_bool_env(os.getenv("VOXDUBBING_VOICE_CLONE_HARD_FAIL"), False)
    tts_voice_mode = os.getenv("VOXDUBBING_TTS_VOICE_MODE", "auto")
    tts_voice_id = os.getenv("VOXDUBBING_TTS_VOICE_ID", "male-qn-qingse")
    tts_voice_catalog = _parse_csv_env(
        os.getenv(
            "VOXDUBBING_TTS_VOICE_CATALOG",
            "male-qn-qingse,female-yujie,male-qn-jingying,female-shaonv",
        )
    )
    tts_output_format = os.getenv("VOXDUBBING_TTS_OUTPUT_FORMAT", "wav")
    tts_sample_rate_hz = int(os.getenv("VOXDUBBING_TTS_SAMPLE_RATE_HZ", "32000"))
    tts_bitrate = int(os.getenv("VOXDUBBING_TTS_BITRATE", "128000"))
    tts_emotion_enabled = _parse_bool_env(os.getenv("VOXDUBBING_TTS_EMOTION_ENABLED"), True)
    tts_language_boost = os.getenv("VOXDUBBING_TTS_LANGUAGE_BOOST") or None
    tts_speed_base = float(os.getenv("VOXDUBBING_TTS_SPEED_BASE", "1.0"))
    tts_volume_base = float(os.getenv("VOXDUBBING_TTS_VOLUME_BASE", "1.0"))
    tts_pitch_base = int(os.getenv("VOXDUBBING_TTS_PITCH_BASE", "0"))
    tts_speaker_speed_step = float(os.getenv("VOXDUBBING_TTS_SPEAKER_SPEED_STEP", "0.03"))
    tts_speaker_volume_step = float(os.getenv("VOXDUBBING_TTS_SPEAKER_VOLUME_STEP", "0.02"))
    tts_speaker_pitch_step = int(os.getenv("VOXDUBBING_TTS_SPEAKER_PITCH_STEP", "2"))
    tts_clone_min_reference_seconds = float(os.getenv("VOXDUBBING_TTS_CLONE_MIN_REFERENCE_SECONDS", "10.0"))
    tts_clone_max_reference_seconds = float(os.getenv("VOXDUBBING_TTS_CLONE_MAX_REFERENCE_SECONDS", "45.0"))
    tts_clone_preview_text = os.getenv(
        "VOXDUBBING_TTS_CLONE_PREVIEW_TEXT",
        "This is a voice clone preview for localized dubbing.",
    )
    tts_clone_noise_reduction = _parse_bool_env(os.getenv("VOXDUBBING_TTS_CLONE_NOISE_REDUCTION"), False)
    tts_clone_volume_normalization = _parse_bool_env(
        os.getenv("VOXDUBBING_TTS_CLONE_VOLUME_NORMALIZATION"),
        False,
    )
    background_provider = os.getenv("VOXDUBBING_BACKGROUND_PROVIDER", "ffmpeg")
    demucs_command = os.getenv("VOXDUBBING_DEMUCS_COMMAND", "python -m demucs.separate")
    demucs_model = os.getenv("VOXDUBBING_DEMUCS_MODEL", "htdemucs")
    demucs_device = os.getenv("VOXDUBBING_DEMUCS_DEVICE") or None
    demucs_shifts = int(os.getenv("VOXDUBBING_DEMUCS_SHIFTS", "1"))
    mix_background_gain = float(os.getenv("VOXDUBBING_MIX_BACKGROUND_GAIN", "0.22"))
    mix_tts_gain = float(os.getenv("VOXDUBBING_MIX_TTS_GAIN", "1.0"))
    mix_ducking_enabled = _parse_bool_env(os.getenv("VOXDUBBING_MIX_DUCKING_ENABLED"), True)
    mix_ducking_threshold = float(os.getenv("VOXDUBBING_MIX_DUCKING_THRESHOLD", "0.08"))
    mix_ducking_ratio = float(os.getenv("VOXDUBBING_MIX_DUCKING_RATIO", "8.0"))
    mix_ducking_attack_ms = int(os.getenv("VOXDUBBING_MIX_DUCKING_ATTACK_MS", "15"))
    mix_ducking_release_ms = int(os.getenv("VOXDUBBING_MIX_DUCKING_RELEASE_MS", "180"))
    mix_overlap_gain_reduction = float(os.getenv("VOXDUBBING_MIX_OVERLAP_GAIN_REDUCTION", "0.22"))
    mix_background_extraction_enabled = _parse_bool_env(
        os.getenv("VOXDUBBING_MIX_BACKGROUND_EXTRACTION_ENABLED"),
        True,
    )
    mix_background_speech_attenuation_db = float(
        os.getenv("VOXDUBBING_MIX_BACKGROUND_SPEECH_ATTENUATION_DB", "10.0")
    )
    openai_api_key = os.getenv("VOXDUBBING_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
    openai_api_base_url = os.getenv("VOXDUBBING_OPENAI_API_BASE_URL", "https://api.openai.com/v1")
    fish_audio_api_key = os.getenv("VOXDUBBING_FISH_AUDIO_API_KEY") or os.getenv("FISH_AUDIO_API_KEY")
    fish_audio_api_base_url = os.getenv("VOXDUBBING_FISH_AUDIO_API_BASE_URL", "https://api.fish.audio")
    fish_audio_tts_model = os.getenv("VOXDUBBING_FISH_AUDIO_TTS_MODEL", "s2-pro")
    fish_audio_reference_ids = _parse_csv_env(os.getenv("VOXDUBBING_FISH_AUDIO_REFERENCE_IDS", ""))
    fish_audio_catalog_page_size = int(os.getenv("VOXDUBBING_FISH_AUDIO_CATALOG_PAGE_SIZE", "100"))
    fish_audio_catalog_self_only = _parse_bool_env(os.getenv("VOXDUBBING_FISH_AUDIO_CATALOG_SELF_ONLY"), False)
    fish_audio_clone_train_mode = os.getenv("VOXDUBBING_FISH_AUDIO_CLONE_TRAIN_MODE", "fast")
    fish_audio_clone_visibility = os.getenv("VOXDUBBING_FISH_AUDIO_CLONE_VISIBILITY", "private")
    fish_audio_clone_enhance_audio_quality = _parse_bool_env(
        os.getenv("VOXDUBBING_FISH_AUDIO_CLONE_ENHANCE_AUDIO_QUALITY"),
        False,
    )
    minimaxi_api_key = os.getenv("VOXDUBBING_MINIMAXI_API_KEY") or os.getenv("MINIMAXI_API_KEY")
    minimaxi_api_base_url = os.getenv("VOXDUBBING_MINIMAXI_API_BASE_URL", "https://api.minimaxi.com/v1")
    minimaxi_model = os.getenv("VOXDUBBING_MINIMAXI_MODEL", "MiniMax-M2.7")
    google_cloud_translate_api_key = (
        os.getenv("VOXDUBBING_GOOGLE_CLOUD_TRANSLATE_API_KEY")
        or os.getenv("GOOGLE_CLOUD_TRANSLATE_API_KEY")
    )
    google_cloud_translate_api_base_url = os.getenv(
        "VOXDUBBING_GOOGLE_CLOUD_TRANSLATE_API_BASE_URL",
        "https://translation.googleapis.com",
    )
    billing_currency = os.getenv("VOXDUBBING_BILLING_CURRENCY", "USD").upper()
    billing_dubbing_rate_per_minute = float(os.getenv("VOXDUBBING_BILLING_DUBBING_RATE_PER_MINUTE", "1.79"))
    billing_clone_rate_per_speaker = float(os.getenv("VOXDUBBING_BILLING_CLONE_RATE_PER_SPEAKER", "3.99"))
    billing_minimum_charge = float(os.getenv("VOXDUBBING_BILLING_MINIMUM_CHARGE", "0.50"))
    billing_credit_packs = _parse_semicolon_env(
        os.getenv(
            "VOXDUBBING_BILLING_CREDIT_PACKS",
            "starter|16.5|15|Starter pack;creator|56|49|Creator pack;studio|118|99|Studio pack",
        )
    )
    payment_provider = os.getenv("VOXDUBBING_PAYMENT_PROVIDER", "mock_stripe")
    app_base_url = os.getenv("VOXDUBBING_APP_BASE_URL", "http://127.0.0.1:5173")
    stripe_api_key = os.getenv("VOXDUBBING_STRIPE_API_KEY") or os.getenv("STRIPE_API_KEY")
    stripe_api_base_url = os.getenv("VOXDUBBING_STRIPE_API_BASE_URL", "https://api.stripe.com")
    stripe_webhook_secret = os.getenv("VOXDUBBING_STRIPE_WEBHOOK_SECRET") or os.getenv("STRIPE_WEBHOOK_SECRET")
    stripe_webhook_tolerance_seconds = int(os.getenv("VOXDUBBING_STRIPE_WEBHOOK_TOLERANCE_SECONDS", "300"))
    return Settings(
        database_url=database_url,
        storage_root=storage_root,
        default_segments=default_segments,
        ffmpeg_path=ffmpeg_path,
        ffprobe_path=ffprobe_path,
        segment_padding_seconds=segment_padding_seconds,
        speech_provider=speech_provider,
        diarization_provider=diarization_provider,
        asr_provider=asr_provider,
        whisperx_model=whisperx_model,
        whisperx_device=whisperx_device,
        whisperx_compute_type=whisperx_compute_type,
        whisperx_batch_size=whisperx_batch_size,
        huggingface_token=huggingface_token,
        diarization_model=diarization_model,
        diarization_device=diarization_device,
        diarization_speakers_expected=diarization_speakers_expected,
        diarization_min_speakers=diarization_min_speakers,
        diarization_max_speakers=diarization_max_speakers,
        diarization_merge_gap_seconds=diarization_merge_gap_seconds,
        diarization_max_segment_seconds=diarization_max_segment_seconds,
        diarization_min_segment_seconds=diarization_min_segment_seconds,
        speaker_refine_enabled=speaker_refine_enabled,
        speaker_refine_min_segment_count=speaker_refine_min_segment_count,
        speaker_refine_min_duration_seconds=speaker_refine_min_duration_seconds,
        speaker_refine_distance_threshold=speaker_refine_distance_threshold,
        assemblyai_api_key=assemblyai_api_key,
        assemblyai_api_base_url=assemblyai_api_base_url,
        assemblyai_speech_models=assemblyai_speech_models,
        assemblyai_language_detection=assemblyai_language_detection,
        assemblyai_enable_sentiment_analysis=assemblyai_enable_sentiment_analysis,
        assemblyai_poll_interval_seconds=assemblyai_poll_interval_seconds,
        assemblyai_speakers_expected=assemblyai_speakers_expected,
        assemblyai_prompt=assemblyai_prompt,
        translation_provider=translation_provider,
        translation_model=translation_model,
        translation_reasoning_effort=translation_reasoning_effort,
        translation_timeout_seconds=translation_timeout_seconds,
        translation_pause_aware=translation_pause_aware,
        translation_pause_boundary_ms=translation_pause_boundary_ms,
        translation_max_phrase_words=translation_max_phrase_words,
        tts_engine=tts_engine,
        tts_provider=tts_provider,
        tts_model=tts_model,
        tts_timeout_seconds=tts_timeout_seconds,
        tts_synthesis_mode=tts_synthesis_mode,
        tts_dialogue_max_segments=tts_dialogue_max_segments,
        tts_dialogue_max_characters=tts_dialogue_max_characters,
        voice_clone_provider=voice_clone_provider,
        voice_clone_hard_fail=voice_clone_hard_fail,
        tts_voice_mode=tts_voice_mode,
        tts_voice_id=tts_voice_id,
        tts_voice_catalog=tts_voice_catalog,
        tts_output_format=tts_output_format,
        tts_sample_rate_hz=tts_sample_rate_hz,
        tts_bitrate=tts_bitrate,
        tts_emotion_enabled=tts_emotion_enabled,
        tts_language_boost=tts_language_boost,
        tts_speed_base=tts_speed_base,
        tts_volume_base=tts_volume_base,
        tts_pitch_base=tts_pitch_base,
        tts_speaker_speed_step=tts_speaker_speed_step,
        tts_speaker_volume_step=tts_speaker_volume_step,
        tts_speaker_pitch_step=tts_speaker_pitch_step,
        tts_clone_min_reference_seconds=tts_clone_min_reference_seconds,
        tts_clone_max_reference_seconds=tts_clone_max_reference_seconds,
        tts_clone_preview_text=tts_clone_preview_text,
        tts_clone_noise_reduction=tts_clone_noise_reduction,
        tts_clone_volume_normalization=tts_clone_volume_normalization,
        background_provider=background_provider,
        demucs_command=demucs_command,
        demucs_model=demucs_model,
        demucs_device=demucs_device,
        demucs_shifts=demucs_shifts,
        mix_background_gain=mix_background_gain,
        mix_tts_gain=mix_tts_gain,
        mix_ducking_enabled=mix_ducking_enabled,
        mix_ducking_threshold=mix_ducking_threshold,
        mix_ducking_ratio=mix_ducking_ratio,
        mix_ducking_attack_ms=mix_ducking_attack_ms,
        mix_ducking_release_ms=mix_ducking_release_ms,
        mix_overlap_gain_reduction=mix_overlap_gain_reduction,
        mix_background_extraction_enabled=mix_background_extraction_enabled,
        mix_background_speech_attenuation_db=mix_background_speech_attenuation_db,
        openai_api_key=openai_api_key,
        openai_api_base_url=openai_api_base_url,
        fish_audio_api_key=fish_audio_api_key,
        fish_audio_api_base_url=fish_audio_api_base_url,
        fish_audio_tts_model=fish_audio_tts_model,
        fish_audio_reference_ids=fish_audio_reference_ids,
        fish_audio_catalog_page_size=fish_audio_catalog_page_size,
        fish_audio_catalog_self_only=fish_audio_catalog_self_only,
        fish_audio_clone_train_mode=fish_audio_clone_train_mode,
        fish_audio_clone_visibility=fish_audio_clone_visibility,
        fish_audio_clone_enhance_audio_quality=fish_audio_clone_enhance_audio_quality,
        minimaxi_api_key=minimaxi_api_key,
        minimaxi_api_base_url=minimaxi_api_base_url,
        minimaxi_model=minimaxi_model,
        google_cloud_translate_api_key=google_cloud_translate_api_key,
        google_cloud_translate_api_base_url=google_cloud_translate_api_base_url,
        billing_currency=billing_currency,
        billing_dubbing_rate_per_minute=billing_dubbing_rate_per_minute,
        billing_clone_rate_per_speaker=billing_clone_rate_per_speaker,
        billing_minimum_charge=billing_minimum_charge,
        billing_credit_packs=billing_credit_packs,
        payment_provider=payment_provider,
        app_base_url=app_base_url,
        stripe_api_key=stripe_api_key,
        stripe_api_base_url=stripe_api_base_url,
        stripe_webhook_secret=stripe_webhook_secret,
        stripe_webhook_tolerance_seconds=stripe_webhook_tolerance_seconds,
    )


def _load_local_dotenv() -> None:
    dotenv_path = _discover_dotenv_path()
    if dotenv_path is None or not dotenv_path.exists():
        return
    _apply_dotenv_file(dotenv_path)


def _discover_dotenv_path() -> Path | None:
    cwd = Path.cwd().resolve()
    for candidate_dir in (cwd, *cwd.parents):
        candidate = candidate_dir / ".env"
        if candidate.exists():
            return candidate

    repo_root = Path(__file__).resolve().parents[3]
    candidate = repo_root / ".env"
    if candidate.exists():
        return candidate
    return None


def _apply_dotenv_file(path: Path) -> None:
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, raw_value = stripped.split("=", 1)
        key = key.strip()
        value = raw_value.strip()
        if value and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


def _parse_csv_env(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split(",") if item.strip())


def _parse_semicolon_env(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split(";") if item.strip())


def _parse_bool_env(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_optional_int(value: str | None) -> int | None:
    if value is None or not value.strip():
        return None
    return int(value)
