from __future__ import annotations

import json
import socket
import re
from typing import Any
from urllib import error, request


class MiniMaxiChatClient:
    def __init__(self, *, api_key: str, api_base_url: str, model: str, timeout_seconds: float):
        self._api_key = api_key
        self._api_base_url = api_base_url.rstrip("/")
        self._model = model
        self._timeout_seconds = timeout_seconds

    def complete_text(self, *, system_prompt: str, user_prompt: str) -> str:
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "name": "VoxDubbingCodex", "content": system_prompt},
                {"role": "user", "name": "User", "content": user_prompt},
            ],
        }
        req = request.Request(
            f"{self._api_base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=self._timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"MiniMaxi request failed: HTTP {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"MiniMaxi request failed: {exc.reason}") from exc
        except TimeoutError as exc:
            raise RuntimeError(
                f"MiniMaxi request timed out after {self._timeout_seconds:.1f}s"
            ) from exc
        except socket.timeout as exc:
            raise RuntimeError(
                f"MiniMaxi request timed out after {self._timeout_seconds:.1f}s"
            ) from exc

        try:
            return str(body["choices"][0]["message"]["content"])
        except Exception as exc:
            raise RuntimeError(f"MiniMaxi response did not contain assistant content: {body}") from exc


def parse_json_object_from_text(text: str) -> dict[str, Any]:
    stripped = text.strip()
    candidate = _extract_json_candidate(stripped)
    try:
        return json.loads(candidate)
    except json.JSONDecodeError as exc:
        normalized_candidate = _normalize_json_like_object(candidate)
        if normalized_candidate != candidate:
            try:
                return json.loads(normalized_candidate)
            except json.JSONDecodeError:
                pass
        repaired_candidate = _repair_json_like_strings(normalized_candidate)
        if repaired_candidate != normalized_candidate:
            try:
                return json.loads(repaired_candidate)
            except json.JSONDecodeError:
                pass
        numeric_repaired_candidate = _repair_numeric_values_with_trailing_text(repaired_candidate)
        if numeric_repaired_candidate != repaired_candidate:
            try:
                return json.loads(numeric_repaired_candidate)
            except json.JSONDecodeError:
                pass
        raise RuntimeError(f"Model response was not valid JSON: {text}") from exc


def _strip_fenced_code_block(text: str) -> str:
    lines = text.splitlines()
    if len(lines) >= 3 and lines[0].startswith("```") and lines[-1].startswith("```"):
        return "\n".join(lines[1:-1]).strip()
    return text


def _extract_json_candidate(text: str) -> str:
    if text.startswith("```"):
        return _strip_fenced_code_block(text)

    fenced_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL | re.IGNORECASE)
    if fenced_match:
        return fenced_match.group(1).strip()

    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            _, end = decoder.raw_decode(text[index:])
            return text[index : index + end].strip()
        except json.JSONDecodeError:
            continue
    brace_candidate = _extract_balanced_braces(text)
    if brace_candidate:
        return brace_candidate
    return text


def _extract_balanced_braces(text: str) -> str | None:
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1].strip()
    return None


def _normalize_json_like_object(text: str) -> str:
    normalized = re.sub(r"([{\[,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:", r'\1"\2":', text)
    normalized = re.sub(r",(\s*[}\]])", r"\1", normalized)
    return normalized


def _repair_json_like_strings(text: str) -> str:
    result: list[str] = []
    in_string = False
    escaped = False
    for index, char in enumerate(text):
        if not in_string:
            result.append(char)
            if char == '"':
                in_string = True
                escaped = False
            continue

        if escaped:
            result.append(char)
            escaped = False
            continue

        if char == "\\":
            result.append(char)
            escaped = True
            continue

        if char == '"':
            next_nonspace = _next_nonspace_char(text, index + 1)
            if next_nonspace in {",", "}", "]", ":"} or next_nonspace is None:
                result.append(char)
                in_string = False
            else:
                result.append('\\"')
            continue

        result.append(char)
    return "".join(result)


def _repair_numeric_values_with_trailing_text(text: str) -> str:
    repaired = re.sub(
        r'(:\s*-?\d+(?:\.\d+)?)(?:(?!,\s*["\}\]]).)+(?=,\s*["\}\]])',
        r"\1",
        text,
        flags=re.DOTALL,
    )
    return re.sub(
        r'(:\s*-?\d+(?:\.\d+)?)(\s+[A-Za-z\u00C0-\u024F\u4E00-\u9FFF][^,\}\]]*)(?=\s*[,}\]])',
        r"\1",
        repaired,
    )


def _next_nonspace_char(text: str, start_index: int) -> str | None:
    for char in text[start_index:]:
        if not char.isspace():
            return char
    return None
