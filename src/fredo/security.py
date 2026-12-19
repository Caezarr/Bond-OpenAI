from __future__ import annotations

from collections.abc import Mapping


def validate_twilio_signature(
    auth_token: str,
    url: str,
    params: Mapping[str, str],
    signature: str,
) -> bool:
    """Validate a Twilio webhook signature without exposing request data."""
    if (
        not auth_token
        or not auth_token.strip()
        or not url
        or not url.strip()
        or not signature
        or not signature.strip()
    ):
        return False
    try:
        from twilio.request_validator import RequestValidator

        return bool(RequestValidator(auth_token).validate(url, dict(params), signature))
    except Exception:
        return False
