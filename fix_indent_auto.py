#!/usr/bin/env python3
"""
Corrige automaticamente o bug de indentação no llm_bridge.py linha 1085
Bug: faltando 'pass' após 'except SomeException as e:'
"""
import sys
from pathlib import Path

def fix_indent_issue():
    llm_bridge_path = Path("engine/core/llm_bridge.py")
    
    if not llm_bridge_path.exists():
        print(f"❌ Erro: {llm_bridge_path} não encontrado")
        return False
    
    print(f"📖 Lendo {llm_bridge_path}...")
    with open(llm_bridge_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    print(f"📊 Arquivo tem {len(lines)} linhas")
    
    # Verificar se a correção já foi aplicada (procurar por 'pass' após linha 1084)
    if len(lines) > 1085:
        line_1084 = lines[1083]  # índice 1083 = linha 1084
        line_1085 = lines[1084]  # índice 1084 = linha 1085
        line_1086 = lines[1085] if len(lines) > 1085 else ""
        
        print(f"\n🔍 Verificando linhas 1084-1086:")
        print(f"  Linha 1084: {line_1084.rstrip()}")
        print(f"  Linha 1085: {line_1085.rstrip()}")
        print(f"  Linha 1086: {line_1086.rstrip()}")
        
        # Verificar se é o padrão problemático
        if "except" in line_1084 and "as e:" in line_1084:
            # Verificar se a próxima linha tem indentação correta
            if line_1085.strip() and not line_1085.startswith(" " * 12):
                print("\n⚠️  Bug detectado: falta 'pass' após except")
                
                # Inserir 'pass' com indentação correta (12 espaços)
                lines.insert(1084, " " * 12 + "pass\n")
                
                # Salvar arquivo
                print("💾 Salvando correção...")
                with open(llm_bridge_path, 'w', encoding='utf-8') as f:
                    f.writelines(lines)
                
                print("✅ Correção aplicada com sucesso!")
            else:
                print("✅ Correção já foi aplicada anteriormente")
        else:
            print("⚠️  Padrão esperado não encontrado na linha 1084")
            print("   Verificando se há problemas de indentação em outras linhas...")
    
    # Verificar sintaxe
    print("\n🔍 Verificando sintaxe do arquivo...")
    import subprocess
    result = subprocess.run(
        [sys.executable, "-m", "py_compile", str(llm_bridge_path)],
        capture_output=True,
        text=True
    )
    
    if result.returncode == 0:
        print("✅ Sintaxe OK!")
        return True
    else:
        print("❌ Erro de sintaxe:")
        print(result.stderr)
        return False

if __name__ == "__main__":
    success = fix_indent_issue()
    sys.exit(0 if success else 1)