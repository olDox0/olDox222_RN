#!/usr/bin/env python3
"""
Verifica a estrutura do projeto e localiza arquivos críticos
"""
from pathlib import Path
import os

print("=" * 70)
print("DIAGNÓSTICO DE ESTRUTURA DO PROJETO")
print("=" * 70)

# Diretório atual
cwd = Path.cwd()
print(f"\n[1] Diretório atual: {cwd}")

# Verificar se estamos na raiz do projeto
project_markers = ["pyproject.toml", "README.md", "engine"]
found_markers = [m for m in project_markers if (cwd / m).exists()]
print(f"    Marcadores encontrados: {found_markers}")

if not found_markers:
    print("    ⚠️  Pode não estar na raiz do projeto!")

# Procurar arquivos críticos
print("\n[2] Procurando arquivos críticos:")

files_to_find = [
    ("engine/core/llm_bridge_native.py", "Bridge Python"),
    ("native/orn_llama_wrapper.c", "Wrapper C"),
    ("native/orn_llama_wrapper.h", "Header C"),
    ("native/orn.dll", "DLL compilada"),
]

for file_path, description in files_to_find:
    full_path = cwd / file_path
    exists = full_path.exists()
    status = "✓" if exists else "✗"
    print(f"    {status} {description}: {file_path}")
    if exists:
        print(f"      Tamanho: {full_path.stat().st_size} bytes")

# Listar diretório native/
print("\n[3] Conteúdo do diretório native/:")
native_dir = cwd / "native"
if native_dir.exists():
    for item in sorted(native_dir.iterdir()):
        marker = "📁" if item.is_dir() else "📄"
        size = f"({item.stat().st_size} bytes)" if item.is_file() else ""
        print(f"    {marker} {item.name} {size}")
else:
    print("    ⚠️  Diretório native/ não existe!")

# Listar diretório engine/core/
print("\n[4] Conteúdo do diretório engine/core/:")
core_dir = cwd / "engine" / "core"
if core_dir.exists():
    for item in sorted(core_dir.glob("*.py")):
        size = f"({item.stat().st_size} bytes)"
        print(f"    📄 {item.name} {size}")
else:
    print("    ⚠️  Diretório engine/core/ não existe!")

print("\n" + "=" * 70)
print("DIAGNÓSTICO CONCLUÍDO")
print("=" * 70)
