# Guia de Profiling do Pipeline de Treino

## Visão Geral

Este guia explica como identificar e resolver gargalos no pipeline de treino do ORN.

## Scripts Disponíveis

### 1. `quick_profile.py` - Profiling Rápido
**Tempo:** ~2-5 minutos  
**Uso:** Identificar gargalos principais

```bash
python scripts/quick_profile.py
```

**Output:**
- Tempo de cada fase (import, dataset, tokenizer, modelo, LoRA)
- Top 20 funções mais lentas
- Relatório em `telemetry/quick_profile/`

**Quando usar:**
- Primeira análise
- Comparação rápida entre configurações
- Identificar fase mais lenta

### 2. `profile_training.py` - Profiling Completo
**Tempo:** ~10-15 minutos  
**Uso:** Análise detalhada com cProfile + monitoramento

```bash
python scripts/profile_training.py
```

**Output:**
- cProfile de cada fase
- Monitoramento de memória (RAM)
- Monitoramento de CPU
- Monitoramento de I/O
- Timeline de execução
- Relatório em `telemetry/training_profile/`

**Quando usar:**
- Análise profunda
- Identificar funções específicas lentas
- Monitorar uso de recursos

### 3. `profile_system.py` - Profiling de Sistema
**Tempo:** Contínuo (Ctrl+C para parar)  
**Uso:** Identificar gargalos externos (I/O, memória, swap)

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

**Quando usar:**
- Suspeita de gargalo de hardware
- Problemas de performance não explicados pelo código
- Otimização de recursos do sistema

### 4. `analyze_bottlenecks.py` - Análise Automatizada
**Tempo:** Instantâneo  
**Uso:** Analisar resultados e gerar recomendações

```bash
python scripts/analyze_bottlenecks.py
```

**Output:**
- Comparação com thresholds
- Identificação de gargalos críticos
- Recomendações de otimização
- Lista de próximos passos

**Quando usar:**
- Após rodar os scripts de profiling
- Para obter sugestões automáticas
- Para priorizar otimizações

## Fluxo de Trabalho Recomendado

### Passo 1: Profiling Rápido
```bash
python scripts/quick_profile.py
```

Analise o output:
- Qual fase é mais lenta?
- Há algum tempo anormal?

### Passo 2: Profiling Detalhado
Se identificou uma fase problemática:

```bash
python scripts/profile_training.py
```

Analise:
- Quais funções dentro da fase são lentas?
- Há uso excessivo de memória?
- CPU está saturada?

### Passo 3: Profiling de Sistema
Se suspeita de gargalo externo:

```bash
python scripts/profile_system.py
# Deixe rodando durante o treino
# Ctrl+C para parar
```

Analise:
- Disco está em 100%?
- Swap está sendo usado?
- CPU está ociosa?

### Passo 4: Análise Automatizada
```bash
python scripts/analyze_bottlenecks.py
```

Siga as recomendações geradas.

### Passo 5: Otimização e Validação
1. Implemente as otimizações sugeridas
2. Re-execute o profiling
3. Compare resultados
4. Documente em `docs/troubleshooting/training_bottlenecks.md`

## Exemplos de Uso

### Exemplo 1: Dataset Lento

**Problema:** Fase de dataset leva 60s (threshold: 30s)

**Solução:**
```python
# Antes (lento)
builder = DatasetBuilder("python_format_v1")
train_data, val_data = builder.load()

# Depois (rápido)
# Pré-processe uma vez
builder = DatasetBuilder("python_format_v1")
train_data, val_data = builder.load()
tokenized = tokenize_dataset(train_data)
tokenized.save_to_disk("data/tokenized_v1")

# Nas próximas execuções
from datasets import load_from_disk
tokenized = load_from_disk("data/tokenized_v1")
```

### Exemplo 2: Memória Alta

**Problema:** Pico de 12GB de RAM (threshold: 8GB)

**Solução:**
```python
# Antes
config = TrainConfig(
    batch_size=4,
    max_length=512
)

# Depois
config = TrainConfig(
    batch_size=1,
    gradient_accumulation_steps=4,
    max_length=384,
    gradient_checkpointing=True
)
```

### Exemplo 3: CPU Saturada

**Problema:** CPU em 100% em um core

**Solução:**
```python
# Antes
dataloader = DataLoader(dataset, num_workers=0)

# Depois
dataloader = DataLoader(
    dataset,
    num_workers=4,  # ou 2x número de cores
    prefetch_factor=2,
    pin_memory=True  # se usando GPU
)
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

### Intel VTune / AMD uProf
Para análise profunda de CPU:
- Cache misses
- Branch mispredictions
- Vectorization opportunities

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
- [ ] Comparar resultados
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
