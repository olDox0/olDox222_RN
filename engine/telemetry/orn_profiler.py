# -*- coding: utf-8 -*-
# engine/telemetry/orn_profiler.py
"""
🐺 ORN SOVEREIGN HARDWARE & SPAN PROFILER (Protocolo Typhon / 5W1H)
Projetado para hardware embarcado e CPU-bound.
Zero overhead, telemetria de Kernel (RAM RSS, I/O e Ciclos de CPU).
"""
from __future__ import annotations

import os
import sys
import time
import json
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Optional, Dict, List

# Coleta de métricas de SO de baixo nível (Windows Win32 / Linux /proc)
def _get_process_metrics() -> dict:
    rss_mb = 0.0
    read_bytes = 0
    write_bytes = 0
    
    # 1. Tentativa via psutil se instalado
    try:
        import psutil
        p = psutil.Process(os.getpid())
        mem = p.memory_info()
        rss_mb = mem.rss / (1024 * 1024)
        io = p.io_counters()
        read_bytes = io.read_bytes
        write_bytes = io.write_bytes
        return {"rss_mb": round(rss_mb, 2), "read_bytes": read_bytes, "write_bytes": write_bytes}
    except Exception:
        pass

    # 2. Fallback Win32 nativo via ctypes (Zero dependências)
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ('cb', wintypes.DWORD),
                    ('PageFaultCount', wintypes.DWORD),
                    ('PeakWorkingSetSize', ctypes.c_size_t),
                    ('WorkingSetSize', ctypes.c_size_t),
                    ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                    ('PagefileUsage', ctypes.c_size_t),
                    ('PeakPagefileUsage', ctypes.c_size_t),
                ]
            counters = PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                rss_mb = counters.WorkingSetSize / (1024 * 1024)
        except Exception:
            pass

    return {"rss_mb": round(rss_mb, 2), "read_bytes": read_bytes, "write_bytes": write_bytes}


@dataclass
class SpanEvent:
    name: str
    phase: str
    why: str
    start_ms: float
    duration_ms: float
    start_rss_mb: float
    end_rss_mb: float
    ram_delta_mb: float
    tokens: int = 0


class SpanContext:
    def __init__(self, profiler: "OrnProfiler", name: str, phase: str, why: str, tokens: int = 0):
        self.profiler = profiler
        self.name = name
        self.phase = phase
        self.why = why
        self.tokens = tokens
        self.t0 = 0.0
        self.start_metrics = {}

    def __enter__(self):
        self.t0 = time.perf_counter()
        self.start_metrics = _get_process_metrics()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration_ms = (time.perf_counter() - self.t0) * 1000.0
        end_metrics = _get_process_metrics()
        ram_delta = round(end_metrics["rss_mb"] - self.start_metrics["rss_mb"], 2)
        
        event = SpanEvent(
            name=self.name,
            phase=self.phase,
            why=self.why,
            start_ms=round((self.t0 - self.profiler.t_init) * 1000.0, 2),
            duration_ms=round(duration_ms, 2),
            start_rss_mb=self.start_metrics["rss_mb"],
            end_rss_mb=end_metrics["rss_mb"],
            ram_delta_mb=ram_delta,
            tokens=self.tokens,
        )
        self.profiler.record_span(event)


class OrnProfiler:
    def __init__(self, target_name: str = "orn_task"):
        self.target_name = target_name
        self.t_init = time.perf_counter()
        self.initial_metrics = _get_process_metrics()
        self.events: List[SpanEvent] = []
        self.aggregated: Dict[str, dict] = {}

    def span(self, name: str, phase: str = "compute", why: str = "", tokens: int = 0) -> SpanContext:
        return SpanContext(self, name, phase, why, tokens)

    def record_span(self, event: SpanEvent):
        self.events.append(event)
        if event.name not in self.aggregated:
            self.aggregated[event.name] = {
                "phase": event.phase,
                "why": event.why,
                "calls": 0,
                "total_ms": 0.0,
                "max_ms": 0.0,
                "total_tokens": 0,
                "peak_ram_delta_mb": 0.0,
            }
        agg = self.aggregated[event.name]
        agg["calls"] += 1
        agg["total_ms"] += event.duration_ms
        agg["max_ms"] = max(agg["max_ms"], event.duration_ms)
        agg["total_tokens"] += event.tokens
        agg["peak_ram_delta_mb"] = max(agg["peak_ram_delta_mb"], event.ram_delta_mb)

    def print_typhon_report(self):
        total_time_ms = (time.perf_counter() - self.t_init) * 1000.0
        final_metrics = _get_process_metrics()
        
        print("\n" + "═" * 78)
        print(f"🐺 ORN TYPHON FORENSIC PROFILER — RELATÓRIO DE SILÍCIO (5W1H)")
        print(f"   Alvo: {self.target_name} │ Duração Total: {total_time_ms/1000.0:.2f}s")
        print(f"   RAM Inicial: {self.initial_metrics['rss_mb']} MB ➔ Final: {final_metrics['rss_mb']} MB (Pico)")
        print("═" * 78)

        print(f"{'ONDE / OPERAÇÃO':<22} │ {'HITS':>5} │ {'MÉD (ms)':>9} │ {'TOTAL (ms)':>10} │ {'% T':>5} │ {'RAM Δ':>7} │ {'POR QUÊ (MOTIVO)'}")
        print("─" * 78)

        sorted_items = sorted(self.aggregated.items(), key=lambda x: x[1]["total_ms"], reverse=True)
        for name, data in sorted_items:
            avg_ms = data["total_ms"] / data["calls"] if data["calls"] else 0.0
            pct = (data["total_ms"] / total_time_ms * 100.0) if total_time_ms > 0 else 0.0
            ram_str = f"{data['peak_ram_delta_mb']:+.1f}MB"
            print(
                f"{name:<22} │ {data['calls']:>5} │ {avg_ms:>8.1f}ms │ "
                f"{data['total_ms']:>9.1f}ms │ {pct:>4.1f}% │ {ram_str:>7} │ {data['why'][:20]}"
            )

        print("─" * 78)
        print(f"💡 DIAGNÓSTICO PARA EMBARCADOS:")
        if sorted_items:
            top_op = sorted_items[0]
            top_pct = (top_op[1]["total_ms"] / total_time_ms * 100.0)
            print(f"   • Maior consumidor: '{top_op[0]}' ({top_pct:.1f}% do tempo total de CPU).")
            print(f"   • O que otimizar: Otimizações nesta fase dão o maior retorno para Celeron/Atom.")
        print("═" * 78 + "\n")

    def save_json(self, path: str = "telemetry/orn_typhon_run.json"):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "target": self.target_name,
            "total_ms": round((time.perf_counter() - self.t_init) * 1000.0, 2),
            "ram_initial_mb": self.initial_metrics["rss_mb"],
            "ram_final_mb": _get_process_metrics()["rss_mb"],
            "aggregated": self.aggregated,
            "timeline_events": [asdict(e) for e in self.events],
        }
        p.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[TYPHON] Dossiê completo salvo em: {p.resolve()}")
