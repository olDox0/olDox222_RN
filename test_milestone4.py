# test_milestone4.py
"""
Teste end-to-end do Milestone 4
Valida integração do streaming ao CLI
"""
import subprocess
import sys
from pathlib import Path

def test_sync_mode():
    """Teste modo síncrono (não-streaming)"""
    print("=" * 70)
    print("TESTE 1: Modo Síncrono")
    print("=" * 70)
    
    result = subprocess.run(
        [sys.executable, "-m", "engine.cli", "think", "Explique recursão em 3 linhas"],
        capture_output=True,
        text=True,
        timeout=30
    )
    
    print("STDOUT:")
    print(result.stdout)
    
    if result.returncode != 0:
        print(f"STDERR: {result.stderr}")
        return False
    
    return True

def test_stream_mode():
    """Teste modo streaming"""
    print("\n" + "=" * 70)
    print("TESTE 2: Modo Streaming")
    print("=" * 70)
    
    result = subprocess.run(
        [sys.executable, "-m", "engine.cli", "think", "Escreva um poema sobre código", "--stream"],
        capture_output=True,
        text=True,
        timeout=30
    )
    
    print("STDOUT:")
    print(result.stdout)
    
    if result.returncode != 0:
        print(f"STDERR: {result.stderr}")
        return False
    
    # Verificar se há output progressivo (indicador de streaming)
    if "[STREAM]" in result.stdout:
        print("✓ Streaming habilitado")
        return True
    else:
        print("✗ Streaming não detectado")
        return False

def main():
    print("MILESTONE 4 - Testes End-to-End\n")
    
    tests = [
        ("Modo Síncrono", test_sync_mode),
        ("Modo Streaming", test_stream_mode),
    ]
    
    results = []
    for name, test_fn in tests:
        try:
            ok = test_fn()
            results.append((name, ok))
        except Exception as e:
            print(f"✗ Exceção: {e}")
            results.append((name, False))
    
    print("\n" + "=" * 70)
    print("RESULTADOS")
    print("=" * 70)
    
    for name, ok in results:
        status = "✓ PASSOU" if ok else "✗ FALHOU"
        print(f"{status}: {name}")
    
    passed = sum(1 for _, ok in results if ok)
    total = len(results)
    
    print(f"\n{passed}/{total} testes passaram")
    
    if passed == total:
        print("\n🎉 Milestone 4 concluído com sucesso!")
        return 0
    else:
        print("\n❌ Alguns testes falharam")
        return 1

if __name__ == "__main__":
    sys.exit(main())
