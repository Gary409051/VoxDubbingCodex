from __future__ import annotations

import shutil
from pathlib import Path
from urllib.parse import urlparse, unquote


class LocalObjectStorage:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def build_job_path(self, job_id: str, relative_name: str) -> Path:
        target = self.root / "jobs" / job_id / relative_name
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def build_account_path(self, account_key: str, relative_name: str) -> Path:
        target = self.root / "accounts" / account_key / relative_name
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def store_upload(self, job_id: str, source_path: Path, filename: str) -> str:
        target = self.build_job_path(job_id, f"uploads/{filename}")
        shutil.copy2(source_path, target)
        return target.resolve().as_uri()

    def store_account_upload(self, account_key: str, relative_name: str, source_path: Path) -> str:
        target = self.build_account_path(account_key, relative_name)
        shutil.copy2(source_path, target)
        return target.resolve().as_uri()

    def write_text_artifact(self, job_id: str, relative_name: str, content: str) -> str:
        target = self.build_job_path(job_id, relative_name)
        target.write_text(content, encoding="utf-8")
        return target.resolve().as_uri()

    def write_binary_artifact(self, job_id: str, relative_name: str, content: bytes) -> str:
        target = self.build_job_path(job_id, relative_name)
        target.write_bytes(content)
        return target.resolve().as_uri()

    def path_to_uri(self, path: Path) -> str:
        return path.resolve().as_uri()

    def uri_to_path(self, uri: str) -> Path:
        parsed = urlparse(uri)
        if parsed.scheme not in {"", "file"}:
            raise ValueError(f"Unsupported local storage URI: {uri}")
        if parsed.scheme == "":
            return Path(uri).resolve()
        return Path(unquote(parsed.path)).resolve()
