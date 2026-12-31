# Sistema de Profiling do Pipeline de Treino ORN

## Visão Geral

Este sistema completo de profiling identifica e resolve gargalos no pipeline de treino do ORN, cobrindo tanto código Python quanto recursos do sistema.

## Scripts Incluídos

### 1. `quick_profile.py` ⚡
**Propósito:** Profiling rápido para identificar gargalos principais  
**Tempo:** ~2-5 minutos  
**Uso:** Primeira análise

```bash
python scripts/quick_profile.py
```

**Output:**
- Tempo de cada fase (import, dataset, tokenizer, modelo, LoRA)
- Top 20 funções mais lentas (cProfile)
- Relatório em `telemetry/quick_profile/`

### 2. `profile_training.py` 🔍
**Propósito:** Profiling completo com monitoramento de recursos  
**Tempo:** ~10-15 minutos  
**Uso:** Análise detalhada

```bash
python scripts/profile_training.py
```

**Output:**
- cProfile de cada fase
- Monitoramento de memória (RAM) em tempo real
- Monitoramento de CPU
- Monitoramento de I/O
- Timeline de execução
- Relatório em `telemetry/training_profile/`

### 3. `profile_system.py` 💻
**Propósito:** Profiling de nível de sistema  
**Tempo:** Contínuo (Ctrl+C para parar)  
**Uso:** Identificar gargalos externos

```bash
python scripts/profile_system.py
```

**Output:**
- I/O do disco (leitura/escrita)
- Uso de CPU por core
- Memória e swap
- Context switches
- Network I/O
- Relatório em `telemetry/system_profile/`

### 4. `analyze_bottlenecks.py` 🎯
**Propósito:** Análise automatizada com recomendações  
**Tempo:** Instantâneo  
**Uso:** Após rodar os scripts de profiling

```bash
python scripts/analyze_bottlenecks.py
```

**Output:**
- Comparação com thresholds
- Identificação de gargalos críticos
- Recomendações de otimização
- Lista de próximos passos

### 5. `optimize_training.py` 🚀
**Propósito:** Otimização automática baseada em profiling  
**Tempo:** Instantâneo  
**Uso:** Aplicar otimizações automaticamente

```bash
python scripts/optimize_training.py
```

**Output:**
- Configurações otimizadas
- Arquivo `configs/optimized_train_config.json`
- Comandos para executar treino otimizado

### 6. `compare_profiles.py` 📊
**Propósito:** Comparar perfis antes e depois de otimizações  
**Tempo:** Instantâneo  
**Uso:** Validar melhorias

```bash
python scripts/compare_profiles.py telemetry_before telemetry_after
```

**Output:**
- Comparação de tempos por fase
- Comparação de métricas do sistema
- Percentual de melhoria
- Resumo e recomendações

## Fluxo de Trabalho Recomendado

### Passo 1: Profiling Inicial
```bash
# Profiling rápido
python scripts/quick_profile.py

# Profiling de sistema (deixe rodando durante o treino)
python scripts/profile_system.py
# Ctrl+C para parar
```

### Passo 2: Análise
```bash
# Análise automatizada
python scripts/analyze_bottlenecks.py
```

### Passo 3: Otimização
```bash
# Otimização automática
python scripts/optimize_training.py
```

### Passo 4: Treino Otimizado
```bash
# Use a configuração gerada
orn train lora optimized_run --config configs/optimized_train_config.json
```

### Passo 5: Validação
```bash
# Copie telemetry para telemetry_before
cp -r telemetry telemetry_before

# Re-execute profiling
python scripts/quick_profile.py
python scripts/profile_system.py

# Compare resultados
python scripts/compare_profiles.py telemetry_before telemetry
```

## Exemplos de Uso

### Exemplo 1: Dataset Lento

**Problema identificado:**
```
📊 Dataset: 65.23s (threshold: 30s) ⚠️
```

**Solução automática:**
```python
# Antes
builder = DatasetBuilder("python_format_v1")
train_data, val_data = builder.load()

# Depois (otimizado)
builder = DatasetBuilder("python_format_v1")
train_data, val_data = builder.load()
tokenized = tokenize_dataset(train_data)
tokenized.save_to_disk("data/tokenized_v1")

# Nas próximas execuções
from datasets import load_from_disk
tokenized = load_from_disk("data/tokenized_v1")
```

### Exemplo 2: Memória Alta

**Problema identificado:**
```
💾 Pico de memória: 12.5GB (threshold: 8GB) ⚠️
```

**Solução automática:**
```python
# Configuração otimizada gerada
{
    "batch_size": 1,
    "gradient_accumulation_steps": 4,
    "max_length": 256,
    "gradient_checkpointing": true
}
```

### Exemplo 3: CPU Saturada

**Problema identificado:**
```
🔥 CPU média: 95% (threshold: 80%) ⚠️
```

**Solução automática:**
```python
# Configuração otimizada gerada
{
    "num_workers": 4,
    "prefetch_factor": 2,
    "pin_memory": true
}
```

## Thresholds e Métricas

### Tempos de Fase (segundos)
| Fase | Threshold | Ação se exceder |
|------|-----------|-----------------|
| Import | 10s | Lazy imports |
| Dataset | 30s | Pré-processar e salvar |
| Tokenizer | 5s | Cache do tokenizer |
| Modelo | 60s | Usar modelo quantizado |
| LoRA | 10s | Reduzir rank/alpha |

### Recursos do Sistema
| Métrica | Threshold | Ação se exceder |
|---------|-----------|-----------------|
| Memória | 8GB | Reduzir batch_size |
| Swap | 20% | Fechar outros programas |
| CPU | 80% | Otimizar código ou usar GPU |
| Disco | 90% | Usar SSD, reduzir I/O |

## Interpretação de Resultados

### cProfile Output
```
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
      100    5.234    0.052   45.678    0.457 train.py:123(training_step)
```

- **tottime alto**: Função é lenta por si só → otimize o código
- **cumtime alto**: Função chama outras lentas → otimize subfunções
- **ncalls alto**: Função chamada muitas vezes → considere batching

### Memory Profile Output
```
Line #    Mem usage    Increment   Line Contents
================================================
    10     45.2 MiB     45.2 MiB   @profile
    11                             def load_model():
    12    512.3 MiB    467.1 MiB       model = AutoModel.from_pretrained(...)
```

- **Increment grande**: Alocação grande → considere streaming ou chunks
- **Memória não liberada**: Vazamento → use `del` e `gc.collect()`

### System Profile Output
```
DISK I/O
Total lido: 1500.5 MB
Total escrito: 800.2 MB
```

- **I/O alto**: Gargalo de disco → use SSD, reduza checkpoints
- **Swap alto**: Memória insuficiente → reduza batch_size

## Documentação de Findings

Após cada análise, documente em `docs/troubleshooting/training_bottlenecks.md`:

```markdown
## Finding: Dataset Loading Lento

**Data:** 2026-12-31  
**Hardware:** N2808, 16GB RAM  
**Dataset:** python_format_v1 (300 amostras)

**Problema:**
- Tempo de carregamento: 65s (threshold: 30s)
- Causa: Tokenização em runtime

**Solução:**
- Pré-tokenizar e salvar em disco
- Tempo após otimização: 8s

**Ganho:** 87% mais rápido
```

## Ferramentas Avançadas

### PyTorch Profiler
```python
from torch.profiler import profile, ProfilerActivity

with profile(
    activities=[ProfilerActivity.CPU],
    record_shapes=True,
    profile_memory=True
) as prof:
    # Seu código de treino
    pass

print(prof.key_averages().table(sort_by="cpu_time_total", row_limit=20))
prof.export_chrome_trace("trace.json")
```

### TensorBoard
```python
from torch.utils.tensorboard import SummaryWriter

writer = SummaryWriter('runs/experiment1')
writer.add_scalar('Loss/train', loss, epoch)
writer.add_scalar('Memory/peak', peak_memory, epoch)
writer.close()
```

## Checklist de Otimização

- [ ] Rodar `quick_profile.py`
- [ ] Identificar fase mais lenta
- [ ] Rodar `profile_training.py` na fase problemática
- [ ] Analisar top funções
- [ ] Rodar `profile_system.py` durante treino
- [ ] Verificar I/O, memória, CPU
- [ ] Rodar `analyze_bottlenecks.py`
- [ ] Implementar recomendações
- [ ] Re-executar profiling
- [ ] Comparar resultados com `compare_profiles.py`
- [ ] Documentar findings

## Suporte

Se encontrar gargalos não cobertos:
1. Documente em `docs/troubleshooting/training_bottlenecks.md`
2. Abra issue com:
   - Hardware specs
   - Output dos scripts de profiling
   - Descrição do problema
   - Tentativas de solução

## Referências

- [PyTorch Profiling](https://pytorch.org/tutorials/recipes/recipes/profiler_recipe.html)
- [HuggingFace Performance](https://huggingface.co/docs/transformers/perf_train_gpu_one)
- [Python Profiling](https://docs.python.org/3/library/profile.html)
- [Linux Performance](https://www.brendangregg.com/linuxperf.html)

## Licença

Este sistema de profiling é parte do projeto ORN e segue a mesma licença.
