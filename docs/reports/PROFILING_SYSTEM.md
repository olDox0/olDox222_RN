# Sistema de Profiling do Pipeline de Treino ORN

## 🎯 Objetivo

Identificar e resolver gargalos no pipeline de treino do ORN através de profiling abrangente (código Python + sistema).

## 📦 Scripts Incluídos

### Profiling
1. **`scripts/quick_profile.py`** - Profiling rápido (2-5 min)
2. **`scripts/profile_training.py`** - Profiling completo com cProfile (10-15 min)
3. **`scripts/profile_system.py`** - Profiling de sistema (contínuo)

### Análise e Otimização
4. **`scripts/analyze_bottlenecks.py`** - Análise automatizada com recomendações
5. **`scripts/optimize_training.py`** - Otimização automática de configurações
6. **`scripts/compare_profiles.py`** - Comparação antes/depois
7. **`scripts/generate_profiling_report.py`** - Geração de relatório final

### Documentação
8. **`scripts/PROFILING_GUIDE.md`** - Guia completo de profiling
9. **`scripts/README_PROFILING.md`** - README detalhado dos scripts
10. **`docs/troubleshooting/training_bottlenecks.md`** - Documentação de gargalos

## 🚀 Quick Start

### 1. Profiling Rápido
```bash
python scripts/quick_profile.py
```

### 2. Análise Automatizada
```bash
python scripts/analyze_bottlenecks.py
```

### 3. Otimização Automática
```bash
python scripts/optimize_training.py
```

### 4. Treino Otimizado
```bash
orn train lora optimized_run --config configs/optimized_train_config.json
```

### 5. Validação
```bash
# Backup
cp -r telemetry telemetry_before

# Re-execute profiling
python scripts/quick_profile.py

# Compare
python scripts/compare_profiles.py telemetry_before telemetry
```

## 📊 Fluxo Completo

```bash
# Sessão completa de profiling
bash scripts/example_profiling_session.sh
```

Ou passo a passo:

```bash
# 1. Profiling rápido
python scripts/quick_profile.py

# 2. Profiling de sistema (em background)
python scripts/profile_system.py &

# 3. Treino de teste
orn train lora profile_test \
    --data data/processed/python_format_v1 \
    --base HuggingFaceTB/SmolLM2-135M-Instruct \
    --rank 8 --alpha 16 \
    --epochs 1 \
    --batch-size 1 \
    --max-length 256

# 4. Análise
python scripts/analyze_bottlenecks.py

# 5. Otimização
python scripts/optimize_training.py

# 6. Relatório final
python scripts/generate_profiling_report.py
```

## 🎯 Gargalos Comuns e Soluções

### 1. Dataset Lento (>30s)
**Sintoma:** Fase de dataset > 30s  
**Solução:** Pré-tokenizar e salvar em disco
```python
# Pré-processe uma vez
tokenized = tokenize_dataset(train_data)
tokenized.save_to_disk("data/tokenized_v1")

# Carregue rapidamente
from datasets import load_from_disk
tokenized = load_from_disk("data/tokenized_v1")
```

### 2. Memória Alta (>8GB)
**Sintoma:** Pico de memória > 8GB  
**Solução:** Reduzir batch_size e habilitar gradient_checkpointing
```python
config = {
    "batch_size": 1,
    "gradient_accumulation_steps": 4,
    "gradient_checkpointing": True,
    "max_length": 256
}
```

### 3. CPU Saturada (>80%)
**Sintoma:** CPU média > 80%  
**Solução:** Aumentar num_workers e usar torch.compile()
```python
dataloader = DataLoader(dataset, num_workers=4, prefetch_factor=2)
model = torch.compile(model)  # PyTorch 2.0+
```

### 4. I/O Alto (>100 MB/s)
**Sintoma:** Taxa de I/O > 100 MB/s  
**Solução:** Usar SSD, reduzir save_steps
```python
config = {
    "save_steps": 1000,  # em vez de 500
    "logging_steps": 100
}
```

## 📈 Thresholds

### Tempos de Fase
| Fase | Threshold | Ação |
|------|-----------|------|
| Import | 10s | Lazy imports |
| Dataset | 30s | Pré-processar |
| Tokenizer | 5s | Cache |
| Modelo | 60s | Quantizar |
| LoRA | 10s | Reduzir rank |

### Recursos do Sistema
| Métrica | Threshold | Ação |
|---------|-----------|------|
| Memória | 8GB | Reduzir batch |
| Swap | 20% | Liberar RAM |
| CPU | 80% | Paralelizar |
| Disco | 90% | Usar SSD |

## 📝 Documentação de Findings

Após cada análise, documente em `docs/troubleshooting/training_bottlenecks.md`:

```markdown
## Finding: [Nome do Gargalo]

**Data:** YYYY-MM-DD  
**Hardware:** [specs]  
**Dataset:** [nome]

**Problema:**
- Sintoma: [descrição]
- Causa: [análise]

**Solução:**
- Otimização: [descrição]
- Resultado: [métrica antes → depois]

**Ganho:** X% mais rápido
```

## 🔧 Ferramentas Avançadas

### PyTorch Profiler
```python
from torch.profiler import profile, ProfilerActivity

with profile(
    activities=[ProfilerActivity.CPU],
    record_shapes=True,
    profile_memory=True
) as prof:
    # código de treino
    pass

print(prof.key_averages().table(sort_by="cpu_time_total", row_limit=20))
```

### TensorBoard
```python
from torch.utils.tensorboard import SummaryWriter

writer = SummaryWriter('runs/experiment1')
writer.add_scalar('Loss/train', loss, epoch)
writer.close()
```

## ✅ Checklist

- [ ] Rodar `quick_profile.py`
- [ ] Identificar fase mais lenta
- [ ] Rodar `profile_training.py` na fase problemática
- [ ] Analisar top funções
- [ ] Rodar `profile_system.py` durante treino
- [ ] Verificar I/O, memória, CPU
- [ ] Rodar `analyze_bottlenecks.py`
- [ ] Implementar recomendações
- [ ] Re-executar profiling
- [ ] Comparar resultados
- [ ] Documentar findings

## 📚 Referências

- [PyTorch Profiling](https://pytorch.org/tutorials/recipes/recipes/profiler_recipe.html)
- [HuggingFace Performance](https://huggingface.co/docs/transformers/perf_train_gpu_one)
- [Python Profiling](https://docs.python.org/3/library/profile.html)
- [Linux Performance](https://www.brendangregg.com/linuxperf.html)

## 🎓 Exemplos de Uso

### Exemplo 1: Dataset Lento
```bash
# Problema identificado
python scripts/analyze_bottlenecks.py
# Output: Dataset: 65.23s (threshold: 30s) ⚠️

# Solução automática
python scripts/optimize_training.py
# Output: Configuração otimizada gerada

# Validação
python scripts/compare_profiles.py telemetry_before telemetry
# Output: Melhoria de 87% no tempo de dataset
```

### Exemplo 2: Memória Alta
```bash
# Problema identificado
python scripts/profile_system.py
# Output: Pico de memória: 12.5GB (threshold: 8GB) ⚠️

# Solução
python scripts/optimize_training.py
# Output: batch_size reduzido, gradient_checkpointing habilitado

# Validação
python scripts/quick_profile.py
# Output: Pico de memória: 6.2GB ✅
```

## 🐛 Troubleshooting

### Profiling não encontra arquivos
```bash
# Verifique se os scripts foram executados
ls telemetry/quick_profile/
ls telemetry/system_profile/

# Se não existirem, execute os scripts
python scripts/quick_profile.py
python scripts/profile_system.py
```

### Otimizações não são aplicadas
```bash
# Verifique se há gargalos identificados
python scripts/analyze_bottlenecks.py

# Se não houver gargalos, o sistema não gera otimizações
# Isso é esperado se o pipeline já está otimizado
```

### Comparação falha
```bash
# Verifique se ambos os diretórios existem
ls telemetry_before/
ls telemetry/

# Se telemetry_before não existir, crie um backup
cp -r telemetry telemetry_before
```

## 📞 Suporte

Se encontrar problemas não cobertos:
1. Documente em `docs/troubleshooting/training_bottlenecks.md`
2. Abra issue com:
   - Hardware specs
   - Output dos scripts de profiling
   - Descrição do problema
   - Tentativas de solução

## 📄 Licença

Este sistema de profiling é parte do projeto ORN e segue a mesma licença.

---

# 🚀 Quick Reference - Profiling do Treino ORN

## ⚡ Comandos Essenciais

```bash
# 1. Profiling rápido (2-5 min)
python scripts/quick_profile.py

# 2. Análise automatizada
python scripts/analyze_bottlenecks.py

# 3. Otimização automática
python scripts/optimize_training.py

# 4. Treino otimizado
orn train lora optimized_run --config configs/optimized_train_config.json

# 5. Comparar resultados
python scripts/compare_profiles.py telemetry_before telemetry
```

## 🎯 Gargalos Comuns

| Problema | Sintoma | Solução |
|----------|---------|---------|
| Dataset lento | >30s | Pré-tokenizar e salvar |
| Memória alta | >8GB | batch_size=1, gradient_checkpointing |
| CPU saturada | >80% | num_workers=4, torch.compile() |
| I/O alto | >100MB/s | Usar SSD, save_steps=1000 |

## 📊 Thresholds

```
Import:      10s  | Dataset:    30s  | Tokenizer:   5s
Modelo:      60s  | LoRA:       10s  | Total:     <120s

Memória:      8GB | Swap:      20%  | CPU:        80%
Disco:       100MB/s
```

## 🔧 Configuração Otimizada Típica

```json
{
  "batch_size": 1,
  "gradient_accumulation_steps": 4,
  "max_length": 256,
  "gradient_checkpointing": true,
  "num_workers": 4,
  "save_steps": 1000
}
```

## 📝 Documentação

- **Guia completo:** `scripts/PROFILING_GUIDE.md`
- **README detalhado:** `scripts/README_PROFILING.md`
- **Gargalos:** `docs/troubleshooting/training_bottlenecks.md`
- **Quick ref:** `PROFILING_QUICK_REFERENCE.md` (este arquivo)

## ✅ Checklist Rápido

- [ ] Rodar `quick_profile.py`
- [ ] Rodar `analyze_bottlenecks.py`
- [ ] Implementar otimizações
- [ ] Re-executar profiling
- [ ] Documentar findings

## 🎓 Fluxo de Trabalho

```
1. Profile → 2. Analise → 3. Otimize → 4. Valide → 5. Documente
   ↓            ↓           ↓           ↓           ↓
quick.py    analyze.py   optimize.py  compare.py  bottlenecks.md
```

## 📞 Suporte

Problemas? Documente em `docs/troubleshooting/training_bottlenecks.md`

---

**Versão:** 1.0 | **Atualizado:** 2026-12-31
