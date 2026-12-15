# -*- coding: utf-8 -*-
# engine/telemetry/profiler.py
"""
ORN — Inference Profiler (Cronos)
Telemetria fina de inferência: spans por etapa + derivados.

OSL-4:  Um método, uma responsabilidade.
OSL-6:  Spans imutáveis após end() — sem modificação retroativa.
OSL-15: Fail-silent: erros de gravação nunca interrompem o fluxo principal.
OSL-18: stdlib only (json, pathlib, time).
God: Cronos — mede tudo, não atrasa nada.

Arquivo de saída: telemetry/profiler.jsonl
Schema de uma entrada:

{
  "v": 1,
  "ts": 1773410362,          -- unix timestamp de início
  "query_chars": 12,         -- chars da query pura (user turn)
  "system_hint_chars": 22,   -- chars do bloco de síntese (system turn)
  "prompt_built_chars": 181, -- chars do ChatML completo montado
  "token_hint": 43,          -- estimativa de tokens enviada ao bridge

  "spans_ms": {
    "load_check":    0.3,    -- _ensure_loaded() (≈0 se modelo já estava na RAM)
    "ctx_push":      0.1,    -- ContextWindow.push() incluindo sliding window
    "prompt_build":  0.4,    -- _build_prompt() (monta ChatML completo)
    "llm_call":   57921.0,   -- _call_engine() — decode puro no llama.cpp
    "text_parse":    0.1,    -- extração do texto e usage do dict de retorno
    "memo_lookup":   0.0,    -- _memo_get() (cache de repetição)
    "memo_store":    0.1,    -- _memo_put() após resposta
    "total":      57923.1    -- monotonic total (pode incluir gaps menores)
  },

  "derived": {
    "overhead_ms":       2.1,   -- total - llm_call
    "overhead_pct":      0.0,   -- overhead / total * 100
    "ms_per_token":   1316.4,   -- llm_call / completion_tokens
    "ttft_est_ms":     880.0,   -- estimativa TTFT = prompt_tokens * ms_per_prompt_token
    "prompt_eval_share_pct": 1.5  -- % do llm_call gasto em prompt eval (estimado)
  },

  "counters": {
    "prompt_tokens":     44,
    "completion_tokens": 44,
    "total_tokens":      88,
    "tokens_per_second": 0.76,
    "context_turns":      2,
    "active_window_used": 204,   -- janela efetiva após token_hint
    "active_window_cfg":  512,   -- janela configurada em BridgeConfig
    "memo_hit": false            -- true se respondeu do cache
  },

  "hw": {
    "n_ctx":     1024,
    "n_threads":    2,
    "n_gpu_layers": 0
  }
}
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Span — unidade de medição
# ---------------------------------------------------------------------------

@dataclass
class Span:
    """Intervalo de tempo de uma etapa do pipeline.

    Attributes:
        name:    Identificador da etapa.
        start_s: Timestamp de início (perf_counter).
        end_s:   Timestamp de fim (perf_counter). None até end().
    """
    name:    str
    start_s: float
    end_s:   float | None = None

    def end(self) -> "Span":
        """Finaliza o span. Idempotente."""
        if self.end_s is None:
            self.end_s = time.perf_counter()
        return self

    @property
    def ms(self) -> float:
        """Duração em milissegundos. 0.0 se não finalizado."""
        if self.end_s is None:
            return 0.0
        return round((self.end_s - self.start_s) * 1000.0, 3)


# ---------------------------------------------------------------------------
# InferenceProfiler
# ---------------------------------------------------------------------------

class InferenceProfiler:
    """Coleta spans de uma inferência e grava telemetria fina.

    Uso no bridge:
        prof = InferenceProfiler(output_path)
        prof.begin(query_chars, system_hint_chars, token_hint)

        with prof.span("load_check"): self._ensure_loaded()
        with prof.span("ctx_push"):   self._ctx.push("user", prompt)
        with prof.span("prompt_build"): built = self._build_prompt()
        with prof.span("llm_call"):   resp = self._call_engine(built, max_t)
        # ... etc

        prof.finish(usage, prompt_built_chars, active_window_used,
                    active_window_cfg, context_turns, hw)

    OSL-15: finish() é fail-silent — nunca lança exceção.
    OSL-3:  _spans é limpo em begin() — sem acúmulo entre chamadas.
    """

    _KNOWN_SPANS = frozenset({
        "load_check", "ctx_push", "prompt_build",
        "llm_call", "text_parse", "memo_lookup", "memo_store",
    })

    def __init__(self, output_path: Path | None = None) -> None:
        self._path     = output_path or Path("telemetry/profiler.jsonl")
        self._spans:   dict[str, Span] = {}
        self._t_begin: float = 0.0
        self._meta:    dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Ciclo de vida
    # ------------------------------------------------------------------

    def begin(
        self,
        query_chars:       int = 0,
        system_hint_chars: int = 0,
        token_hint:        int | None = None,
    ) -> None:
        """Inicia uma nova sessão de profiling. Limpa spans anteriores."""
        self._spans  = {}
        self._t_begin = time.perf_counter()
        self._meta = {
            "ts":                int(time.time()),
            "query_chars":       max(0, int(query_chars)),
            "system_hint_chars": max(0, int(system_hint_chars)),
            "token_hint":        token_hint,
        }

    def span(self, name: str) -> "_SpanCtx":
        """Context manager para medir uma etapa.

        Exemplo:
            with prof.span("llm_call"):
                resp = self._call_engine(built, max_tokens)
        """
        return _SpanCtx(self, name)

    def _record_span(self, name: str, start_s: float, end_s: float) -> None:
        self._spans[name] = Span(name, start_s, end_s)

    def finish(
        self,
        usage:               dict[str, Any],
        prompt_built_chars:  int = 0,
        active_window_used:  int = 0,
        active_window_cfg:   int = 0,
        context_turns:       int = 0,
        memo_hit:            bool = False,
        hw:                  dict[str, Any] | None = None,
    ) -> None:
        """Finaliza profiling, calcula derivados e grava no JSONL.

        OSL-15: exceções de I/O são suprimidas — nunca interrompem o fluxo.

        Args:
            usage:              Dict com prompt_tokens, completion_tokens, total_tokens.
            prompt_built_chars: Chars do ChatML completo montado por _build_prompt().
            active_window_used: Janela efetiva usada nesta chamada (após token_hint).
            active_window_cfg:  Janela configurada em BridgeConfig.active_window.
            context_turns:      Turns no ContextWindow após push.
            memo_hit:           True se a resposta veio do cache de repetição.
            hw:                 Dict com n_ctx, n_threads, n_gpu_layers.
        """
        try:
            t_total_end = time.perf_counter()
            total_ms = round((t_total_end - self._t_begin) * 1000.0, 3)

            prompt_tokens     = int(usage.get("prompt_tokens", 0) or 0)
            completion_tokens = int(usage.get("completion_tokens", 0) or 0)
            total_tokens      = int(usage.get("total_tokens", prompt_tokens + completion_tokens))

            spans_ms = {name: s.ms for name, s in self._spans.items()}
            spans_ms["total"] = total_ms

            llm_ms   = spans_ms.get("llm_call", 0.0)
            overhead = round(total_ms - llm_ms, 3)
            overhead_pct = round(overhead / total_ms * 100, 2) if total_ms > 0 else 0.0
            ms_per_token = round(llm_ms / max(1, completion_tokens), 2)

            # Estimativa TTFT: llama.cpp faz prompt eval em batch antes de gerar
            # o primeiro token. Proporção empírica: ~1 ms/prompt_token no N2808.
            # Refinável quando tivermos streaming.
            ms_per_prompt_token_est = ms_per_token * 0.015   # heurística N2808 SSE4.2
            ttft_est = round(ms_per_prompt_token_est * prompt_tokens, 1)

            # Proporção do llm_call gasto em prompt eval (estimado)
            prompt_eval_ms_est = ms_per_prompt_token_est * prompt_tokens
            prompt_eval_share  = round(
                prompt_eval_ms_est / max(1.0, llm_ms) * 100, 2
            )

            tokens_per_second = 0.0
            llm_s = llm_ms / 1000.0
            if llm_s > 0:
                tokens_per_second = round(completion_tokens / llm_s, 3)

            entry: dict[str, Any] = {
                "v":                   1,
                "ts":                  self._meta.get("ts", 0),
                "query_chars":         self._meta.get("query_chars", 0),
                "system_hint_chars":   self._meta.get("system_hint_chars", 0),
                "prompt_built_chars":  int(prompt_built_chars),
                "token_hint":          self._meta.get("token_hint"),
                "spans_ms":            spans_ms,
                "derived": {
                    "overhead_ms":            overhead,
                    "overhead_pct":           overhead_pct,
                    "ms_per_token":           ms_per_token,
                    "ttft_est_ms":            ttft_est,
                    "prompt_eval_share_pct":  prompt_eval_share,
                    "tokens_per_second":      tokens_per_second,
                },
                "counters": {
                    "prompt_tokens":      prompt_tokens,
                    "completion_tokens":  completion_tokens,
                    "total_tokens":       total_tokens,
                    "context_turns":      context_turns,
                    "active_window_used": active_window_used,
                    "active_window_cfg":  active_window_cfg,
                    "memo_hit":           memo_hit,
                },
                "hw": hw or {},
            }

            self._write(entry)

        except Exception:
            pass   # OSL-15: falha silenciosa

    # ------------------------------------------------------------------
    # I/O
    # ------------------------------------------------------------------

    def _write(self, entry: dict) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Context manager auxiliar
# ---------------------------------------------------------------------------

class _SpanCtx:
    """Context manager que registra um span no profiler pai."""
    __slots__ = ("_prof", "_name", "_start")

    def __init__(self, prof: InferenceProfiler, name: str) -> None:
        self._prof  = prof
        self._name  = name
        self._start = 0.0

    def __enter__(self) -> "_SpanCtx":
        self._start = time.perf_counter()
        return self

    def __exit__(self, *_: Any) -> None:
        self._prof._record_span(self._name, self._start, time.perf_counter())