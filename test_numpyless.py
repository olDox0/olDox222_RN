# -*- coding: utf-8 -*-
"""
test_numpyless.py — Inferência nativa SEM numpy (Milestone 2)

ARQUIVO: ORN_proj/test_numpyless.py
OBJETIVO: Validar inferência básica via native/orn.dll (ctypes puro)
PROTOCOLO: ProDeNov 3.1.4 (diagnóstico) + 3.1.6 (anti long-shot)
"""
import ctypes
import os
import sys
import time
from pathlib import Path

# ============================================================================
# [1] CAMINHOS — subdiretório isolado (evita conflito com native/libllama.dll)
# ============================================================================
ROOT = Path(__file__).resolve().parent
NUMPYLESS_DIR = ROOT / "native" / "numpyless"
ORN_DLL = NUMPYLESS_DIR / "orn_numpyless.dll"

MODEL_PATH = ROOT / "models" / "smolm_sys" / "smollm2-135m-instruct-q2_k.gguf"
if not MODEL_PATH.exists():
    MODEL_PATH = ROOT / "models" / "sicdox" / "qwen2.5-coder-0.5b-instruct-q2_k.gguf"

print("=" * 70)
print("TESTE NUMPY-LESS — Inferência nativa via ctypes")
print("=" * 70)
print(f"[1] Python  : {sys.version.split()[0]} ({8 * ctypes.sizeof(ctypes.c_void_p)}-bit)")
print(f"[1] numpy   : {'PRESENTE (ERRO)' if 'numpy' in sys.modules else 'NÃO CARREGADO (OK)'}")
print(f"[1] orn.dll : {'OK' if ORN_DLL.exists() else 'FALTANDO'}")
print(f"[1] Modelo  : {MODEL_PATH.name} ({'OK' if MODEL_PATH.exists() else 'FALTANDO'})")

if not ORN_DLL.exists():
    print("\n[ERRO] orn.dll não encontrado. Execute: doxoade metal build")
    sys.exit(1)
if not MODEL_PATH.exists():
    print(f"\n[ERRO] Modelo não encontrado: {MODEL_PATH}")
    sys.exit(1)

# ============================================================================
# [2] REGISTRO DE DLLs — APENAS o necessário para a build standalone
# ============================================================================
print("\n[2] Registrando diretórios de DLL:")
candidate_dirs = [
    NUMPYLESS_DIR,                          # orn_numpyless.dll + libllama.dll standalone
    Path(r"C:\winlibs\mingw64\bin"),        # runtime MinGW
]
# IMPORTANTE: NÃO registrar venv/Lib/site-packages/llama_cpp/lib
# para não haver conflito de ABI com a build standalone.

registered = 0
for d in candidate_dirs:
    if d.is_dir():
        try:
            os.add_dll_directory(str(d))
            print(f"    [+] {d}")
            registered += 1
        except OSError as e:
            print(f"    [!] Falha: {d} -> {e}")
    else:
        print(f"    [-] Não existe: {d}")

if registered == 0:
    print("\n[ERRO] Nenhum diretório de DLL registrado.")
    sys.exit(1)

# ============================================================================
# [3] CARREGAMENTO DA DLL
# ============================================================================
print(f"\n[3] Carregando {ORN_DLL}...")
try:
    lib = ctypes.CDLL(str(ORN_DLL))
    print("    [OK] DLL carregada.")
except OSError as e:
    print(f"    [ERRO] {e}")
    sys.exit(1)

# ============================================================================
# [4] ASSINATURAS (contratos explícitos — orn_llama_wrapper.h)
# ============================================================================
lib.orn_init.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
lib.orn_init.restype = ctypes.c_int

lib.orn_infer.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
lib.orn_infer.restype = ctypes.c_int

lib.orn_free.argtypes = []
lib.orn_free.restype = None

# Tabela de erros (ProDeNov 5.4: err table)
ERR_INIT = {
    -1: "llama_model_load_from_file falhou (ABI mismatch?)",
    -2: "Vocabulário não encontrado",
    -3: "Falha ao criar contexto",
    -4: "Falha ao criar sampler",
    -5: "Falha ao alocar batch",
    -10: "model_path vazio/inválido",
}
ERR_INFER = {
    -1: "Estado não inicializado",
    -2: "Parâmetros inválidos",
    -3: "Falha na tokenização",
    -5: "Falha no decode do prompt",
    -6: "Falha no decode do token gerado",
    -7: "Batch não alocado",
}

# ============================================================================
# [5] TESTE: INICIALIZAÇÃO
# ============================================================================
print("\n[5] Inicializando (n_ctx=512, n_threads=2)...")
t0 = time.perf_counter()
rc = lib.orn_init(str(MODEL_PATH).encode("utf-8"), 512, 2)
t_init = time.perf_counter() - t0

if rc != 0:
    print(f"    [ERRO] orn_init = {rc}: {ERR_INIT.get(rc, 'desconhecido')}")
    sys.exit(1)
print(f"    [OK] orn_init = 0 ({t_init:.2f}s)")

# ============================================================================
# [6] TESTE: INFERÊNCIA
# ============================================================================
prompt = b"def hello_world():"
max_tokens = 32
buf_size = 4096
buf = ctypes.create_string_buffer(buf_size)

print(f"\n[6] Inferência: prompt='{prompt.decode()}' max_tokens={max_tokens}")
t0 = time.perf_counter()
n = lib.orn_infer(prompt, max_tokens, buf, buf_size)
t_infer = time.perf_counter() - t0

if n < 0:
    print(f"    [ERRO] orn_infer = {n}: {ERR_INFER.get(n, 'desconhecido')}")
    lib.orn_free()
    sys.exit(1)

output = buf.value.decode("utf-8", errors="replace")
tps = n / t_infer if t_infer > 0 else 0

print(f"    [OK] orn_infer = {n} bytes em {t_infer:.2f}s ({tps:.1f} bytes/s)")
print("\n--- SAÍDA GERADA ---")
print(prompt.decode("utf-8") + output)
print("--------------------")

# ============================================================================
# [7] LIMPEZA E VEREDITO
# ============================================================================
lib.orn_free()
print("\n[7] Recursos liberados.")
numpy_status = "FALHA — numpy foi importado!" if "numpy" in sys.modules else "OK — zero numpy"
print(f"[VEREDITO] {numpy_status}")
print("\n" + "=" * 70)
print("MILESTONE 2 (Inferência Numpy-Less) CONCLUÍDO")
print("=" * 70)
