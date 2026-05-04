from __future__ import annotations

import json
import uuid
from pathlib import Path
from urllib import error, request

from voxdubbing.infrastructure.assemblyai import AssemblyAISpeechResult, AssemblyAIUtterance
from voxdubbing.infrastructure.asr import _wav_is_effectively_silent
from voxdubbing.infrastructure.settings import Settings


class FishAudioSpeechAnalyzer:
    def __init__(self, settings: Settings):
        api_key = settings.fish_audio_api_key
        if not api_key:
            raise RuntimeError(
                "Fish Audio speech analysis is configured, but no API key was found. "
                "Set `VOXDUBBING_FISH_AUDIO_API_KEY` or `FISH_AUDIO_API_KEY`."
            )
        self._api_key = api_key
        self._base_url = settings.fish_audio_api_base_url.rstrip("/")
        self._timeout_seconds = settings.translation_timeout_seconds

    def analyze(self, audio_path: Path, *, language_code: str | None = None) -> AssemblyAISpeechResult:
        if _wav_is_effectively_silent(audio_path):
            payload = {
                "provider": "fish_audio",
                "text": "",
                "duration": 0.0,
                "segments": [],
                "utterances": [],
            }
            return AssemblyAISpeechResult(
                transcript_id=f"fish-audio:{audio_path.stem}:silence",
                model_name="fish_audio:silence-skip",
                utterances=[],
                raw_response=payload,
            )

        content_type, body = _encode_multipart_form_data(
            {
                "language": language_code or "",
                "ignore_timestamps": "false",
            },
            file_field="audio",
            file_name=audio_path.name,
            file_bytes=audio_path.read_bytes(),
        )
        req = request.Request(
            f"{self._base_url}/v1/asr",
            data=body,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": content_type,
            },
            method="POST",
        )
        body = self._request_json(req)
        return _parse_fish_speech_payload(body)

    def _request_json(self, req: request.Request) -> dict:
        try:
            with request.urlopen(req, timeout=self._timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Fish Audio speech request failed: HTTP {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"Fish Audio speech request failed: {exc.reason}") from exc


def _parse_fish_speech_payload(payload: dict) -> AssemblyAISpeechResult:
    utterances: list[AssemblyAIUtterance] = []
    normalized_utterances: list[dict] = []
    segments = payload.get("segments") or []
    for index, segment in enumerate(segments):
        start_seconds = float(segment.get("start") or 0.0)
        end_seconds = float(segment.get("end") or start_seconds)
        speaker_label = (
            str(segment.get("speaker"))
            if segment.get("speaker") is not None
            else (str(segment.get("speaker_label")) if segment.get("speaker_label") is not None else None)
        )
        event_tags = list(segment.get("paralinguistic_events") or segment.get("paralanguage_events") or segment.get("event_tags") or [])
        style_metadata = {
            key: segment.get(key)
            for key in ("emotion", "emotion_label", "emotion_tags", "style", "delivery")
            if segment.get(key) is not None
        }
        metadata = {
            "provider": "fish_audio",
            "speaker": speaker_label,
            "event_tags": event_tags,
            **style_metadata,
            "raw_segment": segment,
        }
        utterances.append(
            AssemblyAIUtterance(
                speaker_label=speaker_label,
                start_seconds=round(start_seconds, 3),
                end_seconds=round(end_seconds, 3),
                text=str(segment.get("text", "")).strip(),
                confidence=float(segment.get("confidence") or payload.get("confidence") or 0.0),
                words=list(segment.get("words") or []),
                metadata=metadata,
            )
        )
        normalized_utterances.append(
            {
                "speaker": speaker_label,
                "start": int(round(start_seconds * 1000)),
                "end": int(round(end_seconds * 1000)),
                "text": str(segment.get("text", "")).strip(),
                "confidence": float(segment.get("confidence") or payload.get("confidence") or 0.0),
                "words": list(segment.get("words") or []),
                "event_tags": event_tags,
                **style_metadata,
            }
        )

    normalized_payload = {
        **payload,
        "provider": "fish_audio",
        "id": str(payload.get("id") or f"fish-audio-{uuid.uuid4()}"),
        "speech_model_used": str(payload.get("model") or payload.get("speech_model_used") or "fish-audio-asr"),
        "utterances": normalized_utterances,
    }
    return AssemblyAISpeechResult(
        transcript_id=str(normalized_payload["id"]),
        model_name=str(normalized_payload["speech_model_used"]),
        utterances=utterances,
        raw_response=normalized_payload,
    )


def _encode_multipart_form_data(
    fields: dict[str, str],
    *,
    file_field: str,
    file_name: str,
    file_bytes: bytes,
) -> tuple[str, bytes]:
    boundary = f"----VoxDubbingFish{uuid.uuid4().hex}"
    lines: list[bytes] = []
    for name, value in fields.items():
        if value == "":
            continue
        lines.extend(
            [
                f"--{boundary}".encode("utf-8"),
                f'Content-Disposition: form-data; name="{name}"'.encode("utf-8"),
                b"",
                str(value).encode("utf-8"),
            ]
        )
    lines.extend(
        [
            f"--{boundary}".encode("utf-8"),
            f'Content-Disposition: form-data; name="{file_field}"; filename="{file_name}"'.encode("utf-8"),
            b"Content-Type: application/octet-stream",
            b"",
            file_bytes,
            f"--{boundary}--".encode("utf-8"),
            b"",
        ]
    )
    body = b"\r\n".join(lines)
    return f"multipart/form-data; boundary={boundary}", body
