from __future__ import annotations

import json
import mimetypes
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib import error, request
from uuid import uuid4

from voxdubbing.infrastructure.media import build_stub_wav_bytes
from voxdubbing.infrastructure.fish_audio_models import FISH_AUDIO_DEFAULT_HEADERS
from voxdubbing.infrastructure.settings import Settings


@dataclass(frozen=True)
class VoiceEngineCapabilities:
    synthesis: bool = True
    voice_cloning: bool = False
    expressive_controls: bool = False


@dataclass(frozen=True)
class TTSResult:
    audio_bytes: bytes
    file_extension: str
    voice_profile: str
    metadata: dict[str, Any]


@dataclass(frozen=True)
class VoiceOnboardingResult:
    provider: str
    status: str
    voice_id: str
    metadata: dict[str, Any]


class VoiceEngine:
    engine_name: str = "unknown"
    capabilities = VoiceEngineCapabilities()

    def synthesize(
        self,
        *,
        text: str,
        target_language: str,
        expression_features: dict[str, Any] | None,
        speaker_profile: dict[str, Any] | None,
        segment_duration_seconds: float,
    ) -> TTSResult:
        raise NotImplementedError

    def clone_voice(
        self,
        *,
        speaker_id: str,
        speaker_label: str,
        reference_audio_path: Path,
        reference_duration_seconds: float,
        preview_text: str,
        existing_profile: dict[str, Any],
    ) -> VoiceOnboardingResult:
        raise RuntimeError(f"Voice engine `{self.engine_name}` does not support voice cloning.")

    def synthesize_dialogue(
        self,
        *,
        text: str,
        target_language: str,
        speaker_reference_ids: list[str],
        speaker_map: list[dict[str, Any]],
        duration_seconds: float,
        metadata: dict[str, Any],
    ) -> TTSResult:
        raise RuntimeError(f"Voice engine `{self.engine_name}` does not support dialogue synthesis.")


class StubVoiceEngine(VoiceEngine):
    engine_name = "stub"
    capabilities = VoiceEngineCapabilities(synthesis=True, voice_cloning=True, expressive_controls=False)

    def synthesize(
        self,
        *,
        text: str,
        target_language: str,
        expression_features: dict[str, Any] | None,
        speaker_profile: dict[str, Any] | None,
        segment_duration_seconds: float,
    ) -> TTSResult:
        is_silence = not text.strip()
        emotion_hint = (expression_features or {}).get("emotion_hint") or "neutral"
        voice_id = str((speaker_profile or {}).get("voice_id") or "demo-voice")
        return TTSResult(
            audio_bytes=build_stub_wav_bytes(
                duration_seconds=segment_duration_seconds,
                frequency_hz=0.0 if is_silence else 440.0,
            ),
            file_extension="wav",
            voice_profile="demo-silence" if is_silence else f"demo:{voice_id}:{emotion_hint}",
            metadata={
                "provider": "stub",
                "engine": self.engine_name,
                "emotion_hint": emotion_hint,
                "speaker_profile": speaker_profile or {},
                "target_language": target_language,
            },
        )

    def clone_voice(
        self,
        *,
        speaker_id: str,
        speaker_label: str,
        reference_audio_path: Path,
        reference_duration_seconds: float,
        preview_text: str,
        existing_profile: dict[str, Any],
    ) -> VoiceOnboardingResult:
        return VoiceOnboardingResult(
            provider="stub-clone",
            status="ready",
            voice_id=f"clone-{speaker_id[:8]}",
            metadata={
                "reference_duration_seconds": round(reference_duration_seconds, 3),
                "preview_text": preview_text,
                "reference_audio_path": str(reference_audio_path),
            },
        )

    def synthesize_dialogue(
        self,
        *,
        text: str,
        target_language: str,
        speaker_reference_ids: list[str],
        speaker_map: list[dict[str, Any]],
        duration_seconds: float,
        metadata: dict[str, Any],
    ) -> TTSResult:
        return TTSResult(
            audio_bytes=build_stub_wav_bytes(duration_seconds=max(duration_seconds, 0.1), frequency_hz=440.0),
            file_extension="wav",
            voice_profile="demo-dialogue",
            metadata={
                "provider": "stub",
                "engine": self.engine_name,
                "speaker_reference_ids": speaker_reference_ids,
                "speaker_map": speaker_map,
                "target_language": target_language,
                "duration_seconds": duration_seconds,
                **metadata,
            },
        )


class MiniMaxiVoiceEngine(VoiceEngine):
    engine_name = "minimaxi"
    capabilities = VoiceEngineCapabilities(synthesis=True, voice_cloning=True, expressive_controls=True)

    def __init__(self, settings: Settings):
        api_key = settings.minimaxi_api_key
        if not api_key:
            raise RuntimeError(
                "MiniMaxi voice engine is configured, but no API key was found. "
                "Set `VOXDUBBING_MINIMAXI_API_KEY` or `MINIMAXI_API_KEY`."
            )
        self._settings = settings
        self._api_key = api_key

    def synthesize(
        self,
        *,
        text: str,
        target_language: str,
        expression_features: dict[str, Any] | None,
        speaker_profile: dict[str, Any] | None,
        segment_duration_seconds: float,
    ) -> TTSResult:
        if not text.strip():
            return StubVoiceEngine().synthesize(
                text=text,
                target_language=target_language,
                expression_features=expression_features,
                speaker_profile=speaker_profile,
                segment_duration_seconds=segment_duration_seconds,
            )

        voice_setting = _build_voice_setting(self._settings, expression_features or {}, speaker_profile or {})
        payload: dict[str, Any] = {
            "model": self._settings.tts_model,
            "text": text,
            "stream": False,
            "voice_setting": voice_setting,
            "audio_setting": {
                "sample_rate": self._settings.tts_sample_rate_hz,
                "bitrate": self._settings.tts_bitrate,
                "format": self._settings.tts_output_format,
                "channel": 1,
            },
            "subtitle_enable": False,
            "output_format": "hex",
        }
        language_boost = self._settings.tts_language_boost or _map_language_boost(target_language)
        if language_boost:
            payload["language_boost"] = language_boost

        body = self._json_request(
            "/t2a_v2",
            data=json.dumps(payload).encode("utf-8"),
            content_type="application/json",
            timeout_seconds=self._settings.tts_timeout_seconds,
            error_prefix="MiniMaxi TTS request failed",
        )

        base_resp = body.get("base_resp") or {}
        if int(base_resp.get("status_code", 0) or 0) != 0:
            raise RuntimeError(f"MiniMaxi TTS failed: {body}")

        audio_hex = ((body.get("data") or {}).get("audio") or "").strip()
        if not audio_hex:
            raise RuntimeError(f"MiniMaxi TTS response did not contain audio data: {body}")

        try:
            audio_bytes = bytes.fromhex(audio_hex)
        except ValueError as exc:
            raise RuntimeError("MiniMaxi TTS response audio was not valid hex.") from exc

        return TTSResult(
            audio_bytes=audio_bytes,
            file_extension=self._settings.tts_output_format,
            voice_profile=f"minimaxi:{voice_setting['voice_id']}:{voice_setting.get('emotion', 'none')}",
            metadata={
                "provider": "minimaxi",
                "engine": self.engine_name,
                "model": self._settings.tts_model,
                "voice_setting": voice_setting,
                "speaker_profile": speaker_profile or {},
                "audio_info": body.get("extra_info") or {},
                "target_language": target_language,
                "segment_duration_seconds": segment_duration_seconds,
            },
        )

    def clone_voice(
        self,
        *,
        speaker_id: str,
        speaker_label: str,
        reference_audio_path: Path,
        reference_duration_seconds: float,
        preview_text: str,
        existing_profile: dict[str, Any],
    ) -> VoiceOnboardingResult:
        fallback_voice_id = str(existing_profile.get("voice_id") or self._settings.tts_voice_id)
        if reference_duration_seconds < self._settings.tts_clone_min_reference_seconds:
            return VoiceOnboardingResult(
                provider="minimaxi-voice-clone",
                status="fallback",
                voice_id=fallback_voice_id,
                metadata={
                    "reason": "reference_too_short",
                    "reference_duration_seconds": round(reference_duration_seconds, 3),
                    "required_min_seconds": self._settings.tts_clone_min_reference_seconds,
                },
            )

        file_id = self._upload_file(reference_audio_path, purpose="voice_clone")
        clone_voice_id = _build_clone_voice_id(speaker_label=speaker_label, speaker_id=speaker_id)
        payload = {
            "file_id": file_id,
            "voice_id": clone_voice_id,
            "text": preview_text[:1000],
            "model": self._settings.tts_model,
            "need_noise_reduction": self._settings.tts_clone_noise_reduction,
            "need_volume_normalization": self._settings.tts_clone_volume_normalization,
            "aigc_watermark": False,
        }
        response = self._json_request(
            "/voice_clone",
            data=json.dumps(payload).encode("utf-8"),
            content_type="application/json",
            timeout_seconds=self._settings.tts_timeout_seconds,
            error_prefix="MiniMaxi voice onboarding request failed",
        )
        base_resp = response.get("base_resp") or {}
        if int(base_resp.get("status_code", 0) or 0) != 0:
            raise RuntimeError(f"MiniMaxi voice cloning failed: {response}")

        return VoiceOnboardingResult(
            provider="minimaxi-voice-clone",
            status="ready",
            voice_id=clone_voice_id,
            metadata={
                "reference_duration_seconds": round(reference_duration_seconds, 3),
                "uploaded_file_id": file_id,
                "demo_audio": response.get("demo_audio"),
                "model": self._settings.tts_model,
            },
        )

    def _upload_file(self, path: Path, *, purpose: str) -> int:
        mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        boundary = f"----VoxDubbingBoundary{uuid4().hex}"
        body = bytearray()
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(b'Content-Disposition: form-data; name="purpose"\r\n\r\n')
        body.extend(f"{purpose}\r\n".encode("utf-8"))
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(
            (
                f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
                f"Content-Type: {mime_type}\r\n\r\n"
            ).encode("utf-8")
        )
        body.extend(path.read_bytes())
        body.extend(b"\r\n")
        body.extend(f"--{boundary}--\r\n".encode("utf-8"))

        response = self._json_request(
            "/files/upload",
            data=bytes(body),
            content_type=f"multipart/form-data; boundary={boundary}",
            timeout_seconds=self._settings.tts_timeout_seconds,
            error_prefix="MiniMaxi voice onboarding request failed",
        )
        file_info = response.get("file") or {}
        file_id = file_info.get("file_id")
        if file_id is None:
            raise RuntimeError(f"MiniMaxi upload did not return file_id: {response}")
        return int(file_id)

    def _json_request(
        self,
        path: str,
        *,
        data: bytes,
        content_type: str,
        timeout_seconds: float,
        error_prefix: str,
    ) -> dict[str, Any]:
        req = request.Request(
            f"{self._settings.minimaxi_api_base_url.rstrip('/')}{path}",
            data=data,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": content_type,
            },
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"{error_prefix}: HTTP {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"{error_prefix}: {exc.reason}") from exc


class FishAudioVoiceEngine(VoiceEngine):
    engine_name = "fish_audio"
    capabilities = VoiceEngineCapabilities(synthesis=True, voice_cloning=True, expressive_controls=True)

    def __init__(self, settings: Settings):
        api_key = settings.fish_audio_api_key
        if not api_key:
            raise RuntimeError(
                "Fish Audio voice engine is configured, but no API key was found. "
                "Set `VOXDUBBING_FISH_AUDIO_API_KEY` or `FISH_AUDIO_API_KEY`."
            )
        self._settings = settings
        self._api_key = api_key

    def synthesize(
        self,
        *,
        text: str,
        target_language: str,
        expression_features: dict[str, Any] | None,
        speaker_profile: dict[str, Any] | None,
        segment_duration_seconds: float,
    ) -> TTSResult:
        if not text.strip():
            return StubVoiceEngine().synthesize(
                text=text,
                target_language=target_language,
                expression_features=expression_features,
                speaker_profile=speaker_profile,
                segment_duration_seconds=segment_duration_seconds,
            )

        voice_setting = _build_voice_setting(self._settings, expression_features or {}, speaker_profile or {})
        rendered_text = build_fish_expressive_text(
            text,
            expression_features or {},
            model=self._settings.fish_audio_tts_model,
        )
        payload: dict[str, Any] = {
            "text": rendered_text,
            "reference_id": str((speaker_profile or {}).get("voice_id") or self._settings.tts_voice_id),
            "format": self._settings.tts_output_format,
            "sample_rate": self._settings.tts_sample_rate_hz,
            "normalize": True,
            "latency": "normal",
            "prosody": {
                "speed": round(float(voice_setting["speed"]), 2),
                "volume": _fish_volume_from_voice_setting(float(voice_setting["vol"])),
                "normalize_loudness": True,
            },
        }
        if self._settings.tts_output_format == "mp3":
            payload["mp3_bitrate"] = max(64, min(192, int(round(self._settings.tts_bitrate / 1000))))

        audio_bytes = self._binary_request(
            "/v1/tts",
            model=self._settings.fish_audio_tts_model,
            payload=payload,
            timeout_seconds=self._settings.tts_timeout_seconds,
            error_prefix="Fish Audio TTS request failed",
        )

        return TTSResult(
            audio_bytes=audio_bytes,
            file_extension=self._settings.tts_output_format,
            voice_profile=f"fish_audio:{payload['reference_id']}",
            metadata={
                "provider": "fish_audio",
                "engine": self.engine_name,
                "model": self._settings.fish_audio_tts_model,
                "voice_setting": voice_setting,
                "speaker_profile": speaker_profile or {},
                "rendered_text": rendered_text,
                "target_language": target_language,
                "segment_duration_seconds": segment_duration_seconds,
            },
        )

    def clone_voice(
        self,
        *,
        speaker_id: str,
        speaker_label: str,
        reference_audio_path: Path,
        reference_duration_seconds: float,
        preview_text: str,
        existing_profile: dict[str, Any],
    ) -> VoiceOnboardingResult:
        fallback_voice_id = str(existing_profile.get("voice_id") or self._settings.tts_voice_id)
        if reference_duration_seconds < self._settings.tts_clone_min_reference_seconds:
            return VoiceOnboardingResult(
                provider="fish_audio-model",
                status="fallback",
                voice_id=fallback_voice_id,
                metadata={
                    "reason": "reference_too_short",
                    "reference_duration_seconds": round(reference_duration_seconds, 3),
                    "required_min_seconds": self._settings.tts_clone_min_reference_seconds,
                },
            )

        model_id = self._create_model(
            speaker_id=speaker_id,
            speaker_label=speaker_label,
            reference_audio_path=reference_audio_path,
        )
        return VoiceOnboardingResult(
            provider="fish_audio-model",
            status="ready",
            voice_id=model_id,
            metadata={
                "reference_duration_seconds": round(reference_duration_seconds, 3),
                "train_mode": self._settings.fish_audio_clone_train_mode,
                "visibility": self._settings.fish_audio_clone_visibility,
                "preview_text": preview_text,
            },
        )

    def synthesize_dialogue(
        self,
        *,
        text: str,
        target_language: str,
        speaker_reference_ids: list[str],
        speaker_map: list[dict[str, Any]],
        duration_seconds: float,
        metadata: dict[str, Any],
    ) -> TTSResult:
        if not text.strip():
            return StubVoiceEngine().synthesize_dialogue(
                text=text,
                target_language=target_language,
                speaker_reference_ids=speaker_reference_ids,
                speaker_map=speaker_map,
                duration_seconds=duration_seconds,
                metadata=metadata,
            )
        payload: dict[str, Any] = {
            "text": text,
            "format": self._settings.tts_output_format,
            "sample_rate": self._settings.tts_sample_rate_hz,
            "normalize": True,
            "latency": "normal",
            "prosody": {
                "speed": round(float(self._settings.tts_speed_base), 2),
                "volume": _fish_volume_from_voice_setting(float(self._settings.tts_volume_base)),
                "normalize_loudness": True,
            },
        }
        if speaker_reference_ids:
            payload["reference_id"] = speaker_reference_ids
        if self._settings.tts_output_format == "mp3":
            payload["mp3_bitrate"] = max(64, min(192, int(round(self._settings.tts_bitrate / 1000))))

        audio_bytes = self._binary_request(
            "/v1/tts",
            model=self._settings.fish_audio_tts_model,
            payload=payload,
            timeout_seconds=self._settings.tts_timeout_seconds,
            error_prefix="Fish Audio dialogue TTS request failed",
        )
        return TTSResult(
            audio_bytes=audio_bytes,
            file_extension=self._settings.tts_output_format,
            voice_profile=f"fish_audio_dialogue:{len(speaker_reference_ids)}",
            metadata={
                "provider": "fish_audio",
                "engine": self.engine_name,
                "model": self._settings.fish_audio_tts_model,
                "speaker_reference_ids": speaker_reference_ids,
                "speaker_map": speaker_map,
                "target_language": target_language,
                "duration_seconds": duration_seconds,
                **metadata,
            },
        )

    def _create_model(self, *, speaker_id: str, speaker_label: str, reference_audio_path: Path) -> str:
        mime_type = mimetypes.guess_type(reference_audio_path.name)[0] or "application/octet-stream"
        boundary = f"----VoxDubbingBoundary{uuid4().hex}"
        body = bytearray()
        fields = [
            ("type", "tts"),
            ("title", _build_fish_model_title(speaker_label=speaker_label, speaker_id=speaker_id)),
            ("train_mode", self._settings.fish_audio_clone_train_mode),
            ("visibility", self._settings.fish_audio_clone_visibility),
            ("enhance_audio_quality", "true" if self._settings.fish_audio_clone_enhance_audio_quality else "false"),
        ]
        for name, value in fields:
            body.extend(f"--{boundary}\r\n".encode("utf-8"))
            body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
            body.extend(f"{value}\r\n".encode("utf-8"))

        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(
            (
                f'Content-Disposition: form-data; name="voices"; filename="{reference_audio_path.name}"\r\n'
                f"Content-Type: {mime_type}\r\n\r\n"
            ).encode("utf-8")
        )
        body.extend(reference_audio_path.read_bytes())
        body.extend(b"\r\n")
        body.extend(f"--{boundary}--\r\n".encode("utf-8"))

        response = self._json_request(
            "/model",
            data=bytes(body),
            content_type=f"multipart/form-data; boundary={boundary}",
            timeout_seconds=self._settings.tts_timeout_seconds,
            error_prefix="Fish Audio voice model creation failed",
        )
        model_id = response.get("_id")
        if not model_id:
            raise RuntimeError(f"Fish Audio model creation did not return _id: {response}")
        return str(model_id)

    def _binary_request(
        self,
        path: str,
        *,
        model: str,
        payload: dict[str, Any],
        timeout_seconds: float,
        error_prefix: str,
    ) -> bytes:
        req = request.Request(
            f"{self._settings.fish_audio_api_base_url.rstrip('/')}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                "model": model,
                **FISH_AUDIO_DEFAULT_HEADERS,
            },
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=timeout_seconds) as response:
                return response.read()
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"{error_prefix}: HTTP {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"{error_prefix}: {exc.reason}") from exc

    def _json_request(
        self,
        path: str,
        *,
        data: bytes,
        content_type: str,
        timeout_seconds: float,
        error_prefix: str,
    ) -> dict[str, Any]:
        req = request.Request(
            f"{self._settings.fish_audio_api_base_url.rstrip('/')}{path}",
            data=data,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": content_type,
                **FISH_AUDIO_DEFAULT_HEADERS,
            },
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"{error_prefix}: HTTP {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"{error_prefix}: {exc.reason}") from exc


def build_voice_engine(settings: Settings, engine_name: str) -> VoiceEngine:
    normalized = _normalize_engine_name(engine_name)
    if normalized == "stub":
        return StubVoiceEngine()
    if normalized == "minimaxi":
        return MiniMaxiVoiceEngine(settings)
    if normalized == "fish_audio":
        return FishAudioVoiceEngine(settings)
    raise RuntimeError(
        f"Unsupported voice engine `{engine_name}`. "
        "Implement a new VoiceEngine adapter in `voice_engines.py` and register it in `build_voice_engine`."
    )


def resolve_tts_engine_name(settings: Settings) -> str:
    configured = _normalize_engine_name(settings.tts_engine)
    if configured == "auto":
        return "minimaxi" if settings.minimaxi_api_key else "stub"
    return configured


def resolve_voice_clone_engine_name(settings: Settings) -> str:
    configured = settings.voice_clone_provider.strip().lower()
    if configured == "inherit":
        return resolve_tts_engine_name(settings)
    if configured in {"none", "catalog"}:
        return "stub"
    normalized = _normalize_engine_name(configured)
    if normalized == "auto":
        return "minimaxi" if settings.minimaxi_api_key else "stub"
    return normalized


def _normalize_engine_name(name: str) -> str:
    normalized = name.strip().lower()
    aliases = {
        "minimax": "minimaxi",
        "demo": "stub",
        "none": "stub",
        "fish": "fish_audio",
        "fishaudio": "fish_audio",
        "fish-audio": "fish_audio",
    }
    return aliases.get(normalized, normalized or "stub")


def _build_voice_setting(
    settings: Settings,
    expression_features: dict[str, Any],
    speaker_profile: dict[str, Any],
) -> dict[str, Any]:
    speaking_rate = float(expression_features.get("speaking_rate_wps") or 0.0)
    intensity_hint = str(expression_features.get("intensity_hint") or "medium")
    emotion_hint = str(
        expression_features.get("emotion_hint")
        or expression_features.get("delivery_hint")
        or "neutral"
    )
    pitch_range_hz = expression_features.get("pitch_range_hz")
    style_speed_delta = float(expression_features.get("style_speed_delta") or 0.0)
    style_volume_delta = float(expression_features.get("style_volume_delta") or 0.0)
    style_pitch_delta = int(expression_features.get("style_pitch_delta") or 0)

    speed = settings.tts_speed_base + float(speaker_profile.get("speed_bias") or 0.0)
    if speaking_rate >= 3.4:
        speed += 0.08
    elif speaking_rate and speaking_rate <= 2.0:
        speed -= 0.05
    speed += style_speed_delta
    speed = round(_clamp(speed, 0.7, 1.3), 2)

    vol = settings.tts_volume_base + float(speaker_profile.get("volume_bias") or 0.0)
    if intensity_hint == "strong":
        vol += 0.05
    elif intensity_hint == "quiet":
        vol -= 0.05
    vol += style_volume_delta
    vol = round(_clamp(vol, 0.5, 1.5), 2)

    pitch = settings.tts_pitch_base + int(speaker_profile.get("pitch_bias") or 0)
    if isinstance(pitch_range_hz, (int, float)):
        if pitch_range_hz >= 90:
            pitch += 1
        elif pitch_range_hz <= 30:
            pitch -= 1
    pitch += style_pitch_delta
    pitch = int(_clamp(pitch, -12, 12))

    voice_setting = {
        "voice_id": str(speaker_profile.get("voice_id") or settings.tts_voice_id),
        "speed": speed,
        "vol": vol,
        "pitch": pitch,
    }
    if settings.tts_emotion_enabled:
        voice_setting["emotion"] = _map_emotion_hint(emotion_hint)
    return voice_setting


def _map_emotion_hint(emotion_hint: str) -> str:
    normalized = emotion_hint.strip().lower()
    mapping = {
        "excited": "happy",
        "warm": "happy",
        "tense": "angry",
        "somber": "sad",
        "sad": "sad",
        "serious": "sad",
        "calm": "neutral",
        "neutral": "neutral",
        "emphatic": "neutral",
        "gentle": "happy",
    }
    return mapping.get(normalized, "neutral")


def _map_language_boost(target_language: str) -> str | None:
    normalized = target_language.strip().lower()
    mapping = {
        "zh": "Chinese",
        "zh-cn": "Chinese",
        "zh-hans": "Chinese",
        "yue": "Chinese,Yue",
        "zh-yue": "Chinese,Yue",
        "en": "English",
        "en-us": "English",
        "en-gb": "English",
        "ja": "Japanese",
        "ko": "Korean",
        "fr": "French",
        "de": "German",
        "es": "Spanish",
        "pt": "Portuguese",
        "ru": "Russian",
        "ar": "Arabic",
        "tr": "Turkish",
        "nl": "Dutch",
        "uk": "Ukrainian",
        "vi": "Vietnamese",
        "id": "Indonesian",
        "it": "Italian",
        "th": "Thai",
        "pl": "Polish",
        "ro": "Romanian",
        "el": "Greek",
        "cs": "Czech",
        "fi": "Finnish",
        "hi": "Hindi",
    }
    return mapping.get(normalized)


def _build_clone_voice_id(*, speaker_label: str, speaker_id: str) -> str:
    normalized_label = re.sub(r"[^A-Za-z0-9_-]+", "-", speaker_label).strip("-_")
    if not normalized_label:
        normalized_label = "speaker"
    if not normalized_label[0].isalpha():
        normalized_label = f"v{normalized_label}"
    normalized_label = normalized_label[:24].rstrip("-_") or "speaker"
    return f"vdc-{normalized_label}-{speaker_id[:8]}"


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _fish_volume_from_voice_setting(volume_scale: float) -> int:
    # Fish Audio uses a decibel-like integer range from -20 to 20.
    adjusted = round((volume_scale - 1.0) * 20)
    return int(_clamp(adjusted, -20, 20))


def build_fish_expressive_text(text: str, expression_features: dict[str, Any], *, model: str) -> str:
    cleaned = text.strip()
    if not cleaned:
        return text
    prefix = build_fish_expression_prefix(expression_features, model=model)
    if not prefix:
        return text
    return f"{prefix} {cleaned}"


def build_fish_expression_prefix(expression_features: dict[str, Any], *, model: str) -> str:
    tags = _collect_fish_expression_tags(expression_features, model=model)
    return "".join(tags[:3])


def _collect_fish_expression_tags(expression_features: dict[str, Any], *, model: str) -> list[str]:
    emotion_hint = str(
        expression_features.get("fish_emotion_hint")
        or _fish_emotion_fallback(expression_features)
        or ""
    ).strip().lower()
    tone_hint = _normalize_fish_text_tag(expression_features.get("tone_hint"))
    effect_hint = _normalize_fish_text_tag(expression_features.get("audio_effect_hint"))

    tags: list[str] = []
    if emotion_hint:
        tags.append(_format_fish_text_tag(emotion_hint, model=model))
    if tone_hint and tone_hint != emotion_hint:
        tags.append(_format_fish_text_tag(tone_hint, model=model))
    if effect_hint and effect_hint not in {emotion_hint, tone_hint}:
        tags.append(_format_fish_text_tag(effect_hint, model=model))
    return tags


def _fish_emotion_fallback(expression_features: dict[str, Any]) -> str | None:
    normalized = str(expression_features.get("emotion_hint") or "").strip().lower()
    mapping = {
        "excited": "excited",
        "warm": "empathetic",
        "tense": "anxious",
        "somber": "sad",
        "calm": "calm",
        "emphatic": "confident",
    }
    return mapping.get(normalized)


def _normalize_fish_text_tag(value: Any) -> str | None:
    normalized = str(value or "").strip().lower()
    if not normalized:
        return None
    allowed = {
        "excited",
        "calm",
        "sad",
        "anxious",
        "frustrated",
        "relaxed",
        "empathetic",
        "confident",
        "determined",
        "worried",
        "curious",
        "surprised",
        "whispering",
        "soft tone",
        "in a hurry tone",
        "shouting",
        "laughing",
        "chuckling",
        "sighing",
        "groaning",
        "panting",
        "gasping",
        "yawning",
    }
    return normalized if normalized in allowed else normalized


def _format_fish_text_tag(tag: str, *, model: str) -> str:
    if model.strip().lower() == "s1":
        return f"({tag})"
    return f"[{tag}]"


def _build_fish_model_title(*, speaker_label: str, speaker_id: str) -> str:
    normalized_label = re.sub(r"[^A-Za-z0-9 _-]+", " ", speaker_label).strip()
    normalized_label = normalized_label[:32] or "Speaker"
    return f"VoxDubbing {normalized_label} {speaker_id[:8]}"
