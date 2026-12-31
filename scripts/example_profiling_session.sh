#!/bin/bash
# Sessão exemplo de profiling completo

echo "========================================================================"
echo "SESSÃO EXEMPLO: Profiling Completo do Pipeline de Treino ORN"
echo "========================================================================"
echo ""

# Passo 1: Backup do estado atual
echo "[PASSO 1] Fazendo backup do estado atual..."
if [ -d "telemetry_before" ]; then
    echo "⚠️  telemetry_before já existe. Removendo..."
    rm -rf telemetry_before
fi
cp -r telemetry telemetry_before 2>/dev/null || echo "Primeira execução - sem backup"
echo "✅ Backup concluído"
echo ""

# Passo 2: Profiling rápido
echo "[PASSO 2] Executando profiling rápido..."
python scripts/quick_profile.py
echo ""

# Passo 3: Profiling de sistema (em background)
echo "[PASSO 3] Iniciando profiling de sistema..."
python scripts/profile_system.py &
PROFILE_PID=$!
echo "✅ Profiling de sistema iniciado (PID: $PROFILE_PID)"
echo ""

# Passo 4: Treino de teste
echo "[PASSO 4] Executando treino de teste..."
echo "Isso permitirá que o profiling de sistema colete dados..."
echo ""
echo "⚠️  ATENÇÃO: Este é um treino rápido apenas para profiling"
echo "   Para treino real, use: orn train lora ..."
echo ""

# Treino rápido (1 epoch, batch pequeno)
orn train lora profile_test \
    --data data/processed/python_format_v1 \
    --base HuggingFaceTB/SmolLM2-135M-Instruct \
    --rank 8 --alpha 16 \
    --epochs 1 \
    --batch-size 1 \
    --max-length 256 \
    --lr 1e-5 \
    --patience 1

echo ""
echo "✅ Treino de teste concluído"
echo ""

# Passo 5: Parar profiling de sistema
echo "[PASSO 5] Parando profiling de sistema..."
kill $PROFILE_PID 2>/dev/null
wait $PROFILE_PID 2>/dev/null
echo "✅ Profiling de sistema parado"
echo ""

# Passo 6: Análise automatizada
echo "[PASSO 6] Executando análise automatizada..."
python scripts/analyze_bottlenecks.py
echo ""

# Passo 7: Otimização
echo "[PASSO 7] Gerando otimizações..."
python scripts/optimize_training.py
echo ""

# Passo 8: Resumo
echo "========================================================================"
echo "RESUMO DA SESSÃO"
echo "========================================================================"
echo ""
echo "Arquivos gerados:"
echo "  - telemetry/quick_profile/quick_profile_*.txt"
echo "  - telemetry/system_profile/system_profile_*.json"
echo "  - telemetry/system_profile/system_profile_*.txt"
echo "  - configs/optimized_train_config.json"
echo ""
echo "Próximos passos:"
echo "  1. Revise as otimizações em configs/optimized_train_config.json"
echo "  2. Execute treino otimizado:"
echo "     orn train lora optimized_run --config configs/optimized_train_config.json"
echo "  3. Re-execute profiling para validar melhorias"
echo "  4. Compare com:"
echo "     python scripts/compare_profiles.py telemetry_before telemetry"
echo ""
echo "Documentação:"
echo "  - scripts/PROFILING_GUIDE.md"
echo "  - scripts/README_PROFILING.md"
echo "  - docs/troubleshooting/training_bottlenecks.md"
echo ""
echo "========================================================================"
