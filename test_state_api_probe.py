# test_state_api_probe.py — v3
import ctypes, hashlib, os, sys
from pathlib import Path

ROOT = Path.cwd()
VENV_LIB = ROOT / "venv" / "Lib" / "site-packages" / "llama_cpp" / "lib"

# CRÍTICO: registrar diretório de DLLs do venv antes de carregar qualquer coisa
if VENV_LIB.exists():
    os.add_dll_directory(str(VENV_LIB))
    print(f"[PATH] add_dll_directory: {VENV_LIB}")

# Ordem importa: llama.dll primeiro (é o real), libllama.dll é legado
CANDIDATES = [
    VENV_LIB / "llama.dll",                       # ← runtime atual do orn.dll
    ROOT / "native" / "libllama.dll",             # ← legado
    ROOT / "native" / "numpyless" / "libllama.dll",
    ROOT / "llama.cpp" / "build" / "bin" / "libllama.dll",
    ROOT / "libllama.dll",
]

SYMBOLS = [
    "llama_state_get_size", "llama_state_get_data", "llama_state_set_data",
    "llama_state_seq_get_size", "llama_state_seq_get_data", "llama_state_seq_set_data",
    "llama_model_hash", "llama_model_desc",
    "llama_kv_cache_seq_rm", "llama_kv_cache_clear",
]

def sha256_short(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]

for dll in CANDIDATES:
    print("=" * 72)
    if not dll.exists():
        print(f"  [SKIP] não existe: {dll}")
        continue
    print(f"  DLL:   {dll}")
    print(f"  size:  {dll.stat().st_size / (1024*1024):.2f} MB")
    print(f"  sha256: {sha256_short(dll)}...")
    try:
        lib = ctypes.CDLL(str(dll))
    except OSError as e:
        print(f"  [FAIL] {e}")
        continue
    print("  API:")
    for name in SYMBOLS:
        try:
            getattr(lib, name)
            print(f"    OK      {name}")
        except AttributeError:
            print(f"    MISSING {name}")
print("=" * 72)
