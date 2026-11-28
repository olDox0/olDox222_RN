# EXP-012 — Integração SiCDoxBridge e benchmark CPU no Alpine/QEMU

**Data da coleta:** 2026-11-28  
**Status:** integração básica aprovada; benchmark controlado concluído (3 amostras por perfil); validação de CLI e estabilidade prolongada pendentes  
**Projeto:** ORN / Alpine Runtime  
**Experimento anterior:** [EXP-010 — backend CPU genérico vs. nativo](alpine_qwen_cpu_simd_benchmark_2026-11-27.md)  
**Plano de continuação:** [alpine_orn_next_steps_2026-11-28.md](../plans/alpine_orn_next_steps_2026-11-28.md)

## 1. Objetivo

Validar que o próprio `SiCDoxBridge.ask()` funciona no Alpine/QEMU com o backend Linux `llama-cpp-python`, e comparar os perfis genérico e nativo através do caminho integrado do ORN.

O EXP-010 mediu o binding/modelo de forma isolada. Este EXP-012 responde à etapa seguinte: verificar a integração do Bridge e medir prefill, decode, tempo externo e RSS no caminho usado pelo ORN.

**Este experimento não compara Alpine contra Windows como sistemas operacionais.** Os dois perfis foram executados no mesmo guest QEMU, com a mesma cópia de código, GGUF e configuração de Bridge.

## 2. Ambiente

| Item | Valor observado |
|---|---|
| Host | Bluebaby / Windows 11 Pro |
| CPU do host e CPU exposta ao guest | Intel Core i5-1235U |
| CPU flags relevantes no Alpine | SSE4.2, AVX, AVX2, AVX-VNNI, FMA, F16C, BMI2 |
| QEMU | 11.1.0 |
| Argumentos relevantes | `-accel whpx -accel tcg -cpu host,vmx=off -m 2048M -smp 2` |
| vCPU do guest | 2 |
| RAM configurada | 2.048 MiB |
| Guest | Alpine Linux 3.24.4 x86_64 |
| Kernel | 6.18.64-0-virt |
| libc | musl |
| Python | 3.14.10 |
| llama-cpp-python | 0.3.38 |
| llama.cpp | commit `f5e6915c28f10330885fcb9243a93ae98d3115ab` |
| Modelo | Qwen2.5-Coder-0.5B-Instruct Q2_K |
| GGUF | `/opt/orn-models/qwen2.5-coder-0.5b-instruct-q2_k.gguf` |
| SHA256 GGUF | `f9bddf294ef15c80bb64a2cdcf15d5b25caf88fb4f4a12383bc9f7a01a09c2e3` |

A linha de comando do QEMU inclui WHPX e TCG, mas o acelerador efetivamente selecionado durante estas execuções não foi confirmado. Não atribuir os resultados exclusivamente a WHPX.

### 2.1 Proveniência do código ORN

O código estava disponível em `/opt/orn-src` e os imports de `engine.core.llm_bridge` funcionaram. Entretanto:

- `git rev-parse HEAD` retornou que o diretório não é um repositório Git.
- `git status --short` também falhou por ausência de `.git`.
- A tentativa inicial de clone falhou porque `/opt/orn-src` já existia e não estava vazio.
- Portanto, o commit exato da árvore executada não pode ser comprovado por esta coleta.

No momento da documentação, o `main` remoto foi observado em `d4d41f16b8bad3563c668ff84c6df7fedf01e121`, mas **não se afirma que essa seja a revisão efetivamente testada**. A próxima etapa deve criar um checkout separado e fixado, sem sobrescrever `/opt/orn-src`.

## 3. Artefatos e perfis de backend

Foram usados os dois wheels preservados do EXP-010, sem instalar nenhum deles definitivamente no venv:

| Perfil | Origem | SHA256 |
|---|---|---|
| Genérico | `/var/tmp/orn-wheel-test` | `9f418eea1780f232c162ef0bd5df9b4d8f993cb95ed33dba94e9a0af26b35d69` |
| Nativo | `/var/tmp/orn-wheel-native-test` | `d85d0ecfa4585a693d69f69b380735ff66b4d58ce91d93974dc4b9bfb9cb776d` |

Perfil nativo do EXP-010: `-O3 -march=native -mtune=native`, `GGML_NATIVE=ON`, OpenMP/BLAS/CUDA desligados. As opções detalhadas de build e o perfil genérico estão documentados no relatório EXP-010.

O wheel nativo reportou SSE3, SSSE3, AVX, AVX-VNNI, AVX2, F16C, FMA e BMI2 ativos. A falha anterior `Illegal instruction` ocorreu quando o guest expunha somente uma CPU virtual genérica QEMU 2.5+ sem AVX; após reiniciar com `ORN_QEMU_CPU_MODEL=host,vmx=off`, o guest passou a expor o i5-1235U e o wheel nativo importou e executou.

## 4. Integração funcional do Bridge

O teste criou `BridgeConfig` com caminho explícito do GGUF e chamou:

- `SiCDoxBridge.ask(..., max_tokens=64)`;
- `bridge.stats()`;
- `bridge.shutdown()`.

Resultado funcional:

| Verificação | Wheel genérico | Wheel nativo |
|---|---:|---:|
| Import de `llama_cpp` | PASS | PASS |
| Import de `engine.core.llm_bridge` | PASS | PASS |
| Construção de `SiCDoxBridge` | PASS | PASS |
| Carregamento do GGUF | PASS | PASS |
| `ask()` retorna texto não vazio | PASS | PASS |
| `stats()["model_loaded"]` | `true` | `true` |
| `shutdown()` | PASS | PASS |

O log do caminho integrado exibiu `Modo direto — carregando modelo (rápido via mmap)...`, e ambos os perfis concluíram com `ORN_BRIDGE_SMOKE_OK` e `BRIDGE_SHUTDOWN_OK`.

Isto valida o caminho direto do Bridge para `llama-cpp-python`; não valida o CLI completo do ORN, serviços, concorrência nem o backend Windows `orn.dll`.

### 4.1 Dependências e instalação

O teste foi executado com os wheels fornecidos por `PYTHONPATH`, sem substituir o pacote instalado no venv. Durante a inspeção:

- NumPy estava disponível.
- `click` não estava instalado.
- `psutil` não estava instalado.
- O import e o uso direto do Bridge passaram apesar dessas ausências.

O caminho CLI e a instalação de desenvolvimento do pacote ORN permanecem pendentes. Não foi instalado o conjunto completo de `requirements.txt`; PyTorch não foi necessário para este teste.

## 5. Configuração do benchmark integrado

O script temporário foi `/var/tmp/orn-bridge-bench-perf.py`. Cada amostra iniciou um processo Python independente e:

1. criou `SiCDoxBridge`;
2. mediu `bridge._ensure_loaded()`;
3. acessou o contexto nativo via `bridge._llm.ctx`;
4. executou `llama_perf_context_reset(ctx)`;
5. chamou `bridge.ask()`;
6. capturou `llama_perf_context(ctx)`;
7. registrou o tempo externo, métricas internas, hash da resposta e pico RSS.

Configuração usada nos dois perfis:

| Parâmetro | Valor |
|---|---:|
| `n_ctx` | 1.024 |
| `active_window` | 512 |
| `n_batch` | 32 |
| `n_threads` | 2 |
| `n_threads_batch` | 2 |
| `n_gpu_layers` | 0 |
| `max_tokens` no Bridge e em `ask()` | 64 |
| `response_hard_limit` | 128 |
| `temperature` | 0.0 |
| `top_p` | 1.0 |
| `top_k` | 1 |
| `use_mmap` | true |
| `use_mlock` | false |
| `no_alloc` | false |
| `cont_batching` | false |
| `flash_attn` | null |
| `rope_freq_base` | null |
| `repetition_memo_enabled` | false |

Prompt fixo:

> Explique em português o que é uma função em Python. Use um exemplo pequeno.

Amostras: três por perfil, cada uma em processo separado. Não foi adicionado um warm-up formal no script deste EXP-012; a ordem das execuções e o estado de cache do guest podem influenciar os resultados.

## 6. Métricas e resultados

A estrutura `llama_perf_context_data` da versão usada contém:

- `t_p_eval_ms`, `n_p_eval`: tempo e contador da avaliação do prompt;
- `t_eval_ms`, `n_eval`: tempo e contador de avaliação durante decode;
- `n_reused`: contador de tokens reutilizados;
- `t_load_ms`, `t_start_ms`: tempos internos adicionais.

As funções Python acessíveis foram `llama_perf_context(ctx)` e `llama_perf_context_reset(ctx)`, com `ctx = bridge._llm.ctx`.

### 6.1 Médias agregadas

O throughput abaixo é calculado como soma dos tokens reportados dividida pela soma dos tempos internos das três amostras, e não como média simples dos três valores arredondados impressos.

| Métrica | Genérico | Nativo | Razão nativo/genérico |
|---|---:|---:|---:|
| Prefill | 3,1345 tok/s | **60,9862 tok/s** | **19,46×** |
| Decode | 2,4199 tok/s | **19,6436 tok/s** | **8,12×** |
| Tempo externo médio | 132,5987 s | **10,9668 s** | **12,09×** |
| Tempo de avaliação interno médio | 132,1442 s | **10,5300 s** | **12,55×** |
| Carregamento médio | 0,6956 s | 0,7053 s | — |
| Diferença externa menos avaliação interna | 0,4545 s | 0,4368 s | — |
| Pico RSS médio | 507,38 MiB | 632,15 MiB | +24,6% no nativo |

A diferença externa menos avaliação interna é uma estimativa agregada. Ela inclui qualquer operação fora dos dois temporizadores de avaliação e **não deve ser interpretada como overhead exclusivo do Python/ORN**.

### 6.2 Amostras individuais

| Perfil | Amostra | Prefill tokens/s | Decode tokens/s | Request (s) | RSS (KiB) |
|---|---:|---:|---:|---:|---:|
| Genérico | 1 | 3,418 | 2,484 | 124,5974 | 518.624 |
| Genérico | 2 | 3,093 | 2,403 | 134,0387 | 520.696 |
| Genérico | 3 | 2,931 | 2,375 | 139,1601 | 519.340 |
| Nativo | 1 | 62,044 | 19,952 | 10,7926 | 647.420 |
| Nativo | 2 | 63,444 | 18,807 | 11,0843 | 647.320 |
| Nativo | 3 | 57,763 | 20,231 | 11,0235 | 647.224 |

### 6.3 Contadores por execução

Os três processos de cada perfil reportaram:

| Contador | Genérico | Nativo |
|---|---:|---:|
| `n_p_eval` | 251 em todas | 251 em todas |
| `n_eval` | 126 em todas | 126 em todas |
| `n_reused` | 130 em todas | 130 em todas |

### 6.4 Repetibilidade da resposta

O SHA256 foi idêntico nas três amostras de cada perfil:

- Genérico: `879d53219c37a9249f4a7ad92e78065d14598f52be30e022004fe3d7e9247833`
- Nativo: `7440a0a2f7d33406f470a6a6576fc7b07cf1e7185ba76a678efb4d7665ef0367`

Os hashes entre perfis são diferentes. Portanto, a temperatura zero e seleção gulosa reproduziram a mesma resposta dentro de cada build, mas não respostas textualmente idênticas entre builds. Diferenças numéricas na execução podem alterar a sequência de tokens.

### 6.5 Ponto de auditoria: limite de tokens

A configuração passou `max_tokens=64` tanto em `BridgeConfig` quanto em `ask()`, mas o contador `n_eval` registrou 126. O texto final tinha 485 caracteres/80 palavras no genérico e 462 caracteres/77 palavras no nativo.

Ainda não está estabelecido se `n_eval` nessa versão representa a contagem de tokens de conclusão esperada para esse caminho ou se existe discrepância no limite efetivamente encaminhado/na semântica do contador. **Não usar `n_eval=126` como prova de 126 tokens de resposta até cruzar o valor com `resp["usage"]` e o limite efetivamente passado ao `create_completion`.**

## 7. Interpretação

1. O perfil nativo reduziu o tempo externo médio de 132,60 s para 10,97 s, cerca de 91,7% de redução.
2. O throughput agregado de prefill foi aproximadamente 19,46 vezes maior; o de decode, 8,12 vezes maior.
3. O pico RSS aumentou cerca de 124,77 MiB (24,6%).
4. A diferença média entre o tempo externo e a avaliação interna foi semelhante nos perfis, cerca de 0,45 s. Isto aponta para o backend de avaliação como principal fonte da diferença observada, mas não isola exclusivamente o custo do Python.
5. O backend nativo é um perfil completo de compilação. O ganho não pode ser atribuído apenas ao AVX2: `-O3`, `-march=native`, `-mtune=native`, `GGML_NATIVE` e as opções do GGML diferem do perfil genérico.
6. Este resultado não prova que Alpine seja mais rápido que Windows. Ambos os perfis foram medidos no mesmo Alpine/QEMU.

## 8. Limitações

- Uma CPU hospedeira e duas vCPUs no guest.
- Um modelo Qwen2.5-Coder-0.5B Q2_K.
- Um prompt fixo e três amostras por perfil.
- O script não executou uma fase de aquecimento formal separada.
- A aceleração QEMU efetivamente selecionada (WHPX ou TCG) não foi confirmada nesta coleta.
- A cópia `/opt/orn-src` não tinha metadados Git; o commit exato testado é desconhecido.
- O CLI completo, as dependências completas e o caminho de uso real do ORN ainda não foram validados.
- Não foram executadas 20 requisições sequenciais nem teste prolongado de TTL/reload.
- O contador `n_eval=126` ainda precisa ser correlacionado com o uso de conclusão e `max_tokens=64`.
- O efeito de otimização do compilador e o efeito das extensões ISA ainda não foram separados.
- Os wheels permaneceram isolados por `PYTHONPATH`; nenhum foi promovido para instalação definitiva no venv.

## 9. Conclusão

O EXP-012 comprova que `SiCDoxBridge.ask()` e `shutdown()` funcionam no Alpine com os wheels genérico e nativo de `llama-cpp-python 0.3.38`. O benchmark integrado de três amostras por perfil mediu 12,09× de aceleração no tempo externo médio, 19,46× no prefill e 8,12× no decode para o perfil nativo, com aumento médio de RSS de aproximadamente 124,6 MiB.

A conclusão operacional é manter o perfil nativo como candidato preferencial para Bluebaby/i5-1235U, mas não substituir ainda a instalação padrão nem declarar a portabilidade completa do ORN. Primeiro, fixar a revisão fonte, validar CLI/dependências, auditar contagem de tokens e executar a sequência de estabilidade.

## 10. Artefatos locais

Os seguintes arquivos permaneceram no Alpine e não devem ser adicionados ao Git como logs individuais:

- `/var/tmp/orn-bridge-smoke.py`
- `/var/tmp/orn-bridge-smoke.log`
- `/var/tmp/orn-bridge-generic.log`
- `/var/tmp/orn-bridge-native.log`
- `/var/tmp/orn-bridge-bench.py`
- `/var/tmp/orn-bridge-bench-generic.log`
- `/var/tmp/orn-bridge-bench-native.log`
- `/var/tmp/orn-bridge-bench-native-1.log`
- `/var/tmp/orn-bridge-bench-native-23.log`
- `/var/tmp/orn-bench-controlled-generic.log`
- `/var/tmp/orn-bench-controlled-native.log`
- `/var/tmp/orn-bridge-bench-perf.py`
- `/var/tmp/orn-perf-generic.log`
- `/var/tmp/orn-perf-generic-23.log`
- `/var/tmp/orn-perf-native.log`
- `/var/tmp/orn-perf-native-23.log`

Wheels, GGUF e diretórios de build continuam fora do repositório.
