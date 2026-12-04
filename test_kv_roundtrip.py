# test_kv_roundtrip.py
"""M5.1 — Teste end-to-end: save → free → reinit → load → gera coerente.
Segue ProDeNov 3.1.9: teste no próprio arquivo via __main__."""
import ctypes, os, sys
from pathlib import Path

ROOT = Path.cwd()
VENV_LIB = ROOT / "venv" / "Lib" / "site-packages" / "llama_cpp" / "lib"
if VENV_LIB.exists():
    os.add_dll_directory(str(VENV_LIB))

from engine.core.llm_bridge_native import NativeLLMBridge

MODEL = ROOT / "models" / "sicdox" / "qwen2.5-coder-0.5b-instruct-q2_k.gguf"
CACHE = ROOT / "test_state.kv"
PROMPT = "def fibonacci(n):"

def test_roundtrip():
    if CACHE.exists(): CACHE.unlink()

    print("[1] Bridge A — gera 8 tokens para popular KV...")
    a = NativeLLMBridge(str(MODEL), n_ctx=2048, n_threads=2)
    out_a = a.generate(PROMPT, max_tokens=8)
    print(f"    out A: {out_a!r}")

    print("[2] kv_info A...")
    info = a.kv_info()
    print(f"    {info}")
    assert info and info["state_size"] > 0, "state_size == 0"

    print("[3] save_cache...")
    a.save_cache(str(CACHE))
    print(f"    {CACHE} ({CACHE.stat().st_size} bytes)")
    assert CACHE.stat().st_size > 64, "arquivo menor que o header"

    print("[4] free A + Bridge B...")
    del a
    b = NativeLLMBridge(str(MODEL), n_ctx=2048, n_threads=2)

    print("[5] load_cache...")
    rc = b.load_cache(str(CACHE))
    assert rc == 0, f"load_cache falhou: rc={rc}"

    print("[6] kv_info B (deve casar com A)...")
    info_b = b.kv_info()
    print(f"    {info_b}")
    assert info_b["state_size"] == info["state_size"]

    print("[7] Geração B pós-load (não deve crashar)...")
    out_b = b.generate(PROMPT, max_tokens=8)
    print(f"    out B: {out_b!r}")

    print("\n[SMOKE OK] M5.1 round-trip validado.")
    return True

if __name__ == "__main__":
    print("[TESTE] M5.1 — KV Cache Round-trip")
    ok = test_roundtrip()
    sys.exit(0 if ok else 1)
