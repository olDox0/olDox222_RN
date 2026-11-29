"""Tests isolados para ownership e ciclo de vida da InferenceFacade."""

from __future__ import annotations

import threading
import time

import pytest

from engine.api.facade import InferenceFacade
from engine.core.llm_bridge import SiCDoxBridge
from engine.core.native_backend import NativeBackend
from engine.tools import server_client


class RecordingBridge:
    def __init__(self):
        self.calls = []
        self.closed = False
        self.context_clears = 0

    def ask(self, prompt, **kwargs):
        self.calls.append((prompt, kwargs))
        return "ok"

    def clear_context(self):
        self.context_clears += 1

    def shutdown(self):
        self.closed = True

    def stats(self):
        return {"model_loaded": False}


def test_direct_ask_forwards_request_hints():
    facade = InferenceFacade(prefer="direct")
    bridge = RecordingBridge()
    facade._bridge = bridge

    result = facade.ask(
        "prompt",
        max_tokens=77,
        token_hint=123,
        system_hint="instrução extra",
    )

    assert result == "ok"
    assert bridge.calls == [
        (
            "prompt",
            {
                "max_tokens": 77,
                "token_hint": 123,
                "system_hint": "instrução extra",
            },
        )
    ]


def test_status_does_not_create_bridge():
    facade = InferenceFacade(prefer="direct")

    status = facade.status()

    assert status["facade_mode"] == "direct"
    assert status["closed"] is False
    assert "bridge_stats" not in status
    assert facade._bridge is None


def test_clear_context_uses_direct_bridge():
    facade = InferenceFacade(prefer="direct")
    bridge = RecordingBridge()
    facade._bridge = bridge

    facade.clear_context()

    assert bridge.context_clears == 1


def test_direct_calls_are_serialized():
    class ConcurrentBridge(RecordingBridge):
        def __init__(self):
            super().__init__()
            self.active = 0
            self.max_active = 0
            self.guard = threading.Lock()

        def ask(self, prompt, **kwargs):
            with self.guard:
                self.active += 1
                self.max_active = max(self.max_active, self.active)
            time.sleep(0.02)
            with self.guard:
                self.active -= 1
            return prompt

    facade = InferenceFacade(prefer="direct")
    bridge = ConcurrentBridge()
    facade._bridge = bridge

    threads = [
        threading.Thread(target=facade.ask, args=(f"p{i}",))
        for i in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=2)

    assert all(not thread.is_alive() for thread in threads)
    assert bridge.max_active == 1


def test_sync_stream_fallback_holds_lock_until_generator_close():
    entered = threading.Event()
    ask_done = threading.Event()

    class FallbackBridge(RecordingBridge):
        def ask(self, prompt, **kwargs):
            entered.set()
            return "fallback"

    facade = InferenceFacade(prefer="direct")
    facade._bridge = FallbackBridge()

    stream = facade.ask_stream("stream")
    first = next(stream)
    assert first.kind == "chunk"
    assert first.delta == "fallback"
    assert entered.is_set()

    worker = threading.Thread(
        target=lambda: (facade.ask("another"), ask_done.set())
    )
    worker.start()
    assert not ask_done.wait(0.05)

    stream.close()
    assert ask_done.wait(2)
    worker.join(timeout=2)
    assert not worker.is_alive()


def test_stream_error_releases_lock():
    class BrokenStreamBridge(RecordingBridge):
        def stream_ask(self, prompt, max_tokens=None):
            yield "partial"
            raise RuntimeError("stream failed")

    facade = InferenceFacade(prefer="direct")
    facade._bridge = BrokenStreamBridge()

    stream = facade.ask_stream("stream")
    assert next(stream).kind == "chunk"
    error_event = next(stream)
    assert error_event.kind == "error"
    assert "stream failed" in error_event.error
    with pytest.raises(StopIteration):
        next(stream)

    assert facade.ask("after error") == "ok"


def test_shutdown_waits_for_active_direct_call_and_is_idempotent():
    entered = threading.Event()
    release = threading.Event()
    shutdown_done = threading.Event()

    class BlockingBridge(RecordingBridge):
        def ask(self, prompt, **kwargs):
            entered.set()
            assert release.wait(2)
            return "finished"

    facade = InferenceFacade(prefer="direct")
    bridge = BlockingBridge()
    facade._bridge = bridge

    infer_thread = threading.Thread(target=facade.ask, args=("active",))
    infer_thread.start()
    assert entered.wait(2)

    shutdown_thread = threading.Thread(
        target=lambda: (facade.shutdown(), shutdown_done.set())
    )
    shutdown_thread.start()
    deadline = time.monotonic() + 2
    while not facade._closing and time.monotonic() < deadline:
        time.sleep(0.001)
    assert facade._closing
    assert not shutdown_done.wait(0.05)
    with pytest.raises(RuntimeError, match="encerrada"):
        facade.ask("must be rejected while shutdown waits")

    release.set()
    infer_thread.join(timeout=2)
    shutdown_thread.join(timeout=2)

    assert not infer_thread.is_alive()
    assert not shutdown_thread.is_alive()
    assert shutdown_done.is_set()
    assert bridge.closed is True
    assert facade.closed is True

    facade.shutdown()
    assert bridge.closed is True
    with pytest.raises(RuntimeError, match="encerrada"):
        facade.ask("after shutdown")


def test_server_facade_shutdown_does_not_own_remote_backend(monkeypatch):
    facade = InferenceFacade(prefer="server")
    monkeypatch.setattr(facade, "_server_online", lambda: True)

    assert facade.mode == "server"
    facade.shutdown()

    assert facade.closed is True
    assert facade._bridge is None


def test_server_client_query_forwards_system_hint(monkeypatch):
    captured = {}

    def fake_raw_query(payload):
        import json

        captured.update(json.loads(payload.decode("utf-8")))
        return {"output": "ok"}

    monkeypatch.setattr(server_client, "_raw_query", fake_raw_query)

    result = server_client.query(
        "prompt",
        max_tokens=42,
        system_hint="restrição extra",
    )

    assert result == {"output": "ok"}
    assert captured == {
        "prompt": "prompt",
        "max_tokens": 42,
        "system_hint": "restrição extra",
    }


def test_bridge_shutdown_closes_python_and_native_backends_even_if_python_fails():
    calls = []

    class BrokenPythonBackend:
        def close(self):
            calls.append("python")
            raise RuntimeError("close failed")

    class Native:
        def shutdown(self):
            calls.append("native")

    bridge = SiCDoxBridge.__new__(SiCDoxBridge)
    bridge._llm = BrokenPythonBackend()
    bridge._native = Native()
    bridge._load_time = 10.0

    bridge.shutdown()
    bridge.shutdown()

    assert calls == ["python", "native"]
    assert bridge._llm is None
    assert bridge._native is None
    assert bridge._load_time is None



def test_native_stream_close_signals_callback_and_joins_worker():
    class FakeCFunction:
        argtypes = None
        restype = None

        def __init__(self):
            self.done = threading.Event()
            self.callback_result = None

        def __call__(self, prompt, max_tokens, callback, user_data):
            callback(b"A", 1, None)
            time.sleep(0.2)
            self.callback_result = callback(b"B", 1, None)
            self.done.set()
            return 0

    native_fn = FakeCFunction()

    class FakeLibrary:
        orn_infer_stream = native_fn

    backend = NativeBackend.__new__(NativeBackend)
    backend._ready = True
    backend._n_ctx = 1024
    backend._n_threads = 1
    backend._model_path = "fake-model.gguf"
    backend._lib = FakeLibrary()

    stream = backend.stream("prompt", max_tokens=32)
    assert next(stream) == "A"

    stream.close()

    assert native_fn.done.wait(1)
    # O callback retornou 1, sinal definido pela API C como interrupção.
    assert native_fn.callback_result == 1



def test_explicit_server_mode_does_not_fallback_to_direct(monkeypatch):
    facade = InferenceFacade(prefer="server")
    monkeypatch.setattr(facade, "_server_online", lambda: True)
    monkeypatch.setattr(facade, "_server_ask", lambda *args, **kwargs: None)

    def unexpected_bridge_creation():
        raise AssertionError("não deveria criar Bridge no modo server explícito")

    monkeypatch.setattr(facade, "_ensure_bridge", unexpected_bridge_creation)

    with pytest.raises(RuntimeError, match="fallback automático desativado"):
        facade.ask("prompt")


def test_auto_mode_falls_back_to_direct_after_server_failure(monkeypatch):
    facade = InferenceFacade(prefer="auto")
    bridge = RecordingBridge()
    monkeypatch.setattr(facade, "_server_online", lambda: True)
    monkeypatch.setattr(facade, "_server_ask", lambda *args, **kwargs: None)
    monkeypatch.setattr(facade, "_ensure_bridge", lambda: bridge)

    assert facade.ask("prompt") == "ok"
    assert facade.mode == "direct"
    assert bridge.calls[0][0] == "prompt"



def test_facade_stream_close_closes_child_bridge_iterator():
    child_closed = threading.Event()

    class ChildStreamBridge(RecordingBridge):
        def stream_ask(self, prompt, max_tokens=None):
            try:
                yield "first"
                yield "second"
            finally:
                child_closed.set()

    facade = InferenceFacade(prefer="direct")
    facade._bridge = ChildStreamBridge()

    stream = facade.ask_stream("prompt")
    event = next(stream)
    assert event.kind == "chunk"
    assert event.delta == "first"

    stream.close()

    assert child_closed.wait(1)
    assert facade.ask("after stream close") == "ok"
