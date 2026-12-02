import ctypes
import os
import sys
from pathlib import Path

# Definir caminhos
PROJECT_ROOT = Path.cwd()
LLAMA_BIN = PROJECT_ROOT / "llama.cpp" / "build" / "bin"
WRAPPER_DLL = PROJECT_ROOT / "llama_wrapper.dll"

print(f"Project root: {PROJECT_ROOT}")
print(f"LLAMA bin dir: {LLAMA_BIN}")
print(f"Wrapper DLL: {WRAPPER_DLL}")
print()

# Verificar se os arquivos existem
if not WRAPPER_DLL.exists():
    print(f"❌ ERRO: {WRAPPER_DLL} não encontrado!")
    print("Compile primeiro com:")
    print("  gcc -shared -o llama_wrapper.dll llama_wrapper.c -Illama.cpp/include -Lllama.cpp/build/bin -lllama")
    sys.exit(1)

if not LLAMA_BIN.exists():
    print(f"❌ ERRO: {LLAMA_BIN} não encontrado!")
    sys.exit(1)

# Verificar se libllama.dll existe
libllama = LLAMA_BIN / "libllama.dll"
if not libllama.exists():
    print(f"❌ ERRO: {libllama} não encontrado!")
    sys.exit(1)

print(f"✅ Todos os arquivos necessários encontrados")
print()

# Adicionar diretórios ao PATH do Windows (Python 3.8+)
if hasattr(os, 'add_dll_directory'):
    print("Adicionando diretórios ao PATH do Windows...")
    os.add_dll_directory(str(PROJECT_ROOT))
    os.add_dll_directory(str(LLAMA_BIN))
    print(f"  ✓ Adicionado: {PROJECT_ROOT}")
    print(f"  ✓ Adicionado: {LLAMA_BIN}")
    print()

# Tentar carregar a DLL
try:
    print(f"Carregando {WRAPPER_DLL}...")
    lib = ctypes.CDLL(str(WRAPPER_DLL))
    print(f"✅ DLL carregada com sucesso!")
    print(f"   Handle: {lib._handle}")
    
    # Testar uma função simples
    if hasattr(lib, 'wrapper_init'):
        print(f"✅ Função 'wrapper_init' encontrada")
    else:
        print(f"⚠️  Função 'wrapper_init' NÃO encontrada")
        
except OSError as e:
    print(f"❌ ERRO ao carregar DLL: {e}")
    print()
    print("Possíveis causas:")
    print("  1. libllama.dll não está em llama.cpp/build/bin/")
    print("  2. ggml.dll ou outras dependências estão faltando")
    print("  3. A DLL foi compilada com arquitetura diferente (32 vs 64 bit)")
    print()
    print("Para verificar as dependências, execute:")
    print(f"  objdump -p {WRAPPER_DLL} | findstr 'DLL Name'")
    sys.exit(1)
