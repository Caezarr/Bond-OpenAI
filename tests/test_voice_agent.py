"""Fredo voice runtime: agent settings, silence handling and the duration guard."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from fredo.agent_config import build_agent_settings
from fredo.models import CallRequest
from fredo.settings import Settings
from fredo.silence_monitor import SilenceMonitor
from fredo.voice_agent import VoiceAgentSession


def test_voice_agent_uses_typed_language_for_greeting() -> None:
    settings = build_agent_settings(Settings(deepgram_api_key="test"), "Réserver une table", "fr")
    assert settings.agent.greeting.startswith("Bonjour")
    assert "Speak French" in settings.agent.think.prompt


def test_greeting_discloses_synthetic_voice_and_no_recording() -> None:
    settings = build_agent_settings(Settings(deepgram_api_key="test"), "Reserve a table", "en")
    greeting = settings.agent.greeting
    assert "synthetic voice" in greeting
    assert "not recorded" in greeting


def test_flux_endpointing_is_applied_to_listen_provider() -> None:
    settings = Settings(
        deepgram_api_key="test", eot_threshold=0.85, eot_timeout_ms=9000, eager_eot_threshold=0.4
    )
    provider = build_agent_settings(settings, "Reserve a table", "en").agent.listen.provider
    dumped = provider.model_dump()
    assert dumped["eot_threshold"] == 0.85
    assert dumped["eot_timeout_ms"] == 9000
    assert dumped["eager_eot_threshold"] == 0.4


def test_flux_endpointing_omits_eager_when_unset() -> None:
    provider = build_agent_settings(
        Settings(deepgram_api_key="test"), "Reserve a table", "en"
    ).agent.listen.provider
    assert provider.model_dump().get("eager_eot_threshold") is None


async def test_silence_monitor_reprompts_then_hangs_up() -> None:
    events: list[str] = []

    async def inject(message: str) -> None:
        events.append(message)

    async def hangup() -> None:
        events.append("hangup")

    monitor = SilenceMonitor(
        inject_message=inject,
        on_timeout=hangup,
        language="en",
        reprompt_seconds=0.01,
        goodbye_seconds=0.01,
    )
    monitor.notify_agent_audio_done()
    await asyncio.sleep(0.02)
    assert events == ["Sorry, are you still there?"]
    monitor.notify_agent_audio_done()
    await asyncio.sleep(0.02)
    monitor.stop()
    assert events[-2:] == [
        "I can't hear anyone, so I'll try again another time. Goodbye.",
        "hangup",
    ]


async def test_silence_monitor_rearms_goodbye_when_reprompt_inject_fails() -> None:
    events: list[str] = []

    async def inject(message: str) -> None:
        events.append(message)
        raise RuntimeError("inject failed")

    async def hangup() -> None:
        events.append("hangup")

    monitor = SilenceMonitor(
        inject_message=inject,
        on_timeout=hangup,
        language="en",
        reprompt_seconds=0.01,
        goodbye_seconds=0.01,
    )
    monitor.notify_agent_audio_done()
    await asyncio.sleep(0.05)
    monitor.stop()
    assert events[0] == "Sorry, are you still there?"
    assert "I can't hear anyone, so I'll try again another time. Goodbye." in events
    assert "hangup" in events


async def test_silence_monitor_successful_reprompt_waits_for_agent_audio_done() -> None:
    events: list[str] = []

    async def inject(message: str) -> None:
        events.append(message)

    async def hangup() -> None:
        events.append("hangup")

    monitor = SilenceMonitor(
        inject_message=inject,
        on_timeout=hangup,
        language="en",
        reprompt_seconds=0.01,
        goodbye_seconds=0.01,
    )
    monitor.notify_agent_audio_done()
    await asyncio.sleep(0.05)
    assert events == ["Sorry, are you still there?"]
    assert "hangup" not in events
    monitor.notify_agent_audio_done()
    await asyncio.sleep(0.05)
    monitor.stop()
    assert events[-2:] == [
        "I can't hear anyone, so I'll try again another time. Goodbye.",
        "hangup",
    ]


_EN_REPROMPT = "Sorry, are you still there?"
_FR_REPROMPT = "Excusez-moi, êtes-vous toujours là ?"


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("fr", _FR_REPROMPT),
        ("FR", _FR_REPROMPT),
        ("fr-FR", _FR_REPROMPT),
        ("fr_FR", _FR_REPROMPT),
        ("fr-ca", _FR_REPROMPT),
        ("en", _EN_REPROMPT),
        ("en-US", _EN_REPROMPT),
        ("de", _EN_REPROMPT),
        ("", _EN_REPROMPT),
    ],
)
async def test_silence_monitor_normalizes_language(language: str, expected: str) -> None:
    events: list[str] = []

    async def inject(message: str) -> None:
        events.append(message)

    async def hangup() -> None:
        return None

    monitor = SilenceMonitor(
        inject_message=inject,
        on_timeout=hangup,
        language=language,
        reprompt_seconds=0.01,
        goodbye_seconds=0.01,
    )
    monitor.notify_agent_audio_done()
    await asyncio.sleep(0.05)
    monitor.stop()
    assert events[0] == expected


def test_silence_monitor_rejects_non_positive_timeouts() -> None:
    async def inject(message: str) -> None:
        del message

    async def hangup() -> None:
        return None

    with pytest.raises(ValueError, match="reprompt_seconds"):
        SilenceMonitor(
            inject_message=inject,
            on_timeout=hangup,
            language="en",
            reprompt_seconds=0,
            goodbye_seconds=10,
        )
    with pytest.raises(ValueError, match="reprompt_seconds"):
        SilenceMonitor(
            inject_message=inject,
            on_timeout=hangup,
            language="en",
            reprompt_seconds=-1,
            goodbye_seconds=10,
        )
    with pytest.raises(ValueError, match="goodbye_seconds"):
        SilenceMonitor(
            inject_message=inject,
            on_timeout=hangup,
            language="en",
            reprompt_seconds=10,
            goodbye_seconds=0,
        )
    with pytest.raises(ValueError, match="goodbye_seconds"):
        SilenceMonitor(
            inject_message=inject,
            on_timeout=hangup,
            language="en",
            reprompt_seconds=10,
            goodbye_seconds=-5,
        )


class _RecordingTelephony:
    def __init__(self) -> None:
        self.hangups: list[str] = []

    async def place_call(self, request: CallRequest, call_id: str) -> str:
        return call_id

    async def get_status(self, provider_call_id: str) -> str:
        return "in-progress"

    async def hangup(self, provider_call_id: str) -> None:
        self.hangups.append(provider_call_id)


async def test_duration_guard_hangs_up_at_the_cap() -> None:
    telephony = _RecordingTelephony()
    session = VoiceAgentSession(
        twilio_ws=Any,  # type: ignore[arg-type]
        stream_sid="MZ1",
        provider_call_id="CA1",
        intent="Reserve a table",
        language="en",
        # Constructed directly to bypass the 10-180 s env validation for speed.
        settings=Settings(max_duration_seconds=0),
        telephony=telephony,
        on_transcript=None,  # type: ignore[arg-type]
        on_outcome=None,  # type: ignore[arg-type]
    )
    await asyncio.wait_for(session._duration_guard(), timeout=1)
    assert telephony.hangups == ["CA1"]


class _Function:
    def __init__(self, arguments: object, name: str = "finish_demo") -> None:
        self.id = "fn-1"
        self.name = name
        self.arguments = arguments


class _FunctionEvent:
    def __init__(self, arguments: object, name: str = "finish_demo") -> None:
        self.functions = [_Function(arguments, name)]


class _RecordingConnection:
    def __init__(self) -> None:
        self.responses: list[Any] = []

    async def send_function_call_response(self, response: Any) -> None:
        self.responses.append(response)


def _function_session() -> tuple[VoiceAgentSession, list[dict[str, object]], _RecordingConnection]:
    outcomes: list[dict[str, object]] = []

    async def on_outcome(outcome: dict[str, object]) -> None:
        outcomes.append(outcome)

    session = VoiceAgentSession(
        twilio_ws=Any,  # type: ignore[arg-type]
        stream_sid="MZ1",
        provider_call_id="CA1",
        intent="Reserve a table",
        language="en",
        settings=Settings(),
        telephony=_RecordingTelephony(),
        on_transcript=None,  # type: ignore[arg-type]
        on_outcome=on_outcome,
    )
    connection = _RecordingConnection()
    session._connection = connection
    return session, outcomes, connection


@pytest.mark.parametrize("arguments", ["null", "[1]", "true", '"hello"', "{"])
async def test_finish_demo_rejects_non_object_arguments(arguments: str) -> None:
    # json.loads("null") / a JSON array used to raise AttributeError before a
    # FunctionCallResponse was sent, and invalid JSON still hung up the call.
    session, outcomes, connection = _function_session()
    await session._handle_function_call(_FunctionEvent(arguments))
    assert outcomes == []
    assert session._finish_requested.is_set() is False
    assert session._finish_task is None
    assert len(connection.responses) == 1
    assert "invalid_arguments" in connection.responses[0].content


async def test_finish_demo_accepts_already_parsed_object_arguments() -> None:
    session, outcomes, connection = _function_session()
    await session._handle_function_call(
        _FunctionEvent({"works": True, "answer": "yes", "summary": "booked"})
    )
    assert outcomes == [{"works": True, "answer": "yes", "summary": "booked"}]
    assert session._finish_requested.is_set() is True
    assert len(connection.responses) == 1
    if session._finish_task is not None:
        session._finish_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await session._finish_task
