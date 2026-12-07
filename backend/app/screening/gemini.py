"""Gemini provider (REST, no SDK).

Built from Google's docs: POST /v1beta/models/{model}:generateContent with the key as a query
parameter, `systemInstruction`, and `generationConfig.responseMimeType = application/json`.
The free-tier limits are not published in the docs, so rate handling is defensive: a 429 is
parsed for RetryInfo and for quota ids that mention a daily limit, and anything ambiguous is
retried with backoff by ThrottledProvider.
"""

import re

import httpx

from app.screening.provider import ProviderError, RateLimitError

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
OK_FINISH = {None, "STOP"}


def _retry_delay(details: list) -> float | None:
    for d in details:
        if isinstance(d, dict) and str(d.get("@type", "")).endswith("RetryInfo"):
            m = re.fullmatch(r"\s*([\d.]+)s\s*", str(d.get("retryDelay", "")))
            if m:
                return float(m.group(1))
    return None


def _is_daily(message: str, details: list) -> bool:
    blob = message.lower()
    for d in details:
        if isinstance(d, dict):
            for v in d.get("violations", []) or []:
                blob += f" {v.get('quotaId', '')} {v.get('quotaMetric', '')}".lower()
    return any(t in blob for t in ("perday", "per day", "daily", "per_day"))


def _error_message(resp: httpx.Response) -> tuple[str, list]:
    try:
        err = resp.json().get("error", {})
        return str(err.get("message", ""))[:300], err.get("details", []) or []
    except Exception:
        return "", []


class GeminiProvider:
    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        timeout: float = 90.0,
        client: httpx.Client | None = None,
        base_url: str = BASE_URL,
        max_output_tokens: int = 8192,
    ):
        if not api_key:
            raise ValueError("GEMINI_API_KEY is not set")
        self._key = api_key
        self.model = model
        self.timeout = timeout
        self.base_url = base_url
        self.max_output_tokens = max_output_tokens
        self._client = client or httpx.Client()

    def complete_json(self, *, system: str, user: str) -> str:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0,
                "maxOutputTokens": self.max_output_tokens,
            },
        }
        try:
            resp = self._client.post(
                f"{self.base_url}/models/{self.model}:generateContent",
                params={"key": self._key},
                json=body,
                timeout=self.timeout,
            )
        except httpx.HTTPError as e:
            # `from None`: httpx errors carry the request URL, which contains the API key.
            raise ProviderError(f"network error: {type(e).__name__}", transient=True) from None

        if resp.status_code == 429:
            msg, details = _error_message(resp)
            raise RateLimitError(
                f"rate limited: {msg}",
                retry_after=_retry_delay(details),
                daily=_is_daily(msg, details),
            )
        if resp.status_code in (408, 500, 502, 503, 504):
            raise ProviderError(f"server error {resp.status_code}", transient=True)
        if resp.status_code != 200:
            msg, _ = _error_message(resp)
            raise ProviderError(f"HTTP {resp.status_code}: {msg}")

        data = resp.json()
        block = (data.get("promptFeedback") or {}).get("blockReason")
        if block:
            raise ProviderError(f"prompt blocked by the provider: {block}")
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderError("provider returned no candidates")
        cand = candidates[0]
        finish = cand.get("finishReason")
        if finish not in OK_FINISH:
            raise ProviderError(f"output not usable (finishReason={finish})")
        parts = (cand.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text.strip():
            raise ProviderError("provider returned empty text")
        return text
