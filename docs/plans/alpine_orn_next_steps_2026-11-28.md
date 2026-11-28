# ORN Alpine Runtime — próximos passos após EXP-012

**Data:** 2026-11-28  
**Estado:** integração básica do `SiCDoxBridge` validada; estabilização e promoção do runtime ainda pendentes  
**Relatório de evidência:** [EXP-012 — integração SiCDoxBridge](../research/alpine_orn_bridge_perf_2026-11-28.md)  
**Plano-mestre:** [alpine_orn_blitz.md](alpine_orn_blitz.md)  
**Taskier:** [alpine_orn_taskier.md](alpine_orn_taskier.md)

## 1. Estado atual

| Área | Estado |
|---|---|
| Alpine persistente e QEMU configurável | Validado em etapas anteriores |
| CPU host passthrough com AVX2/FMA/F16C/BMI2 | Validado dentro do guest |
| llama-cpp-python 0.3.38 genérico | Importa e gera via Bridge |
| llama-cpp-python 0.3.38 nativo | Importa e gera via Bridge |
| `SiCDoxBridge.ask()` e `shutdown()` | Smoke test aprovado nos dois perfis |
| Benchmark Bridge, 3 amostras por perfil | Concluído |
| Proveniência/commit exato da árvore testada | Pendente; `/opt/orn-src` não tem `.git` |
| Dependências de CLI e comando real | Pendente; `click` não estava instalado |
| Estabilidade, 20 requisições sequenciais | Pendente |
| Contagem de tokens de conclusão | Pendente; `n_eval=126` observado com `max_tokens=64` |
| Instalação definitiva do wheel no venv | Pendente por decisão |
| Identificação do acelerador efetivo WHPX/TCG | Pendente |
| GPU Iris Xe / SYCL | Experimento separado, posterior |

## 2. Prioridades

### P0 — Fixar a fonte e tornar o teste reproduzível

**Objetivo:** eliminar a incerteza sobre qual revisão do ORN foi executada.

A cópia `/opt/orn-src` deve ser preservada. Não apagar nem tentar convertê-la diretamente em Git. Criar um checkout separado, por exemplo `/opt/orn-src-git`, com clone limpo e revisão explicitamente fixada.

Procedimento proposto:

1. Registrar o HEAD remoto atual como referência inicial: `d4d41f16b8bad3563c668ff84c6df7fedf01e121` (observado no GitHub em 2026-11-28; não presumir que seja o commit da cópia antiga).
2. Clonar em diretório novo, sem sobrescrever `/opt/orn-src`.
3. Fixar um commit explícito e registrar `git rev-parse HEAD`, `git status --short` e hash dos arquivos relevantes.
4. Comparar `engine/core/llm_bridge.py` e os módulos importados com a cópia usada no EXP-012.
5. Repetir um smoke test genérico e nativo na revisão fixada.

**Gate P0:** toda execução subsequente aponta para um commit e uma árvore limpa ou tem suas alterações documentadas.

### P0 — Fechar o caminho mínimo de dependências e CLI

O teste de Bridge passou com imports diretos, mas `click` e `psutil` não estavam instalados no venv do guest. O `pyproject.toml` declara Click; o caminho CLI ainda não foi exercitado.

Ações:

1. Inspecionar os imports do entry point `orn = engine.__main__:main` e os módulos carregados pelo comando escolhido.
2. Instalar somente dependências demonstradas como necessárias no venv Alpine.
3. Validar Click e o comando CLI representativo.
4. Tratar `psutil` conforme o uso real: dependência obrigatória apenas se o caminho de produção exigir; caso contrário, documentar o fallback existente.
5. Não instalar o `requirements.txt` completo por conveniência; manter PyTorch fora do runtime mínimo até existir dependência demonstrada.

**Gate P0:** um comando CLI real inicializa o Bridge, carrega o modelo e retorna resposta.

### P0 — Estabilidade operacional do Bridge

Manter o mesmo guest e backend selecionado no primeiro ciclo. Não alterar vCPU, OpenMP, contexto e batch ao mesmo tempo.

Sequência:

1. Confirmar carregamento inicial e encerramento explícito.
2. Executar 10 prompts curtos distintos com o modelo residente.
3. Executar 20 requisições sequenciais sem reconstruir o Bridge entre elas.
4. Incluir prompts que não ativem memoização como cache hit; registrar `memo_hit`, reload, TTL e rotação de contexto.
5. Registrar RSS antes/depois, pico RSS, memória disponível no guest, OOM em `dmesg`, falhas e latência.
6. Fazer shutdown, reinicializar o processo e repetir um subconjunto.

**Gate P0:** 20/20 respostas válidas, sem crash/OOM, sem reload inesperado e com consumo de memória explicado.

### P1 — Auditar métricas e limite de saída

O EXP-012 capturou `n_p_eval=251`, `n_eval=126` e `n_reused=130` em todas as amostras. Entretanto, `max_tokens=64` foi passado na configuração e em `ask()`.

Ações:

1. Instrumentar a resposta retornada por `_call_engine` para registrar `resp["usage"]`.
2. Registrar o `final_max_tokens` efetivamente passado ao método de completion.
3. Comparar `usage.completion_tokens`, `n_eval`, tamanho do texto e stop reason.
4. Verificar se o contador de performance inclui tokens avaliados em chamadas adicionais ou tem semântica diferente do campo de usage.
5. Corrigir o benchmark, não o limite de produção, caso a divergência seja apenas interpretação do contador.

**Gate P1:** cada campo de token é definido e sua semântica documentada; o limite de saída é confirmado.

### P1 — Versionar ferramenta de benchmark

Criar uma ferramenta dedicada, por exemplo `scripts/benchmarks/bench_alpine_bridge.py`, sem incluir GGUF, wheels, venv ou logs de execução no Git.

Requisitos:

- parâmetros configuráveis por CLI ou argumentos;
- seleção explícita do caminho do wheel por ambiente/instalação;
- JSON por execução com timestamp, backend, checksum do wheel, commit ORN, versão llama-cpp-python/llama.cpp, SHA256 GGUF, configuração completa, tokens, tempos, TPS, RSS, hashes e erros;
- temporizador externo e métricas `llama_perf_context`;
- etapa de warm-up separada;
- três ou mais amostras por configuração;
- resumo com média, mediana, desvio padrão e throughput agregado por soma de tokens/soma de tempo;
- detecção e registro de `finish_reason`, `usage` e tokens efetivamente produzidos;
- identificação das flags de CPU vistas pelo guest e do acelerador QEMU confirmado.

**Gate P1:** outro operador consegue repetir o benchmark a partir do repositório e produzir JSON comparável.

### P1 — Separar ganho de otimização e ganho de ISA

O EXP-010 e o EXP-012 comparam perfis completos de build. Não permitem atribuir todo o ganho à AVX2 ou a qualquer instrução isolada.

Executar uma matriz controlada, sempre com mesma versão/tag/commit de llama.cpp, mesmos CMake options não relacionados, modelo, prompt, contexto e threads:

| Perfil | Flags C/C++ sugeridas | Objetivo |
|---|---|---|
| A — genérico O2 | `-O2 -march=x86-64 -mtune=generic`; GGML_NATIVE=OFF | Base genérica |
| B — genérico O3 | `-O3 -march=x86-64 -mtune=generic`; GGML_NATIVE=OFF | Isolar otimização de compilador |
| C — ISA x86-64-v3 | `-O3 -march=x86-64-v3 -mtune=generic`; GGML_NATIVE=OFF, se suportado pelo build | Avaliar pacote ISA AVX2/FMA/BMI2/F16C sem native host |
| D — host nativo | `-O3 -march=native -mtune=native`; GGML_NATIVE=ON | Perfil otimizado para Bluebaby |

Manter OpenMP, BLAS e CUDA desligados nesta matriz. Compilar serialmente. Confirmar as flags efetivas dos comandos de build e o relatório de CPU do backend. Não assumir que o perfil C foi efetivamente aplicado apenas porque os CFLAGS foram definidos.

**Gate P1:** identificar o ganho associado à otimização do compilador, ao alvo x86-64-v3 e ao perfil nativo, dentro das limitações da matriz.

### P2 — Escala de vCPU, threads e OpenMP

Depois dos gates P0:

1. Comparar 2 vCPU e 4 vCPU no QEMU mantendo inicialmente `n_threads=2`; mudar somente vCPU.
2. Com 4 vCPU, comparar `n_threads=1,2,4`; manter o restante fixo.
3. Testar OpenMP OFF/ON em experimento separado, incluindo número de threads e possíveis oversubscriptions.
4. Registrar CPU time, wall time, RSS, latência, prefill e decode.
5. Só variar RAM da VM se houver pressão de memória observada; não assumir que mais RAM aumenta tokens/s.

**Gate P2:** configuração escolhida com base em throughput, latência e consumo, não apenas no número de vCPUs.

### P2 — GPU Iris Xe / SYCL

Manter o EXP-011 separado e executar primeiro no Windows hospedeiro, pois o QEMU atual não tem passthrough de GPU.

Pré-condição: Bridge/CLI e baseline CPU estáveis e reproduzíveis. Depois confirmar dispositivo, driver, `sycl-ls`, Level Zero e compatibilidade do oneAPI antes de build ou atualização de driver.

Plano existente: [bluebaby_iris_xe_gpu_experiment_2026-11-27.md](bluebaby_iris_xe_gpu_experiment_2026-11-27.md).

## 3. Decisões técnicas atuais

| Tema | Decisão |
|---|---|
| Backend para testes Bluebaby | Manter wheel nativo como candidato preferencial, mas isolado |
| Wheel genérico | Preservar como baseline de compatibilidade |
| Instalação no venv | Não promover antes dos gates P0 |
| Modelo | Manter Qwen Q2_K fixo até completar baseline |
| Recursos QEMU | Manter 2.048 MiB / 2 vCPU durante estabilização |
| OpenMP | OFF até experimento específico |
| BLAS/CUDA | OFF nesta fase |
| CLI | Não declarar validado até instalar dependências mínimas e executar comando real |
| Fonte ORN | Fixar commit em checkout separado |
| Perfil `code` | Não modificar limites para acomodar inferência |

## 4. Critério de encerramento desta fase

A etapa ORN no Alpine será considerada estabilizada quando:

- o checkout do ORN estiver fixado em commit;
- dependências mínimas estiverem documentadas;
- CLI representativo funcionar;
- `SiCDoxBridge.ask()` concluir 20 requisições sequenciais;
- métricas de token e stop reason estiverem coerentes;
- RSS e ciclo de vida do modelo estiverem medidos;
- benchmark estiver versionado e reproduzível;
- o wheel nativo estiver escolhido por decisão documentada, mantendo o genérico disponível como fallback.

Até lá, o EXP-012 é evidência de integração básica e performance, não uma declaração de portabilidade completa para produção.

## 5. Transição para a fase de produto

Este plano continua responsável pelos gates específicos do laboratório Alpine/SiCDoxBridge: checkout reproduzível, CLI, auditoria de métricas e estabilidade. A fase mais ampla de consolidação da plataforma passa a ser acompanhada pelo Blitz de Runtime Hardening.

- [ORN Runtime Hardening — Blitz de desenvolvimento](orn_runtime_hardening_blitz_2026-11-28.md)
- [Rascunho de arquitetura e contratos](orn_runtime_hardening_design_draft_2026-11-28.md)

O Runtime Hardening não substitui os testes Alpine pendentes; utiliza-os como evidência e como ambiente de homologação. Nenhuma refatoração ampla deve começar antes do baseline RH-00 e da decisão arquitetural RH-01.
