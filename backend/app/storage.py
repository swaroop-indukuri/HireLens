"""Where resume files live. Render's disk is wiped on restart, so production uses a private
Supabase Storage bucket (reached with the service key, which never leaves the server)."""

import re
from functools import lru_cache
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import httpx

from app.config import Settings

_SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")


class StorageError(Exception):
    pass


class Storage(Protocol):
    def put(self, path: str, data: bytes, content_type: str) -> None: ...
    def get(self, path: str) -> bytes: ...
    def delete(self, path: str) -> None: ...


def _check(path: str) -> None:
    if not _SAFE.match(path) or ".." in path or path.startswith("/"):
        raise StorageError("invalid storage path")


class LocalStorage:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def _file(self, path: str) -> Path:
        _check(path)
        target = (self.root / path).resolve()
        if self.root not in target.parents:
            raise StorageError("invalid storage path")
        return target

    def put(self, path: str, data: bytes, content_type: str) -> None:
        f = self._file(path)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)

    def get(self, path: str) -> bytes:
        try:
            return self._file(path).read_bytes()
        except OSError as e:
            raise StorageError("file not found in storage") from e

    def delete(self, path: str) -> None:
        self._file(path).unlink(missing_ok=True)


class SupabaseStorage:
    def __init__(
        self,
        supabase_url: str,
        service_key: str,
        bucket: str,
        client: httpx.Client | None = None,
    ):
        if not supabase_url or not service_key:
            raise StorageError("SUPABASE_URL and SUPABASE_SERVICE_KEY are required")
        self._base = f"{supabase_url.rstrip('/')}/storage/v1/object"
        self._bucket = bucket
        self._headers = {"Authorization": f"Bearer {service_key}", "apikey": service_key}
        self._client = client or httpx.Client(timeout=60)

    def _url(self, path: str) -> str:
        _check(path)
        return f"{self._base}/{self._bucket}/{quote(path)}"

    def _call(self, method: str, path: str, **kw) -> httpx.Response:
        try:
            resp = self._client.request(method, self._url(path), headers=self._headers, **kw)
        except httpx.HTTPError as e:
            raise StorageError(f"storage network error: {type(e).__name__}") from None
        if resp.status_code >= 400:
            raise StorageError(f"storage returned HTTP {resp.status_code}")
        return resp

    def put(self, path: str, data: bytes, content_type: str) -> None:
        self._call(
            "POST",
            path,
            content=data,
            headers={**self._headers, "Content-Type": content_type, "x-upsert": "true"},
        )

    def get(self, path: str) -> bytes:
        return self._call("GET", path).content

    def delete(self, path: str) -> None:
        self._call("DELETE", path)


@lru_cache(maxsize=4)
def _build(backend: str, local_dir: str, url: str, key: str, bucket: str) -> Storage:
    if backend == "supabase":
        return SupabaseStorage(url, key, bucket)
    return LocalStorage(local_dir)


def build_storage(settings: Settings) -> Storage:
    return _build(
        settings.storage_backend, settings.local_storage_dir, settings.supabase_url,
        settings.supabase_service_key, settings.storage_bucket,
    )  # fmt: skip
