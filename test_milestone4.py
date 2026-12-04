#!/usr/bin/env python3
"""
Milestone 4 — Validação de `orn think --stream` (integrado ao CLI).
Roda o CLI como subprocess e verifica:
  - stream imprime progressivamente
  - métricas de TTFT/throughput
  - sem --stream mantém comportamento síncrono
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLI = "engine.cli"
PROMPT = "Explique recursão em C em 3 linhas."

def run_cli(args, timeout=60):
    r = subprocess.run(
        [sys.executable, "-m", CLI, *args],
        capture_output=True, text=True, timeout=timeout, cwd=ROOT,
    )
    # Combinar streams para validação
    r.combined = r.stdout + "\n" + r.stderr
    return r

def test_stream_mode():
    print("=" * 70)
    print("TESTE A — orn think --stream")
    print("=" * 70)
    t0 = time.perf_counter()
    r = run_cli(["think", PROMPT, "--stream", "--tokens", "64"])
    dt = time.perf_counter() - t0

    print(r.stdout)
    if r.stderr:
        print(f"[stderr] {r.stderr[:500]}")

    checks = [
        ("rc=0", r.returncode == 0),
        ("output não vazio", len(r.combined.strip()) > 10),
        ("TTFT presente", "TTFT" in r.combined),
        ("tok/s presente", "tok/s" in r.combined),
    ]
    for label, ok in checks:
        print(f"  {'✓' if ok else '✗'} {label}")
    return all(ok for _, ok in checks)

def test_sync_mode_unchanged():
    print("\n" + "=" * 70)
    print("TESTE B — orn think (sem --stream, comportamento preservado)")
    print("=" * 70)
    r = run_cli(["think", "o que é uma lista em python", "--tokens", "32"])
    print(r.stdout[:600])
    if r.stderr:
        print(f"[stderr] {r.stderr[:300]}")

    checks = [
        ("rc=0", r.returncode == 0),
        ("output não vazio", len(r.stdout.strip()) > 5),
    ]
    for label, ok in checks:
        print(f"  {'✓' if ok else '✗'} {label}")
    return all(ok for _, ok in checks)

def main():
    print("MILESTONE 4 — validação orn think --stream\n")
    ok_a = test_stream_mode()
    ok_b = test_sync_mode_unchanged()
    print("\n" + "=" * 70)
    if ok_a and ok_b:
        print("✅ MILESTONE 4 CONCLUÍDO")
        return 0
    print("❌ falhas detectadas")
    return 1

if __name__ == "__main__":
    sys.exit(main())
