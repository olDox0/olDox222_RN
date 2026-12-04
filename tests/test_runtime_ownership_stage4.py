"""Regressões de ownership para WebServer e TaskRunner."""
from __future__ import annotations

import threading

import pytest

from engine.tasks.factory import build_default_runner
from engine.tasks.runner import TaskRunner
from engine.tasks.store import TaskStore
from engine.web.server import WebServer


class _FakeFacade:
    def __init__(self) -> None:
        self.shutdown_calls = 0

    @property
    def mode(self) -> str:
        return "direct"

    def shutdown(self) -> None:
        self.shutdown_calls += 1

    def ask(self, prompt: str, max_tokens: int | None = None) -> str:
        return "ok"

    def clear_context(self) -> None:
        pass


class _FakeHTTPServer:
    def __init__(self, request_done: threading.Event | None = None) -> None:
        self.request_done = request_done
        self.shutdown_calls = 0
        self.close_started = threading.Event()
        self.close_finished = threading.Event()
        self.order: list[str] = []

    def shutdown(self) -> None:
        self.order.append("server_shutdown")
        self.shutdown_calls += 1

    def server_close(self) -> None:
        self.order.append("server_close_started")
        self.close_started.set()
        if self.request_done is not None:
            assert self.request_done.wait(2)
        self.order.append("server_close_finished")
        self.close_finished.set()


def test_webserver_does_not_close_injected_facade(tmp_path, monkeypatch) -> None:
    import engine.web.server as server_module

    monkeypatch.setattr(server_module, "PID_FILE", tmp_path / "web.pid")
    facade = _FakeFacade()
    server = WebServer(facade=facade, open_browser=False)

    server.stop()
    server.stop()

    assert facade.shutdown_calls == 0


def test_webserver_closes_own_facade_once(tmp_path, monkeypatch) -> None:
    import engine.web.server as server_module

    monkeypatch.setattr(server_module, "PID_FILE", tmp_path / "web.pid")
    facade = _FakeFacade()
    monkeypatch.setattr(server_module, "InferenceFacade", lambda **_kwargs: facade)
    server = WebServer(open_browser=False)

    server.stop()
    server.stop()

    assert facade.shutdown_calls == 1


def test_webserver_waits_for_handlers_before_closing_owned_facade(
    tmp_path, monkeypatch
) -> None:
    import engine.web.server as server_module

    monkeypatch.setattr(server_module, "PID_FILE", tmp_path / "web.pid")
    facade = _FakeFacade()
    monkeypatch.setattr(server_module, "InferenceFacade", lambda **_kwargs: facade)
    server = WebServer(open_browser=False)
    request_done = threading.Event()
    fake_http = _FakeHTTPServer(request_done)
    server._srv = fake_http  # type: ignore[assignment]
    server._serving = True
    server._serving_thread_id = -1

    request_thread = threading.Thread(target=lambda: request_done.wait(2))
    request_thread.start()
    stopper = threading.Thread(target=server.stop)
    stopper.start()

    assert fake_http.close_started.wait(2)
    assert facade.shutdown_calls == 0
    request_done.set()
    stopper.join(2)
    request_thread.join(2)

    assert not stopper.is_alive()
    assert fake_http.order == [
        "server_shutdown",
        "server_close_started",
        "server_close_finished",
    ]
    assert facade.shutdown_calls == 1


def test_task_runner_closes_only_owned_inference_after_active_run(tmp_path) -> None:
    facade = _FakeFacade()
    runner = TaskRunner(
        store=TaskStore(tmp_path / "tasks"),
        bridge=facade,
        validator=object(),
        owns_inference=True,
    )
    run_started = threading.Event()
    release_run = threading.Event()
    close_started = threading.Event()
    close_finished = threading.Event()

    def fake_run(_task_id: str) -> str:
        run_started.set()
        assert release_run.wait(2)
        return "done"

    runner._run_task = fake_run  # type: ignore[method-assign]
    run_thread = threading.Thread(target=lambda: runner.run("task-1"))
    run_thread.start()
    assert run_started.wait(2)

    def close_runner() -> None:
        close_started.set()
        runner.close()
        close_finished.set()

    close_thread = threading.Thread(target=close_runner)
    close_thread.start()
    assert close_started.wait(2)
    assert not close_finished.wait(0.05)
    assert facade.shutdown_calls == 0

    release_run.set()
    run_thread.join(2)
    close_thread.join(2)

    assert not run_thread.is_alive()
    assert not close_thread.is_alive()
    assert facade.shutdown_calls == 1
    with pytest.raises(RuntimeError, match="TaskRunner encerrado"):
        runner.run("task-2")


def test_factory_marks_created_facade_as_owned(monkeypatch, tmp_path) -> None:
    import engine.api.facade as facade_module

    facade = _FakeFacade()
    monkeypatch.setattr(facade_module, "InferenceFacade", lambda **_kwargs: facade)
    runner = build_default_runner(
        TaskStore(tmp_path / "tasks"),
        validator=object(),
        sandbox_step=lambda _task: (True, ""),
        code_hook=lambda code, _task: code,
    )

    assert runner.bridge is facade
    runner.close()
    runner.close()
    assert facade.shutdown_calls == 1


def test_factory_treats_injected_client_as_borrowed(tmp_path) -> None:
    facade = _FakeFacade()
    runner = build_default_runner(
        TaskStore(tmp_path / "tasks"),
        bridge=facade,
        validator=object(),
        sandbox_step=lambda _task: (True, ""),
        code_hook=lambda code, _task: code,
    )

    assert runner.bridge is facade
    runner.close()
    assert facade.shutdown_calls == 0


def test_webserver_shares_facade_with_handlers_and_enables_drain(
    tmp_path, monkeypatch
) -> None:
    import engine.web.server as server_module

    class _Socket:
        def settimeout(self, _value: float) -> None:
            pass

    created_servers = []

    class _HTTPServer:
        def __init__(self, _address, handler_class) -> None:
            self.handler_class = handler_class
            created_servers.append(self)
            self.socket = _Socket()
            self.daemon_threads = True
            self.block_on_close = False
            self.close_calls = 0

        def serve_forever(self) -> None:
            pass

        def server_close(self) -> None:
            self.close_calls += 1

        def shutdown(self) -> None:
            raise AssertionError("serve_forever já terminou")

    monkeypatch.setattr(server_module, "PID_FILE", tmp_path / "web.pid")
    monkeypatch.setattr(server_module.logging, "basicConfig", lambda **_kwargs: None)
    monkeypatch.setattr(server_module, "ThreadingHTTPServer", _HTTPServer)
    facade = _FakeFacade()
    monkeypatch.setattr(server_module, "InferenceFacade", lambda **_kwargs: facade)
    server = WebServer(open_browser=False)

    server.start()

    http = created_servers[0]
    handler = http.handler_class
    assert handler.func is server_module.ORNHandler
    assert handler.keywords["facade"] is facade
    assert handler.keywords["cache"] is server.cache
    assert http.daemon_threads is False
    assert http.block_on_close is True
    assert http.close_calls == 1
    assert facade.shutdown_calls == 1
    assert server._stopped is True
