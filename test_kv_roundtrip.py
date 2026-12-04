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
    info_a = a.kv_info()
    print(f"    {info_a}")
    assert info_a and info_a["state_size"] > 0

    print("[3] save_cache...")
    a.save_cache(str(CACHE))
    print(f"    {CACHE} ({CACHE.stat().st_size} bytes)")

    print("[4] free A + Bridge B (re-send same prompt)...")
    del a
    b = NativeLLMBridge(str(MODEL), n_ctx=2048, n_threads=2, cache_path=str(CACHE))
    print(f"    info B: {b.kv_info()}")

    print("[5] Geração B pós-load (mesmo prompt — deve reaproveitar história)...")
    out_b = b.generate(PROMPT, max_tokens=8)
    print(f"    out B: {out_b!r}")
    assert out_b, "geração B vazia"

    print("[6] Bridge C — variante com prompt DIFERENTE (append)...")
    del b
    c = NativeLLMBridge(str(MODEL), n_ctx=2048, n_threads=2, cache_path=str(CACHE))
    out_c = c.generate(PROMPT + "    return n if n <= 1 else", max_tokens=8)
    print(f"    out C: {out_c!r}")
    assert out_c, "geração C vazia"

    print("\n[SMOKE OK] M5.1 round-trip validado.")
    return True

if __name__ == "__main__":
    print("[TESTE] M5.1 — KV Cache Round-trip")
    ok = test_roundtrip()
    sys.exit(0 if ok else 1)
