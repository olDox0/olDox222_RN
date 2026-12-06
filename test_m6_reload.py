#!/usr/bin/env python3
"""Milestone 6 — Validação de Model Hot-Reload"""
import subprocess
import sys
from pathlib import Path

def run_repl(inputs: str, timeout=60):
    """Executa REPL com inputs e captura output."""
    r = subprocess.run(
        [sys.executable, "-m", "engine.cli", "session"],
        input=inputs,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return r.stdout + "\n" + r.stderr

def test_reload():
    print("=" * 70)
    print("TESTE: Hot-Reload via /model")
    print("=" * 70)
    
    # 1. Listar modelos disponíveis
    print("\n[1] Listando modelos disponíveis...")
    out1 = run_repl("/model list\n/exit\n")
    print(out1[:800])
    
    # 2. Trocar de modelo
    print("\n[2] Trocando modelo (exemplo: smolm-135m)...")
    out2 = run_repl("/model smolm-135m\n/exit\n")
    print(out2[:500])
    
    # 3. Validar
    checks = [
        ("Model list funciona", "MODEL LIST" in out1 or "modelos" in out1.lower()),
        ("Model switch funciona", "Modelo ativo" in out2 or "Hot-reload" in out2),
    ]
    
    print("\n[3] Validação:")
    all_ok = True
    for name, ok in checks:
        print(f"  {'✓' if ok else '✗'} {name}")
        if not ok:
            all_ok = False
    
    return all_ok

def test_cli_model_flag():
    print("\n" + "=" * 70)
    print("TESTE: --model no CLI")
    print("=" * 70)
    
    r = subprocess.run(
        [sys.executable, "-m", "engine.cli", "think", 
         "conte até 3", "--tokens", "10", "--model", "smolm-135m"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    
    combined = r.stdout + "\n" + r.stderr
    print(combined[:600])
    
    checks = [
        ("rc=0", r.returncode == 0),
        ("Mensagem de modelo", "Usando modelo" in combined or "smolm" in combined.lower()),
        ("Output gerado", len(r.stdout.strip()) > 0),
    ]
    
    print("\nValidação:")
    all_ok = True
    for name, ok in checks:
        print(f"  {'✓' if ok else '✗'} {name}")
        if not ok:
            all_ok = False
    
    return all_ok

if __name__ == "__main__":
    print("MILESTONE 6 — Model Hot-Reload\n")
    ok1 = test_reload()
    ok2 = test_cli_model_flag()
    
    print("\n" + "=" * 70)
    if ok1 and ok2:
        print("✅ MILESTONE 6 CONCLUÍDO")
        sys.exit(0)
    print("❌ Falhas detectadas")
    sys.exit(1)
