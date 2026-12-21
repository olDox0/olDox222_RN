# -*- coding: utf-8 -*-
# engine\api\facade.py
"""InferenceFacade — interface única e proprietária da sessão direta.

Modos:
  "server" : cliente TCP para orn-server (porta 8371); não possui o servidor.
  "direct" : Bridge em processo; a facade possui a Bridge que cria.
  "auto"   : tenta server e usa direct como fallback.

A facade serializa toda operação sobre sua sessão direta. O lock permanece
adquirido durante streaming, inclusive no fallback síncrono, e shutdown espera
a operação ativa terminar antes de liberar o backend.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Iterator, Literal

from engine.api.events import StreamEvent

logger = logging.getLogger("orn.api")

Prefer = Literal["auto", "server", "direct"]
Mode = Literal["server", "direct", "offline"]


class InferenceFacade:
    """Fronteira pública de inferência e dona da Bridge criada internamente."""

    def __init__(self, prefer: Prefer = "auto") -> None:
        if prefer not in ("auto", "server", "direct"):
            raise ValueError(f"prefer inválido: {prefer!r}")

        self._prefer: Prefer = prefer
        self._mode: Mode = "offline"
        self._bridge: Any = None
        self._probed = False
        self._closed = False
        self._closing = False

        # _infer_lock protege Bridge, contexto, inferência, streaming e shutdown.
        # _state_lock protege somente o estado lógico da facade.
        self._infer_lock = threading.Lock()
        self._state_lock = threading.RLock()

    # ── API pública ──────────────────────────────────────────────────

    @property
    def mode(self) -> Mode:
        return self._resolve()

    @property
    def closed(self) -> bool:
        with self._state_lock:
            return self._closed

    def ask(
        self,
        prompt: str,
        max_tokens: int = 128,
        token_hint: int | None = None,
        system_hint: str | None = None,
    ) -> str:
        """Executa uma inferência síncrona.

        token_hint é usado pelo backend direto para dimensionar a janela ativa.
        O servidor atual é stateless por requisição, portanto esse ajuste local
        não se aplica ao transporte server. system_hint é enviado nos dois
        transportes.
        """
        if not prompt:
            raise ValueError("prompt vazio")

        self._assert_open()
        mode = self._resolve()

        if mode == "server":
            # O shutdown também aguarda requisições server já iniciadas.
            with self._infer_lock:
                self._assert_open()
                out = self._server_ask(
                    prompt,
                    max_tokens,
                    system_hint=system_hint,
                )
            if out is not None:
                return out
            if self._prefer != "auto":
                raise RuntimeError(
                    "servidor selecionado não respondeu; fallback automático desativado"
                )
            logger.warning(
                "[FACADE] Servidor indisponível; fallback para direct (prefer=auto)."
            )
            mode = self._fallback_direct()

        if mode == "direct":
            return self._direct_ask(
                prompt,
                max_tokens,
                token_hint=token_hint,
                system_hint=system_hint,
            )

        raise RuntimeError("inferência indisponível (offline)")

    def ask_stream(
        self,
        prompt: str,
        max_tokens: int = 128,
    ) -> Iterator[StreamEvent]:
        if not prompt:
            raise ValueError("prompt vazio")

        self._assert_open()
        mode = self._resolve()

        if mode == "server":
            # O lock acompanha o iterador até término ou close().
            with self._infer_lock:
                self._assert_open()
                yield from self._server_stream(prompt, max_tokens)
            return

        if mode == "direct":
            yield from self._direct_stream(prompt, max_tokens)
            return

        yield StreamEvent(kind="error", error="inferência offline")

    def clear_context(self) -> None:
        """Limpa o contexto da sessão direta sem descarregar o modelo.

        orn-server atualmente processa cada requisição como uma sessão
        independente; nesse modo não existe histórico conversacional local
        para limpar.
        """
        self._assert_open()
        mode = self._resolve()

        if mode == "server":
            return
        if mode != "direct":
            raise RuntimeError("não há sessão direta disponível para limpar")

        with self._infer_lock:
            self._assert_open()
            bridge = self._ensure_bridge()
            clear = getattr(bridge, "clear_context", None)
            if not callable(clear):
                raise NotImplementedError(
                    "o backend direto não oferece clear_context()"
                )
            clear()

    def status(self) -> dict[str, Any]:
        """Retorna estado sem criar ou carregar o backend como efeito colateral."""
        mode = self._resolve()
        with self._state_lock:
            closed = self._closed
            closing = self._closing

        info: dict[str, Any] = {
            "facade_mode": mode,
            "prefer": self._prefer,
            "closed": closed,
            "closing": closing,
        }

        if mode == "server":
            try:
                from engine.tools.server_client import status as server_status

                result = server_status()
                if result:
                    info.update(
                        {
                            "server_status": result.get("status", "?"),
                            "server_requests": result.get("requests", 0),
                            "server_uptime_s": result.get("uptime_s", 0),
                            "server_port": result.get("port"),
                            "ai_perf": result.get("ai_perf", {}),
                        }
                    )
            except Exception as exc:
                info["server_error"] = str(exc)
            return info

        # Consultar stats só se a Bridge já foi criada. Não chama _ensure_bridge.
        with self._infer_lock:
            with self._state_lock:
                bridge = self._bridge
            if bridge is not None:
                try:
                    info["bridge_stats"] = bridge.stats()
                except Exception as exc:
                    info["bridge_error"] = str(exc)

        return info

    def shutdown(self) -> None:
        """Fecha a sessão própria e bloqueia novas operações imediatamente."""
        # Marca o fechamento antes de esperar pelo lock: novas chamadas não
        # podem entrar na fila e prolongar indefinidamente o shutdown.
        with self._state_lock:
            if self._closed:
                return
            self._closing = True

        with self._infer_lock:
            with self._state_lock:
                if self._closed:
                    return

                self._closed = True
                self._closing = False
                self._probed = True
                self._mode = "offline"
                bridge = self._bridge
                self._bridge = None

            # Em modo server não existe Bridge local; não envia stop remoto.
            if bridge is not None:
                try:
                    bridge.shutdown()
                except Exception:
                    logger.exception("[FACADE] Falha ao encerrar a Bridge própria")

    # ── Estado e seleção de transporte ───────────────────────────────

    def _assert_open(self) -> None:
        with self._state_lock:
            if self._closed or self._closing:
                raise RuntimeError("InferenceFacade encerrada ou em encerramento")

    def _resolve(self) -> Mode:
        with self._state_lock:
            if self._closed or self._closing:
                return "offline"
            if self._probed:
                return self._mode
            if self._prefer == "direct":
                self._mode = "direct"
                self._probed = True
                return self._mode
            prefer = self._prefer

        online = self._server_online()

        with self._state_lock:
            if self._closed or self._closing:
                return "offline"
            if not self._probed:
                if prefer == "server":
                    self._mode = "server" if online else "offline"
                else:
                    self._mode = "server" if online else "direct"
                self._probed = True
            return self._mode

    def _server_online(self) -> bool:
        try:
            from engine.tools.server_client import is_server_online

            return bool(is_server_online())
        except Exception:
            return False

    def _fallback_direct(self) -> Mode:
        with self._state_lock:
            if self._closed or self._closing:
                raise RuntimeError("InferenceFacade encerrada ou em encerramento")
            self._mode = "direct"
            self._probed = True
            return self._mode

    # ── Transporte server ────────────────────────────────────────────

    def _server_ask(
        self,
        prompt: str,
        max_tokens: int,
        *,
        system_hint: str | None = None,
    ) -> str | None:
        try:
            from engine.tools.server_client import query

            response = query(
                prompt,
                max_tokens=max_tokens,
                system_hint=system_hint,
            )
            if response is None:
                logger.warning("[FACADE] Server não retornou resposta.")
                return None
            if response.get("error"):
                logger.warning(
                    "[FACADE] Server retornou erro: %s", response.get("error")
                )
                return None
            return str(response.get("output", ""))
        except Exception as exc:
            logger.warning("[FACADE] Requisição server falhou: %s", exc)
            return None

    def _server_stream(
        self,
        prompt: str,
        max_tokens: int,
    ) -> Iterator[StreamEvent]:
        try:
            from engine.web.web_proxy import stream_infer_events
            from engine.tools.server_client import HOST, PORT
        except ImportError:
            yield StreamEvent(kind="error", error="stream proxy indisponível")
            return

        try:
            for raw in stream_infer_events(
                prompt,
                max_tokens,
                host=HOST,
                infer_port=PORT,
            ):
                event = StreamEvent.from_raw(raw)
                if event is not None:
                    yield event
        except Exception as exc:
            yield StreamEvent(kind="error", error=str(exc))

    # ── Transporte direct ─────────────────────────────────────────────

    def _direct_ask(
        self,
        prompt: str,
        max_tokens: int,
        *,
        token_hint: int | None = None,
        system_hint: str | None = None,
    ) -> str:
        with self._infer_lock:
            self._assert_open()
            bridge = self._ensure_bridge()
            return bridge.ask(
                prompt,
                max_tokens=max_tokens,
                token_hint=token_hint,
                system_hint=system_hint,
            )

    def _direct_stream(
        self,
        prompt: str,
        max_tokens: int,
    ) -> Iterator[StreamEvent]:
        logger.info(
            "[FACADE] Iniciando stream direct | prompt_len=%s | max_tokens=%s",
            len(prompt),
            max_tokens,
        )

        # O contexto 'with' fica ativo enquanto o consumidor itera o gerador.
        # close(), erro ou término normal sempre libera o mesmo lock da sessão.
        with self._infer_lock:
            self._assert_open()
            bridge = self._ensure_bridge()
            stream_fn = getattr(bridge, "stream_ask", None)

            if not callable(stream_fn):
                logger.warning(
                    "[FACADE] Bridge sem stream_ask; usando fallback síncrono."
                )
                try:
                    output = bridge.ask(prompt, max_tokens=max_tokens)
                except Exception as exc:
                    yield StreamEvent(kind="error", error=str(exc))
                    return

                yield StreamEvent(kind="chunk", delta=output, chunk_idx=0)
                yield StreamEvent(kind="done", output=output, elapsed_s=0.0)
                return

            started_at = time.monotonic()
            index = 0
            chunks: list[str] = []
            stream_iter = iter(stream_fn(prompt, max_tokens=max_tokens))

            try:
                try:
                    for piece in stream_iter:
                        if not piece:
                            continue
                        chunks.append(piece)
                        yield StreamEvent(
                            kind="chunk",
                            delta=piece,
                            chunk_idx=index,
                        )
                        index += 1
                except Exception as exc:
                    logger.exception("[FACADE] Erro durante streaming direct")
                    yield StreamEvent(kind="error", error=str(exc))
                    return
            finally:
                # Não dependa da finalização implícita do iterador filho:
                # fechar a facade deve fechar o gerador da Bridge agora.
                close_stream = getattr(stream_iter, "close", None)
                if callable(close_stream):
                    close_stream()

            elapsed = round(time.monotonic() - started_at, 2)
            output = "".join(chunks)
            logger.info(
                "[FACADE] Stream finalizado | chunks=%s | elapsed_s=%s",
                index,
                elapsed,
            )
            yield StreamEvent(
                kind="done",
                output=output,
                elapsed_s=elapsed,
            )

    def _ensure_bridge(self):
        """Cria a Bridge uma única vez; chamar somente sob _infer_lock."""
        if self._bridge is None:
            from engine.core.llm_bridge import SiCDoxBridge

            self._bridge = SiCDoxBridge()
        return self._bridge
