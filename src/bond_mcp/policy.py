from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .models import PhoneTask

E164_RE = re.compile(r"^\+[1-9][0-9]{7,14}$")


class PolicyError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class Policy:
    allowed_numbers: frozenset[str]
    max_duration_seconds: int = 180

    def __post_init__(self) -> None:
        # bool is a subclass of int (True == 1), so type() rejects it along with
        # zero/negative values. Fail closed: a non-positive cap is not a cap.
        if type(self.max_duration_seconds) is not int or self.max_duration_seconds <= 0:
            raise PolicyError(
                "invalid_max_duration", "max_duration_seconds must be a positive integer"
            )
        # Normalize the operator-supplied allowlist once at the policy boundary.
        # Invalid entries fail closed instead of becoming unreachable targets.
        normalized = frozenset(normalize_phone(value) for value in self.allowed_numbers)
        object.__setattr__(self, "allowed_numbers", normalized)


def normalize_phone(value: Any) -> str:
    if not isinstance(value, str):
        raise PolicyError("invalid_destination", "destination_phone must be a string")
    normalized = re.sub(r"[\s().-]", "", value.strip())
    if not E164_RE.fullmatch(normalized):
        raise PolicyError("invalid_destination", "destination_phone must use E.164 format")
    return normalized


def build_task(payload: Any, policy: Policy) -> PhoneTask:
    if not isinstance(payload, dict):
        raise PolicyError("invalid_task", "task_input must be an object")
    required = ("task_id", "caller_identity", "destination_phone", "call_goal")
    missing = [
        name
        for name in required
        if not isinstance(payload.get(name), str) or not payload[name].strip()
    ]
    if missing:
        raise PolicyError("needs_input", f"Missing required fields: {', '.join(missing)}")
    destination = normalize_phone(payload["destination_phone"])
    if destination not in policy.allowed_numbers:
        raise PolicyError("destination_not_allowed", "Destination is not pre-enrolled")
    if payload.get("consent_confirmed") is not True:
        raise PolicyError("consent_required", "Explicit recipient consent is required")
    language = payload.get("language", "en")
    # isinstance first: a JSON list or object is unhashable and would raise a
    # bare TypeError (an internal error) instead of a policy error.
    if not isinstance(language, str) or language not in {"en", "fr"}:
        raise PolicyError("invalid_language", "language must be en or fr")
    goal = " ".join(payload["call_goal"].split())
    if len(goal) > 500:
        raise PolicyError("invalid_goal", "call_goal must be at most 500 characters")
    timezone = payload.get("timezone", "Europe/Brussels")
    if not isinstance(timezone, str) or not timezone.strip():
        raise PolicyError("invalid_timezone", "timezone must be a non-empty string")
    idempotency_key = payload.get("idempotency_key")
    if idempotency_key is None:
        # str(None) used to yield the shared key "None", so unrelated tasks
        # sent with a null key replayed or conflicted with each other.
        idempotency_key = ""
    elif not isinstance(idempotency_key, str):
        raise PolicyError("invalid_idempotency_key", "idempotency_key must be a string")
    return PhoneTask(
        task_id=payload["task_id"].strip(),
        caller_identity=payload["caller_identity"].strip(),
        destination_phone=destination,
        call_goal=goal,
        consent_confirmed=True,
        language=language,
        timezone=timezone,
        idempotency_key=idempotency_key,
        confirmed=payload.get("confirmed") is True,
    )


def classify(text: str, context: dict[str, Any] | None = None) -> str:
    """Classify a request without making a carrier call."""
    text = text.strip()
    lowered = text.lower()
    phone_words = (
        "call",
        "phone",
        "ring",
        "telephone",
        "appelle",
        "appeler",
        "téléphone",
        "réserve",
        "reservation",
        "réservation",
    )
    if not any(word in lowered for word in phone_words):
        return "not_phone_call"
    context = context or {}
    combined = f"{text} {context.get('destination_phone', '')}"
    has_destination = bool(re.search(r"\+[1-9][0-9\s().-]{7,18}", combined))
    return "phone_call" if has_destination else "needs_input"
