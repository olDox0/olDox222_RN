#!/usr/bin/env python3
"""
Apply Milestone 6 patches to orn_llama_wrapper.c and orn_llama_wrapper.h
Adds orn_reload_model function for hot-reload capability.
"""
import os
import sys
from pathlib import Path

def patch_header():
    """Add orn_reload_model declaration to header file."""
    h_path = Path("native/orn_llama_wrapper.h")
    content = h_path.read_text(encoding='utf-8')
    
    # Check if already declared
    if 'orn_reload_model' in content:
        print("[✓] orn_reload_model já declarado no header")
        return True
    
    # Find the line with orn_free declaration and add after it
    lines = content.split('\n')
    new_lines = []
    added = False
    
    for i, line in enumerate(lines):
        new_lines.append(line)
        # Add after orn_free declaration
        if 'ORN_API void orn_free(void);' in line and not added:
            new_lines.append('')
            new_lines.append('/* ── M6: Hot-reload ──────────────────────────────────────────────────── */')
            new_lines.append('/* Troca o modelo ativo em runtime sem reiniciar o contexto Python.      */')
            new_lines.append('/* Libera o modelo atual e carrega um novo no mesmo contexto.            */')
            new_lines.append('ORN_API int orn_reload_model(const char* new_model_path, int n_ctx, int n_threads);')
            added = True
    
    if not added:
        print("[✗] Não foi possível encontrar posição para inserir orn_reload_model no header")
        return False
    
    h_path.write_text('\n'.join(new_lines), encoding='utf-8')
    print("[✓] orn_reload_model adicionado ao header")
    return True

def patch_implementation():
    """Add orn_reload_model implementation to .c file."""
    c_path = Path("native/orn_llama_wrapper.c")
    content = c_path.read_text(encoding='utf-8')
    
    # Check if already implemented
    if 'int orn_reload_model(' in content:
        print("[✓] orn_reload_model já implementado")
        return True
    
    # Find the end of orn_free function and add after it
    # Look for the pattern: orn_free function ends, then orn_init starts
    lines = content.split('\n')
    new_lines = []
    added = False
    in_orn_free = False
    brace_count = 0
    found_orn_free_start = False
    
    for i, line in enumerate(lines):
        # Detect start of orn_free
        if 'void orn_free(void)' in line or 'void orn_free()' in line:
            found_orn_free_start = True
            in_orn_free = True
            brace_count = 0
        
        if in_orn_free:
            brace_count += line.count('{') - line.count('}')
            # When we close all braces, we've finished orn_free
            if brace_count == 0 and found_orn_free_start and '}' in line:
                new_lines.append(line)
                # Add orn_reload_model after orn_free
                new_lines.append('')
                new_lines.append('/* ── M6: Hot-reload ──────────────────────────────────────────────────── */')
                new_lines.append('ORN_API int orn_reload_model(const char* new_model_path, int n_ctx, int n_threads)')
                new_lines.append('{')
                new_lines.append('    if (!new_model_path || !new_model_path[0]) return -10;')
                new_lines.append('    ')
                new_lines.append('    /* Libera o modelo atual */')
                new_lines.append('    orn_free();')
                new_lines.append('    ')
                new_lines.append('    /* Carrega o novo modelo */')
                new_lines.append('    return orn_init(new_model_path, n_ctx, n_threads);')
                new_lines.append('}')
                added = True
                in_orn_free = False
                found_orn_free_start = False
                continue
        
        new_lines.append(line)
    
    if not added:
        print("[✗] Não foi possível encontrar posição para inserir orn_reload_model no .c")
        return False
    
    c_path.write_text('\n'.join(new_lines), encoding='utf-8')
    print("[✓] orn_reload_model implementado no .c")
    return True

def rebuild_dll():
    """Rebuild orn.dll with the new function."""
    print("\n[→] Recompilando orn.dll...")
    result = os.system("doxoade metal build")
    if result == 0:
        print("[✓] DLL recompilada com sucesso")
        return True
    else:
        print("[✗] Falha ao recompilar DLL")
        return False

def verify_export():
    """Verify that orn_reload_model is exported."""
    print("\n[→] Verificando exportação...")
    result = os.system('objdump -p native/orn.dll | findstr "orn_reload_model"')
    if result == 0:
        print("[✓] orn_reload_model exportado corretamente")
        return True
    else:
        print("[✗] orn_reload_model não encontrado nos exports")
        return False

def main():
    print("=" * 70)
    print("Aplicando patches do Milestone 6 (Hot-Reload)")
    print("=" * 70)
    
    if not patch_header():
        return 1
    
    if not patch_implementation():
        return 1
    
    if not rebuild_dll():
        return 1
    
    if not verify_export():
        return 1
    
    print("\n" + "=" * 70)
    print("✅ Patches aplicados com sucesso!")
    print("=" * 70)
    print("\nPróximo passo: Implementar reload_model() em llm_bridge_native.py")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
