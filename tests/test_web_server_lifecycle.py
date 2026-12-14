import threading

from engine.web import server as web_server


class _FakeFacade:
    def __init__(self, calls):
        self.calls = calls
        self.mode = "direct"

    def shutdown(self):
        self.calls.append("facade.shutdown")


class _FakeHTTPServer:
    def __init__(self, calls, close_entered=None, close_release=None, shutdown_error=None):
        self.calls = calls
        self.close_entered = close_entered
        self.close_release = close_release
        self.shutdown_error = shutdown_error

    def shutdown(self):
        self.calls.append("http.shutdown")
        if self.shutdown_error:
            raise self.shutdown_error

    def server_close(self):
        self.calls.append("http.server_close")
        if self.close_entered:
            self.close_entered.set()
        if self.close_release:
            assert self.close_release.wait(2), "server_close release timeout"


def _make_web_server(monkeypatch, tmp_path, *, srv=None, serving_thread_id=None):
    calls = srv.calls if srv is not None else []
    instance = web_server.WebServer.__new__(web_server.WebServer)
    instance._state = web_server.WebServer.RUNNING if srv else web_server.WebServer.NEW
    instance._state_lock = threading.RLock()
    instance._stop_lock = threading.Lock()
    instance._srv = srv
    instance._serving_thread_id = serving_thread_id
    instance._serve_thread = None
    instance._serve_ready = threading.Event()
    instance.facade = _FakeFacade(calls)
    instance._previous_sigterm = None
    instance._sigterm_installed = False
    monkeypatch.setattr(web_server, "PID_FILE", tmp_path / "web_server.pid")
    return instance, calls


def test_stop_is_idempotent_and_orders_http_before_facade(monkeypatch, tmp_path):
    calls = []
    srv = _FakeHTTPServer(calls)
    instance, calls = _make_web_server(
        monkeypatch, tmp_path, srv=srv, serving_thread_id=-1
    )

    instance.stop()
    instance.stop()

    assert calls == [
        "http.shutdown",
        "http.server_close",
        "facade.shutdown",
    ]
    assert instance.state == web_server.WebServer.STOPPED
    assert instance._srv is None


def test_stop_does_not_shutdown_from_serve_forever_thread(monkeypatch, tmp_path):
    calls = []
    srv = _FakeHTTPServer(calls)
    instance, calls = _make_web_server(
        monkeypatch,
        tmp_path,
        srv=srv,
        serving_thread_id=threading.get_ident(),
    )

    instance.stop()

    assert calls == ["http.server_close", "facade.shutdown"]
    assert instance.state == web_server.WebServer.STOPPED


def test_facade_shutdown_waits_until_active_handlers_are_drained(monkeypatch, tmp_path):
    entered = threading.Event()
    release = threading.Event()
    calls = []
    srv = _FakeHTTPServer(calls, close_entered=entered, close_release=release)
    instance, calls = _make_web_server(
        monkeypatch, tmp_path, srv=srv, serving_thread_id=-1
    )

    worker = threading.Thread(target=instance.stop)
    worker.start()
    assert entered.wait(1), "server_close was not reached"
    assert "facade.shutdown" not in calls

    release.set()
    worker.join(2)

    assert not worker.is_alive()
    assert calls.index("http.server_close") < calls.index("facade.shutdown")


def test_cleanup_continues_if_http_shutdown_raises(monkeypatch, tmp_path):
    calls = []
    srv = _FakeHTTPServer(calls, shutdown_error=RuntimeError("shutdown failed"))
    instance, calls = _make_web_server(
        monkeypatch, tmp_path, srv=srv, serving_thread_id=-1
    )

    instance.stop()

    assert calls == [
        "http.shutdown",
        "http.server_close",
        "facade.shutdown",
    ]
    assert instance.state == web_server.WebServer.STOPPED


def test_stop_before_start_closes_facade_once(monkeypatch, tmp_path):
    instance, calls = _make_web_server(monkeypatch, tmp_path)

    instance.stop()
    instance.stop()

    assert calls == ["facade.shutdown"]
    assert instance.state == web_server.WebServer.STOPPED


def test_stop_waits_for_http_loop_before_shutdown(monkeypatch, tmp_path):
    entered = threading.Event()
    release = threading.Event()
    facade_calls = []
    original_serve_forever = web_server._ManagedThreadingHTTPServer.serve_forever

    def delayed_serve_forever(srv, *args, **kwargs):
        entered.set()
        assert release.wait(2), "startup gate was not released"
        return original_serve_forever(srv, *args, **kwargs)

    monkeypatch.setattr(
        web_server._ManagedThreadingHTTPServer,
        "serve_forever",
        delayed_serve_forever,
    )
    monkeypatch.setattr(web_server, "PID_FILE", tmp_path / "web_server.pid")
    monkeypatch.setattr(web_server.logging, "basicConfig", lambda **kwargs: None)

    class Facade(_FakeFacade):
        def __init__(self):
            super().__init__(facade_calls)

    monkeypatch.setattr(web_server, "InferenceFacade", lambda **kwargs: Facade())

    instance = web_server.WebServer(port=0, open_browser=False)
    starter = threading.Thread(target=instance.start)
    starter.start()

    assert entered.wait(1), "serve_forever thread did not start"
    assert instance.state == web_server.WebServer.STARTING

    stopped = threading.Event()

    def stop_server():
        instance.stop()
        stopped.set()

    stopper = threading.Thread(target=stop_server)
    stopper.start()
    stopper.join(0.05)
    assert stopper.is_alive(), "stop must wait for the HTTP loop readiness barrier"

    release.set()
    stopper.join(3)
    starter.join(3)

    assert not stopper.is_alive()
    assert not starter.is_alive()
    assert stopped.is_set()
    assert instance.state == web_server.WebServer.STOPPED
    assert facade_calls == ["facade.shutdown"]
    assert not (tmp_path / "web_server.pid").exists()
