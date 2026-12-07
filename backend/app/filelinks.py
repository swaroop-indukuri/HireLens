"""Short-lived, signed links to resume files. The storage bucket stays private: the API checks
the caller's organisation when it makes a link, and serves the file when the link is opened."""

import base64
import hashlib
import hmac
import json
import secrets
import time

_PROCESS_SECRET = secrets.token_hex(32)


def _key(secret: str) -> bytes:
    return (secret or _PROCESS_SECRET).encode()


def make_token(
    path: str, secret: str, seconds: int, filename: str, now: float | None = None
) -> str:
    payload = json.dumps(
        {"p": path, "f": filename, "e": int((now or time.time()) + seconds)}, separators=(",", ":")
    ).encode()
    body = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    sig = hmac.new(_key(secret), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def read_token(token: str, secret: str, now: float | None = None) -> dict | None:
    try:
        body, sig = token.rsplit(".", 1)
        good = hmac.new(_key(secret), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if data["e"] < (now or time.time()):
            return None
        return {"path": str(data["p"]), "filename": str(data["f"])}
    except (ValueError, KeyError, TypeError):
        return None
