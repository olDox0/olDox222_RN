import ctypes
import os
import sys
from pathlib import Path

print('=' * 70)
print('DIAGNÓSTICO PROFUNDO DE DLLs')
print('=' * 70)

PROJECT_ROOT = Path.cwd()
MINGW_BIN = Path(r"C:\winlibs\mingw64\bin")

print(f'\n[1] Arquitetura Python: {8 * ctypes.sizeof(ctypes.c_void_p)}-bit')

# CRÍTICO: Registrar diretórios de DLL (Python 3.8+ ignora PATH)
print('\n[2] Registrando diretórios de DLL:')
for d in [PROJECT_ROOT, MINGW_BIN]:
    if d.exists():
        os.add_dll_directory(str(d))
        print(f'  ✓ {d}')
    else:
        print(f'  ✗ NÃO EXISTE: {d}')

dlls = [
    'libwinpthread-1.dll',
    'libgcc_s_seh-1.dll',
    'libstdc++-6.dll',
    'libgomp-1.dll',
    'ggml-base.dll',
    'ggml-cpu.dll',
    'ggml.dll',
    'libllama.dll',
    'llama_wrapper.dll'
]

print('\n[3] Testando carregamento individual:')
for dll_name in dlls:
    dll_path = PROJECT_ROOT / dll_name
    if not dll_path.exists():
        print(f'  ✗ {dll_name}: NÃO EXISTE no diretório')
        continue
    try:
        lib = ctypes.CDLL(str(dll_path))
        print(f'  ✓ {dll_name}: OK')
    except OSError as e:
        print(f'  ✗ {dll_name}: {e}')

print('\n' + '=' * 70)
