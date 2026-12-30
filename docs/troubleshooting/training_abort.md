
## Problema
O treino LoRA aborta sem mensagem de erro clara, geralmente nos primeiros segundos.

## Causas Comuns

### 1. Watchdog Timeout (Mais Provável)
**Sintoma:** Treino aborta após exatamente X segundos (ex: 900s = 15 min)  
**Causa:** Watchdog em `engine/training/train.py` está configurado com timeout muito baixo  
**Solução:** Aumentar `WATCHDOG_TIMEOUT` para 3600s (1 hora)

```python
# engine/training/train.py linha ~20
WATCHDOG_TIMEOUT = 3600  # segundos (era 900)
```

### 2. Memória Insuficiente (OOM)
**Sintoma:** Treino aborta após carregar modelo, sem mensagem clara  
**Causa:** Sistema mata processo por falta de RAM  
**Solução:**
- Reduzir `batch_size` (de 4 para 2 ou 1)
- Reduzir `max_length` (de 512 para 384 ou 256)
- Fechar outros programas
- Verificar RAM disponível: `python scripts/debug_training_abort.py`

### 3. Dataset Corrompido
**Sintoma:** Erro de JSON ou tokenização  
**Causa:** Amostras inválidas no dataset  
**Solução:**
```bash
python scripts/debug_training_abort.py
```
Verifica integridade de cada linha do JSONL.

### 4. Modelo Base Inacessível
**Sintoma:** Erro ao carregar tokenizer/modelo  
**Causa:** Problema de rede ou cache corrompido  
**Solução:**
```bash
# Limpa cache do HuggingFace
rm -rf ~/.cache/huggingface/hub/models--HuggingFaceTB--SmolLM2-135M-Instruct

# Baixa novamente
python -c "from transformers import AutoModelForCausalLM; AutoModelForCausalLM.from_pretrained('HuggingFaceTB/SmolLM2-135M-Instruct')"
```

### 5. Hardware Superaquecendo
**Sintoma:** Treino aborta após alguns minutos, especialmente em laptops  
**Causa:** CPU throttling por temperatura  
**Solução:**
- Monitorar temperatura: `sensors` (Linux) ou HWMonitor (Windows)
- Melhorar ventilação
- Reduzir `batch_size` e `grad_accum`

## Diagnóstico Sistemático

### Passo 1: Rodar Debug Script
```bash
python scripts/debug_training_abort.py
```

Verifica:
- ✅ Dataset íntegro
- ✅ Modelo acessível
- ✅ Memória suficiente
- ✅ Watchdog configurado
- ✅ Logs recentes
- ✅ Diretório de training

### Passo 2: Treino com Verbose
```bash
orn train lora test_debug \
  --data data/processed/python_format_v1 \
  --base HuggingFaceTB/SmolLM2-135M-Instruct \
  --rank 8 --alpha 16 \
  --epochs 1 \
  --batch-size 1 \
  --max-length 256 \
  --verbose
```

Logs detalhados mostram onde aborta.

### Passo 3: Monitorar Recursos
Em outro terminal:
```bash
# Linux/Mac
watch -n 1 'free -h && ps aux | grep python'

# Windows (PowerShell)
while ($true) { Get-Process python | Select-Object CPU, WorkingSet64; Start-Sleep 1 }
```

## Soluções por Sintoma

### "Aborted!" sem mensagem
**Causa provável:** Watchdog ou OOM  
**Ação:**
1. Aumentar `WATCHDOG_TIMEOUT` para 3600s
2. Reduzir `batch_size` para 1
3. Reduzir `max_length` para 256

### Erro de tokenização
**Causa provável:** Dataset corrompido  
**Ação:**
```bash
python scripts/debug_training_abort.py
```
Corrigir amostras inválidas.

### Erro ao carregar modelo
**Causa provável:** Cache corrompido ou rede  
**Ação:**
```bash
rm -rf ~/.cache/huggingface/hub/models--HuggingFaceTB--SmolLM2-135M-Instruct
```

### Treino muito lento
**Causa provável:** Hardware limitado ou batch grande  
**Ação:**
- Reduzir `batch_size` para 1
- Reduzir `max_length` para 256
- Usar `dtype=fp16` (se suportado)
- Treinar no i5 em vez do N2808

## Prevenção

### Checklist Antes do Treino
- [ ] Rodar `python scripts/debug_training_abort.py`
- [ ] Verificar RAM disponível (> 4GB)
- [ ] Verificar espaço em disco (> 10GB)
- [ ] Fechar programas pesados (Chrome, IDEs)
- [ ] Verificar temperatura da CPU
- [ ] Aumentar `WATCHDOG_TIMEOUT` para 3600s

### Configuração Recomendada para N2808
```bash
orn train lora nome_treino \
  --data data/processed/dataset \
  --base HuggingFaceTB/SmolLM2-135M-Instruct \
  --rank 8 --alpha 16 \
  --dropout 0.1 \
  --epochs 3 \
  --batch-size 1 \
  --max-length 384 \
  --lr 1e-5 \
  --patience 2
```

### Configuração Recomendada para i5-1235U
```bash
orn train lora nome_treino \
  --data data/processed/dataset \
  --base HuggingFaceTB/SmolLM2-135M-Instruct \
  --rank 16 --alpha 32 \
  --dropout 0.1 \
  --epochs 5 \
  --batch-size 4 \
  --max-length 512 \
  --lr 1e-5 \
  --patience 2
```

## Logs Úteis

### Ver Logs do Treino
```bash
# Últimas 50 linhas
tail -n 50 telemetry/direct_runtime.jsonl

# Buscar erros
grep -i "error\|fail\|abort" telemetry/direct_runtime.jsonl
```

### Ver Status do Adapter
```bash
orn train status nome_treino
```

## Recursos Externos

- [HuggingFace Transformers Troubleshooting](https://huggingface.co/docs/transformers/troubleshooting)
- [PEFT Issues](https://github.com/huggingface/peft/issues)
- [PyTorch Memory Issues](https://pytorch.org/docs/stable/notes/faq.html#my-model-runs-out-of-memory)

## Contato

Se o problema persistir após seguir este guia:
1. Rodar `python scripts/debug_training_abort.py` e salvar output
2. Rodar treino com `--verbose` e salvar logs
3. Abrir issue no repositório com:
   - Output do debug script
   - Logs do treino
   - Configuração do sistema (RAM, CPU, SO)
   - Comando exato usado
