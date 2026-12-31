# Guia de Identificação de Gargalos no Treino

## Estratégias de Profiling

### 1. Profiling de Código Python

#### cProfile (padrão)
```bash
python -m cProfile -o profile.stats scripts/train.py
python -c "import pstats; p = pstats.Stats('profile.stats'); p.sort_stats('cumulative').print_stats(30)"
```

**O que identifica:**
- Funções mais lentas
- Tempo cumulativo vs tempo próprio
- Número de chamadas

**Limitações:**
- Overhead significativo (10-50% mais lento)
- Não mostra gargalos de I/O ou memória

#### line_profiler (linha por linha)
```bash
pip install line_profiler
kernprof -l -v scripts/train.py
```

**O que identifica:**
- Linhas específicas dentro de funções que são lentas
- Útil para loops internos

#### memory_profiler (uso de memória)
```bash
pip install memory_profiler
python -m memory_profiler scripts/train.py
```

**O que identifica:**
- Picos de uso de memória
- Vazamentos de memória
- Alocações grandes

### 2. Profiling de Sistema

#### iostat (I/O do disco)
```bash
# Linux
iostat -x 1

# Windows (PowerShell)
Get-Counter '\PhysicalDisk(_Total)\Disk Read Bytes/sec', '\PhysicalDisk(_Total)\Disk Write Bytes/sec' -SampleInterval 1
```

**Gargalos típicos:**
- Disco em 100% de utilização
- Latência alta de leitura/escrita
- I/O pendente grande

#### vmstat (memória e swap)
```bash
# Linux
vmstat 1

# Windows (PowerShell)
Get-Counter '\Memory\Available MBytes', '\Memory\Pages/sec', '\Paging File(_Total)\% Usage' -SampleInterval 1
```

**Gargalos típicos:**
- Swap alto (paginação)
- Memória disponível baixa
- Page faults frequentes

#### perf (CPU profiling avançado)
```bash
# Linux
perf record -g -- python scripts/train.py
perf report
```

**O que identifica:**
- Hotspots de CPU
- Cache misses
- Branch mispredictions

#### htop/top (monitoramento em tempo real)
```bash
# Linux
htop

# Windows
taskmgr  # ou Process Explorer
```

### 3. Profiling Específico para Treino

#### PyTorch Profiler
```python
from torch.profiler import profile, record_function, ProfilerActivity

with profile(
    activities=[ProfilerActivity.CPU, ProfilerActivity.CUDA],
    record_shapes=True,
    profile_memory=True,
    with_stack=True
) as prof:
    with record_function("training_step"):
        # Seu código de treino aqui
        pass

print(prof.key_averages().table(sort_by="cpu_time_total", row_limit=20))
```

#### HuggingFace Trainer com profiling
```python
from transformers import TrainerCallback

class ProfilingCallback(TrainerCallback):
    def on_step_begin(self, args, state, control, **kwargs):
        self.step_start = time.time()
    
    def on_step_end(self, args, state, control, **kwargs):
        step_time = time.time() - self.step_start
        print(f"Step {state.global_step}: {step_time:.2f}s")
```

## Gargalos Comuns e Soluções

### 1. I/O do Disco

**Sintomas:**
- Disco em 100% durante o treino
- Tempo de epoch muito alto
- CPU ociosa esperando I/O

**Causas:**
- Dataset muito grande para RAM
- Checkpoints salvos frequentemente
- Logs escritos constantemente

**Soluções:**
```python
# Aumentar buffer de I/O
dataloader = DataLoader(dataset, num_workers=4, prefetch_factor=2)

# Reduzir frequência de salvamento
TrainingArguments(save_steps=500)  # em vez de 100

# Usar disco mais rápido (SSD/NVMe)
# Mover dataset para RAM se possível
```

### 2. Memória Insuficiente

**Sintomas:**
- Uso de swap alto
- OOM (Out of Memory) errors
- Sistema lento

**Causas:**
- Batch size muito grande
- Modelo muito grande para RAM
- Vazamento de memória

**Soluções:**
```python
# Reduzir batch size
batch_size = 1  # em vez de 4

# Usar gradient accumulation
gradient_accumulation_steps = 4

# Habilitar gradient checkpointing
TrainingArguments(gradient_checkpointing=True)

# Usar mixed precision (se suportado)
TrainingArguments(fp16=True)

# Limpar cache periodicamente
import gc
gc.collect()
torch.cuda.empty_cache()  # se usando GPU
```

### 3. CPU Bottleneck

**Sintomas:**
- CPU em 100% em um core
- Outros cores ociosos
- Tempo de treino alto

**Causas:**
- Tokenização sequencial
- Data loading em thread única
- Operações não vetorizadas

**Soluções:**
```python
# Pré-tokenizar dataset
tokenized_dataset = dataset.map(tokenize_function, batched=True, num_proc=4)

# Aumentar num_workers
DataLoader(dataset, num_workers=4)

# Usar pin_memory (se GPU disponível)
DataLoader(dataset, pin_memory=True)

# Vetorizar operações
# Em vez de:
for item in dataset:
    process(item)

# Use:
processed = [process(item) for item in dataset]  # ou numpy/pandas vectorization
```

### 4. Tokenização Lenta

**Sintomas:**
- Fase de preparação do dataset muito lenta
- CPU alta durante tokenização

**Causas:**
- Tokenizer carregado repetidamente
- Tokenização linha por linha
- Textos muito longos

**Soluções:**
```python
# Cache do tokenizer
tokenizer = AutoTokenizer.from_pretrained(model_name)

# Tokenização em batch
encodings = tokenizer(texts, batch_size=1000, truncation=True)

# Salvar dataset tokenizado
tokenized_dataset.save_to_disk("tokenized_data")

# Carregar dataset tokenizado
from datasets import load_from_disk
tokenized_dataset = load_from_disk("tokenized_data")
```

### 5. Forward/Backward Pass Lento

**Sintomas:**
- Tempo por step alto
- GPU/CPU subutilizada
- Throughput baixo (samples/sec)

**Causas:**
- Modelo muito grande
- Batch size ineficiente
- Operações não otimizadas

**Soluções:**
```python
# Usar modelo menor ou quantizado
model = AutoModelForCausalLM.from_pretrained(
    model_name,
    torch_dtype=torch.float16,  # ou bfloat16
    device_map="auto"
)

# Otimizar batch size
# Teste diferentes valores para encontrar o ótimo
for batch_size in [1, 2, 4, 8, 16]:
    try:
        # treino de teste
        pass
    except RuntimeError:
        break

# Usar compile (PyTorch 2.0+)
model = torch.compile(model)

# Desabilitar gradientes quando não necessário
with torch.no_grad():
    # avaliação
    pass
```

## Scripts de Profiling Incluídos

### 1. `scripts/profile_training.py`
Profiling completo com cProfile + monitoramento de recursos.

**Uso:**
```bash
python scripts/profile_training.py
```

**Output:**
- `telemetry/training_profile/profile_*.json` (dados brutos)
- `telemetry/training_profile/profile_*.txt` (relatório legível)

### 2. `scripts/profile_system.py`
Profiling de nível de sistema (I/O, memória, CPU).

**Uso:**
```bash
python scripts/profile_system.py
```

**Output:**
- `telemetry/system_profile/system_profile_*.json`
- `telemetry/system_profile/system_profile_*.txt`

### 3. `scripts/quick_profile.py`
Profiling rápido para identificar gargalos principais.

**Uso:**
```bash
python scripts/quick_profile.py
```

**Output:**
- Resumo das fases
- Top 20 funções mais lentas
- `telemetry/quick_profile/quick_profile_*.txt`

## Análise de Resultados

### Interpretando cProfile

```
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
      100    5.234    0.052   45.678    0.457 train.py:123(training_step)
```

- **ncalls**: número de chamadas
- **tottime**: tempo total na função (excluindo subfunções)
- **percall**: tempo médio por chamada (tottime/ncalls)
- **cumtime**: tempo cumulativo (incluindo subfunções)
- **percall**: tempo médio por chamada (cumtime/ncalls)

**O que procurar:**
- Funções com `cumtime` alto são gargalos
- Funções com `tottime` alto mas poucas chamadas são candidatas a otimização
- Funções com muitas chamadas mas pouco tempo podem ser otimizadas com batching

### Interpretando memory_profiler

```
Line #    Mem usage    Increment   Line Contents
================================================
    10     45.2 MiB     45.2 MiB   @profile
    11                             def load_model():
    12    512.3 MiB    467.1 MiB       model = AutoModel.from_pretrained(...)
```

**O que procurar:**
- Incrementos grandes de memória
- Memória que não é liberada (vazamentos)
- Picos de uso durante operações específicas

### Interpretando iostat/vmstat

**iostat:**
```
Device            r/s     w/s     rMB/s     wMB/s   %util
sda             120.5   450.2      5.2      18.3   95.3
```

- **%util > 90%**: disco é gargalo
- **r/s e w/s altos**: muitas operações de I/O
- **rMB/s e wMB/s altos**: alto throughput de dados

**vmstat:**
```
procs -----------memory---------- ---swap-- -----io---- -system-- ------cpu-----
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st
 2  1 102400  50000  20000 300000    5   10   100   200  500  300 40 20 30 10  0
```

- **si/so altos**: swap ativo (memória insuficiente)
- **wa alto**: CPU esperando I/O
- **b alto**: processos bloqueados

## Próximos Passos

1. **Rodar quick_profile.py** para identificar gargalos principais
2. **Analisar resultados** e priorizar otimizações
3. **Implementar soluções** para os gargalos identificados
4. **Repetir profiling** para validar melhorias
5. **Documentar findings** em `docs/troubleshooting/training_bottlenecks.md`

## Referências

- [PyTorch Profiler](https://pytorch.org/tutorials/recipes/recipes/profiler_recipe.html)
- [HuggingFace Performance Tips](https://huggingface.co/docs/transformers/perf_train_gpu_one)
- [Python Profiling](https://docs.python.org/3/library/profile.html)
- [Linux Performance](https://www.brendangregg.com/linuxperf.html)
