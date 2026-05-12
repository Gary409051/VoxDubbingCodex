from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib import error, parse, request

from voxdubbing.infrastructure.settings import Settings

FISH_AUDIO_DEFAULT_HEADERS = {
    "User-Agent": "VoxDubbing/0.1",
    "Accept": "*/*",
}


@dataclass(frozen=True)
class FishAudioModelSummary:
    model_id: str
    title: str
    description: str
    tags: tuple[str, ...]
    languages: tuple[str, ...]
    visibility: str
    state: str
    task_count: int
    like_count: int
    author_nickname: str | None = None


class FishAudioModelCatalogClient:
    def __init__(self, settings: Settings):
        api_key = settings.fish_audio_api_key
        if not api_key:
            raise RuntimeError(
                "Fish Audio model catalog is configured, but no API key was found. "
                "Set `VOXDUBBING_FISH_AUDIO_API_KEY` or `FISH_AUDIO_API_KEY`."
            )
        self._settings = settings
        self._api_key = api_key

    def list_models(self, *, target_language: str | None = None) -> list[FishAudioModelSummary]:
        models = self._fetch_models_page_filtered(target_language=target_language)
        if models:
            return models
        if target_language:
            return self._fetch_models_page_filtered(target_language=None)
        return []

    def _fetch_models_page_filtered(self, *, target_language: str | None) -> list[FishAudioModelSummary]:
        page_size = max(1, min(self._settings.fish_audio_catalog_page_size, 100))
        page_number = 1
        all_items: list[FishAudioModelSummary] = []
        while True:
            params: dict[str, Any] = {
                "page_size": page_size,
                "page_number": page_number,
                "sort_by": "score",
            }
            if self._settings.fish_audio_catalog_self_only:
                params["self"] = "true"
            if target_language:
                params["language"] = _normalize_catalog_language(target_language)
            payload = self._get_json("/model", params=params, error_prefix="Fish Audio model list request failed")
            items = list(payload.get("items") or [])
            normalized = [_normalize_model_item(item) for item in items]
            filtered = [
                item
                for item in normalized
                if item is not None and item.state in {"trained", "created", "training"}
            ]
            all_items.extend(filtered)
            if len(items) < page_size:
                break
            page_number += 1
            if page_number > 5:
                break
        return all_items

    def _get_json(
        self,
        path: str,
        *,
        params: dict[str, Any],
        error_prefix: str,
    ) -> dict[str, Any]:
        query = parse.urlencode({key: value for key, value in params.items() if value not in (None, "")})
        url = f"{self._settings.fish_audio_api_base_url.rstrip('/')}{path}"
        if query:
            url = f"{url}?{query}"
        req = request.Request(
            url,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                **FISH_AUDIO_DEFAULT_HEADERS,
            },
            method="GET",
        )
        try:
            with request.urlopen(req, timeout=self._settings.tts_timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"{error_prefix}: HTTP {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"{error_prefix}: {exc.reason}") from exc


def _normalize_model_item(item: dict[str, Any]) -> FishAudioModelSummary | None:
    model_id = str(item.get("_id") or "").strip()
    if not model_id:
        return None
    return FishAudioModelSummary(
        model_id=model_id,
        title=str(item.get("title") or "").strip(),
        description=str(item.get("description") or "").strip(),
        tags=tuple(str(tag).strip() for tag in (item.get("tags") or []) if str(tag).strip()),
        languages=tuple(str(language).strip() for language in (item.get("languages") or []) if str(language).strip()),
        visibility=str(item.get("visibility") or ""),
        state=str(item.get("state") or ""),
        task_count=int(item.get("task_count") or 0),
        like_count=int(item.get("like_count") or 0),
        author_nickname=str((item.get("author") or {}).get("nickname") or "").strip() or None,
    )


def _normalize_catalog_language(language: str) -> str:
    normalized = language.strip().lower()
    mapping = {
        "zh-cn": "zh",
        "zh-hans": "zh",
        "zh-hant": "zh",
        "en-us": "en",
        "en-gb": "en",
    }
    return mapping.get(normalized, normalized)
