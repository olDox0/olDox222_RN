"""
Milestone 3: Streaming via callback C→Python (ORN native, zero numpy)
"""
import ctypes
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DLL = ROOT / "native" / "orn.dll"
MODEL = ROOT / "models" / "smolm_sys" / "smollm2-135m-instruct-q2_k.gguf"
if not MODEL.exists():
    MODEL = ROOT / "models" / "sicdox" / "qwen2.5-coder-0.5b-instruct-q2_k.gguf"

# Registrar diretórios de DLL
import os
for d in [
    ROOT / "venv" / "Lib" / "site-packages" / "llama_cpp" / "lib",
    Path(r"C:\winlibs\mingw64\bin"),
]:
    if d.is_dir():
        os.add_dll_directory(str(d))
os.add_dll_directory(str(ROOT / "native"))

print("=" * 70)
print("MILESTONE 3: Streaming Nativo (ORN / ctypes / zero numpy)")
print("=" * 70)

lib = ctypes.CDLL(str(DLL))

# Callback: int (*orn_token_cb)(const char*, int, void*)
CALLBACK = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)

# Assinaturas
lib.orn_init.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
lib.orn_init.restype = ctypes.c_int
lib.orn_infer_stream.argtypes = [ctypes.c_char_p, ctypes.c_int, CALLBACK, ctypes.c_void_p]
lib.orn_infer_stream.restype = ctypes.c_int
lib.orn_free.argtypes = []
lib.orn_free.restype = None

print(f"[1] Carregando modelo: {MODEL.name}")
t0 = time.perf_counter()
rc = lib.orn_init(str(MODEL).encode('utf-8'), 2048, 2)
init_t = time.perf_counter() - t0
print(f"    orn_init = {rc} ({init_t:.3f}s)")
if rc != 0:
    print("❌ Falha na inicialização"); exit(1)

# Estado do callback
state = {"n": 0, "first_t": None, "start_t": None, "chars": 0}

def make_callback(label):
    state["n"] = 0
    state["first_t"] = None
    state["chars"] = 0

    def cb(piece_ptr, n_bytes, _user):
        if state["first_t"] is None:
            state["first_t"] = time.perf_counter()
            ttft = state["first_t"] - state["start_t"]
            print(f"\n[{label} TTFT: {ttft:.3f}s]\n", flush=True)
        piece = piece_ptr[:n_bytes].decode('utf-8', errors='replace') if n_bytes > 0 else ""
        print(piece, end="", flush=True)
        state["n"] += 1
        state["chars"] += len(piece)
        return 0

    return CALLBACK(cb)

# === Teste A: geração completa ===
print("\n" + "=" * 70)
print("TESTE A: Geração completa (max_tokens=128)")
print("=" * 70)
prompt = b"Explique recursao em C em 3 linhas."
print(f"Prompt: {prompt.decode()}\n")

cb = make_callback("A")
state["start_t"] = time.perf_counter()
rc = lib.orn_infer_stream(prompt, 128, cb, None)
total = time.perf_counter() - state["start_t"]
ttft = (state["first_t"] or state["start_t"]) - state["start_t"]
tps = state["n"] / total if total > 0 else 0

print(f"\n\n[RESULTADO A]")
print(f"  • Tokens: {state['n']}")
print(f"  • Caracteres: {state['chars']}")
print(f"  • Tempo total: {total:.3f}s")
print(f"  • First token: {ttft:.3f}s")
print(f"  • Throughput: {tps:.1f} tok/s")
print(f"  • Return code: {rc}")

# === Teste B: cancelamento em 10 tokens ===
print("\n" + "=" * 70)
print("TESTE B: Cancelamento em 10 tokens (callback retorna !=0)")
print("=" * 70)
prompt2 = b"Escreva um poema longo sobre o oceano:"
print(f"Prompt: {prompt2.decode()}\n")

def cancel_cb(piece_ptr, n_bytes, _user):
    if state["first_t"] is None:
        state["first_t"] = time.perf_counter()
    state["n"] += 1
    piece = piece_ptr[:n_bytes].decode('utf-8', errors='replace') if n_bytes > 0 else ""
    print(piece, end="", flush=True)
    if state["n"] >= 10:
        print(f"\n[B interrompido em {state['n']} tokens]", flush=True)
        return 1  # cancelar
    return 0

cancel_cb_typed = CALLBACK(cancel_cb)
state["n"] = 0
state["first_t"] = None
state["start_t"] = time.perf_counter()
rc = lib.orn_infer_stream(prompt2, 200, cancel_cb_typed, None)
total2 = time.perf_counter() - state["start_t"]
print(f"\n[RESULTADO B]")
print(f"  • Tokens: {state['n']} (esperado: 10)")
print(f"  • Tempo total: {total2:.3f}s")
print(f"  • Return code: {rc}")

print("\n" + "=" * 70)
lib.orn_free()
print("✅ Milestone 3 concluído.")
