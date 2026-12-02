import ctypes
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NATIVE = ROOT / "native"
ORN_DLL = NATIVE / "orn.dll"
MODEL = ROOT / "models" / "sicdox" / "qwen2.5-coder-0.5b-instruct-q2_k.gguf"

if not ORN_DLL.exists():
    print(f"❌ orn.dll não encontrado: {ORN_DLL}")
    sys.exit(1)
if not MODEL.exists():
    print(f"❌ Modelo não encontrado: {MODEL}")
    sys.exit(1)

for d in [
    ROOT / "venv" / "Lib" / "site-packages" / "llama_cpp" / "lib",
    Path(r"C:\winlibs\mingw64\bin"),
    NATIVE,
]:
    if d.is_dir():
        os.add_dll_directory(str(d))

print("=" * 70)
print("ORN NATIVE STREAMING — Qwen2.5-Coder-0.5B")
print("=" * 70)
print(f"  Python : {sys.version.split()[0]} ({8 * ctypes.sizeof(ctypes.c_void_p)}-bit)")
print(f"  DLL    : {ORN_DLL.name}")
print(f"  Modelo : {MODEL.name}")
print()

lib = ctypes.CDLL(str(ORN_DLL))

TOKEN_CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)

lib.orn_init.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
lib.orn_init.restype = ctypes.c_int
lib.orn_infer_stream.argtypes = [ctypes.c_char_p, ctypes.c_int, TOKEN_CB, ctypes.c_void_p]
lib.orn_infer_stream.restype = ctypes.c_int
lib.orn_free.argtypes = []
lib.orn_free.restype = None

print("[1] Inicializando modelo...")
t0 = time.perf_counter()
rc = lib.orn_init(str(MODEL).encode('utf-8'), 2048, 2)
init_t = time.perf_counter() - t0
if rc != 0:
    print(f"  ❌ orn_init falhou: {rc}")
    sys.exit(1)
print(f"  ✓ orn_init = 0 ({init_t:.3f}s)\n")

state = {"n_tokens": 0, "first_t": None, "start_t": None, "chars": 0, "stop_at": None}

def make_callback(label, stop_at=None):
    state["n_tokens"] = 0
    state["first_t"] = None
    state["chars"] = 0
    state["stop_at"] = stop_at

    def cb(piece_ptr, n_bytes, _user):
        if state["first_t"] is None:
            state["first_t"] = time.perf_counter()
            ttft = state["first_t"] - state["start_t"]
            print(f"[{label} TTFT: {ttft:.3f}s]", end=" ", flush=True)
        try:
            piece = piece_ptr[:n_bytes].decode('utf-8', errors='replace') if n_bytes > 0 else ""
        except Exception:
            piece = ""
        print(piece, end="", flush=True)
        state["n_tokens"] += 1
        state["chars"] += len(piece)
        if stop_at and state["n_tokens"] >= stop_at:
            print(f"\n[{label} interrupção em {stop_at} tokens]")
            return 1
        return 0

    return TOKEN_CB(cb)

# TESTE A
print("=" * 70)
print("TESTE A: Geração completa (max_tokens=128)")
print("=" * 70)
prompt = b"Explique recursao em C em 3 linhas."
print(f"Prompt: {prompt.decode()}\n")

cb_a = make_callback("A")
state["start_t"] = time.perf_counter()
rc = lib.orn_infer_stream(prompt, 128, cb_a, None)
total_t = time.perf_counter() - state["start_t"]
print(f"\n\n[RESULTADO A]")
print(f"  • Tokens gerados : {state['n_tokens']}")
print(f"  • Caracteres     : {state['chars']}")
print(f"  • Tempo total    : {total_t:.3f}s")
print(f"  • First token    : {(state['first_t'] or 0) - state['start_t']:.3f}s")
if total_t > 0:
    print(f"  • Throughput     : {state['n_tokens']/total_t:.1f} tok/s")
print(f"  • Return code    : {rc}")

# TESTE B
print("\n" + "=" * 70)
print("TESTE B: Cancelamento em 10 tokens")
print("=" * 70)
prompt2 = b"Escreva um poema longo sobre o oceano:"
print(f"Prompt: {prompt2.decode()}\n")

cb_b = make_callback("B", stop_at=10)
state["start_t"] = time.perf_counter()
rc = lib.orn_infer_stream(prompt2, 200, cb_b, None)
total_t = time.perf_counter() - state["start_t"]
print(f"\n[RESULTADO B]")
print(f"  • Tokens gerados : {state['n_tokens']} (esperado: ~10)")
print(f"  • Tempo total    : {total_t:.3f}s")
print(f"  • Return code    : {rc}")

print("\n" + "=" * 70)
lib.orn_free()
print("✓ Recursos liberados. Milestone 3 concluído.")
