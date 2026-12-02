#!/usr/bin/env python3
"""
Uso direto do llama.cpp via ctypes (sem llama-cpp-python, sem numpy)
"""
import ctypes
import os
import sys

# Definir tipos
LlamaState = ctypes.c_void_p

def main():
    # Carregar a DLL
    dll_path = "libllama_wrapper.dll"
    if not os.path.exists(dll_path):
        print(f"ERRO: {dll_path} não encontrado!")
        print("Compile primeiro: gcc -shared -o libllama_wrapper.dll -fPIC llama_wrapper.c -I. -L. -lllama")
        sys.exit(1)
    
    try:
        lib = ctypes.CDLL(dll_path)
    except Exception as e:
        print(f"ERRO ao carregar {dll_path}: {e}")
        print("Certifique-se que libllama.dll está acessível")
        sys.exit(1)
    
    # Configurar tipos de retorno
    lib.llama_init.restype = LlamaState
    lib.llama_init.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
    
    lib.llama_generate.restype = ctypes.c_int
    lib.llama_generate.argtypes = [LlamaState, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
    
    lib.llama_cleanup.restype = None
    lib.llama_cleanup.argtypes = [LlamaState]
    
    # Inicializar modelo
    model_path = "models/smolm_sys/smollm2-135m-instruct-q2_k.gguf"
    print(f"Carregando modelo: {model_path}")
    
    state = lib.llama_init(model_path.encode('utf-8'), 512, 2)
    if not state:
        print("ERRO: Falha ao inicializar modelo")
        sys.exit(1)
    
    print("Modelo carregado com sucesso!")
    
    # Gerar texto
    prompt = "Escreva um poema curto sobre programação:"
    print(f"\nPrompt: {prompt}")
    print("Gerando resposta...\n")
    
    output_buffer = ctypes.create_string_buffer(1024)
    n_generated = lib.llama_generate(state, prompt.encode('utf-8'), output_buffer, 50)
    
    if n_generated < 0:
        print(f"ERRO: Falha na geração (código: {n_generated})")
    else:
        print("Resposta gerada:")
        print("-" * 60)
        print(output_buffer.value.decode('utf-8', errors='replace'))
        print("-" * 60)
        print(f"\nTokens gerados: {n_generated}")
    
    # Limpar
    lib.llama_cleanup(state)
    print("\nRecursos liberados.")

if __name__ == "__main__":
    main()
