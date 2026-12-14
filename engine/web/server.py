# -*- coding: utf-8 -*-
"""WebServer — orquestra HTTP + InferenceFacade (auto/embedded/proxy)."""
from __future__ import annotations

import functools
import os
import sys
import logging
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


class _ManagedThreadingHTTPServer(ThreadingHTTPServer):
    """HTTP server que sinaliza quando serve_forever entrou efetivamente no loop."""

    def __init__(self, *args, **kwargs):
        self.serve_ready = threading.Event()
        super().__init__(*args, **kwargs)

    def service_actions(self) -> None:
        # Este hook só é chamado de dentro do loop serve_forever.
        self.serve_ready.set()
        super().service_actions()


class WebServer:
    """Orquestra HTTP + InferenceFacade e coordena seu ciclo de vida."""

    NEW = "NEW"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"

    def __init__(
        self, *, prefer: str = "auto",
        port: int = WEB_PORT, open_browser: bool = True,
    ) -> None:
        self.port = int(port)
        self.prefer = prefer
        self.open_browser = open_browser
        self.facade = InferenceFacade(prefer=prefer)
        self.cache = StreamCache()
        self._srv: _ManagedThreadingHTTPServer | None = None
        self._state = self.NEW
        self._state_lock = threading.RLock()
        self._stop_lock = threading.Lock()
        self._serving_thread_id: int | None = None
        self._serve_thread: threading.Thread | None = None
        self._serve_ready = threading.Event()
        self._serve_error: BaseException | None = None
        self._previous_sigterm = None
        self._sigterm_installed = False

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}"

    @property
    def state(self) -> str:
        with self._state_lock:
            return self._state

    def start(self) -> None:
        logging.basicConfig(
            level=logging.DEBUG,
            format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
            handlers=[
                logging.FileHandler('web_server.log', mode='a', encoding='utf-8'),
                logging.StreamHandler(sys.stdout)
            ]
        )
        logger = logging.getLogger("orn.web.server")
        logger.info("--- Iniciando Servidor Web ---")

        with self._state_lock:
            if self._state != self.NEW:
                raise RuntimeError(f"WebServer não pode iniciar no estado {self._state}")
            handler_cls = functools.partial(
                ORNHandler, facade=self.facade, cache=self.cache,
            )
            self._srv = _ManagedThreadingHTTPServer((HOST, self.port), handler_cls)
            self._srv.daemon_threads = False
            self._srv.block_on_close = True
            self._srv.socket.settimeout(1.0)
            self._serve_ready = self._srv.serve_ready
            self._state = self.STARTING
            self._serve_thread = threading.Thread(
                target=self._serve_loop,
                name="orn-web-http",
                daemon=False,
            )
            # Inicie enquanto o lock ainda impede stop() de observar um thread
            # criado, mas ainda não iniciado.
            try:
                self._serve_thread.start()
            except BaseException:
                self._serve_ready.set()
                raise

        try:
            # A prontidão só é sinalizada por service_actions(), dentro de
            # serve_forever; não existe mais janela para shutdown antes do loop.
            self._serve_ready.wait()
            if self._serve_error is not None:
                raise RuntimeError("Loop HTTP falhou durante a inicialização") from self._serve_error

            with self._state_lock:
                should_publish = self._state == self.STARTING
                if should_publish:
                    self._state = self.RUNNING

            if should_publish:
                self._install_sigterm_handler()
                PID_FILE.write_text(str(os.getpid()))
                print(f"[WEB] Interface ORN em: {self.url}", flush=True)
                print(f"[WEB] Modo: {self.facade.mode}  PID={os.getpid()}", flush=True)

                if self.open_browser:
                    threading.Timer(0.8, lambda: webbrowser.open(self.url)).start()

            self._serve_thread.join()
            if self._serve_error is not None:
                raise RuntimeError("Loop HTTP terminou com erro") from self._serve_error
        except KeyboardInterrupt:
            print("\n[WEB] Encerrando...", flush=True)
        finally:
            self._restore_sigterm_handler()
            self.stop()

    def _serve_loop(self) -> None:
        srv = self._srv
        if srv is None:
            self._serve_ready.set()
            return
        self._serving_thread_id = threading.get_ident()
        try:
            srv.serve_forever()
        except BaseException as exc:
            self._serve_error = exc
            logging.getLogger("orn.web.server").exception(
                "Falha no loop HTTP"
            )
        finally:
            # Também libera stop() se o loop falhar antes do primeiro ciclo.
            self._serve_ready.set()

    def stop(self) -> None:
        """Interrompe HTTP, drena handlers e fecha a fachada exatamente uma vez."""
        with self._stop_lock:
            with self._state_lock:
                if self._state == self.STOPPED:
                    return
                if self._state == self.STOPPING:
                    return
                self._state = self.STOPPING
                srv = self._srv
                serving_thread_id = self._serving_thread_id
                serve_thread = self._serve_thread
                serve_ready = self._serve_ready

            try:
                if srv is not None:
                    # Se start() ainda está iniciando o loop, aguarde o sinal
                    # emitido dentro de service_actions ou o encerramento por erro.
                    if (
                        serve_thread is not None
                        and serve_thread.is_alive()
                        and not serve_ready.is_set()
                    ):
                        serve_ready.wait()

                    # O thread define seu ID ao iniciar; atualize após a barreira.
                    with self._state_lock:
                        serving_thread_id = self._serving_thread_id

                    shutdown_succeeded = False
                    should_shutdown = (
                        serving_thread_id is not None
                        and threading.get_ident() != serving_thread_id
                        and (
                            serve_thread is None
                            or serve_thread.is_alive()
                        )
                    )
                    if should_shutdown:
                        try:
                            srv.shutdown()
                            shutdown_succeeded = True
                        except Exception:
                            logging.getLogger("orn.web.server").exception(
                                "Falha ao solicitar shutdown do loop HTTP"
                            )

                    try:
                        # Com daemon_threads=False e block_on_close=True,
                        # aguarda os handlers ativos terminarem.
                        srv.server_close()
                    except Exception:
                        logging.getLogger("orn.web.server").exception(
                            "Falha ao fechar o servidor HTTP"
                        )

                    if (
                        serve_thread is not None
                        and serve_thread.is_alive()
                        and threading.get_ident() != serving_thread_id
                    ):
                        # Em caso de falha no shutdown, server_close já fechou
                        # o socket; não permita join indefinido do loop.
                        serve_thread.join(
                            timeout=None if shutdown_succeeded else 2.0
                        )
                        if serve_thread.is_alive():
                            logging.getLogger("orn.web.server").error(
                                "Loop HTTP ainda ativo após fechamento do socket"
                            )
            finally:
                self._srv = None
                try:
                    self.facade.shutdown()
                except Exception:
                    logging.getLogger("orn.web.server").exception(
                        "Falha ao encerrar InferenceFacade"
                    )
                finally:
                    try:
                        PID_FILE.unlink(missing_ok=True)
                    except OSError:
                        logging.getLogger("orn.web.server").exception(
                            "Falha ao remover PID file"
                        )
                    with self._state_lock:
                        self._state = self.STOPPED

    def _install_sigterm_handler(self) -> None:
        """Converte SIGTERM em encerramento gracioso sem bloquear o signal handler."""
        if threading.current_thread() is not threading.main_thread():
            return
        try:
            import signal

            self._previous_sigterm = signal.getsignal(signal.SIGTERM)

            def _handle_sigterm(_signum, _frame):
                threading.Thread(
                    target=self.stop,
                    name="orn-web-stop",
                    daemon=True,
                ).start()

            signal.signal(signal.SIGTERM, _handle_sigterm)
            self._sigterm_installed = True
        except (ValueError, OSError):
            self._sigterm_installed = False

    def _restore_sigterm_handler(self) -> None:
        if not self._sigterm_installed:
            return
        try:
            import signal
            signal.signal(signal.SIGTERM, self._previous_sigterm)
        except (ValueError, OSError):
            pass
        finally:
            self._sigterm_installed = False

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
    handler = ORNHandler(*args, **kwargs)
    handler.facade = facade
    handler.cache = cache
    return handler
