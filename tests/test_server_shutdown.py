"""Testes de drenagem do servidor e serialização do backend."""
from __future__ import annotations

import socket
import threading
import time
from types import SimpleNamespace

import engine.server.server as server_module


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_serve_waits_for_active_handler_before_returning(monkeypatch) -> None:
    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()
    port = _free_port()

    def fake_handle(conn: socket.socket) -> None:
        started.set()
        release.wait(3)
        conn.close()

    monkeypatch.setattr(server_module, "_handle", fake_handle)
    server_module._shutdown_event.clear()

    def run_server() -> None:
        try:
            server_module._serve("127.0.0.1", port)
        finally:
            finished.set()

    worker = threading.Thread(target=run_server)
    worker.start()
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    client.settimeout(2)
    try:
        deadline = time.monotonic() + 3
        while True:
            try:
                client.connect(("127.0.0.1", port))
                break
            except ConnectionRefusedError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.02)

        client.sendall(b'{"prompt":"active"}\n')
        assert started.wait(2)
        with server_module._active_handlers_condition:
            active = list(server_module._active_handlers)
        assert len(active) == 1
        assert active[0].daemon is False

        server_module._shutdown_event.set()
        # Uma conexão tenta acordar accept(); se o loop já fechou, a espera
        # ainda comprova que o handler ativo impede o retorno de _serve().
        try:
            wake = socket.create_connection(("127.0.0.1", port), timeout=1)
            wake.close()
        except OSError:
            # O listener pode ter fechado entre o sinal de shutdown e a
            # tentativa de wake-up; no Windows isso também pode ser timeout.
            pass
        assert not finished.wait(1.25)
        release.set()
        assert finished.wait(3)
        worker.join(1)
        assert not worker.is_alive()
        with server_module._active_handlers_condition:
            assert not server_module._active_handlers
    finally:
        server_module._shutdown_event.set()
        release.set()
        try:
            wake = socket.create_connection(("127.0.0.1", port), timeout=1)
            wake.close()
        except OSError:
            pass
        client.close()
        worker.join(3)
        server_module._shutdown_event.clear()


def test_inference_stream_holds_backend_lock_until_closed(monkeypatch) -> None:
    acquired = threading.Event()
    waiter_started = threading.Event()

    def fake_stream(_prompt: str, _max_tokens: int):
        yield {"delta": "first", "done": False}

    monkeypatch.setattr(server_module, "_infer_stream_locked", fake_stream)
    stream = server_module._infer_stream("prompt", 32)
    waiter = threading.Thread(
        target=lambda: (
            waiter_started.set(),
            server_module._inference_lock.acquire(),
            acquired.set(),
            server_module._inference_lock.release(),
        )
    )
    try:
        first = next(stream)
        assert first["delta"] == "first"
        waiter.start()
        assert waiter_started.wait(1)
        assert not acquired.wait(0.1)
    finally:
        stream.close()
    assert acquired.wait(2)
    waiter.join(1)
    assert not waiter.is_alive()


def test_shutdown_waits_for_active_native_inference_and_is_idempotent(
    monkeypatch, tmp_path
) -> None:
    started = threading.Event()
    release = threading.Event()

    class _Native:
        def __init__(self) -> None:
            self.shutdown_calls = 0

        def call(self, _prompt: str, _max_tokens: int) -> dict:
            started.set()
            assert release.wait(3)
            return {"text": "result", "llm_call_ms": 12.0}

        def shutdown(self) -> None:
            self.shutdown_calls += 1

    native = _Native()
    monkeypatch.setattr(server_module, "_native", native)
    monkeypatch.setattr(server_module, "_llm", None)
    monkeypatch.setattr(
        server_module,
        "_cfg",
        SimpleNamespace(system_prompt="system", n_ctx=2048),
    )
    monkeypatch.setattr(server_module, "_sandbox", None)
    monkeypatch.setattr(server_module, "_VULCAN_ACTIVE", False)
    monkeypatch.setattr(server_module, "_flush_telemetry_snapshot", lambda: None)
    monkeypatch.setattr(server_module, "PID_FILE", tmp_path / "server.pid")
    monkeypatch.setattr(server_module, "_stats", dict(server_module._stats))
    server_module._shutdown_event.clear()
    server_module._shutdown_complete.clear()

    infer_result: list[tuple[str, float]] = []
    infer_thread = threading.Thread(
        target=lambda: infer_result.append(server_module._infer("prompt", 32))
    )
    infer_thread.start()
    assert started.wait(2)

    shutdown_started = threading.Event()
    shutdown_finished = threading.Event()

    def shutdown_server() -> None:
        shutdown_started.set()
        server_module._shutdown()
        shutdown_finished.set()

    shutdown_thread = threading.Thread(target=shutdown_server)
    shutdown_thread.start()
    assert shutdown_started.wait(1)
    assert not shutdown_finished.wait(0.1)
    assert native.shutdown_calls == 0

    release.set()
    infer_thread.join(2)
    shutdown_thread.join(2)
    assert not infer_thread.is_alive()
    assert not shutdown_thread.is_alive()
    assert infer_result and infer_result[0][0] == "result"
    assert native.shutdown_calls == 1

    server_module._shutdown()
    assert native.shutdown_calls == 1

    server_module._shutdown_event.clear()
    server_module._shutdown_complete.clear()


def test_disconnected_stream_closes_generator_and_releases_backend_lock(monkeypatch) -> None:
    closed = threading.Event()

    class _Connection:
        def __init__(self) -> None:
            self.send_calls = 0
            self.closed = False

        def settimeout(self, _timeout: float) -> None:
            pass

        def recv(self, _size: int) -> bytes:
            return b'{"prompt":"stream","stream":true}\n'

        def sendall(self, _data: bytes) -> None:
            self.send_calls += 1
            if self.send_calls == 2:
                raise OSError("client disconnected")

        def close(self) -> None:
            self.closed = True

    def fake_stream(_prompt: str, _max_tokens: int):
        try:
            yield {"delta": "chunk", "done": False}
        finally:
            closed.set()

    conn = _Connection()
    monkeypatch.setattr(server_module, "_infer_stream", fake_stream)
    monkeypatch.setattr(server_module, "_stats", dict(server_module._stats))
    server_module._handle(conn)  # type: ignore[arg-type]

    assert closed.is_set()
    assert conn.closed is True
    assert server_module._inference_lock.acquire(timeout=1)
    server_module._inference_lock.release()


def test_server_cli_stop_uses_ctrl_break_and_preserves_pid_file(
    monkeypatch, tmp_path
) -> None:
    calls: list[tuple[int, int]] = []

    class _FakeOS:
        name = "nt"

        @staticmethod
        def kill(pid: int, sig: int) -> None:
            calls.append((pid, sig))

    pid_file = tmp_path / "server.pid"
    pid_file.write_text("4321", encoding="utf-8")
    monkeypatch.setattr(server_module, "PID_FILE", pid_file)
    monkeypatch.setattr(server_module, "os", _FakeOS())
    monkeypatch.setattr(server_module.signal, "CTRL_BREAK_EVENT", 9876, raising=False)

    server_module.ServerCLI()._stop()

    assert calls == [(4321, 9876)]
    assert pid_file.exists()
