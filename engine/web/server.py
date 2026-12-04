# -*- coding: utf-8 -*-
"""WebServer — orquestra HTTP + InferenceFacade (auto/embedded/proxy)."""
from __future__ import annotations

import functools
import logging
import os
import signal
import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

from engine.api import InferenceFacade
from engine.web.handler import ORNHandler
from engine.web.stream_cache import StreamCache

HOST = "127.0.0.1"
WEB_PORT = 8372
PID_FILE = Path("web_server.pid")


class WebServer:
    def __init__(
        self, *, prefer: str = "auto",
        port: int = WEB_PORT, open_browser: bool = True,
        facade: InferenceFacade | None = None,
    ) -> None:
        self.port = int(port)
        self.prefer = prefer
        self.open_browser = open_browser
        self.facade = facade if facade is not None else InferenceFacade(prefer=prefer)
        self._owns_facade = facade is None
        self.cache = StreamCache()
        self._srv: ThreadingHTTPServer | None = None
        self._browser_timer: threading.Timer | None = None
        self._serving = False
        self._serving_thread_id: int | None = None
        self._stop_lock = threading.Lock()
        self._stopped = False

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}"

    @staticmethod
    def _handle_sigterm(signum: int, _frame: object) -> None:
        """Converte SIGTERM em saída controlada para executar o finally de start()."""
        raise SystemExit(128 + signum)

    def start(self) -> None:
        if self._stopped:
            raise RuntimeError("WebServer já foi encerrado")

        try:
            # Configura o log para mandar pro arquivo E pro terminal.
            logging.basicConfig(
                level=logging.DEBUG,
                format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
                handlers=[
                    logging.FileHandler('web_server.log', mode='a', encoding='utf-8'),
                    logging.StreamHandler(sys.stdout),
                ],
            )
            logger = logging.getLogger("orn.web.server")
            logger.info("--- Iniciando Servidor Web ---")

            handler_cls = functools.partial(
                ORNHandler, facade=self.facade, cache=self.cache,
            )
            self._srv = ThreadingHTTPServer((HOST, self.port), handler_cls)
            # ThreadingHTTPServer usa handlers daemon por padrão. Desativamos
            # isso para que server_close() aguarde requisições em andamento.
            self._srv.daemon_threads = False
            self._srv.block_on_close = True
            self._srv.socket.settimeout(1.0)
            PID_FILE.write_text(str(os.getpid()))
            print(f"[WEB] Interface ORN em: {self.url}", flush=True)
            print(f"[WEB] Modo: {self.facade.mode}  PID={os.getpid()}", flush=True)

            if self.open_browser:
                self._browser_timer = threading.Timer(
                    0.8, lambda: webbrowser.open(self.url)
                )
                self._browser_timer.daemon = True
                self._browser_timer.start()

            self._serving_thread_id = threading.get_ident()
            self._serving = True
            previous_sigterm = None
            previous_sigbreak = None
            if threading.current_thread() is threading.main_thread():
                previous_sigterm = signal.getsignal(signal.SIGTERM)
                signal.signal(signal.SIGTERM, self._handle_sigterm)
                if hasattr(signal, "SIGBREAK"):
                    previous_sigbreak = signal.getsignal(signal.SIGBREAK)
                    signal.signal(signal.SIGBREAK, self._handle_sigterm)
            try:
                self._srv.serve_forever()
            except KeyboardInterrupt:
                print("\n[WEB] Encerrando...", flush=True)
            finally:
                self._serving = False
                self._serving_thread_id = None
                if previous_sigterm is not None:
                    signal.signal(signal.SIGTERM, previous_sigterm)
                if previous_sigbreak is not None:
                    signal.signal(signal.SIGBREAK, previous_sigbreak)
        finally:
            self.stop()

    def stop(self) -> None:
        """Para de aceitar requests, drena handlers e fecha somente a facade própria."""
        with self._stop_lock:
            if self._stopped:
                return

            server = self._srv
            if server is not None:
                # shutdown() deve ser chamado por uma thread diferente daquela
                # que executa serve_forever(). No finally de start(), o loop já
                # terminou e a chamada não é necessária.
                if (
                    self._serving
                    and threading.get_ident() != self._serving_thread_id
                ):
                    server.shutdown()
                try:
                    # Com daemon_threads=False e block_on_close=True, aguarda
                    # handlers ativos antes de liberar a facade compartilhada.
                    server.server_close()
                finally:
                    self._srv = None

            if self._browser_timer is not None:
                self._browser_timer.cancel()
                self._browser_timer = None

            self.cache.clear()
            if self._owns_facade:
                self.facade.shutdown()
            PID_FILE.unlink(missing_ok=True)
            self._stopped = True

    def _start_bg(self, args: list[str]) -> None:
        import subprocess
        import sys
        child_args = [a for a in args if a != "--bg"]
        log_file = open("web_server.log", "w", encoding="utf-8")
        subprocess.Popen(
            [sys.executable, "-m", "engine.web"] + child_args,
            stdout=log_file,
            stderr=log_file,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        log_file.close()
        print("[WEB] Iniciado em background. Log: web_server.log")


def _bind(*args, facade: InferenceFacade, cache: StreamCache, **kwargs):
    """Injeta dependências no handler sem herdar (evita global)."""
    handler = ORNHandler(*args, facade=facade, cache=cache, **kwargs)
    return handler
