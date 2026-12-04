# -*- coding: utf-8 -*-
# engine\api\facade.py
"""InferenceFacade — interface única de inferência, transport-agnostic.

Modos:
  "server" : TCP para orn-server (porta 8371) — processo separado
  "direct" : bridge em processo (sem TCP) — "servidor acoplado"
  "auto"   : tenta server, cai para direct se offline (default)

Nenhuma dependência de HTTP, Click, ou UI.
"""
from __future__ import annotations

import os
import sys
import logging
import threading
from pathlib import Path
import time
from typing import Any, Iterator, Literal

from engine.api.config import InferenceConfig
from engine.api.events import StreamEvent

logger = logging.getLogger("orn.api")

Prefer = Literal["auto", "server", "direct"]
Mode   = Literal["server", "direct", "offline"]


class InferenceFacade:
    """Fronteira pública de inferência e dona da Bridge criada internamente."""

    def __init__(
        self,
        prefer: Prefer = "auto",
        direct_config: InferenceConfig | None = None,
    ) -> None:
        if prefer not in ("auto", "server", "direct"):
            raise ValueError(f"prefer inválido: {prefer!r}")
        if direct_config is not None and not isinstance(direct_config, InferenceConfig):
            raise TypeError("direct_config deve ser InferenceConfig")
        if prefer == "server" and direct_config is not None:
            raise ValueError(
                "direct_config não pode ser usado com prefer='server'; "
                "a configuração remota pertence ao processo orn-server"
            )

        self._prefer: Prefer = prefer
        self._direct_config = direct_config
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
        max_tokens: int | None = None,
        token_hint: int | None = None,
        system_hint: str | None = None,
    ) -> str:
        if not prompt:
            raise ValueError("prompt vazio")

        self._assert_open()
        mode = self._resolve()

        if mode == "server":
            server_tokens = 128 if max_tokens is None else max_tokens
            out = self._server_ask(
                prompt,
                server_tokens,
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
                self._direct_max_tokens(max_tokens),
                token_hint=token_hint,
                system_hint=system_hint,
            )

        raise RuntimeError("inferência indisponível (offline)")

    def ask_stream(
        self,
        prompt: str,
        max_tokens: int | None = None,
    ) -> Iterator[StreamEvent]:
        if not prompt:
            raise ValueError("prompt vazio")

        self._assert_open()
        mode = self._resolve()
        if mode == "server":
            yield from self._server_stream(
                prompt,
                128 if max_tokens is None else max_tokens,
            )
            return
        if mode == "direct":
            yield from self._direct_stream(
                prompt,
                self._direct_max_tokens(max_tokens),
            )
            return
        yield StreamEvent(kind="error", error="inferência offline")

    def clear_context(self) -> None:
        """Limpa contexto direto sem descarregar o modelo.

        orn-server processa cada requisição como uma sessão independente.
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
            info["configuration_owner"] = "server"
            try:
                from engine.tools.server_client import status as server_status
                result = server_status()
                if result:
                    info.update({
                        "server_status": result.get("status", "?"),
                        "server_requests": result.get("requests", 0),
                        "server_uptime_s": result.get("uptime_s", 0),
                        "server_port": result.get("port"),
                        "ai_perf": result.get("ai_perf", {}),
                    })
            except Exception as exc:
                info["server_error"] = str(exc)
            return info

        if mode == "direct":
            with self._infer_lock:
                info.update(self._direct_status())
        return info

    def shutdown(self) -> None:
        """Fecha a Bridge própria; nunca encerra o processo orn-server."""
        with self._state_lock:
            if self._closed or self._closing:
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

            if bridge is not None:
                try:
                    bridge.shutdown()
                except Exception:
                    logger.exception("[FACADE] Falha ao encerrar a Bridge própria")

    def _assert_open(self) -> None:
        with self._state_lock:
            if self._closed or self._closing:
                raise RuntimeError("InferenceFacade encerrada ou em encerramento")

    # ── Configuração e diagnóstico ───────────────────────────────────

    def _direct_max_tokens(self, requested: int | None) -> int:
        if requested is not None:
            return requested
        if self._direct_config is not None:
            configured = self._direct_config.default_max_tokens
            if configured is not None:
                return configured
        return 128

    def _direct_status(self) -> dict:
        from dataclasses import fields
        from engine.api._config_resolver import (
            describe_model,
            resolve_bridge_config_with_sources,
        )

        configured = self._direct_config
        requested = {}
        if configured is not None:
            requested = {
                field.name: (
                    str(getattr(configured, field.name))
                    if field.name == "model_path"
                    and getattr(configured, field.name) is not None
                    else getattr(configured, field.name)
                )
                for field in fields(configured)
                if getattr(configured, field.name) is not None
            }

        try:
            resolved, sources, model_alias = resolve_bridge_config_with_sources(
                configured
            )
        except ValueError as exc:
            # A validação estrita continua valendo para ask()/criação da Bridge,
            # mas status deve conseguir explicar um caminho/alias explícito inválido.
            if configured is None or (
                configured.model_path is None
                and configured.model_alias is None
            ):
                raise

            model_path = (
                Path(configured.model_path).expanduser()
                if configured.model_path is not None
                else None
            )
            file_status = "unresolved-alias"
            size_bytes = None
            if model_path is not None:
                try:
                    stat = model_path.stat()
                    if model_path.is_file():
                        file_status = "present"
                        size_bytes = stat.st_size
                    else:
                        file_status = "not-a-file"
                except OSError:
                    file_status = "missing"

            source = (
                "direct_config.model_path"
                if model_path is not None
                else "direct_config.model_alias"
            )
            return {
                "configuration_owner": "client",
                "configuration_valid": False,
                "configuration_error": str(exc),
                "model_loaded": False,
                "inference_config": {
                    "model_path": str(model_path) if model_path is not None else None,
                    "model_alias": configured.model_alias,
                },
                "requested_inference_config": requested,
                "config_sources": {
                    "model_path": source,
                    "model_alias": (
                        source if configured.model_alias is not None else "not-selected"
                    ),
                },
                "model_metadata": {
                    "alias": configured.model_alias,
                    "path": str(model_path) if model_path is not None else None,
                    "path_is_absolute": (
                        model_path.is_absolute() if model_path is not None else None
                    ),
                    "relative_path_base": (
                        "process-working-directory"
                        if model_path is not None and not model_path.is_absolute()
                        else None
                    ),
                    "file_status": file_status,
                    "size_bytes": size_bytes,
                    "size_mb": (
                        round(size_bytes / (1024 * 1024), 2)
                        if size_bytes is not None else None
                    ),
                    "checksum": {
                        "sha256": None,
                        "state": "not-recorded",
                    },
                },
            }

        effective = {
            "model_path": str(resolved.model_path),
            "model_alias": model_alias,
            "memory_profile": resolved.memory_profile,
            "n_ctx": resolved.n_ctx,
            "active_window": resolved.active_window,
            "n_batch": resolved.n_batch,
            "n_threads": resolved.n_threads,
            "n_threads_batch": resolved.n_threads_batch,
            "n_gpu_layers": resolved.n_gpu_layers,
            "ttl_seconds": resolved.ttl_seconds,
            "default_max_tokens": self._direct_max_tokens(None),
            "temperature": resolved.temperature,
            "top_p": resolved.top_p,
            "top_k": resolved.top_k,
            "repeat_penalty": resolved.repeat_penalty,
            "min_p": resolved.min_p,
        }

        model_metadata = describe_model(resolved, model_alias)
        model_loaded = False
        if self._bridge is not None:
            try:
                model_loaded = bool(
                    self._bridge.stats().get("model_loaded", False)
                )
            except Exception:
                model_loaded = False

        return {
            "configuration_owner": "client",
            "configuration_valid": model_metadata["file_status"] == "present",
            "model_loaded": model_loaded,
            "inference_config": effective,
            "requested_inference_config": requested,
            "config_sources": sources,
            "model_metadata": model_metadata,
        }

    # ── Estado e seleção de transporte ───────────────────────────────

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
            if response is None or response.get("error"):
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
            if self._direct_config is None:
                self._bridge = SiCDoxBridge()
            else:
                from engine.api._config_resolver import resolve_bridge_config
                resolved = resolve_bridge_config(self._direct_config)
                self._bridge = SiCDoxBridge(resolved)
        return self._bridge
