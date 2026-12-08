#!/usr/bin/env python3
"""
Remove a duplicação de orn_reload_model no wrapper C e recompila a DLL.
"""
import subprocess
from pathlib import Path

WRAPPER_C = Path("native/orn_llama_wrapper.c")

# Ler o arquivo
content = WRAPPER_C.read_text(encoding='utf-8')

# Procurar a segunda definição de orn_reload_model (a que está fora do bloco M5.1)
# Ela aparece após a função orn_free() e antes de orn_init()
# Vamos remover essa definição duplicada

lines = content.split('\n')
new_lines = []
skip_until_closing_brace = False
brace_count = 0
in_duplicate_function = False

for i, line in enumerate(lines):
    # Detectar início da função duplicada (linha ~419)
    # Ela vem após orn_free() e não tem ORN_API
    if ('int orn_reload_model' in line and 
        'ORN_API' not in line and 
        not skip_until_closing_brace and
        i > 400):  # Garantir que estamos na segunda metade do arquivo
        print(f"Linha {i+1}: Encontrada duplicação de orn_reload_model")
        print(f"  {line}")
        skip_until_closing_brace = True
        brace_count = 0
        in_duplicate_function = True
        continue
    
    if skip_until_closing_brace:
        brace_count += line.count('{') - line.count('}')
        if brace_count <= 0 and '{' in ''.join(lines[i-5:i+1]):
            # Fechamos a função duplicada
            skip_until_closing_brace = False
            in_duplicate_function = False
            print(f"Linha {i+1}: Fim da função duplicada")
            continue
        continue
    
    new_lines.append(line)

# Escrever de volta
new_content = '\n'.join(new_lines)
WRAPPER_C.write_text(new_content, encoding='utf-8')

print("\n✓ Duplicação removida")
print(f"✓ Arquivo salvo: {WRAPPER_C}")

# Verificar se ainda existe apenas uma definição
remaining_count = new_content.count('int orn_reload_model')
print(f"✓ Definições restantes: {remaining_count}")

if remaining_count != 1:
    print("⚠️  ERRO: Número inesperado de definições")
    exit(1)

# Recompilar
print("\n[1/3] Recompilando DLL...")
result = subprocess.run(
    ["doxoade", "metal", "build", "--force"],
    capture_output=True,
    text=True
)

if result.returncode != 0:
    print("❌ Falha na compilação:")
    print(result.stderr)
    exit(1)

print("✓ DLL compilada com sucesso")

# Verificar export
print("\n[2/3] Verificando exports...")
result = subprocess.run(
    ["objdump", "-p", "native/orn.dll"],
    capture_output=True,
    text=True
)

if "orn_reload_model" in result.stdout:
    print("✓ orn_reload_model exportado")
else:
    print("❌ orn_reload_model NÃO encontrado nos exports")
    print("\nExports encontrados:")
    for line in result.stdout.split('\n'):
        if 'orn_' in line:
            print(f"  {line}")
    exit(1)

print("\n[3/3] Pronto para teste de hot-reload!")
print("\nPróximo passo:")
print("  python test_m6_reload.py")
