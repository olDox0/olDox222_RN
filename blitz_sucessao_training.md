# Sucessão do Projeto ORN — Handoff para Próximo Assistente

## 📍 Estado Atual (27/12/2026)

### Pipeline de Treino LoRA — Funcional
- **Treino completo**: Dataset → LoRA → Merge → Import → Uso
- **Tempo típico**: 5-15 minutos para datasets pequenos (50-200 amostras)
- **Watchdog**: Configurado para 30 minutos (ajustável em `engine/training/train.py`)
- **Modelos treinados**: Vários adapters em `data/training/`, modelos fundidos em `models/smolm_sys/`

### Sandbox QEMU — Operacional
- Validação de código Python em ambiente isolado (Alpine Linux)
- Integrado ao `DatasetBuilder` via flag `--sandbox`
- Função `refine_with_sandbox_feedback()` em `engine/training/sandbox_validator.py`

### Diff Engine — Em Refatoração
- Geração de patches cirúrgicos (`@N` format)
- Parser AST para substituição de funções completas
- **Problema atual**: Modelo SmolLM2-135M gera código logicamente inválido

---

## 🔬 Experimentos Recentes

### 1. Dataset de Garantia (Python Básico)
**Objetivo**: Treinar modelo para gerar funções Python válidas com type hints.

**Resultado**: Modelo aprendeu estrutura (`def`, `if`, `return`) mas lógica ficou errada (`int("fatal")`, variáveis indefinidas).

**Causa raiz**: `max_length` muito baixo (100-128 tokens) → truncamento severo → modelo alucina finais para fechar sintaxe.

**Arquivos**:
- `scripts/create_python_basic_dataset.py` — 20 funções básicas
- `data/processed/python_basic/` — dataset processado
- `data/training/python_basic_oneshot/` — adapter treinado

### 2. Dataset de Diffs (Correção de Código)
**Objetivo**: Treinar modelo para gerar patches no formato `@N \n - old \n + new`.

**Resultado**: Modelo aprendeu formato estrutural, mas lógica ainda inválida.

**Causa raiz**: Mesmo problema de truncamento + modelo não entende semântica de diffs.

**Arquivos**:
- `data/processed/diff_oneshot_dataset/` — 291 amostras de mutações
- `data/training/diff_sweet_spot/` — adapter (max_length=100)
- `data/training/diff_final_v1/` — adapter (max_length=256, abortado por watchdog)

### 3. Mega-Step Sweep
**Objetivo**: Testar múltiplas combinações de hiperparâmetros rapidamente.

**Resultado**: Script `scripts/run_sweep.py` funcional, mas todos os runs falharam com erro `TrainingArguments: unexpected keyword argument 'group_by_length'`.

**Status**: Pendente de correção.

---

## 🚧 Problemas Identificados

### 1. Truncamento Severo
**Sintoma**: `[WARN-TRUNC] 258/261 samples batendo max_length`

**Impacto**: Modelo vê apenas início do código, alucina finais para fechar sintaxe.

**Solução proposta**:
- Aumentar `max_length` para 384-512 (aumenta tempo de treino)
- OU filtrar dataset para manter apenas amostras < 256 tokens
- OU usar modelo maior (Qwen 0.5B) com melhor capacidade de contexto

### 2. Watchdog Abortando Treinos
**Sintoma**: `[WATCHDOG] Treino excedeu 900s — abortando`

**Impacto**: Treinos de 2 épocas com 250+ amostras não completam.

**Solução**: Aumentar timeout em `engine/training/train.py` linha ~285:
```python
def _watchdog():
    if not _abort.wait(timeout=3600):  # 1 hora
```

### 3. Diff Engine Não Aceita Código Completo
**Sintoma**: `[ERRO] Modelo gerou resposta, mas não foi possível extrair um patch ou função reconhecível.`

**Impacto**: Quando modelo gera função completa (não no formato `@N`), parser rejeita.

**Solução proposta**: Adicionar fallback no parser para aceitar bloco Python completo e calcular diff via AST.

### 4. Feedback Loop do Sandbox Não Funciona
**Sintoma**: Código falha no sandbox, mas não há retry automático.

**Impacto**: Erros de runtime (`TypeError`, `NameError`) não são corrigidos automaticamente.

**Solução proposta**: Implementar loop em `generate_and_apply()`:
1. Gerar código
2. Aplicar patch
3. Rodar no sandbox
4. Se falhar → usar stderr como feedback → gerar correção
5. Repetir até `max_retries`

---

## 🎯 Próximos Passos Recomendados

### Prioridade Alta

1. **Corrigir Watchdog** (5 min)
   - Editar `engine/training/train.py` linha ~285
   - Mudar `timeout=900` para `timeout=3600`

2. **Implementar Feedback Loop** (30 min)
   - Adicionar `max_retries` parameter em `generate_and_apply()`
   - Usar `build_correction_prompt()` com stderr
   - Testar com `orn diff teste_fatorial.py -i "..." --verify --apply`

3. **Melhorar Parser de Diffs** (20 min)
   - Adicionar fallback em `parse_diff()` para aceitar bloco Python completo
   - Usar AST para calcular diff automaticamente
   - Testar com código gerado pelo modelo

### Prioridade Média

4. **Otimizar Dataset** (15 min)
   - Filtrar `diff_oneshot_dataset` para manter apenas amostras < 256 tokens
   - OU aumentar `max_length` para 384 e aceitar tempo de treino maior

5. **Corrigir Mega-Step Sweep** (10 min)
   - Remover `group_by_length=True` de `train.py` linha ~345
   - Testar `scripts/run_sweep.py` novamente

### Prioridade Baixa

6. **Testar Qwen 0.5B** (1 hora)
   - Treinar mesmo dataset com `Qwen/Qwen2.5-Coder-0.5B-Instruct`
   - Comparar qualidade de código gerado
   - Decidir se vale a pena migrar

---

## 📚 Lições Aprendidas

### 1. Tamanho de Contexto é Crítico
Modelos pequenos (135M) sofrem muito com truncamento. `max_length < 200` é inviável para código Python real.

### 2. Iteração Rápida > Perfeição
Treinos de 5-10 minutos com datasets pequenos (50-100 amostras) permitem testar hipóteses rapidamente. Não vale a pena esperar 2 horas para descobrir que a abordagem está errada.

### 3. Regularização é Essencial
Para datasets pequenos, usar:
- `dropout=0.1` (evita overfitting)
- `patience=1` (early stopping)
- `rank=4` (capacidade reduzida)

### 4. Validação via Sandbox é Poderosa
Executar código no sandbox antes de aceitar como "correto" pega erros que o parser AST não detecta (lógica inválida, imports faltando, etc).

### 5. Modelos Pequenos Precisam de Scaffolding
SmolLM2-135M não consegue "pensar" em problemas complexos. Precisa de:
- Few-shot examples nos prompts
- Estrutura clara (formato `@N` ou bloco Python)
- Feedback imediato (sandbox)

---

## 🗂️ Arquivos Importantes

### Scripts de Experimentação
- `scripts/create_python_basic_dataset.py` — Dataset de funções básicas
- `scripts/run_sweep.py` — Mega-Step Sweep (pendente de correção)
- `scripts/create_micro_dataset.py` — Cria subset de 100 amostras

### Datasets
- `data/processed/diff_oneshot_dataset/` — 291 amostras de diffs
- `data/processed/python_basic/` — 20 funções básicas
- `data/processed/dataset_foco_correcao/` — 481 amostras de mutações

### Adapters Treinados
- `data/training/python_basic_oneshot/` — Funções Python básicas
- `data/training/diff_sweet_spot/` — Diffs (max_length=100)
- `data/training/diff_final_v1/` — Diffs (max_length=256, incompleto)

### Modelos Fundidos
- `models/smolm_sys/smollm2-135m-python-v1.gguf` — Funções Python
- `models/smolm_sys/smollm2-135m-diff-final.gguf` — Diffs

---

## 🔧 Comandos Úteis

### Treino Rápido (5-10 min)
```bash
orn train lora test_rapido ^
  --data data/processed/diff_oneshot_dataset ^
  --base HuggingFaceTB/SmolLM2-135M-Instruct ^
  --rank 4 --alpha 8 ^
  --dropout 0.1 ^
  --epochs 1 ^
  --batch-size 2 ^
  --max-length 256 ^
  --lr 2e-5 ^
  --patience 1
```

### Merge e Teste
```bash
orn models merge test_rapido ^
  --base models/smolm_sys/SmolLM2-135M-Instruct-F16.gguf ^
  --out models/smolm_sys/smollm2-135m-test.gguf

orn models import models/smolm_sys/smollm2-135m-test.gguf ^
  --alias smollm2-test --base SmolLM2-135M-Instruct --quant f16

orn models use smollm2-test

orn diff teste_fatorial.py -i "adicione condição de parada" --verify --apply
```

### Dataset com Sandbox
```bash
orn data build dataset_validado ^
  --sources data/raw/codealpaca_python.jsonl ^
  --sandbox --max-retries 2
```

---

## 💡 Insights Estratégicos

### O ORN Não Precisa de Modelos Inteligentes
A arquitetura do ORN é baseada em **orquestração de ferramentas**, não em inteligência do modelo:
- **Consult (RAG)**: Traz conhecimento do acervo
- **Diff Engine**: Pede apenas edição cirúrgica (tarefa fácil)
- **Sandbox**: Valida execução antes de aplicar
- **Feedback Loop**: Corrige erros automaticamente

O modelo é apenas um "tradutor" de instruções para código. A inteligência está no sistema.

### Fine-Tuning é Para Alinhamento, Não Para Inteligência
Treinar SmolLM2-135M não vai torná-lo um gênio da programação. O objetivo é:
- Ensinar formato de saída (diffs, type hints, docstrings)
- Reduzir alucinação (código inválido)
- Aumentar consistência (mesmo padrão sempre)

### Independência Tecnológica é Possível
Com pipeline de treino rápido (5-15 min) + validação via sandbox, é possível:
- Testar hipóteses rapidamente
- Iterar sobre datasets
- Melhorar modelos incrementalmente
- Não depender de APIs externas

---

## 📞 Contato e Recursos

### Documentação Interna
- `orn.md` — Documentação completa do ORN
- `engine/training/README.md` — Guia de treino LoRA
- `engine/tools/sandbox.py` — API do sandbox QEMU

### Branches Git
- `training_research` — Branch atual (experimentos de treino)
- `research/tr-04-execution-training` — Sandbox validator
- `main` — Código estável

### Datasets Externos
- `HuggingFaceH4/CodeAlpaca_20K` — 20k pares instrução/código
- `nampdn-ai/tiny-codes` — Dataset menor para smoke tests

---

## ✅ Checklist de Sucessão

- [x] Estado atual documentado
- [x] Problemas identificados
- [x] Próximos passos listados
- [x] Lições aprendidas registradas
- [x] Arquivos importantes mapeados
- [x] Comandos úteis documentados

**Próximo assistente**: Comece corrigindo o watchdog (5 min), depois implemente o feedback loop (30 min). Teste com `orn diff` para validar. Se funcionar, o pipeline de correção automática estará completo.

Boa sorte! 🚀
