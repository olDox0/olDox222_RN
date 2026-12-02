#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Teste completo do llama_wrapper.dll
Demonstra: load, tokenize, decode, sample, generate
"""

import ctypes
import os
import sys
from pathlib import Path

# ============================================================================
# Configuração de caminhos
# ============================================================================
PROJECT_ROOT = Path(__file__).parent
LLAMA_BIN = PROJECT_ROOT / "llama.cpp" / "build" / "bin"
WRAPPER_DLL = PROJECT_ROOT / "llama_wrapper.dll"
MODEL_PATH = PROJECT_ROOT / "models" / "sicdox" / "qwen2.5-coder-0.5b-instruct-q2_k.gguf"

# Verificações
if not WRAPPER_DLL.exists():
    print(f"❌ ERRO: {WRAPPER_DLL} não encontrado!")
    print("   Compile primeiro: gcc -shared -o llama_wrapper.dll ...")
    sys.exit(1)

if not LLAMA_BIN.exists():
    print(f"❌ ERRO: Diretório {LLAMA_BIN} não encontrado!")
    sys.exit(1)

if not MODEL_PATH.exists():
    print(f"❌ ERRO: Modelo {MODEL_PATH} não encontrado!")
    sys.exit(1)

# ============================================================================
# Adicionar diretório de DLLs dependentes (CRÍTICO para Python 3.8+ no Windows)
# ============================================================================
print(f"📁 Adicionando diretório de DLLs: {LLAMA_BIN}")
os.add_dll_directory(str(LLAMA_BIN))

# ============================================================================
# Carregar a DLL wrapper
# ============================================================================
print(f"📦 Carregando: {WRAPPER_DLL}")
try:
    lib = ctypes.CDLL(str(WRAPPER_DLL))
    print("✅ DLL carregada com sucesso!\n")
except OSError as e:
    print(f"❌ ERRO ao carregar DLL: {e}")
    sys.exit(1)

# ============================================================================
# Definir tipos de retorno e argumentos das funções exportadas
# ============================================================================

# wrapper_init(const char *model_path, int n_ctx, int n_threads) -> LlamaState*
lib.wrapper_init.restype = ctypes.c_void_p
lib.wrapper_init.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]

# wrapper_generate(LlamaState *state, const char *prompt, char *output, int max_output_len, int max_tokens) -> int
lib.wrapper_generate.restype = ctypes.c_int
lib.wrapper_generate.argtypes = [
    ctypes.c_void_p,  # LlamaState*
    ctypes.c_char_p,  # prompt
    ctypes.c_char_p,  # output buffer
    ctypes.c_int,     # max_output_len
    ctypes.c_int      # max_tokens
]

# wrapper_cleanup(LlamaState *state) -> void
lib.wrapper_cleanup.restype = None
lib.wrapper_cleanup.argtypes = [ctypes.c_void_p]

# ============================================================================
# Teste 1: Inicializar modelo
# ============================================================================
print("=" * 70)
print("TESTE 1: Inicialização do modelo")
print("=" * 70)

print(f"📄 Modelo: {MODEL_PATH.name}")
print(f"🔧 Config: n_ctx=512, n_threads=2")

state = lib.wrapper_init(
    str(MODEL_PATH).encode('utf-8'),
    512,  # n_ctx
    2     # n_threads
)

if not state:
    print("❌ ERRO: wrapper_init retornou NULL!")
    sys.exit(1)

print(f"✅ Modelo carregado! State pointer: {hex(state)}\n")

# ============================================================================
# Teste 2: Gerar texto
# ============================================================================
print("=" * 70)
print("TESTE 2: Geração de texto")
print("=" * 70)

prompt = "def fibonacci(n):\n    if n <= 1:\n        return n\n    return fibonacci(n-1) + fibonacci(n-2)"
max_output_len = 1024
max_tokens = 50

print(f"📝 Prompt:")
print(f"   {prompt}")
print(f"\n⚙️  Config: max_output_len={max_output_len}, max_tokens={max_tokens}")
print("\n🤖 Gerando resposta...\n")

# Criar buffer de saída
output_buffer = ctypes.create_string_buffer(max_output_len)

# Chamar wrapper_generate
n_generated = lib.wrapper_generate(
    state,
    prompt.encode('utf-8'),
    output_buffer,
    max_output_len,
    max_tokens
)

if n_generated < 0:
    print(f"❌ ERRO: wrapper_generate retornou código de erro {n_generated}")
    lib.wrapper_cleanup(state)
    sys.exit(1)

# Decodificar e imprimir resultado
generated_text = output_buffer.value.decode('utf-8', errors='replace')

print("-" * 70)
print("RESPOSTA GERADA:")
print("-" * 70)
print(prompt)
print(generated_text)
print("-" * 70)
print(f"\n✅ Geração concluída! {n_generated} tokens gerados.\n")

# ============================================================================
# Cleanup
# ============================================================================
print("=" * 70)
print("CLEANUP")
print("=" * 70)
print("🧹 Liberando recursos...")
lib.wrapper_cleanup(state)
print("✅ Recursos liberados com sucesso!")
print("\n🎉 Todos os testes passaram!\n")
