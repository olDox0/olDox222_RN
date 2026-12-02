import ctypes
import os
import sys

# 1. Definir caminhos absolutos
PROJ_DIR = r"C:\Users\Victor Alexandre\Documents\ORN_proj"
LLAMA_BIN = os.path.join(PROJ_DIR, r"llama.cpp\build\bin")
WRAPPER_DLL = os.path.join(PROJ_DIR, "llama_wrapper.dll") # ou llama_wrapper_exp.dll

# 2. REGISTRAR O DIRETÓRIO DA DEPENDÊNCIA (Obrigatório no Python 3.8+ Windows)
if os.path.exists(LLAMA_BIN):
    os.add_dll_directory(LLAMA_BIN)
    print(f"✅ Diretório de DLLs registrado: {LLAMA_BIN}")
else:
    print(f"❌ Diretório não encontrado: {LLAMA_BIN}")
    sys.exit(1)

# 3. Carregar a DLL
print(f"Carregando: {WRAPPER_DLL}")
try:
    lib = ctypes.CDLL(WRAPPER_DLL)
    print("✅ DLL carregada com sucesso!")
    
    # Verificar se a função existe
    if hasattr(lib, 'wrapper_init'):
        print("✅ Função 'wrapper_init' encontrada e pronta para uso.")
    else:
        print("⚠️  Aviso: 'wrapper_init' não encontrada na tabela de exportação.")
        
except OSError as e:
    print(f"❌ ERRO ao carregar DLL: {e}")
    sys.exit(1)
