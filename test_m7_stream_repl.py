#!/usr/bin/env python3
"""
Milestone 7 — Validação de /think no REPL
Testa o handler /think --stream simulando input via subprocess
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def test_repl_think_sync():
    """Testa /think sem --stream"""
    print("=" * 70)
    print("TESTE 1: /think síncrono via REPL")
    print("=" * 70)

    inputs = "/think o que é uma lista em python\n/exit\n"
    proc = subprocess.run(
        [sys.executable, "-m", "engine.cli", "session"],
        input=inputs,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=ROOT,
    )

    combined = proc.stdout + "\n" + proc.stderr
    print(combined[:1000])

    checks = [
        ("rc=0", proc.returncode == 0),
        ("output não vazio", len(combined.strip()) > 20),
        ("SYNC detectado", "[SYNC]" in combined),
    ]
    for label, ok in checks:
        print(f"  {'✓' if ok else '✗'} {label}")
    return all(ok for _, ok in checks)

def test_repl_think_stream():
    """Testa /think --stream via REPL"""
    print("\n" + "=" * 70)
    print("TESTE 2: /think --stream via REPL")
    print("=" * 70)

    inputs = "/think escreva um haiku sobre código --stream\n/exit\n"
    proc = subprocess.run(
        [sys.executable, "-m", "engine.cli", "session"],
        input=inputs,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=ROOT,
    )

    combined = proc.stdout + "\n" + proc.stderr
    print(combined[:1500])

    checks = [
        ("rc=0", proc.returncode == 0),
        ("output não vazio", len(combined.strip()) > 20),
        ("STREAM detectado", "[STREAM]" in combined),
        ("TTFT presente", "TTFT" in combined),
        ("tok/s presente", "tok/s" in combined),
    ]
    for label, ok in checks:
        print(f"  {'✓' if ok else '✗'} {label}")
    return all(ok for _, ok in checks)

def main():
    print("MILESTONE 7 — Validação /think no REPL\n")
    ok1 = test_repl_think_sync()
    ok2 = test_repl_think_stream()

    print("\n" + "=" * 70)
    if ok1 and ok2:
        print("✅ MILESTONE 7 CONCLUÍDO")
        return 0
    print("❌ falhas detectadas")
    return 1

if __name__ == "__main__":
    sys.exit(main())