"""Wrappers that make any provider safe on a rate-limited free tier.

    CachingProvider(ThrottledProvider(GeminiProvider(...)))

- ThrottledProvider spaces calls out, retries transient errors and rate limits with backoff
  (honouring the provider's retry delay), and raises DailyLimitReached when it should stop.
- CachingProvider remembers every reply on disk (JSON lines), so an interrupted run resumes
  without repeating a single AI call, and a repeated prompt is never paid for twice.
"""

import hashlib
import json
import threading
import time
from collections.abc import Callable
from pathlib import Path

from app.screening.provider import (
    DailyLimitReached,
    LLMProvider,
    ProviderError,
    RateLimitError,
)


class ThrottledProvider:
    def __init__(
        self,
        inner: LLMProvider,
        requests_per_minute: float,
        *,
        max_retries: int = 5,
        base_backoff: float = 4.0,
        max_backoff: float = 120.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        if requests_per_minute <= 0:
            raise ValueError("requests_per_minute must be positive")
        self.inner = inner
        self.min_interval = 60.0 / requests_per_minute
        self.max_retries = max_retries
        self.base_backoff = base_backoff
        self.max_backoff = max_backoff
        self._sleep = sleep
        self._clock = clock
        self._last: float | None = None
        self._lock = threading.Lock()  # one slot at a time across request threads
        self.calls = 0  # real calls attempted against the inner provider

    def _wait_for_slot(self) -> None:
        with self._lock:
            if self._last is not None:
                gap = self.min_interval - (self._clock() - self._last)
                if gap > 0:
                    self._sleep(gap)
            self._last = self._clock()

    def complete_json(self, *, system: str, user: str) -> str:
        for attempt in range(self.max_retries + 1):
            self._wait_for_slot()
            self.calls += 1
            try:
                return self.inner.complete_json(system=system, user=user)
            except RateLimitError as e:
                if e.daily:
                    raise DailyLimitReached(str(e)) from e
                if attempt == self.max_retries:
                    raise DailyLimitReached(
                        f"still rate limited after {self.max_retries} retries: {e}"
                    ) from e
                delay = e.retry_after if e.retry_after is not None else self._backoff(attempt)
                self._sleep(min(delay + 1.0, self.max_backoff))
            except ProviderError as e:
                if not e.transient or attempt == self.max_retries:
                    raise
                self._sleep(self._backoff(attempt))
        raise AssertionError("unreachable")

    def _backoff(self, attempt: int) -> float:
        return min(self.base_backoff * 2**attempt, self.max_backoff)


class CachingProvider:
    def __init__(self, inner: LLMProvider, path: Path | str, model: str):
        self.inner = inner
        self.path = Path(path)
        self.model = model
        self.hits = 0
        self.misses = 0
        self._store: dict[str, str] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    try:
                        rec = json.loads(line)
                        self._store[rec["key"]] = rec["reply"]
                    except (json.JSONDecodeError, KeyError):
                        continue  # a half-written last line from an interrupted run

    def key(self, system: str, user: str) -> str:
        return hashlib.sha256(f"{self.model}\n{system}\n{user}".encode()).hexdigest()

    def complete_json(self, *, system: str, user: str) -> str:
        k = self.key(system, user)
        if k in self._store:
            self.hits += 1
            return self._store[k]
        reply = self.inner.complete_json(system=system, user=user)
        self.misses += 1
        self._store[k] = reply
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"key": k, "reply": reply}) + "\n")
            f.flush()
        return reply

    def __len__(self) -> int:
        return len(self._store)
