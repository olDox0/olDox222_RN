#!/bin/bash
# Pipeline de teste para modelo formatador
# Uso: bash scripts/test_format_pipeline.sh

set -e

echo "=== Pipeline de Teste: Modelo Formatador ==="
echo ""

# 1. Merge
echo "[1/4] Fazendo merge..."
orn models merge python_format_v1 \
  --base models/smolm_sys/SmolLM2-135M-Instruct-F16.gguf \
  --out models/smolm_sys/smollm2-135m-format-v1.gguf \
  --force

echo "✓ Merge concluído"
echo ""

# 2. Import
echo "[2/4] Importando modelo..."
orn models import models/smolm_sys/smollm2-135m-format-v1.gguf \
  --alias smollm2-format-v1 \
  --base SmolLM2-135M-Instruct \
  --quant f16

echo "✓ Modelo importado"
echo ""

# 3. Ativar
echo "[3/4] Ativando modelo..."
orn models use smollm2-format-v1

echo "✓ Modelo ativo"
echo ""

# 4. Teste
echo "[4/4] Testando formatação..."
echo "def potencia(base, exp): return base ** exp" > teste_format.py

orn diff teste_format.py \
  -i "adicione type hints, docstring e self-test com assert" \
  --verify-ast \
  --apply \
  --max-retries 2 \
  -v

echo ""
echo "=== Resultado ==="
cat teste_format.py
echo ""

# Limpeza
rm -f teste_format.py teste_format.py.bak

echo "✓ Teste concluído"
