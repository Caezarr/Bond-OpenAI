"""Settings: fail-closed validation of safety bounds and provider selection."""

from __future__ import annotations

import pytest

from fredo.settings import Settings

BASE = {"FREDO_TELEPHONY_PROVIDER": "real"}


@pytest.mark.parametrize("value", ["9", "181", "600"])
def test_duration_cap_cannot_exceed_180_seconds(value: str) -> None:
    with pytest.raises(ValueError, match="FREDO_MAX_DURATION_SECONDS"):
        Settings.from_env({**BASE, "FREDO_MAX_DURATION_SECONDS": value})


def test_duration_cap_defaults_to_180() -> None:
    assert Settings.from_env(BASE).max_duration_seconds == 180


def test_concurrency_is_pinned_to_one_call() -> None:
    with pytest.raises(ValueError, match="FREDO_MAX_CONCURRENT_CALLS"):
        Settings.from_env({**BASE, "FREDO_MAX_CONCURRENT_CALLS": "2"})


def test_allowlist_is_parsed_from_csv() -> None:
    settings = Settings.from_env({**BASE, "FREDO_ALLOWED_NUMBERS": " +33600000000, ,+33600000001"})
    assert settings.allowed_numbers == frozenset({"+33600000000", "+33600000001"})


def test_unknown_provider_is_rejected() -> None:
    with pytest.raises(ValueError, match="FREDO_TELEPHONY_PROVIDER"):
        Settings.from_env({"FREDO_TELEPHONY_PROVIDER": "pstn"})


@pytest.mark.parametrize("value", ["0", "-1", "65536", "70000"])
def test_port_must_be_a_valid_tcp_port(value: str) -> None:
    with pytest.raises(ValueError, match="FREDO_PORT"):
        Settings.from_env({**BASE, "FREDO_PORT": value})


def test_port_defaults_to_8080() -> None:
    assert Settings.from_env(BASE).port == 8080
    assert Settings.from_env({**BASE, "FREDO_PORT": "443"}).port == 443


def test_blank_numeric_env_values_use_defaults() -> None:
    # dotenv templates often ship `FREDO_PORT=` (empty, not unset). int("")
    # used to fail closed as a parse error instead of applying the default.
    settings = Settings.from_env(
        {
            **BASE,
            "FREDO_PORT": "",
            "FREDO_MAX_DURATION_SECONDS": "  ",
            "FREDO_EOT_THRESHOLD": "",
            "FREDO_EOT_TIMEOUT_MS": "",
            "FREDO_SILENCE_REPROMPT_SECONDS": "",
            "FREDO_SILENCE_GOODBYE_SECONDS": "",
        }
    )
    assert settings.port == 8080
    assert settings.max_duration_seconds == 180
    assert settings.eot_threshold == 0.7
    assert settings.eot_timeout_ms == 7000
    assert settings.silence_reprompt_seconds == 12
    assert settings.silence_goodbye_seconds == 10
    assert (
        Settings.from_env({**BASE, "FREDO_EAGER_EOT_THRESHOLD": "  "}).eager_eot_threshold is None
    )


def test_blank_host_uses_loopback_default() -> None:
    # An empty FREDO_HOST used to be stored as "", which binds all interfaces
    # (`sock.bind(('', port))`) instead of the documented 127.0.0.1 default.
    assert Settings.from_env({**BASE, "FREDO_HOST": ""}).host == "127.0.0.1"
    assert Settings.from_env({**BASE, "FREDO_HOST": "   "}).host == "127.0.0.1"
    assert Settings.from_env({**BASE, "FREDO_HOST": "0.0.0.0"}).host == "0.0.0.0"


def test_settings_reject_out_of_range_endpointing() -> None:
    with pytest.raises(ValueError, match="FREDO_EOT_THRESHOLD"):
        Settings.from_env({**BASE, "FREDO_EOT_THRESHOLD": "0.2"})


def test_settings_reject_eager_above_eot() -> None:
    with pytest.raises(ValueError, match="FREDO_EAGER_EOT_THRESHOLD"):
        Settings.from_env(
            {**BASE, "FREDO_EOT_THRESHOLD": "0.6", "FREDO_EAGER_EOT_THRESHOLD": "0.8"}
        )


def test_settings_auto_select_demo_without_provider_keys() -> None:
    settings = Settings.from_env(
        {"FREDO_DEMO_ENDPOINT": "https://relay.example", "FREDO_DEMO_ACCESS_TOKEN": "public-demo"}
    )
    assert settings.telephony_provider == "demo"
    assert settings.missing_for_real_call() == []
    assert settings.public_summary()["demo_configured"] is True


def test_real_mode_reports_missing_configuration_without_values() -> None:
    settings = Settings(telephony_provider="real", deepgram_api_key="dg-secret")
    missing = settings.missing_for_real_call()
    assert "TWILIO_AUTH_TOKEN" in missing and "DEEPGRAM_API_KEY" not in missing
    assert "dg-secret" not in repr(settings)
    assert "dg-secret" not in str(settings.public_summary())
