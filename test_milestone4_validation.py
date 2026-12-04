#!/usr/bin/env python3
"""
Milestone 4 Validation Test
Valida que o streaming via `orn think --stream` está funcionando corretamente.
"""
import subprocess
import sys
import time
import re

def test_streaming_via_cli():
    """Testa o comando `orn think --stream` e valida métricas."""
    print("=" * 70)
    print("MILESTONE 4 VALIDATION - Streaming via CLI")
    print("=" * 70)
    
    prompt = "Explique recursão em C em 3 linhas."
    max_tokens = 64
    
    cmd = [
        "python", "-m", "engine.cli", "think",
        prompt, "--stream", "--tokens", str(max_tokens)
    ]
    
    print(f"\n[1] Executando comando:")
    print(f"    {' '.join(cmd)}")
    print(f"\n[2] Output do streaming:")
    print("-" * 70)
    
    t_start = time.perf_counter()
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1
    )
    
    output_lines = []
    first_token_time = None
    
    for line in process.stdout:
        print(line, end='', flush=True)
        output_lines.append(line)
        
        # Detectar TTFT
        if first_token_time is None and "TTFT" in line:
            match = re.search(r'TTFT:\s*([\d.]+)s', line)
            if match:
                first_token_time = float(match.group(1))
    
    process.wait()
    t_total = time.perf_counter() - t_start
    
    print("-" * 70)
    
    # Validar critérios de sucesso
    print(f"\n[3] Validação:")
    
    full_output = ''.join(output_lines)
    
    checks = [
        ("Processo terminou com sucesso", process.returncode == 0),
        ("Output não está vazio", len(full_output.strip()) > 0),
        ("TTFT detectado no output", first_token_time is not None),
        ("TTFT < 500ms", first_token_time is not None and first_token_time < 0.5),
        ("Streaming ativo (tokens progressivos)", "stream:" in full_output or "history=" in full_output),
        ("Tempo total razoável (< 10s)", t_total < 10),
    ]
    
    all_passed = True
    for check_name, result in checks:
        status = "✓" if result else "✗"
        print(f"    {status} {check_name}")
        if not result:
            all_passed = False
    
    print(f"\n[4] Métricas:")
    if first_token_time:
        print(f"    • First Token (TTFT): {first_token_time:.3f}s")
    print(f"    • Tempo total: {t_total:.3f}s")
    print(f"    • Linhas de output: {len(output_lines)}")
    
    print("\n" + "=" * 70)
    if all_passed:
        print("✅ MILESTONE 4 VALIDADO COM SUCESSO")
        print("=" * 70)
        return 0
    else:
        print("❌ VALIDAÇÃO FALHOU")
        print("=" * 70)
        return 1

if __name__ == "__main__":
    sys.exit(test_streaming_via_cli())
