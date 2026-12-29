# ORN — MoE Caseiro: Handoff para Sucessores

**Data:** 2026-12-28  
**Status:** Pipeline de treino funcional, arquitetura MoE definida, implementação pendente  
**Branch:** `training_research`

---

## 1. Visão Geral do Projeto

**ORN** (olDox222 Reasoning Node) é uma AI CLI para código que roda localmente em hardware limitado (Intel Celeron N2808, 16GB RAM, sem AVX).

**Objetivo:** Tornar modelos pequenos (0.5B-135M parâmetros) utilizáveis em edge/desktop através de:
- Pipeline de treino LoRA rápido (5-15 min)
- Validação via sandbox QEMU (Alpine Linux)
- Arquitetura MoE (Mixture of Experts) com especialistas por tarefa
- Feedback loop automático baseado em erros

---

## 2. Estado Atual (2026-12-28)

### ✅ Funcional

**Pipeline de Treino LoRA**
```bash
# Dataset → Treino → Merge → Import → Uso
orn data build python_math_v2 --sources data/processed/python_math_v2/train.jsonl
orn train lora python_math_v2 --data data/processed/python_math_v2 --base HuggingFaceTB/SmolLM2-135M-Instruct --rank 8 --alpha 16 --epochs 3 --max-length 384
orn models merge python_math_v2 --base models/smolm_sys/SmolLM2-135M-Instruct-F16.gguf --out models/smolm_sys/smollm2-135m-math-v2.gguf
orn models import models/smolm_sys/smollm2-135m-math-v2.gguf --alias smollm2-math-v2 --base SmolLM2-135M-Instruct --quant f16
orn models use smollm2-math-v2
```

**Diff Engine com Feedback Loop**
- Parser AST para extrair patches no formato `@N \n - old \n + new`
- Verificação de nomes indefinidos via AST (`--verify-ast`)
- Loop de retry automático com feedback do sandbox
- Detecção de loops infinitos e recursão sem caso base

**Sandbox QEMU**
- Alpine Linux persistente em `data/sandbox/alpine.img.qcow2`
- Validação de código Python/C em ambiente isolado
- Integração com `DatasetBuilder` via flag `--sandbox`

### ❌ Limitações Identificadas

**Modelos Pequenos Não Aprendem Lógica**
- SmolLM2 135M treinado com 87 amostras de matemática
- Resultado: modelo gera código sintaticamente válido mas logicamente errado
- Exemplo: `def potencia(base, exp): return base ** (2 ** ((int) - 1))` em vez de `base ** exp`
- **Causa raiz:** 135M parâmetros é insuficiente para generalizar semântica de programação

**Truncamento em max_length Baixo**
- `max_length < 200` causa truncamento severo
- Modelo alucina finais para fechar sintaxe
- Solução: aumentar para 384-512 (aumenta tempo de treino)

**Feedback Loop Não Corrige Lógica**
- AST detecta `NameError`, `SyntaxError`, loops infinitos
- Modelo recebe erro e tenta corrigir, mas alucina soluções piores
- Exemplo: modelo inventa função `fator_parada()` inexistente

---

## 3. Arquitetura MoE Caseiro (Decisão Travada)

### Estratégia: Especialistas por Tarefa

```
┌─────────────────────────────────────────────────────┐
│                    ROTEADOR (CLI)                    │
│  orn think/diff/gen → analisa tarefa → escolhe modelo│
└─────────────────────────────────────────────────────┘
                          │
        ┌─────────────────┼─────────────────┐
        ▼                 ▼                 ▼
┌───────────────┐  ┌───────────────┐  ┌───────────────┐
│ Qwen 0.5B     │  │ SmolLM2 135M  │  │ SmolLM2 135M  │
│ (Generalista) │  │ (Diff Expert) │  │ (Python P&D)  │
│               │  │               │  │               │
│ • Geração     │  │ • Patches @N  │  │ • Type hints  │
│ • Raciocínio  │  │ • Refatoração │  │ • Docstrings  │
│ • CoT         │  │ • Manutenção  │  │ • Self-test   │
│ • Tarefas     │  │               │  │ • Formatação  │
│   complexas   │  │               │  │               │
└───────────────┘  └───────────────┘  └───────────────┘
     ~5s                ~0.5s              ~0.5s
```

### Justificativa

**Qwen 0.5B (Generalista)**
- 500M parâmetros → capacidade de raciocínio
- Gera código funcional (mesmo com bugs lógicos)
- Tempo: ~5s por inferência
- Use para: geração de código, tarefas complexas, chain-of-thought

**SmolLM2 135M (Especialistas)**
- 135M parâmetros → rápido, mas limitado semanticamente
- Aprende padrões estruturais (type hints, docstrings, formato @N)
- Tempo: ~0.5s por inferência
- Use para: formatação, diffs cirúrgicos, tarefas repetitivas

### Pipeline 2 Estágios (Implementado em `scripts/two_stage_generator.py`)

```python
# Stage 1: Qwen 0.5B gera código funcional
code = stage1_generate("Crie uma função potência", model_alias="qwen2.5-coder-q2k")
# Output: def potencia(base, exp): return base ** exp

# Stage 2: SmolLM2 135M formata com estilo Doxoade
formatted = stage2_format(code, model_alias="smollm2-math-v2")
# Output: def potencia(base: float, exp: int) -> float:
#             """Calcula base elevado a exp."""
#             return base ** exp
#         if __name__ == "__main__":
#             assert potencia(2, 3) == 8
#             print("Testes OK")
```

**Resultado:** Código funcional + formatado em ~5.5s (vs ~10s só com Qwen)

---

## 4. Lições Aprendidas

### 4.1 Tamanho de Contexto é Crítico
- Modelos pequenos sofrem muito com truncamento
- `max_length < 200` é inviável para código Python real
- **Solução:** aumentar para 384-512, aceitar tempo de treino maior

### 4.2 Iteração Rápida > Perfeição
- Treinos de 5-10 min com datasets pequenos (50-100 amostras) permitem testar hipóteses rapidamente
- Não vale a pena esperar 2 horas para descobrir que a abordagem está errada
- **Prática:** testar com 50 amostras antes de escalar para 500+

### 4.3 Validação via Sandbox é Poderosa
- Executar código no sandbox antes de aceitar como "correto" pega erros que o parser AST não detecta
- Exemplo: lógica inválida (`return n * fator_parada()`) passa no AST mas falha no sandbox
- **Integração:** `DatasetBuilder.build(enable_sandbox=True, max_retries=2)`

### 4.4 Modelos Pequenos Precisam de Scaffolding
- SmolLM2-135M não consegue "pensar" em problemas complexos
- Precisa de:
  - Few-shot examples nos prompts
  - Estrutura clara (formato `@N` ou bloco Python)
  - Feedback imediato (sandbox)
  - Dataset com asserts de validação

### 4.5 Fine-Tuning é Para Alinhamento, Não Para Inteligência
- Treinar SmolLM2-135M não vai torná-lo um gênio da programação
- Objetivo do fine-tuning:
  - Ensinar formato de saída (diffs, type hints, docstrings)
  - Reduzir alucinação (código inválido)
  - Aumentar consistência (mesmo padrão sempre)
- **Não objetivo:** ensinar lógica de programação (para isso, usar modelo maior)

---

## 5. Próximos Passos (Priorizados)

### Prioridade Alta

#### 5.1 Dataset CoT para Qwen 0.5B (30 min)
**Objetivo:** Treinar Qwen para raciocinar antes de responder

**Arquivo:** `scripts/create_cot_dataset.py`

```python
# Exemplo de amostra CoT
{
  "messages": [
    {"role": "system", "content": "Você é um assistente de programação. Pense passo a passo antes de responder."},
    {"role": "user", "content": "Crie uma função que calcula o MDC de dois números"},
    {"role": "assistant", "content": "<think>\nPara calcular o MDC (Máximo Divisor Comum):\n1. Posso usar o algoritmo de Euclides\n2. Enquanto b != 0: a, b = b, a % b\n3. Retornar a quando b == 0\n4. Preciso tratar caso base: se b == 0, retornar a\n</think>\n```python\ndef mdc(a: int, b: int) -> int:\n    \"\"\"Calcula o Máximo Divisor Comum usando o algoritmo de Euclides.\"\"\"\n    while b:\n        a, b = b, a % b\n    return a\n\nif __name__ == '__main__':\n    assert mdc(48, 18) == 6\n    assert mdc(101, 10) == 1\n    print('Testes OK')\n```"}
  ]
}
```

**Comandos:**
```bash
python scripts/create_cot_dataset.py
orn train lora qwen_cot_v1 --data data/processed/qwen_cot_v1 --base Qwen/Qwen2.5-Coder-0.5B-Instruct --rank 8 --alpha 16 --epochs 2 --max-length 512
orn models merge qwen_cot_v1 --base models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf --out models/sicdox/qwen2.5-coder-0.5b-cot-v1.gguf
orn models import models/sicdox/qwen2.5-coder-0.5b-cot-v1.gguf --alias qwen-cot-v1 --base Qwen2.5-Coder-0.5B-Instruct --quant q2_k
```

**Critério de sucesso:** Modelo gera `<think>...</think>` antes de responder

#### 5.2 Dataset Python com Sandbox Validation (1 hora)
**Objetivo:** Treinar SmolLM2 com dataset validado por sandbox

**Arquivo:** `scripts/create_python_math_sandbox.py`

```python
# Expande dataset para 300-500 amostras
# Cada amostra tem:
# - Type hints
# - Docstring
# - Bloco if __name__ == "__main__": com asserts
# - Validação via sandbox (código executa sem erro)

SAMPLES = [
    {
        "instruction": "Crie uma função para calcular o fatorial de n.",
        "code": """def fatorial(n: int) -> int:
    \"\"\"Calcula o fatorial de um número inteiro n.\"\"\"
    if n <= 1:
        return 1
    return n * fatorial(n - 1)

if __name__ == "__main__":
    assert fatorial(0) == 1
    assert fatorial(5) == 120
    print("Testes de fatorial OK")"""
    },
    # ... 29+ funções variadas
]

# Validação via sandbox
for sample in SAMPLES:
    result = run_in_sandbox(sample["code"], timeout_s=5)
    if not result.success:
        print(f"❌ {sample['instruction']} falhou no sandbox")
        continue
    if "AssertionError" in result.stderr:
        print(f"❌ {sample['instruction']} tem assert errado")
        continue
    # Só adiciona ao dataset se passar no sandbox
    DATASET.append(sample)
```

**Comandos:**
```bash
python scripts/create_python_math_sandbox.py
orn data build python_math_v3 --sources data/processed/python_math_v3/train.jsonl --sandbox --max-retries 2
orn train lora python_math_v3 --data data/processed/python_math_v3 --base HuggingFaceTB/SmolLM2-135M-Instruct --rank 16 --alpha 32 --epochs 5 --max-length 384
```

**Critério de sucesso:** Modelo gera código que passa em `assert` de self-test

#### 5.3 Roteador Inteligente (2 horas)
**Objetivo:** CLI escolhe modelo automaticamente baseado na tarefa

**Arquivo:** `engine/tools/model_router.py`

```python
class ModelRouter:
    def route(self, instruction: str, task_type: str) -> str:
        """
        task_type: "generate" | "format" | "diff"
        """
        if task_type == "generate":
            return "qwen2.5-coder-q2k"  # Qwen 0.5B
        elif task_type == "format":
            return "smollm2-math-v2"  # SmolLM2 135M
        elif task_type == "diff":
            return "smollm2-diff-final-v1"  # SmolLM2 especialista em diffs
        else:
            return "qwen2.5-coder-q2k"  # Fallback
```

**Integração CLI:**
```bash
# Usuário não precisa especificar modelo
orn diff teste.py -i "adicione type hints" --auto-model
# CLI analisa tarefa e escolhe smollm2-math-v2 automaticamente
```

**Critério de sucesso:** `orn diff` com `--auto-model` escolhe modelo correto em 90% dos casos

### Prioridade Média

#### 5.4 Chain-of-Thought com Tokens Especiais (3 horas)
**Objetivo:** Modelo usa `<think>...</think>` para raciocinar antes de responder

**Desafio:** Tokens especiais precisam estar no vocabulário

**Opção A: Adicionar special tokens (custo: redimensionar embedding)**
```python
tokenizer.add_special_tokens({
    "additional_special_tokens": ["<think>", "</think>", "<search>", "</search>"]
})
# Requer redimensionar embedding do modelo (custo de treino)
```

**Opção B: Usar marcadores que já existem no vocabulário (recomendado)**
```python
# Ex: [THINK]...[/THINK] ou ###THINK###...###/THINK###
# Mais barato, sem alterar embedding
```

**Dataset CoT:**
```python
{
  "messages": [
    {"role": "user", "content": "Crie uma função fatorial"},
    {"role": "assistant", "content": "[THINK]\nFatorial de n = n * (n-1) * ... * 1\nCaso base: n <= 1 retorna 1\nRecursão: n * fatorial(n-1)\nPreciso evitar loop infinito: decrementar n\n[/THINK]\n```python\ndef fatorial(n: int) -> int:\n    if n <= 1:\n        return 1\n    return n * fatorial(n - 1)\n```"}
  ]
}
```

**Critério de sucesso:** Modelo gera `[THINK]...[/THINK]` antes de código em 80% dos casos

#### 5.5 Interceptor de `<search>` (4 horas)
**Objetivo:** Modelo pede ajuda via `<search>query</search>` quando não sabe

**Arquitetura ReAct (Reasoning + Acting):**
```python
# Treino: ensina modelo a gerar <search>query</search>
# Inferência: sistema intercepta, faz busca real no Consult/FTS5, injeta resultado

def process_with_search(output: str) -> str:
    if "<search>" in output:
        query = extract_search_query(output)
        results = ConsultBridge().search(query, limit=3)
        context = ConsultBridge.format_context(results)
        # Injeta contexto e pede continuação
        return generate_with_context(output, context)
    return output
```

**Critério de sucesso:** Modelo gera `<search>...</search>` em tarefas que exigem conhecimento externo

### Prioridade Baixa

#### 5.6 Otimização de Dataset (15 min)
**Objetivo:** Filtrar dataset para manter apenas amostras < 256 tokens

```bash
# Filtrar dataset diff_oneshot_dataset
python scripts/filter_dataset_by_length.py --input data/processed/diff_oneshot_dataset --max-tokens 256 --output data/processed/diff_oneshot_dataset_filtered
```

#### 5.7 Corrigir Mega-Step Sweep (10 min)
**Objetivo:** Remover `group_by_length=True` de `train.py` linha ~345

```python
# engine/training/train.py linha ~345
# Remover: group_by_length=True
```

---

## 6. Modelos Treinados (Inventário)

### Qwen 0.5B (Generalista)
- `models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf` — Base, sem treino
- `models/sicdox/qwen2.5-coder-0.5b-garantia.gguf` — Treino de garantia (dataset pequeno)

### SmolLM2 135M (Especialistas)
- `models/smolm_sys/smollm2-135m-diff-final-v1.gguf` — Especialista em diffs (formato @N)
- `models/smolm_sys/smollm2-135m-python-v1.gguf` — Funções Python básicas
- `models/smolm_sys/smollm2-135m-math-v2.gguf` — Operações matemáticas (87 amostras, **limitado**)
- `models/smolm_sys/smollm2-135m-oneshot-v1.gguf` — Treino one-shot (dataset pequeno)

### Próximos Modelos (Planejados)
- `qwen2.5-coder-0.5b-cot-v1.gguf` — Qwen com chain-of-thought
- `smollm2-135m-math-v3.gguf` — SmolLM2 com dataset validado por sandbox (300+ amostras)
- `smollm2-135m-format-v1.gguf` — Especialista em formatação (type hints, docstrings)

---

## 7. Comandos Úteis

### Treino Rápido (5-10 min)
```bash
orn train lora test_rapido \
  --data data/processed/diff_oneshot_dataset \
  --base HuggingFaceTB/SmolLM2-135M-Instruct \
  --rank 4 --alpha 8 \
  --dropout 0.1 \
  --epochs 1 \
  --batch-size 2 \
  --max-length 256 \
  --lr 2e-5 \
  --patience 1
```

### Dataset com Sandbox
```bash
orn data build dataset_validado \
  --sources data/raw/codealpaca_python.jsonl \
  --sandbox --max-retries 2
```

### Teste de Diff com Feedback Loop
```bash
echo def fatorial(n): return n * fatorial(n) > teste_fatorial.py
orn diff teste_fatorial.py -i "adicione condição de parada" --verify-ast --apply --max-retries 2 -v
```

### Pipeline 2 Estágios
```bash
python scripts/two_stage_generator.py "Crie uma função potência com type hints e self-test"
```

---

## 8. Arquivos Importantes

### Scripts de Experimentação
- `scripts/create_python_basic_dataset.py` — Dataset de funções básicas
- `scripts/create_python_math_extended.py` — Dataset de matemática (87 amostras)
- `scripts/two_stage_generator.py` — Pipeline 2 estágios (Qwen → SmolLM2)
- `scripts/run_sweep.py` — Mega-Step Sweep (pendente de correção)

### Datasets
- `data/processed/diff_oneshot_dataset/` — 291 amostras de diffs
- `data/processed/python_math_v2/` — 87 amostras de matemática
- `data/processed/python_basic/` — 20 funções básicas

### Adapters Treinados
- `data/training/python_math_v2/` — Adapter de matemática (87 amostras, 3 epochs)
- `data/training/diff_final_v1/` — Adapter de diffs (291 amostras)

### Documentação
- `blitz_sucessao_training.md` — Estado atual do pipeline de treino
- `docs/planning/moe_caseiro.md` — Arquitetura MoE (rascunho inicial)
- `docs/planning/moe_caseiro_handoff.md` — **Este documento**

---

## 9. Decisões Arquiteturais Travadas

### 9.1 MoE Caseiro vs Modelo Único Grande
**Decisão:** Usar múltiplos modelos pequenos especializados em vez de um modelo grande

**Justificativa:**
- Hardware limitado (Celeron N2808, 16GB RAM)
- Modelos grandes (>1B) não rodam em tempo útil
- Especialistas são mais rápidos (~0.5s vs ~5s)
- Roteador inteligente escolhe modelo certo para cada tarefa

**Trade-off:** Complexidade de orquestração vs ganho de performance

### 9.2 Qwen 0.5B para Geração, SmolLM2 135M para Formatação
**Decisão:** Separar geração (tarefa complexa) de formatação (tarefa estrutural)

**Justificativa:**
- Qwen 0.5B tem capacidade de raciocínio (entende semântica)
- SmolLM2 135M aprende padrões estruturais (type hints, docstrings)
- Pipeline 2 estágios: geração (~5s) + formatação (~0.5s) = ~5.5s total
- vs ~10s só com Qwen (sem formatação)

**Trade-off:** Latência adicional vs qualidade de código

### 9.3 Sandbox Validation no Dataset
**Decisão:** Validar código no sandbox antes de adicionar ao dataset

**Justificativa:**
- Parser AST não detecta erros lógicos (ex: `return n * fator_parada()`)
- Sandbox executa código e pega `NameError`, `AssertionError`, etc
- Dataset com código validado = modelo aprende lógica correta
- Custo: tempo de geração do dataset (executar cada amostra no sandbox)

**Trade-off:** Tempo de build vs qualidade do dataset

### 9.4 Chain-of-Thought com Tokens Especiais
**Decisão:** Usar `[THINK]...[/THINK]` em vez de `<think>...</think>`

**Justificativa:**
- `<think>` não está no vocabulário do SmolLM2/Qwen
- Adicionar special tokens requer redimensionar embedding (custo de treino)
- `[THINK]` já existe no vocabulário (mais barato)
- Modelo aprende padrão estrutural (raciocínio antes de resposta)

**Trade-off:** Legibilidade vs custo de implementação

---

## 10. Riscos e Mitigações

### Risco 1: SmolLM2 135M Não Aprende Lógica
**Sintoma:** Modelo gera código sintaticamente válido mas logicamente errado  
**Mitigação:** Usar Qwen 0.5B para geração, SmolLM2 apenas para formatação  
**Status:** ✅ Mitigado (pipeline 2 estágios implementado)

### Risco 2: Feedback Loop Não Corrige Erros
**Sintoma:** Modelo recebe erro do sandbox mas alucina soluções piores  
**Mitigação:** Aumentar `max_retries` para 3-5, melhorar prompt de correção  
**Status:** ⚠️ Parcialmente mitigado (funciona para SyntaxError, não para lógica)

### Risco 3: Dataset Pequeno Não Generaliza
**Sintoma:** Modelo memoriza dataset mas não aplica a novos casos  
**Mitigação:** Expandir dataset para 300-500 amostras, usar data augmentation  
**Status:** ⚠️ Pendente (dataset atual tem 87 amostras)

### Risco 4: Truncamento em max_length Baixo
**Sintoma:** Código gerado é cortado no meio, causa SyntaxError  
**Mitigação:** Aumentar `max_length` para 384-512  
**Status:** ✅ Mitigado (treinos recentes usam max_length=384)

---

## 11. Checklist de Sucessão

- [x] Estado atual documentado
- [x] Problemas identificados
- [x] Próximos passos listados
- [x] Lições aprendidas registradas
- [x] Arquivos importantes mapeados
- [x] Comandos úteis documentados
- [x] Decisões arquiteturais travadas
- [x] Riscos e mitigações identificados

**Próximo assistente:** Comece pelo **5.1 Dataset CoT para Qwen 0.5B** (30 min). Se funcionar, avance para **5.2 Dataset Python com Sandbox Validation** (1 hora). Teste com `orn diff` para validar o pipeline 2 estágios.

Boa sorte! 🚀

---

## 12. Contato e Recursos

### Documentação Interna
- `orn.md` — Documentação completa do ORN
- `engine/training/README.md` — Guia de treino LoRA
- `engine/tools/sandbox.py` — API do sandbox QEMU
- `docs/planning/moe_caseiro.md` — Arquitetura MoE (rascunho)

### Branches Git
- `training_research` — Branch atual (experimentos de treino)
- `research/tr-04-execution-training` — Sandbox validator
- `linux-alpine-sicdox-bridge` — Portabilidade para Alpine
- `main` — Código estável

### Datasets Externos
- `HuggingFaceH4/CodeAlpaca_20K` — 20k pares instrução/código
- `nampdn-ai/tiny-codes` — Dataset menor para smoke tests

### Modelos Base
- `Qwen/Qwen2.5-Coder-0.5B-Instruct` — Generalista (500M parâmetros)
- `HuggingFaceTB/SmolLM2-135M-Instruct` — Especialista (135M parâmetros)

---

**Documento gerado em 2026-12-28. Base: sessões de experimentação com treino LoRA, diff engine e sandbox validation.**
