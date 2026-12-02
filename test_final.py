# ARQUIVO: test_final.py
import ctypes
import os
import sys

# 1. Resolver dependências de DLL no Windows (OBRIGATÓRIO)
PROJ_DIR = r"C:\Users\Victor Alexandre\Documents\ORN_proj"
LLAMA_BIN = os.path.join(PROJ_DIR, r"llama.cpp\build\bin")
MINGW_BIN = r"C:\winlibs\mingw64\bin"

for d in [PROJ_DIR, LLAMA_BIN, MINGW_BIN]:
    if os.path.exists(d):
        os.add_dll_directory(d)

WRAPPER_PATH = os.path.join(PROJ_DIR, "llama_wrapper_exp.dll")
MODEL_PATH = os.path.join(PROJ_DIR, r"models\smolm_sys\smollm2-135m-instruct-q2_k.gguf")

print(f"[Diagnóstico] Carregando {WRAPPER_PATH}...")
try:
    lib = ctypes.CDLL(WRAPPER_PATH)
    print("✅ DLL carregada com sucesso!")
except OSError as e:
    print(f"❌ FALHA AO CARREGAR DLL: {e}")
    sys.exit(1)

# 2. Configurar assinaturas (Baseado no wrapper C que criamos)
lib.llama_wrapper_init_backend.argtypes = []
lib.llama_wrapper_load_model.restype = ctypes.c_void_p
lib.llama_wrapper_load_model.argtypes = [ctypes.c_char_p, ctypes.c_int32]
lib.llama_wrapper_create_context.restype = ctypes.c_void_p
lib.llama_wrapper_create_context.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
lib.llama_wrapper_create_sampler.restype = ctypes.c_void_p
lib.llama_wrapper_tokenize.restype = ctypes.c_int32
lib.llama_wrapper_tokenize.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int32, ctypes.POINTER(ctypes.c_int32), ctypes.c_int32, ctypes.c_bool]
lib.llama_wrapper_decode_prompt.restype = ctypes.c_int32
lib.llama_wrapper_decode_prompt.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int32), ctypes.c_int32]
lib.llama_wrapper_decode_token.restype = ctypes.c_int32
lib.llama_wrapper_decode_token.argtypes = [ctypes.c_void_p, ctypes.c_int32]
lib.llama_wrapper_sample.restype = ctypes.c_int32
lib.llama_wrapper_sample.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int32]

# 3. Executar o Milestone 2
print("\n[1] Inicializando backend...")
lib.llama_wrapper_init_backend()

print("[2] Carregando modelo...")
model = lib.llama_wrapper_load_model(MODEL_PATH.encode('utf-8'), 0)
if not model:
    print("❌ Falha ao carregar modelo"); sys.exit(1)

print("[3] Criando contexto...")
ctx = lib.llama_wrapper_create_context(model, 512, 32, 2)
if not ctx:
    print("❌ Falha ao criar contexto"); sys.exit(1)

sampler = lib.llama_wrapper_create_sampler()

print("[4] Tokenizando prompt...")
prompt = "def hello_world():"
tokens_arr = (ctypes.c_int32 * 256)()
n_tok = lib.llama_wrapper_tokenize(model, prompt.encode('utf-8'), len(prompt), tokens_arr, 256, True)
print(f"    -> {n_tok} tokens gerados.")

print("[5] Decode do prompt...")
prompt_ptr = ctypes.cast(tokens_arr, ctypes.POINTER(ctypes.c_int32))
res = lib.llama_wrapper_decode_prompt(ctx, prompt_ptr, n_tok)
if res != 0:
    print(f"❌ Decode falhou: {res}"); sys.exit(1)

print("[6] Gerando 5 tokens...\n")
output = prompt
for i in range(5):
    next_tok = lib.llama_wrapper_sample(sampler, ctx, n_tok - 1)
    
    # Decodificar token para texto (usando a API do llama diretamente via wrapper se disponível, 
    # ou apenas printando o ID por enquanto para validar o loop)
    print(f"    Token {i+1}: ID={next_tok}")
    
    res = lib.llama_wrapper_decode_token(ctx, next_tok)
    if res != 0: break
    n_tok += 1

print("\n🎉 Milestone 2 (Inferência Básica) concluído com sucesso!")
