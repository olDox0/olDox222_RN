import ctypes, hashlib, os, sys
from pathlib import Path

ROOT = Path.cwd()
VENV_LIB = ROOT / "venv" / "Lib" / "site-packages" / "llama_cpp" / "lib"
if VENV_LIB.exists():
    os.add_dll_directory(str(VENV_LIB))

ORN_DLL = ROOT / "native" / "orn.dll"
# Para state API, usar llama.dll do venv (não libllama.dll)
LIB_DLL = VENV_LIB / "llama.dll"
MODEL   = ROOT / "models" / "sicdox" / "qwen2.5-coder-0.5b-instruct-q2_k.gguf"
STATE_FILE = ROOT / "test_state.bin"

if not ORN_DLL.exists(): sys.exit(f"orn.dll não encontrada: {ORN_DLL}")
if not LIB_DLL.exists(): sys.exit(f"libllama.dll não encontrada: {LIB_DLL}")

print("[0] Carregando orn.dll + libllama.dll...")
orn = ctypes.CDLL(str(ORN_DLL))
lib = ctypes.CDLL(str(LIB_DLL))

# --- Símbolos necessários ---
for sym in ["orn_init", "orn_free"]:
    if not hasattr(orn, sym):
        sys.exit(f"orn.dll não tem {sym}")
STATE_SYMS = ["llama_state_get_size", "llama_state_get_data", "llama_state_set_data"]
for sym in STATE_SYMS:
    if not hasattr(lib, sym):
        sys.exit(f"libllama.dll não tem {sym} — BLOQUEADOR M5.0")

# --- Bindings ---
orn.orn_init.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
orn.orn_init.restype  = ctypes.c_int
orn.orn_free.argtypes = []
orn.orn_free.restype  = ctypes.c_int

lib.llama_state_get_size.argtypes = [ctypes.c_void_p]
lib.llama_state_get_size.restype  = ctypes.c_size_t
lib.llama_state_get_data.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
lib.llama_state_get_data.restype  = ctypes.c_size_t
lib.llama_state_set_data.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
lib.llama_state_set_data.restype  = ctypes.c_size_t

print("[1] orn_init (carrega modelo)...")
rc = orn.orn_init(str(MODEL).encode("utf-8"), 2048, 2)
print(f"    orn_init = {rc}")
if rc != 0:
    sys.exit(f"orn_init falhou com rc={rc}")

print("[2] Pergunta-chave: orn.dll expõe o ctx?")
has_ctx = hasattr(orn, "orn_get_ctx")
print(f"    orn_get_ctx existe: {has_ctx}")
if not has_ctx:
    print("\n    ⚠️  orn.dll NÃO expõe o ponteiro do contexto.")
    print("    Sem o ctx, não podemos testar llama_state_* via orn.dll.")
    print("    Solução: M5.1 adiciona `void* orn_get_ctx(void)` ao wrapper C.")
    print("    Este resultado vira bloqueador formal do M5.0.")
    orn.orn_free()
    sys.exit(2)

# --- Se orn_get_ctx existir (futuro M5.1) ---
orn.orn_get_ctx.argtypes = []
orn.orn_get_ctx.restype  = ctypes.c_void_p
ctx = orn.orn_get_ctx()
print(f"    ctx = {hex(ctx) if ctx else 'NULL'}")
if not ctx:
    sys.exit("orn_get_ctx retornou NULL")

print("[3] llama_state_get_size(ctx)...")
size_a = lib.llama_state_get_size(ctx)
print(f"    size = {size_a} bytes")
assert size_a > 0, "state size == 0 — KV não populado"

print("[4] llama_state_get_data...")
buf = ctypes.create_string_buffer(size_a)
written = lib.llama_state_get_data(ctx, buf, size_a)
print(f"    written = {written} bytes")
assert written == size_a
STATE_FILE.write_bytes(buf.raw[:written])
print(f"    salvo: {STATE_FILE} ({STATE_FILE.stat().st_size} bytes)")

print("[5] model_sha256 (para header do M5.1)...")
h = hashlib.sha256()
with MODEL.open("rb") as f:
    for chunk in iter(lambda: f.read(1 << 20), b""):
        h.update(chunk)
print(f"    {h.hexdigest()[:16]}...")

print("[6] orn_free + reinit (simula reinício de processo)...")
orn.orn_free()
rc = orn.orn_init(str(MODEL).encode("utf-8"), 2048, 2)
print(f"    reinit = {rc}")
ctx2 = orn.orn_get_ctx()

print("[7] llama_state_set_data(ctx2)...")
data = STATE_FILE.read_bytes()
loaded = lib.llama_state_set_data(ctx2, data, len(data))
print(f"    loaded = {loaded} bytes")
assert loaded == len(data)

print("[8] Verificação pós-load...")
size_b = lib.llama_state_get_size(ctx2)
print(f"    size_b = {size_b} bytes")
assert size_b == size_a, f"divergiu: A={size_a} B={size_b}"

orn.orn_free()
print("\n=== SMOKE TEST OK ===")
