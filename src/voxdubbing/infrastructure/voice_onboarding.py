from __future__ import annotations

from pathlib import Path
from typing import Any

from voxdubbing.infrastructure.settings import Settings
from voxdubbing.infrastructure.voice_engines import (
    VoiceEngine,
    VoiceOnboardingResult,
    build_voice_engine,
    resolve_tts_engine_name,
    resolve_voice_clone_engine_name,
)


class VoiceOnboarder:
    def onboard_speaker(
        self,
        *,
        speaker_id: str,
        speaker_label: str,
        reference_audio_path: Path | None,
        reference_duration_seconds: float,
        preview_text: str,
        existing_profile: dict[str, Any],
    ) -> VoiceOnboardingResult:
        raise NotImplementedError


class CatalogVoiceOnboarder(VoiceOnboarder):
    def __init__(self, settings: Settings):
        self._settings = settings

    def onboard_speaker(
        self,
        *,
        speaker_id: str,
        speaker_label: str,
        reference_audio_path: Path | None,
        reference_duration_seconds: float,
        preview_text: str,
        existing_profile: dict[str, Any],
    ) -> VoiceOnboardingResult:
        return VoiceOnboardingResult(
            provider="catalog",
            status="fallback",
            voice_id=str(existing_profile.get("voice_id") or self._settings.tts_voice_id),
            metadata={
                "reason": "catalog_mode",
                "reference_audio_path": str(reference_audio_path) if reference_audio_path else None,
                "reference_duration_seconds": round(reference_duration_seconds, 3),
            },
        )


class EngineBackedVoiceOnboarder(VoiceOnboarder):
    def __init__(self, settings: Settings, engine: VoiceEngine):
        self._settings = settings
        self._engine = engine
        self._fallback = CatalogVoiceOnboarder(settings)

    def onboard_speaker(
        self,
        *,
        speaker_id: str,
        speaker_label: str,
        reference_audio_path: Path | None,
        reference_duration_seconds: float,
        preview_text: str,
        existing_profile: dict[str, Any],
    ) -> VoiceOnboardingResult:
        existing_voice_id = str(existing_profile.get("voice_id") or "").strip()
        existing_voice_origin = str(existing_profile.get("voice_origin") or "").strip().lower()
        if existing_voice_id and existing_voice_origin in {"fish_audio_catalog", "fish_audio_manual_reference"}:
            return VoiceOnboardingResult(
                provider=existing_voice_origin,
                status="ready",
                voice_id=existing_voice_id,
                metadata={
                    "reason": "preassigned_catalog_voice",
                    "reference_audio_path": str(reference_audio_path) if reference_audio_path else None,
                    "reference_duration_seconds": round(reference_duration_seconds, 3),
                },
            )
        if reference_audio_path is None:
            return self._fallback.onboard_speaker(
                speaker_id=speaker_id,
                speaker_label=speaker_label,
                reference_audio_path=reference_audio_path,
                reference_duration_seconds=reference_duration_seconds,
                preview_text=preview_text,
                existing_profile=existing_profile,
            )
        try:
            return self._engine.clone_voice(
                speaker_id=speaker_id,
                speaker_label=speaker_label,
                reference_audio_path=reference_audio_path,
                reference_duration_seconds=reference_duration_seconds,
                preview_text=preview_text,
                existing_profile=existing_profile,
            )
        except Exception as exc:
            if self._settings.voice_clone_hard_fail:
                raise
            fallback = self._fallback.onboard_speaker(
                speaker_id=speaker_id,
                speaker_label=speaker_label,
                reference_audio_path=reference_audio_path,
                reference_duration_seconds=reference_duration_seconds,
                preview_text=preview_text,
                existing_profile=existing_profile,
            )
            return VoiceOnboardingResult(
                provider=fallback.provider,
                status="fallback",
                voice_id=fallback.voice_id,
                metadata={
                    **fallback.metadata,
                    "fallback_from_engine": self._engine.engine_name,
                    "fallback_error": str(exc),
                },
            )


def build_voice_onboarder(settings: Settings) -> VoiceOnboarder:
    clone_provider = settings.voice_clone_provider.strip().lower()
    if clone_provider in {"none", "catalog"} or settings.tts_voice_mode == "catalog":
        return CatalogVoiceOnboarder(settings)

    clone_engine_name = resolve_voice_clone_engine_name(settings)
    if clone_engine_name == "stub" and clone_provider == "inherit":
        tts_engine_name = resolve_tts_engine_name(settings)
        if tts_engine_name == "stub":
            return CatalogVoiceOnboarder(settings)
    engine = build_voice_engine(settings, clone_engine_name)
    return EngineBackedVoiceOnboarder(settings, engine)
