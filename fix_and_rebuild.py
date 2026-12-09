#!/usr/bin/env python3
"""
Remove duplicação de orn_reload_model e recompila a DLL
"""
from pathlib import Path
import subprocess
import sys

def fix_c_file():
    """Remove a função orn_reload_model duplicada"""
    c_file = Path("native/orn_llama_wrapper.c")
    content = c_file.read_text(encoding='utf-8')
    
    # Contar ocorrências
    count = content.count('int orn_reload_model')
    print(f"Ocorrências de 'int orn_reload_model': {count}")
    
    if count == 0:
        print("❌ Função não encontrada!")
        return False
    
    if count == 1:
        print("✓ Apenas uma ocorrência - arquivo OK")
        return True
    
    # Remover duplicatas - manter apenas a primeira
    print(f"⚠️  Encontradas {count} ocorrências - removendo duplicatas...")
    
    # Encontrar a primeira ocorrência e remover todas as outras
    first_pos = content.find('int orn_reload_model')
    
    # Encontrar o fim da primeira função (próxima função ou fim do arquivo)
    # Procurar por "int orn_" após a primeira ocorrência
    search_start = first_pos + 100  # pular alguns caracteres
    
    # Encontrar próxima função
    next_func = content.find('\nint orn_', search_start)
    if next_func == -1:
        next_func = content.find('\nORN_API int orn_', search_start)
    
    if next_func == -1:
        # Não encontrou próxima função, pegar até o fim
        end_pos = len(content)
    else:
        end_pos = next_func
    
    # Extrair a primeira definição
    first_def_end = end_pos
    
    # Remover todas as outras ocorrências
    lines = content.split('\n')
    new_lines = []
    skip_until_next_func = False
    first_found = False
    brace_count = 0
    
    i = 0
    while i < len(lines):
        line = lines[i]
        
        # Detectar início de orn_reload_model
        if 'int orn_reload_model' in line and not first_found:
            # Esta é a primeira - manter
            first_found = True
            new_lines.append(line)
            # Contar chaves para encontrar o fim da função
            brace_count = line.count('{') - line.count('}')
            i += 1
            while i < len(lines) and brace_count > 0:
                new_lines.append(lines[i])
                brace_count += lines[i].count('{') - lines[i].count('}')
                i += 1
            continue
        
        elif 'int orn_reload_model' in line and first_found:
            # Esta é duplicada - pular até o fim da função
            print(f"  Removendo duplicata na linha {i+1}")
            brace_count = line.count('{') - line.count('}')
            i += 1
            while i < len(lines) and brace_count > 0:
                brace_count += lines[i].count('{') - lines[i].count('}')
                i += 1
            continue
        
        new_lines.append(line)
        i += 1
    
    new_content = '\n'.join(new_lines)
    c_file.write_text(new_content, encoding='utf-8')
    
    # Verificar resultado
    new_count = new_content.count('int orn_reload_model')
    print(f"✓ Após correção: {new_count} ocorrência(s)")
    
    return new_count == 1

def ensure_orn_api():
    """Garante que orn_reload_model tem ORN_API"""
    c_file = Path("native/orn_llama_wrapper.c")
    content = c_file.read_text(encoding='utf-8')
    
    # Verificar se já tem ORN_API
    if 'ORN_API int orn_reload_model' in content:
        print("✓ Função já tem ORN_API")
        return True
    
    # Adicionar ORN_API
    print("⚠️  Adicionando ORN_API à função...")
    content = content.replace(
        'int orn_reload_model',
        'ORN_API int orn_reload_model',
        1  # apenas a primeira ocorrência
    )
    
    c_file.write_text(content, encoding='utf-8')
    print("✓ ORN_API adicionado")
    return True

def rebuild_dll():
    """Recompila a DLL"""
    print("\n🔨 Recompilando DLL...")
    
    # Usar o script de build existente
    build_script = Path("native/build.bat")
    
    if not build_script.exists():
        print("❌ build.bat não encontrado!")
        return False
    
    result = subprocess.run(
        [str(build_script)],
        cwd=build_script.parent,
        capture_output=True,
        text=True
    )
    
    print("STDOUT:")
    print(result.stdout)
    
    if result.stderr:
        print("STDERR:")
        print(result.stderr)
    
    if result.returncode != 0:
        print(f"❌ Build falhou com código {result.returncode}")
        return False
    
    print("✓ DLL compilada com sucesso")
    return True

def verify_export():
    """Verifica se orn_reload_model está exportado"""
    print("\n🔍 Verificando exports da DLL...")
    
    dll_path = Path("native/orn.dll")
    if not dll_path.exists():
        print("❌ DLL não encontrada!")
        return False
    
    # Usar objdump para listar exports
    result = subprocess.run(
        ["objdump", "-p", str(dll_path)],
        capture_output=True,
        text=True
    )
    
    exports = [
        line.strip()
        for line in result.stdout.splitlines()
        if '[ORD' in line and 'orn_' in line
    ]
    
    print(f"Exports encontrados ({len(exports)}):")
    for exp in exports:
        print(f"  {exp}")
    
    if 'orn_reload_model' in result.stdout:
        print("\n✅ orn_reload_model está exportado!")
        return True
    else:
        print("\n❌ orn_reload_model NÃO está exportado!")
        return False

def main():
    print("=" * 70)
    print("Correção e Recompilação do orn_reload_model")
    print("=" * 70)
    
    # Passo 1: Corrigir arquivo C
    print("\n[1/4] Corrigindo arquivo C...")
    if not fix_c_file():
        print("❌ Falha ao corrigir arquivo C")
        return 1
    
    # Passo 2: Garantir ORN_API
    print("\n[2/4] Verificando ORN_API...")
    if not ensure_orn_api():
        print("❌ Falha ao adicionar ORN_API")
        return 1
    
    # Passo 3: Recompilar
    print("\n[3/4] Recompilando DLL...")
    if not rebuild_dll():
        print("❌ Falha na recompilação")
        return 1
    
    # Passo 4: Verificar
    print("\n[4/4] Verificando exportação...")
    if not verify_export():
        print("❌ Função não está exportada")
        return 1
    
    print("\n" + "=" * 70)
    print("✅ SUCESSO! DLL recompilada com orn_reload_model exportado")
    print("=" * 70)
    print("\nAgora teste o comando:")
    print("  orn session")
    print("  > /model smolm-135m")
    print("  > /think conte até 3")
    
    return 0

if __name__ == '__main__':
    sys.exit(main())