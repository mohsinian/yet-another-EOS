"""Session cookie: a signed (not encrypted) user id, httpOnly + SameSite=Lax.

The signature (itsdangerous, keyed by SESSION_SECRET) means the browser can hold the cookie but
cannot forge or edit it. Expiry uses real elapsed time: it is a security control, not business
time, so it does not follow APP_NOW.

Expiry is checked here, not with itsdangerous' `max_age`: that option also rejects a token whose
signing time is in the future, which happens when the machine's clock steps back a second (it
does under WSL and in VMs), and would sign people out at random right after they sign in.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import Response
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.clock import real_utc_now

COOKIE_NAME = "eos_session"
SESSION_MAX_AGE_SECONDS = 7 * 24 * 60 * 60
_SALT = "eos-session-v1"


def _serializer(secret: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret, salt=_SALT)


def issue_session(user_id: str, secret: str) -> str:
    return _serializer(secret).dumps({"uid": user_id})


def read_session(token: str, secret: str) -> str | None:
    """The user id in a valid, unexpired token; None for anything tampered, expired or malformed."""
    try:
        payload, signed_at = _serializer(secret).loads(token, return_timestamp=True)
    except BadSignature:
        return None
    if real_utc_now() - signed_at > timedelta(seconds=SESSION_MAX_AGE_SECONDS):
        return None  # expired (a signing time slightly in the future is fine: clock skew)
    uid = payload.get("uid") if isinstance(payload, dict) else None
    return uid if isinstance(uid, str) and uid else None


def set_session_cookie(response: Response, token: str, *, secure: bool) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/",
    )


def clear_session_cookie(response: Response, *, secure: bool) -> None:
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax", secure=secure)
