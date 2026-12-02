import ctypes
import time
import sys
from pathlib import Path

# Caminhos
ROOT = Path(__file__).resolve().parent
DLL_PATH = ROOT / "native" / "orn.dll"
MODEL_PATH = ROOT / "models" / "smolm_sys" / "smollm2-135m-instruct-q2_k.gguf"

if not DLL_PATH.exists():
    print(f"❌ orn.dll não encontrado: {DLL_PATH}")
    sys.exit(1)

# Adicionar diretório do venv para DLLs dependentes
venv_lib = ROOT / "venv" / "Lib" / "site-packages" / "llama_cpp" / "lib"
if venv_lib.exists():
    import os
    os.add_dll_directory(str(venv_lib))

# Carregar DLL
print(f"Carregando {DLL_PATH}...")
lib = ctypes.CDLL(str(DLL_PATH))

# Definir callback
TOKEN_CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)

# Estado global para callback
state = {
    "first_token_time": None,
    "start_time": None,
    "tokens": 0,
    "chars": 0
}

def stream_callback(piece_ptr, n_bytes, user_data):
    """Callback chamado pelo C a cada token gerado"""
    if state["first_token_time"] is None:
        state["first_token_time"] = time.perf_counter()
        first_token_latency = state["first_token_time"] - state["start_time"]
        print(f"[First token: {first_token_latency:.3f}s]", end=" ", flush=True)
    
    # Decodificar e imprimir token
    try:
        piece = piece_ptr.decode('utf-8') if n_bytes > 0 else ""
        print(piece, end="", flush=True)
        state["tokens"] += 1
        state["chars"] += len(piece)
    except UnicodeDecodeError:
        pass
    
    return 0  # Continuar geração

# Configurar assinaturas
lib.orn_init.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
lib.orn_init.restype = ctypes.c_int

lib.orn_infer_stream.argtypes = [
    ctypes.c_char_p,  # prompt
    ctypes.c_int,     # max_tokens
    TOKEN_CB,         # callback
    ctypes.c_void_p   # user_data
]
lib.orn_infer_stream.restype = ctypes.c_int

lib.orn_free.argtypes = []
lib.orn_free.restype = None

# Inicializar
print("Inicializando modelo...")
rc = lib.orn_init(str(MODEL_PATH).encode('utf-8'), 512, 2)
if rc != 0:
    print(f"❌ orn_init falhou: {rc}")
    sys.exit(1)
print("✅ Modelo pronto\n")

# Teste de streaming
prompt = b"Explique recursao em C em 3 linhas."
max_tokens = 128

print(f"Prompt: {prompt.decode('utf-8')}")
print("=" * 60)

# Criar callback
callback = TOKEN_CB(stream_callback)

# Executar streaming
state["start_time"] = time.perf_counter()
rc = lib.orn_infer_stream(prompt, max_tokens, callback, None)
end_time = time.perf_counter()

print("\n" + "=" * 60)

# Métricas
total_time = end_time - state["start_time"]
first_token = state["first_token_time"] - state["start_time"] if state["first_token_time"] else 0
tps = state["tokens"] / total_time if total_time > 0 else 0

print(f"\n📊 Métricas:")
print(f"  • Tokens gerados: {state['tokens']}")
print(f"  • Caracteres: {state['chars']}")
print(f"  • Tempo total: {total_time:.3f}s")
print(f"  • First token: {first_token:.3f}s")
print(f"  • Throughput: {tps:.1f} tok/s")
print(f"  • Return code: {rc}")

# Limpar
lib.orn_free()
print("\n✅ Recursos liberados")
