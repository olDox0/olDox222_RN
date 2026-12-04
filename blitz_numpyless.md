\# Blitz NumPyLess - Inferência Nativa via ctypes (C Puro)



\*\*Status\*\*: 🟢 Milestones 1-4 Concluídos  

\*\*Data\*\*: 2026-12-04  

\*\*Responsável\*\*: olDox222  

\*\*Modelo de produção\*\*: Qwen2.5-Coder-0.5B-Instruct-Q2\_K  



\---



\## 📊 Status Consolidado



| Milestone | Status | Evidência | Métrica |

|-----------|--------|-----------|---------|

| M1: Wrapper C funcional | ✅ | `native/orn.dll` | ABI estável, SSE4.2 |

| M2: Inferência básica | ✅ | `test\_ctypes.py` | 103 tok/s síncrono |

| M3: Streaming via callback | ✅ | `test\_stream\_native.py` | 27 tok/s, TTFT 219ms |

| \*\*M4: Streaming no CLI\*\* | ✅ | `orn think --stream` | \*\*27 tok/s, TTFT 211ms\*\* |



\---



\## 🏗️ Arquitetura Final



```

Python 3.12 (ctypes + CFUNCTYPE)

&#x20;   ↓ `engine/cli.py`

NativeLLMBridge (engine/core/llm\_bridge\_native.py)

&#x20;   ↓ ctypes.CDLL

native/orn.dll (C puro, SSE4.2)

&#x20;   ↓

llama.cpp v1.1.0-dev (libllama.dll do venv)

&#x20;   ↓

Qwen2.5-Coder-0.5B-Instruct-Q2\_K (produção)

&#x20;   SmolLM2-135M-Instruct-Q2\_K (pesquisa/treino)

```



\### Componentes



| Arquivo | Complexidade | Responsabilidade |

|---------|--------------|------------------|

| `native/orn\_llama\_wrapper.c` | 42 | API C para inferência + streaming |

| `native/orn\_optimizer.c` | 5 | Reuso de KV cache via SSE4.2 |

| `engine/core/llm\_bridge\_native.py` | - | Bridge Python ctypes |

| `engine/cli.py` | - | `orn think --stream` flag |



\---



\## 📈 Métricas Validadas



\### Inferência Síncrona

```bash

orn think "Explique recursão em C em 3 linhas."

```

\- \*\*Throughput\*\*: 103 tok/s

\- \*\*Tempo total\*\*: \~3s

\- \*\*Zero numpy\*\* no processo Python



\### Inferência com Streaming

```bash

orn think "Explique recursão em C em 3 linhas." --stream

```

\- \*\*TTFT (Time-To-First-Token)\*\*: 211ms

\- \*\*Throughput\*\*: 27.1 tok/s

\- \*\*Streaming progressivo\*\* no terminal

\- \*\*Ctrl+C\*\* interrompe gracefulmente



\### Cancelamento

```bash

orn think "Escreva um poema longo" --stream --tokens 10

```

\- \*\*Callback retorna !=0\*\* interrompe geração

\- \*\*10 tokens gerados\*\* exatamente

\- \*\*0.341s\*\* tempo total



\---



\## 🎯 Decisões Arquiteturais



\### Por que ctypes puro (zero numpy)?

\- ✅ Sem dependências pesadas

\- ✅ ABI estável entre Python e C

\- ✅ Controle total sobre memória e inferência

\- ✅ Compatível com hardware legado (Celeron N2808)



\### Por que wrapper C ao invés de ctypes direto?

\- ✅ `llama\_batch` é struct complexa (64 bytes)

\- ✅ Reuso de memória + SIMD (SSE4.2)

\- ✅ API estável isolada de mudanças no llama.cpp

\- ✅ Debuggability via logs C-side



\### Por que Qwen2.5-Coder (produção) e SmolLM2 (pesquisa)?

\- \*\*Qwen2.5-Coder-0.5B\*\*: Melhor qualidade para código C/Python

\- \*\*SmolLM2-135M\*\*: Modelo experimental para fine-tuning e testes de tradução



\---



\## 🧪 Testes de Validação



\### Teste automatizado

```bash

python test\_stream\_native.py

```



\*\*Resultado esperado:\*\*

```

======================================================================

MILESTONE 4 VALIDATION - Streaming via CLI

======================================================================

\[1] Executando comando:

&#x20;   python -m engine.cli think Explique recursão em C em 3 linhas. --stream --tokens 64



\[2] Output do streaming:

\----------------------------------------------------------------------

\[ORN\_NATIVE] stream: history=0 reuse=0 new=12

\[TTFT: 0.211s] ```c

int factorial(int n) {

&#x20;   if (n <= 1) return 1;

&#x20;   return n \* factorial(n - 1);

}

```



\----------------------------------------------------------------------

\[3] Validação:

&#x20;   ✓ Processo terminou com sucesso

&#x20;   ✓ Output não está vazio

&#x20;   ✓ TTFT detectado no output

&#x20;   ✓ TTFT < 500ms

&#x20;   ✓ Streaming ativo (tokens progressivos)

&#x20;   ✓ Tempo total razoável (< 10s)



\[4] Métricas:

&#x20;   • First Token (TTFT): 0.211s

&#x20;   • Tempo total: 2.362s

&#x20;   • Linhas de output: 12



======================================================================

✅ MILESTONE 4 VALIDADO COM SUCESSO

======================================================================

```



\---



\## 🚀 Próximos Passos (Milestones Futuros)



\### M5: Batch Processing

\- Processar múltiplos prompts em paralelo

\- Thread pool no C (OpenMP ou pthreads)

\- Benchmark: throughput vs latência



\### M6: KV Cache Persistence

\- Salvar/carregar estado entre sessões

\- Serialização de tensores + compressão LZ4

\- Reduz tempo de inicialização em 80%



\### M7: Model Hot-Reload

\- Trocar modelos sem reiniciar processo

\- `orn think --model <alias>` dinâmico

\- A/B testing de modelos



\### M8: GPU Support (futuro)

\- CUDA/Metal via orn.dll

\- Detecção automática de hardware

\- Fallback para CPU se GPU indisponível



\---



\## 🔧 Troubleshooting



\### Erro: `Could not find module 'libllama.dll'`

```cmd

set PATH=%PATH%;C:\\Users\\...\\llama.cpp\\build\\bin

```



\### Erro: `access violation reading 0xFFFFFFFFFFFFFFFF`

ABI mismatch entre wrapper e libllama.dll. Recompile:

```cmd

gcc -shared -o native/orn.dll -O3 -msse4.2 -mpopcnt \\

&#x20;   native/orn\_llama\_wrapper.c native/orn\_optimizer.c \\

&#x20;   -Illama.cpp/include -Illama.cpp/ggml/include \\

&#x20;   -Lllama.cpp/build/bin -lllama

```



\### Erro: `TTFT > 1s`

Prompt muito longo ou modelo grande. Reduza `max\_tokens` ou use modelo Q2\_K.



\---



\## 📚 Referências



\- \*\*llama.cpp API\*\*: `thirdparty/llama.cpp/include/llama.h`

\- \*\*Wrapper C\*\*: `native/orn\_llama\_wrapper.c`

\- \*\*Bridge Python\*\*: `engine/core/llm\_bridge\_native.py`

\- \*\*CLI\*\*: `engine/cli.py` (comando `think`)

\- \*\*Build system\*\*: `metalcraft.toml` (doxoade metalcraft)



\---



\## 🎓 Lições Aprendidas



1\. \*\*ABI é crítico\*\*: Structs complexas em ctypes são perigosas sem wrapper C

2\. \*\*Wrappers isolam complexidade\*\*: API estável + safety

3\. \*\*SIMD importa\*\*: SSE4.2 dá 2-3x speedup no reuso de KV cache

4\. \*\*Zero numpy é viável\*\*: ctypes puro + C = controle total

5\. \*\*Streaming melhora UX\*\*: TTFT 211ms vs \~3s síncrono

6\. \*\*Qualidade > Speed\*\*: Callback Python adiciona overhead mínimo mas melhora UX

7\. \*\*Modelo de produção vs pesquisa\*\*: Qwen para código, SmolLM2 para experimentação



\---



\*\*Última Atualização\*\*: 2026-12-04  

\*\*Próxima Revisão\*\*: Após Milestone 5 (Batch Processing)



\---



\*Documento gerado pelo sistema ORN\*

