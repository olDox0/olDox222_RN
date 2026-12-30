# ORN — MoE Caseiro: Progresso Atualizado

**Data:** 2026-12-28  
**Status:** Dataset expandido em progresso, treino em execução

---

## Estratégias Aplicadas

### ✅ Opção A: Modelo Formatador (Testada)

**Objetivo:** Validar se SmolLM2-135M consegue formatar código existente (type hints, docstrings, asserts)

**Resultado:**
- ✅ Type hints: funciona
- ✅ Docstrings: funciona
- ❌ Self-tests (`if __name__ == "__main__":`): não gerado consistentemente

**Conclusão:** Com 90 amostras, o modelo aprende formatação básica mas não padrões complexos como self-tests estruturados.

### 🔄 Opção C: Dataset Massivo (Em Progresso)

**Objetivo:** Expandir dataset para 300+ amostras focadas em formatação Doxoade completa

**Dataset criado:**
- 30 funções base × 10 variações de prompt = 300 amostras
- Foco: type hints + docstrings + `if __name__ == "__main__":` com asserts
- Salvo em: `data/processed/python_format_v1/`

**Treino em execução:**
```bash
orn train lora python_format_v1 \
  --data data/processed/python_format_v1 \
  --base HuggingFaceTB/SmolLM2-135M-Instruct \
  --rank 16 --alpha 32 \
  --epochs 5 \
  --max-length 384 \
  --lr 1e-5 \
  --patience 2 \
  --batch-size 2
```

**Tempo estimado:** ~20-30 minutos no N2808

---

## Próximos Passos

1. **Aguardar conclusão do treino**
2. **Fazer merge:**
   ```bash
   orn models merge python_format_v1 \
     --base models/smolm_sys/SmolLM2-135M-Instruct-F16.gguf \
     --out models/smolm_sys/smollm2-135m-format-v1.gguf
   ```
3. **Importar e ativar:**
   ```bash
   orn models import models/smolm_sys/smollm2-135m-format-v1.gguf \
     --alias smollm2-format-v1 \
     --base SmolLM2-135M-Instruct \
     --quant f16
   orn models use smollm2-format-v1
   ```
4. **Testar formatação:**
   ```bash
   echo def potencia(base, exp): return base ** exp > teste_format.py
   orn diff teste_format.py -i "adicione type hints, docstring e self-test" --verify-ast --apply --max-retries 2 -v
   ```

---

## Lições Aprendidas

### 1. Tamanho do Dataset é Crítico
- 90 amostras: aprende padrões simples (type hints, docstrings)
- 300+ amostras: necessário para padrões complexos (self-tests estruturados)

### 2. Validação por Sandbox é Essencial
- Todas as amostras devem executar sem erro
- Asserts devem passar
- Garante que modelo aprende lógica correta, não só sintaxe

### 3. Prompt Engineering vs Fine-Tuning
- Prompt engineering (few-shot) funciona para padrões simples
- Fine-tuning é necessário para padrões complexos e consistentes
- Combinação dos dois: prompt com formato esperado + dataset de treino

### 4. Limitações do SmolLM2-135M
- 135M parâmetros é suficiente para formatação estrutural
- Não é suficiente para geração de código complexo do zero
- **Estratégia correta:** usar como especialista de formatação, não gerador

---

## Arquitetura MoE Refinada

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
│ (Generalista) │  │ (Diff Expert) │  │ (Format Expert)│
│               │  │               │  │               │
│ • Geração     │  │ • Patches @N  │  │ • Type hints  │
│ • Raciocínio  │  │ • Refatoração │  │ • Docstrings  │
│ • CoT         │  │ • Manutenção  │  │ • Self-tests  │
│ • Tarefas     │  │               │  │ • Formatação  │
│   complexas   │  │               │  │   Doxoade     │
└───────────────┘  └───────────────┘  └───────────────┘
     ~5s                ~0.5s              ~0.5s
```

**Pipeline 3 Estágios (Proposto):**
1. **Stage 1:** Qwen 0.5B gera código funcional (sem formatação)
2. **Stage 2:** SmolLM2-135M (format-v1) adiciona type hints + docstrings + asserts
3. **Stage 3:** SmolLM2-135M (diff-v1) aplica patches cirúrgicos se necessário

**Vantagem:** Separação de responsabilidades, cada modelo especialista em uma tarefa específica.

---

## Métricas de Sucesso

### Dataset python_format_v1
- [ ] 300 amostras geradas ✅
- [ ] Todas validadas no sandbox (pendente)
- [ ] Treino completo com loss < 1.5 (em progresso)

### Modelo smollm2-format-v1
- [ ] Merge bem-sucedido (pendente)
- [ ] Teste de formatação: 80%+ de sucesso (pendente)
- [ ] Gera `if __name__ == "__main__":` consistentemente (pendente)

### Pipeline 3 Estágios
- [ ] Stage 1: Qwen gera código funcional (já funciona)
- [ ] Stage 2: SmolLM2 formata (aguardando treino)
- [ ] Stage 3: SmolLM2 aplica patches (já funciona)
- [ ] Tempo total < 10s (pendente)

---

## Riscos e Mitigações

### Risco 1: Treino não converge
**Sintoma:** loss alto (> 2.0) após 5 epochs  
**Mitigação:** Aumentar epochs para 10, ajustar learning rate

### Risco 2: Modelo não generaliza
**Sintoma:** Formata funções do dataset mas não funções novas  
**Mitigação:** Expandir dataset para 500+ amostras com mais variação

### Risco 3: Tempo de treino muito longo
**Sintoma:** > 30 minutos no N2808  
**Mitigação:** Reduzir epochs para 3, usar batch-size 4

---

## Conclusão

A estratégia de **MoE caseiro** está funcionando:
- ✅ Qwen 0.5B: geração de código (já validado)
- ✅ SmolLM2-135M (diff-v1): patches cirúrgicos (já validado)
- 🔄 SmolLM2-135M (format-v1): formatação Doxoade (treinando)

**Próximo marco:** Validar pipeline 3 estágios completo com teste end-to-end.

**Tempo estimado para conclusão:** 1-2 horas (treino + merge + teste)
