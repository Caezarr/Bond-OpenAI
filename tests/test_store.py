"""Task store: idempotency replay/conflict and the single-active-call guard."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fakes import OTHER_ALLOWED, task_payload

from bond_mcp.models import PhoneTask, TaskState
from bond_mcp.policy import Policy, build_task
from bond_mcp.store import ActiveCall, IdempotencyConflict, TaskStore


def _connection_closed(db: sqlite3.Connection) -> bool:
    try:
        db.execute("SELECT 1")
    except sqlite3.ProgrammingError:
        return True
    return False


def _task(policy: Policy, **overrides: object) -> PhoneTask:
    values: dict[str, object] = {"confirmed": True, "idempotency_key": "same-key", **overrides}
    return build_task(task_payload(**values), policy)


def test_store_replays_exact_idempotency(store: TaskStore, policy: Policy) -> None:
    task = _task(policy)
    first = store.reserve(task)
    second = store.reserve(task)
    assert first[0] == second[0]
    assert first[2] is False
    assert second[2] is True


def test_store_rejects_idempotency_key_reuse_with_changed_task(
    store: TaskStore, policy: Policy
) -> None:
    store.reserve(_task(policy))
    changed = _task(policy, task_id="t2", destination_phone=OTHER_ALLOWED, call_goal="Cancel")
    with pytest.raises(IdempotencyConflict):
        store.reserve(changed)


def test_store_allows_one_active_call_only(store: TaskStore, policy: Policy) -> None:
    store.reserve(_task(policy))
    with pytest.raises(ActiveCall):
        store.reserve(_task(policy, idempotency_key="other-key"))


def test_store_allows_new_call_after_terminal_state(store: TaskStore, policy: Policy) -> None:
    _, result, _ = store.reserve(_task(policy))
    result.status = TaskState.COMPLETED
    store.update(result)
    _, second, replayed = store.reserve(_task(policy, idempotency_key="other-key"))
    assert replayed is False
    assert second.status is TaskState.CONFIRMED


def test_store_round_trips_task_and_result(store: TaskStore, policy: Policy) -> None:
    task = _task(policy)
    call_id, _, _ = store.reserve(task)
    assert store.get_task(call_id) == task
    stored = store.get(call_id)
    assert stored is not None and stored.status is TaskState.CONFIRMED
    assert store.get("unknown") is None
    assert store.get_task("unknown") is None


def test_public_result_hides_provider_call_id(store: TaskStore, policy: Policy) -> None:
    _, result, _ = store.reserve(_task(policy))
    result.provider_call_id = "CA-secret"
    public = result.as_dict()
    assert "provider_call_id" not in public
    assert public["recorded"] is False


def test_store_rolls_back_and_closes_on_idempotency_and_active_conflicts(
    tmp_path: Path, policy: Policy, monkeypatch: pytest.MonkeyPatch
) -> None:
    connections: list[sqlite3.Connection] = []
    connect_kwargs: list[dict[str, object]] = []
    real_connect = sqlite3.connect

    def tracking_connect(path: object, **kwargs: object) -> sqlite3.Connection:
        connect_kwargs.append(kwargs)
        db = real_connect(path, **kwargs)  # type: ignore[arg-type]
        connections.append(db)
        return db

    monkeypatch.setattr("bond_mcp.store.sqlite3.connect", tracking_connect)
    store = TaskStore(tmp_path / "tasks.sqlite3")
    task = _task(policy)
    call_id, result, _ = store.reserve(task)
    stored = store.get(call_id)
    assert stored is not None

    with pytest.raises(IdempotencyConflict):
        store.reserve(
            _task(policy, task_id="t2", destination_phone=OTHER_ALLOWED, call_goal="Cancel")
        )
    assert store.get(call_id) == stored
    assert store.get_task(call_id) == task

    with pytest.raises(ActiveCall):
        store.reserve(_task(policy, idempotency_key="other-key"))
    # Rollback released the write lock: completing the first call still admits a second.
    result.status = TaskState.COMPLETED
    store.update(result)
    _, second, replayed = store.reserve(_task(policy, idempotency_key="other-key"))
    assert replayed is False
    assert second.status is TaskState.CONFIRMED

    assert connections
    assert all(_connection_closed(db) for db in connections)
    assert all(kwargs.get("isolation_level") is None for kwargs in connect_kwargs)
    assert all(kwargs.get("timeout") == 10.0 for kwargs in connect_kwargs)
