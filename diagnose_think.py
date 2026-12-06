#!/usr/bin/env python3
"""
Diagnóstico do comando 'orn think'
Verifica se o handler /think está presente no cli.py
"""
import sys
from pathlib import Path

def main():
    print("=" * 70)
    print("DIAGNÓSTICO: orn think")
    print("=" * 70)
    
    # 1. Verificar se cli.py existe
    cli_path = Path("engine/cli.py")
    if not cli_path.exists():
        print("❌ ERRO: engine/cli.py não encontrado")
        return 1
    print("✓ cli.py encontrado")
    
    # 2. Ler conteúdo
    content = cli_path.read_text(encoding='utf-8')
    
    # 3. Verificar se /think está registrado
    checks = {
        "Handler /think": '"/think "' in content or "'/think '" in content,
        "Função think()": 'def think(' in content or '@cli.command("think")' in content,
        "Import SiCDoxExecutive": 'SiCDoxExecutive' in content,
        "Import process_goal": 'process_goal' in content,
    }
    
    print("\n[1] Verificação de componentes:")
    all_ok = True
    for check, result in checks.items():
        status = "✓" if result else "❌"
        print(f"  {status} {check}")
        if not result:
            all_ok = False
    
    if not all_ok:
        print("\n❌ Componentes faltando. Execute:")
        print("   python -m apply_f55b")
        return 1
    
    # 4. Extrair handler /think
    print("\n[2] Handler /think no REPL:")
    lines = content.splitlines()
    in_think_handler = False
    handler_lines = []
    
    for i, line in enumerate(lines, 1):
        if 'if cmd.startswith("/think "' in line or 'if cmd.startswith(\'/think \'' in line:
            in_think_handler = True
            handler_start = i
        
        if in_think_handler:
            handler_lines.append((i, line))
            if line.strip().startswith('continue') and len(handler_lines) > 5:
                break
            if len(handler_lines) > 50:  # limite de segurança
                break
    
    if not handler_lines:
        print("  ❌ Handler /think não encontrado no REPL")
        print("\n[3] Procurando função think()...")
        
        # Procurar função think() standalone
        for i, line in enumerate(lines, 1):
            if 'def think(' in line or '@cli.command("think")' in line:
                print(f"  ✓ Encontrada linha {i}: {line.strip()[:80]}")
                # Mostrar próximas 10 linhas
                print("\n  Trecho:")
                for j in range(i-1, min(i+15, len(lines)+1)):
                    print(f"    {j:4d} {lines[j-1][:70]}")
                break
        else:
            print("  ❌ Nenhuma função think() encontrada")
        
        return 1
    
    print(f"  ✓ Handler encontrado na linha {handler_start}")
    print("\n[3] Código do handler:")
    for line_num, line in handler_lines[:20]:  # mostrar primeiras 20 linhas
        print(f"  {line_num:4d} {line}")
    
    if len(handler_lines) > 20:
        print(f"  ... ({len(handler_lines) - 20} linhas omitidas)")
    
    # 5. Verificar lógica de dispatch
    print("\n[4] Verificação de lógica:")
    handler_text = '\n'.join(line for _, line in handler_lines)
    
    logic_checks = {
        "Chama process_goal": 'process_goal' in handler_text or 'ex.' in handler_text,
        "Define intent": 'intent="think"' in handler_text or "intent='think'" in handler_text,
        "Usa raw_input": 'raw_input' in handler_text or 'payload' in handler_text,
    }
    
    logic_ok = True
    for check, result in logic_checks.items():
        status = "✓" if result else "❌"
        print(f"  {status} {check}")
        if not result:
            logic_ok = False
    
    if not logic_ok:
        print("\n⚠️  Handler /think encontrado mas com lógica incompleta")
        print("   Execute: python -m apply_f55b")
        return 1
    
    print("\n" + "=" * 70)
    print("✓ Diagnóstico concluído - handler /think está correto")
    print("=" * 70)
    print("\nPróximo passo: testar o comando")
    print("  orn session")
    print("  > /think como fazer um loop em python")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())