#!/usr/bin/env python3
"""
Diagnóstico Milestone 6 — Hot-Reload
Verifica se orn_reload_model está implementado e exportado corretamente.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def check_c_code():
    """Verifica se orn_reload_model está no código C."""
    print("=" * 70)
    print("[1] Verificando código C (native/orn_llama_wrapper.c)")
    print("=" * 70)
    
    c_file = ROOT / "native" / "orn_llama_wrapper.c"
    h_file = ROOT / "native" / "orn_llama_wrapper.h"
    
    if not c_file.exists():
        print(f"❌ Arquivo não encontrado: {c_file}")
        return False
    
    c_content = c_file.read_text(encoding='utf-8')
    h_content = h_file.read_text(encoding='utf-8') if h_file.exists() else ""
    
    # Verificar se orn_reload_model está declarado no header
    has_decl_h = "orn_reload_model" in h_content
    print(f"  {'✓' if has_decl_h else '✗'} Declaração em orn_llama_wrapper.h: {has_decl_h}")
    
    # Verificar se orn_reload_model está implementado no .c
    has_impl_c = "orn_reload_model" in c_content
    print(f"  {'✓' if has_impl_c else '✗'} Implementação em orn_llama_wrapper.c: {has_impl_c}")
    
    # Verificar se tem ORN_API na implementação
    has_orn_api = "ORN_API" in c_content and "orn_reload_model" in c_content
    print(f"  {'✓' if has_orn_api else '✗'} Usa ORN_API (export): {has_orn_api}")
    
    # Verificar se chama orn_free e orn_init
    calls_free = "orn_free()" in c_content
    calls_init = "orn_init(" in c_content
    print(f"  {'✓' if calls_free else '✗'} Chama orn_free(): {calls_free}")
    print(f"  {'✓' if calls_init else '✗'} Chama orn_init(): {calls_init}")
    
    return has_decl_h and has_impl_c and has_orn_api

def check_dll_exports():
    """Verifica se orn_reload_model está exportado na DLL."""
    print("\n" + "=" * 70)
    print("[2] Verificando exports da DLL (native/orn.dll)")
    print("=" * 70)
    
    dll_path = ROOT / "native" / "orn.dll"
    if not dll_path.exists():
        print(f"❌ DLL não encontrada: {dll_path}")
        return False
    
    # Usar objdump para listar exports
    result = subprocess.run(
        ["objdump", "-p", str(dll_path)],
        capture_output=True,
        text=True,
        cwd=ROOT
    )
    
    if result.returncode != 0:
        print(f"❌ objdump falhou: {result.stderr}")
        return False
    
    # Procurar orn_reload_model
    has_export = "orn_reload_model" in result.stdout
    
    # Listar todos os exports orn_*
    exports = [line.strip() for line in result.stdout.splitlines() if "orn_" in line and "[" in line]
    print(f"  Exports encontrados: {len(exports)}")
    for exp in exports[:10]:  # mostrar primeiros 10
        print(f"    {exp}")
    if len(exports) > 10:
        print(f"    ... e mais {len(exports) - 10}")
    
    print(f"\n  {'✓' if has_export else '✗'} orn_reload_model exportado: {has_export}")
    
    return has_export

def force_rebuild():
    """Força recompilação da DLL."""
    print("\n" + "=" * 70)
    print("[3] Forçando recompilação")
    print("=" * 70)
    
    # Deletar DLL antiga
    dll_path = ROOT / "native" / "orn.dll"
    if dll_path.exists():
        dll_path.unlink()
        print(f"  ✓ DLL antiga removida: {dll_path}")
    
    # Recompilar
    print("\n  Compilando com doxoade metal...")
    result = subprocess.run(
        ["doxoade", "metal", "build"],
        cwd=ROOT,
        capture_output=False
    )
    
    return result.returncode == 0

def test_hot_reload():
    """Testa hot-reload via ctypes."""
    print("\n" + "=" * 70)
    print("[4] Testando hot-reload via ctypes")
    print("=" * 70)
    
    try:
        import ctypes
        dll_path = ROOT / "native" / "orn.dll"
        lib = ctypes.CDLL(str(dll_path))
        
        # Verificar se a função existe
        if not hasattr(lib, 'orn_reload_model'):
            print("  ✗ orn_reload_model não encontrado na DLL")
            return False
        
        print("  ✓ orn_reload_model encontrado na DLL")
        
        # Configurar assinatura
        lib.orn_reload_model.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        lib.orn_reload_model.restype = ctypes.c_int
        
        print("  ✓ Assinatura configurada")
        
        # Tentar chamar (vai falhar porque não tem modelo carregado, mas deve retornar erro)
        try:
            rc = lib.orn_reload_model(b"invalid_model.gguf", 2048, 2)
            print(f"  ✓ Chamada retornou: {rc} (esperado != 0 pois modelo não existe)")
            return rc != 0  # Deve retornar erro
        except Exception as e:
            print(f"  ✗ Erro na chamada: {e}")
            return False
        
    except Exception as e:
        print(f"  ✗ Erro ao carregar DLL: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    print("DIAGNÓSTICO MILESTONE 6 — Model Hot-Reload\n")
    
    # Passo 1: Verificar código C
    code_ok = check_c_code()
    
    # Passo 2: Verificar DLL
    dll_ok = check_dll_exports()
    
    # Se código está OK mas DLL não tem export, recompilar
    if code_ok and not dll_ok:
        print("\n⚠️  Código C está correto, mas DLL não tem export.")
        print("   Provavelmente o Metal usou cache. Forçando recompilação...\n")
        if force_rebuild():
            dll_ok = check_dll_exports()
    
    # Passo 3: Testar hot-reload
    test_ok = False
    if dll_ok:
        test_ok = test_hot_reload()
    
    # Resultado final
    print("\n" + "=" * 70)
    print("RESULTADO FINAL")
    print("=" * 70)
    print(f"  {'✓' if code_ok else '✗'} Código C implementado")
    print(f"  {'✓' if dll_ok else '✗'} DLL exportado corretamente")
    print(f"  {'✓' if test_ok else '✗'} Hot-reload funcional")
    
    if code_ok and dll_ok and test_ok:
        print("\n✅ MILESTONE 6 VALIDADO")
        return 0
    else:
        print("\n❌ FALHAS DETECTADAS")
        if not code_ok:
            print("\n  → AÇÃO: Adicionar orn_reload_model em:")
            print("     - native/orn_llama_wrapper.h (declaração)")
            print("     - native/orn_llama_wrapper.c (implementação)")
        if not dll_ok:
            print("\n  → AÇÃO: Recompilar DLL (doxoade metal build)")
        if not test_ok:
            print("\n  → AÇÃO: Verificar assinatura ctypes")
        return 1

if __name__ == "__main__":
    sys.exit(main())
