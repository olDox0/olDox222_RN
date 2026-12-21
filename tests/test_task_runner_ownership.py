"""Regressões de ownership e lifecycle do TaskRunner."""

from __future__ import annotations

import threading

import pytest

from engine.tasks.cli import _run_and_close
from engine.tasks.factory import build_default_runner
from engine.tasks.runner import TaskRunner
from engine.tasks.store import TaskStore


class FakeBridge:
    def __init__(self):
        self.shutdown_calls = 0
        self.shutdown_entered = threading.Event()
        self.release_shutdown = threading.Event()

    def ask(self, prompt, max_tokens=None):
        return "ok"

    def shutdown(self):
        self.shutdown_calls += 1
        self.shutdown_entered.set()
        self.release_shutdown.set()


class FakeValidator:
    def validar_output(self, text):
        return True, ""


def make_runner(store, bridge, *, owns_bridge=False):
    return TaskRunner(
        store,
        bridge,
        FakeValidator(),
        code_hook=lambda code, task: code,
        sandbox_step=lambda task: (True, ""),
        owns_bridge=owns_bridge,
    )


def test_runner_does_not_close_borrowed_bridge(tmp_path):
    bridge = FakeBridge()
    runner = make_runner(TaskStore(root=tmp_path), bridge)

    runner.close()
    runner.close()

    assert bridge.shutdown_calls == 0
    assert runner._closed is True


def test_runner_closes_owned_bridge_once(tmp_path):
    bridge = FakeBridge()
    runner = make_runner(TaskStore(root=tmp_path), bridge, owns_bridge=True)

    runner.close()
    runner.close()

    assert bridge.shutdown_calls == 1
    assert runner._closed is True


def test_runner_concurrent_close_is_idempotent(tmp_path):
    entered = threading.Event()
    release = threading.Event()
    calls = []

    class SlowBridge(FakeBridge):
        def shutdown(self):
            calls.append("shutdown")
            entered.set()
            assert release.wait(2)

    bridge = SlowBridge()
    runner = make_runner(TaskStore(root=tmp_path), bridge, owns_bridge=True)

    first = threading.Thread(target=runner.close)
    second = threading.Thread(target=runner.close)
    first.start()
    assert entered.wait(2)
    second.start()
    release.set()
    first.join(timeout=2)
    second.join(timeout=2)

    assert not first.is_alive()
    assert not second.is_alive()
    assert calls == ["shutdown"]


def test_runner_marks_closed_when_bridge_shutdown_raises(tmp_path):
    class BrokenBridge(FakeBridge):
        def shutdown(self):
            self.shutdown_calls += 1
            raise RuntimeError("cleanup failed")

    bridge = BrokenBridge()
    runner = make_runner(TaskStore(root=tmp_path), bridge, owns_bridge=True)

    with pytest.raises(RuntimeError, match="cleanup failed"):
        runner.close()
    runner.close()

    assert bridge.shutdown_calls == 1
    assert runner._closed is True


def test_factory_owns_only_bridge_it_creates(tmp_path, monkeypatch):
    import engine.api.facade as facade_module

    created = []

    class OwnedBridge(FakeBridge):
        def __init__(self, *, prefer):
            super().__init__()
            assert prefer == "auto"
            created.append(self)

    monkeypatch.setattr(facade_module, "InferenceFacade", OwnedBridge)
    store = TaskStore(root=tmp_path)
    runner = build_default_runner(
        store,
        validator=FakeValidator(),
        sandbox_step=lambda task: (True, ""),
        code_hook=lambda code, task: code,
    )

    assert runner._owns_bridge is True
    assert runner.bridge is created[0]
    runner.close()
    assert created[0].shutdown_calls == 1


def test_factory_borrows_injected_bridge_and_hook_uses_same_instance(
    tmp_path, monkeypatch
):
    import engine.tasks.factory as factory_module

    bridge = FakeBridge()
    captured = {}

    def fake_make_code_hook(*, bridge, validator):
        captured["bridge"] = bridge
        return lambda code, task: code

    monkeypatch.setattr(factory_module, "make_code_hook", fake_make_code_hook)
    runner = build_default_runner(
        TaskStore(root=tmp_path),
        bridge=bridge,
        validator=FakeValidator(),
        sandbox_step=lambda task: (True, ""),
    )

    assert runner._owns_bridge is False
    assert captured["bridge"] is bridge
    runner.close()
    assert bridge.shutdown_calls == 0


def test_cli_runner_helper_closes_after_success():
    class Runner:
        closed = 0

        def run(self, task_id):
            return task_id

        def close(self):
            self.closed += 1

    runner = Runner()
    assert _run_and_close(runner, "task-1") == "task-1"
    assert runner.closed == 1


def test_cli_runner_helper_preserves_execution_exception():
    class Runner:
        closed = 0

        def run(self, task_id):
            raise ValueError("execution failed")

        def close(self):
            self.closed += 1
            raise RuntimeError("cleanup failed")

    runner = Runner()
    with pytest.raises(ValueError, match="execution failed"):
        _run_and_close(runner, "task-1")
    assert runner.closed == 1


def test_factory_closes_owned_bridge_if_setup_fails(tmp_path, monkeypatch):
    import engine.api.facade as facade_module
    import engine.tasks.factory as factory_module

    created = []

    class OwnedBridge(FakeBridge):
        def __init__(self, *, prefer):
            super().__init__()
            assert prefer == "auto"
            created.append(self)

    def fail_code_hook(*, bridge, validator):
        raise RuntimeError("hook construction failed")

    monkeypatch.setattr(facade_module, "InferenceFacade", OwnedBridge)
    monkeypatch.setattr(factory_module, "make_code_hook", fail_code_hook)

    with pytest.raises(RuntimeError, match="hook construction failed"):
        build_default_runner(
            TaskStore(root=tmp_path),
            validator=FakeValidator(),
            sandbox_step=lambda task: (True, ""),
        )

    assert len(created) == 1
    assert created[0].shutdown_calls == 1
