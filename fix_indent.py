import sys

# Ler o arquivo
with open('engine/core/llm_bridge.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Verificar linhas ao redor de 1084-1085 (índices 1083-1084)
print("=== Linhas 1080-1090 ===")
for i in range(1079, min(1090, len(lines))):
    print(f"{i+1:4d} [{len(lines[i]) - len(lines[i].lstrip()):2d}] {lines[i].rstrip()}")

# Procurar o padrão problemático: except seguido de bloco vazio
# Vamos adicionar um 'pass' se necessário
fixed = False
for i in range(len(lines) - 1):
    line = lines[i]
    next_line = lines[i + 1]
    
    # Se linha atual é 'except ...:' e próxima linha não está indentada corretamente
    if 'except' in line and line.rstrip().endswith(':'):
        # Verificar indentação
        current_indent = len(line) - len(line.lstrip())
        next_indent = len(next_line) - len(next_line.lstrip())
        
        # Se próxima linha tem mesma ou menor indentação, precisa de 'pass'
        if next_indent <= current_indent and next_line.strip() and not next_line.strip().startswith('#'):
            # Inserir um 'pass' com indentação correta
            indent_str = ' ' * (current_indent + 4)
            lines.insert(i + 1, f"{indent_str}pass\n")
            print(f"Corrigido: Adicionado 'pass' após linha {i+1}")
            fixed = True
            break
        # Se próxima linha está vazia ou é só whitespace
        elif not next_line.strip():
            # Procurar próxima linha não vazia
            for j in range(i + 2, min(i + 5, len(lines))):
                if lines[j].strip():
                    next_real_indent = len(lines[j]) - len(lines[j].lstrip())
                    if next_real_indent <= current_indent:
                        # Precisa de 'pass'
                        indent_str = ' ' * (current_indent + 4)
                        lines.insert(i + 1, f"{indent_str}pass\n")
                        print(f"Corrigido: Adicionado 'pass' após linha {i+1} (linha vazia)")
                        fixed = True
                        break
            if fixed:
                break

if not fixed:
    print("Não foi possível corrigir automaticamente. Verificação manual necessária.")
    sys.exit(1)

# Salvar arquivo corrigido
with open('engine/core/llm_bridge.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Arquivo salvo com sucesso!")