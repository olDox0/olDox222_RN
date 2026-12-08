# test_milestone6_consolidated.py
"""
Milestone 6 + 7 — Validação Consolidada
1. Compilação da DLL
2. Hot-reload (M6)
3. Streaming no REPL (M7)
4. Streaming no CLI (M4)
"""
import subprocess
import sys
from pathlib import Path

def check_dll_compilation():
    """Verifica se orn.dll foi compilada corretamente."""
    dll_path = Path("native/orn.dll")
    if not dll_path.exists():
        print("❌ orn.dll não encontrada")
        return False
    
    # Verificar exports
    result = subprocess.run(
        ["objdump", "-p", str(dll_path)],
        capture_output=True, text=True
    )
    
    exports = [
        "orn_init", "orn_free", "orn_infer", "orn_infer_stream",
        "orn_reload_model",  # M6
        "orn_save_kv", "orn_load_kv"  # M5
    ]
    
    missing = [e for e in exports if e not in result.stdout]
    if missing:
        print(f"❌ Exports faltando: {missing}")
        return False
    
    print("✅ DLL compilada com todos os exports")
    return True

def test_hot_reload():
    """Testa M6: hot-reload via REPL."""
    # ... implementação ...
    pass

def test_streaming_cli():
    """Testa M4: streaming via orn think --stream."""
    # ... implementação ...
    pass

def main():
    print("=" * 70)
    print("VALIDAÇÃO CONSOLIDADA — Milestones 4, 6, 7")
    print("=" * 70)
    
    checks = [
        ("Compilação da DLL", check_dll_compilation),
        ("Hot-reload (M6)", test_hot_reload),
        ("Streaming CLI (M4)", test_streaming_cli),
    ]
    
    results = []
    for name, test_fn in checks:
        print(f"\n[{name}]")
        try:
            ok = test_fn()
            results.append((name, ok))
        except Exception as e:
            print(f"  ❌ Exceção: {e}")
            results.append((name, False))
    
    print("\n" + "=" * 70)
    for name, ok in results:
        print(f"  {'✅' if ok else '❌'} {name}")
    
    return 0 if all(ok for _, ok in results) else 1

if __name__ == "__main__":
    sys.exit(main())
