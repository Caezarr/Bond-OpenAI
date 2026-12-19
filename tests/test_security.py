"""Twilio signature checks fail closed on empty input before touching the SDK."""

from __future__ import annotations

import pytest

from fredo.security import validate_twilio_signature


class _RecordingValidator:
    constructed: list[str] = []

    def __init__(self, auth_token: str) -> None:
        type(self).constructed.append(auth_token)

    def validate(self, url: str, params: dict[str, str], signature: str) -> bool:
        return True


@pytest.fixture(autouse=True)
def _reset_validator(monkeypatch: pytest.MonkeyPatch) -> None:
    _RecordingValidator.constructed = []
    monkeypatch.setattr("twilio.request_validator.RequestValidator", _RecordingValidator)


@pytest.mark.parametrize(
    ("auth_token", "url", "signature"),
    [
        ("", "https://runtime.example/twilio/status", "sig"),
        ("   ", "https://runtime.example/twilio/status", "sig"),
        ("token", "", "sig"),
        ("token", "  ", "sig"),
        ("token", "https://runtime.example/twilio/status", ""),
        ("token", "https://runtime.example/twilio/status", " \t"),
        ("", "", ""),
        ("  ", "  ", "  "),
    ],
)
def test_validate_twilio_signature_fast_fails_empty_inputs(
    auth_token: str, url: str, signature: str
) -> None:
    assert validate_twilio_signature(auth_token, url, {}, signature) is False
    assert _RecordingValidator.constructed == []


def test_validate_twilio_signature_reaches_validator_for_non_empty_inputs() -> None:
    assert (
        validate_twilio_signature(
            "token", "https://runtime.example/twilio/status", {"CallStatus": "completed"}, "sig"
        )
        is True
    )
    assert _RecordingValidator.constructed == ["token"]
