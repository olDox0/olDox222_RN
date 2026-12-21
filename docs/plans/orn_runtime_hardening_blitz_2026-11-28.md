# ORN Runtime Hardening — Blitz de desenvolvimento

**Versão do plano:** 0.1 — rascunho para revisão  
**Data:** 2026-11-28  
**Fase:** implementação incremental / consolidação de RH-01  
**Estado:** RH-01 parcialmente implementado; Executive migrado para `InferenceFacade` e validado no Windows; auditoria dos consumidores especializados pendente  
**Desenho associado:** [Rascunho de arquitetura e contratos](orn_runtime_hardening_design_draft_2026-11-28.md)  
**Evidência técnica:** [EXP-012 — SiCDoxBridge no Alpine/QEMU](../research/alpine_orn_bridge_perf_2026-11-28.md)  
**Experimento de backend:** [EXP-010 — CPU genérico vs. otimizado](../research/alpine_qwen_cpu_simd_benchmark_2026-11-27.md)

---

## 1. Missão da fase

Transformar o ORN de uma prova de conceito funcional em uma plataforma local instalável, utilizável, diagnosticável e extensível.

O critério deixa de ser apenas "o modelo responde" e passa a ser:

- um usuário instala o ORN em um ambiente suportado;
- o sistema identifica o que está disponível e o que falta;
- o usuário configura e seleciona um modelo sem conhecer detalhes internos do llama.cpp;
- o runtime carrega, usa e libera recursos de forma previsível;
- falhas são explicadas e recuperáveis;
- o desenvolvedor integra o ORN por contratos documentados, sem depender de detalhes privados do backend;
- testes reproduzem os resultados em ambientes limpos.

**Resultado pretendido:** ORN Runtime v1 — uma base operacional estável para a CLI, o servidor e futuras integrações.

## 2. Ponto de partida comprovado

O EXP-012 demonstrou:

- `SiCDoxBridge.ask()`, `stats()` e `shutdown()` funcionaram no Alpine/QEMU com wheel genérico e wheel otimizado para a CPU exposta.
- Três amostras por perfil foram medidas usando `llama_perf_context`.
- O perfil otimizado apresentou, neste ambiente e protocolo, aproximadamente 12,09× no tempo externo, 19,46× no prefill e 8,12× no decode.
- O perfil otimizado elevou o pico médio de RSS de aproximadamente 507,38 MiB para 632,15 MiB.
- Os wheels foram selecionados por `PYTHONPATH`; nenhum foi promovido para a instalação principal do venv.
- A árvore `/opt/orn-src` não tinha metadados Git; o commit exato executado no Alpine não foi comprovado.
- O CLI completo, a instalação limpa, as dependências operacionais e vinte chamadas sequenciais ainda não foram validados.

Os números de desempenho são uma linha de base experimental, não uma promessa de throughput para outros computadores, modelos ou sistemas operacionais.

## 3. Escopo

### Incluído

1. Inventariar e estabilizar os pontos de entrada e os contratos existentes.
2. Consolidar a fronteira de inferência e a propriedade do ciclo de vida do modelo.
3. Definir seleção segura de backend e configuração efetiva.
4. Organizar instalação e dependências por plataforma e capacidade.
5. Tornar CLI e diagnóstico coerentes para usuários.
6. Garantir comportamento previsível em carregamento, inferência, memória, falha e encerramento.
7. Documentar a API de integração para desenvolvedores.
8. Estabelecer testes automatizados e uma matriz mínima de ambientes.

### Fora do escopo desta fase

- Treinar ou trocar o modelo principal.
- Reescrever o Executive, Bridge ou CLI sem evidência.
- Criar um novo protocolo de rede antes de mapear o servidor atual.
- Otimizações prematuras de OpenMP, quatro vCPUs, SYCL ou GPU.
- Prometer suporte Android/ARM nesta entrega.
- Tornar o QEMU ou Alpine um requisito para o usuário final.
- Alterar os limites do perfil de sandbox `code`.
- Distribuir GGUFs ou wheels de build junto ao código-fonte.

## 4. Princípios de engenharia

1. **Reutilizar antes de criar:** auditar `InferenceFacade`, `StreamEvent`, `InferQueue`, `SiCDoxExecutive`, `SiCDoxBridge`, ModelRegistry e telemetria antes de introduzir novos componentes.
2. **Uma responsabilidade por camada:** CLI não decide flags SIMD; backend não implementa experiência de usuário; Executive não deve depender de detalhes de uma biblioteca C++.
3. **Um dono por recurso:** cada sessão de runtime deve ter um responsável inequívoco pelo modelo, fila, lock e encerramento.
4. **Fallback explícito:** fallback automático só pode ocorrer em modo automático e deve ser registrado. Uma seleção explícita incompatível deve produzir erro compreensível.
5. **Compatibilidade detectada, não presumida:** nunca carregar wheel `-march=native` em uma CPU não validada.
6. **Local-first e reversível:** configurações e mudanças devem ser inspecionáveis, exportáveis e recuperáveis.
7. **Falha parcial não pode parecer sucesso:** telemetria, diagnóstico e fallback precisam indicar quando dados são incompletos.
8. **Sem regressão silenciosa:** mudanças de contrato devem ter testes e notas de compatibilidade.

## 5. Mapa inicial do código existente

Este mapa é uma leitura inicial da árvore atual; o inventário detalhado será o primeiro trabalho da fase.

| Área | Implementação existente | Questão a resolver |
|---|---|---|
| Empacotamento | `pyproject.toml`, `requirements.txt`, `install.py` | Dependências base, opcionais e específicas por SO não estão claramente separadas |
| Entrada CLI | `engine/__main__.py`, `engine/cli.py` | Bootstrap Vulcan/Doxoade, imports, `--help` e inicialização fora da árvore do projeto |
| Orquestração | `SiCDoxExecutive`, `GoalResult` | Propriedade da Bridge, fila, persistência e shutdown |
| Inferência pública | `engine/api/facade.py` | Modos `auto/server/direct`; mapear adoção real pela CLI e pelo Executive |
| Eventos | `engine/api/events.py` | Preservar schema `StreamEvent` entre direct, server e web |
| Serialização | `engine/runtime/infer_queue.py` | Concorrência, lock e responsabilidade pelo Bridge |
| Bridge | `engine/core/llm_bridge.py` | Configuração, modelo, TTL e fallback |
| Backend DLL | `engine/core/native_backend.py` | Distinguir `orn.dll` do wheel otimizado de llama.cpp |
| Modelos | `engine/tools/model_catalog.py`, `engine/training/registry.py` | Alias, catálogo, importação, validação e origem do modelo |
| Servidor/web | `engine/server/`, `engine/web/` | Ciclo de vida próprio ou compartilhado; protocolos e fallback |
| Telemetria | `engine/telemetry/`, `orn probe status` | Consolidar status local, servidor, arquivos e métricas de inferência |

### Observações que precisam orientar a auditoria

- `pyproject.toml` declara Click como dependência base; `requirements.txt` inclui também BeautifulSoup, Cython, NumPy, psutil, toml e PyTorch.
- `engine/__main__.py` contém bootstrap opcional do Doxoade/Vulcan antes de importar a CLI.
- `engine/cli.py` já possui comandos e grupos `think`, `config`, `diagnose`, `server`, `web`, `probe`, `models`, entre outros. Não criar comandos redundantes antes do inventário.
- `orn diagnose` atualmente faz diagnóstico estático de arquivos Python e execução isolada opcional; não deve ser confundido com diagnóstico do ambiente/runtime.
- `orn models` já oferece operações de catálogo, incluindo list/show/use/scan/verify, além de importações e operações de treinamento.
- `InferenceFacade` já oferece `ask`, `ask_stream`, `status` e `shutdown`; o WebServer cria uma instância e a compartilha com os handlers. O Executive ainda usa Bridge + InferQueue no fluxo principal.
- `SiCDoxExecutive` constrói `SiCDoxBridge` e `InferQueue`; `_run_think()` usa `submit()` em modo síncrono. A fila serializa com lock próprio, e o Executive encerra Bridge e fila separadamente.
- `SiCDoxBridge` pode tentar `native/orn.dll` quando o arquivo existe e, em seguida, usar `llama-cpp-python`; esse backend DLL é diferente de um wheel llama.cpp compilado para AVX2.
- `docs/specs/inference_api.md`, README e documentos de arquitetura precisam ser confrontados com as assinaturas e defaults atuais.

## 6. Blocos de trabalho e gates

### RH-00 — Baseline, proveniência e inventário [P0]

**Objetivo:** tornar cada teste atribuível a uma revisão conhecida.

Tarefas:
- criar checkout Git limpo e separado para Alpine; não sobrescrever `/opt/orn-src`;
- comparar a árvore antiga com o commit fixado;
- registrar HEAD, estado do working tree, hashes dos arquivos relevantes e ambiente;
- executar a suíte atual e inventariar testes ausentes;
- capturar baseline de `orn --help`, `orn config --show`, imports e smoke test;
- catalogar comandos CLI e entry points declarados em `pyproject.toml`.

**Gate RH-00:** checkout rastreável e baseline reproduzível em ambiente limpo.

### RH-01 — Arquitetura atual e contrato de inferência [P0] — fronteira e ownership decididos; migração pendente

**Objetivo:** transformar a decisão de usar `InferenceFacade` em um fluxo coerente entre CLI, Executive, servidor, web e integrações, sem duplicar recursos.

**Decisões já aceitas:** `InferenceFacade` será a fronteira pública canônica de inferência ([ADR-001](../decisions/ADR-001-inference-facade.md)); ownership da sessão, serialização e shutdown estão definidos ([ADR-002](../decisions/ADR-002-runtime-ownership.md)).

Tarefas:
- [x] Definir `InferenceFacade` como contrato público de inferência.
- [x] Mapear chamadas e ownership entre CLI, Executive, InferenceFacade, InferQueue, Bridge, Server e Web.
- [x] Localizar os pontos relevantes que instanciam diretamente `SiCDoxBridge` e classificar usos públicos, internos e especializados.
- [x] Definir quem possui sessão direct, Bridge, modelo, fila/lock, TTL e shutdown em [ADR-002](../decisions/ADR-002-runtime-ownership.md).
- [ ] Definir como configuração chega à facade sem expor `BridgeConfig` como API pública.
- [x] Fixar a preservação inicial de `SiCDoxBridge.ask() -> str`, `GoalResult` e `StreamEvent`.
- [ ] Documentar erros, estado, fallback e semântica de streaming.
- [x] Definir uma facade por escopo de aplicação, compartilhada por injeção quando vários consumidores precisarem da mesma sessão; a migração do código continua pendente.

**Inventário observado:** `engine/web/server.py` cria uma facade por WebServer e a injeta nos handlers. O Executive cria Bridge + `InferQueue`; `_run_think()` chama `submit()` em modo síncrono, enquanto `audit` ainda chama Bridge diretamente. `diff_engine` e `tasks.factory` têm usos operacionais especializados; `benchmark_tuner` cria Bridges temporárias para candidatos. `diff_engine` e o benchmark fecham suas próprias instâncias; a factory ainda precisa de ownership/close explícito para o recurso que cria.

**Entregáveis:** ADR-001 e ADR-002 aceitos para arquitetura; implementação e testes continuam pendentes.

**Gate RH-01:** fluxo principal e propriedade dos recursos documentados, sem segunda API pública ou duplicação de fila/lock.

### Checkpoint de implementação — 2026-11-29

**Branch:** `feat/runtime-ownership-stage-1`  
**Escopo:** Etapa 1 — facade e ciclo de vida local/remoto; Executive, CLI, TaskRunner e WebServer ainda não foram migrados.

Implementado nesta etapa:

- `InferenceFacade.ask()` aceita `token_hint` e `system_hint`; o hint de sistema atravessa também o cliente TCP e é aplicado por requisição no servidor.
- `ask()`, streaming direto, fallback síncrono de streaming, `clear_context()` e `shutdown()` usam o mesmo lock da sessão direta.
- O shutdown marca a facade como em encerramento antes de aguardar a inferência ativa, rejeita novas operações, fecha a Bridge própria e é idempotente.
- O modo `server` permanece cliente: shutdown local não envia comando para encerrar o processo remoto.
- Fallback para `direct` após falha do servidor só ocorre com `prefer="auto"`; seleção explícita `prefer="server"` retorna erro.
- `status()` não cria Bridge; consulta as estatísticas da Bridge apenas quando ela já existe.
- `SiCDoxBridge.shutdown()` fecha backend Python e backend nativo independentemente; o status reconhece o backend nativo como carregado.
- Fechar o gerador de streaming nativo sinaliza cancelamento pelo callback C e aguarda o worker terminar antes de liberar a sessão.
- Criada a suíte `tests/test_inference_facade_lifecycle.py` para contratos, concorrência, fallback, cancelamento e shutdown.

**Validação pendente:** os testes ainda não foram executados neste ambiente. A tentativa de checkout local falhou por indisponibilidade de DNS; portanto, não há resultado de `pytest` a declarar. Próximo gate: executar primeiro a suíte nova, depois a suíte completa, corrigir regressões e só então migrar o Executive.

**Não concluído naquele checkpoint:** configuração pública (RH-ADR-03), migração do Executive/InferQueue, interfaces estruturais de code hook/assembler, ownership de WebServer/TaskRunner, drenagem do `orn-server` e migração do `diff_engine`. ADR-002 continuava sendo uma decisão arquitetural aceita, com implementação global pendente.


### Checkpoint de implementação — 2026-12-13 — Executive / InferenceFacade

**Branch:** `feat/rh-03-executive-facade`  
**Commit validado:** `90d6b93` — `style(test): normalize executive facade test imports`  
**Base de comparação:** `feat/runtime-ownership-stage-1`

**Escopo concluído neste checkpoint:**
- `SiCDoxExecutive` recebe uma `InferenceFacade` opcional; quando não injetada, cria uma instância lazy e única por Executive.
- Ownership explícito: a facade criada pelo Executive é própria; a facade injetada é emprestada e não deve ser encerrada pelo Executive.
- Sincronização de criação e shutdown, incluindo proteção contra recriação após encerramento.
- `think` e `audit` utilizam a facade; `think` preserva `token_hint`, `system_hint` e limpeza de contexto.
- `bridge_stats()` consulta o status sem inicializar o backend.
- `CodeAssembler` e `apply_code_hook` dependem de um protocolo estrutural mínimo (`InferenceClient`), não do tipo concreto `SiCDoxBridge`.
- Foram adicionados testes do ownership/facade do Executive e do protocolo.

**Validação Windows:**
- Suíte direcionada: **33 passed** (`test_inference_facade_lifecycle.py`, `test_executive_inference_facade.py`, `test_inference_client_protocol.py`).
- Suíte completa na branch de trabalho: **148 passed, 18 failed**.
- Suíte completa na branch-base: **134 passed, 18 failed**.
- As 18 falhas da suíte completa foram as mesmas na branch de trabalho e na base; não foi observada ampliação das falhas. Isso não equivale a afirmar que todos os subsistemas estejam sem defeitos.
- Working tree limpa após restauração dos artefatos `.pyc`; branch local sincronizada com `origin/feat/rh-03-executive-facade`.

**Limite deste aceite:** este checkpoint valida a migração do Executive para a facade no Windows. Não declara concluído o gate original **RH-03 — Backend e runtime lifecycle**, nem conclui a migração global prevista pela ADR-002. A validação Alpine permanece pendente.

### Continuação de RH-01 — Auditoria dos consumidores especializados e caminhos diretos

**Objetivo:** fechar o inventário de ownership após a migração do Executive, sem substituir cegamente Bridges especializadas por facades.

**Próxima etapa acordada:**
1. Pesquisar no repositório todas as criações e utilizações diretas de `SiCDoxBridge`, distinguindo produção, testes, benchmark e ferramentas de diagnóstico.
2. Para cada ocorrência, registrar criador, consumidor, duração da sessão, configuração específica, serialização e responsável pelo shutdown.
3. Auditar prioritariamente `engine/tools/diff_engine.py`, `engine/tasks/factory.py` / `TaskRunner` e `engine/tools/benchmark_tuner.py`; revisar também eventuais ocorrências residuais no Executive, assembler e code hook.
4. Classificar cada ocorrência como: migração para `InferenceFacade`, Bridge especializada justificada, ou uso de teste/diagnóstico.
5. Identificar os contratos ausentes antes de propor migração. Em especial, `diff_engine` usa configuração de temperatura e métodos privados da Bridge; não remover esse comportamento sem um contrato público equivalente.
6. Criar testes de caracterização/ownership antes de alterar cada caminho.
7. Atualizar ADR-002 e este Blitz somente quando o inventário confirmar mudanças de decisão ou de estado.

**Restrições:**
- Não remover `SiCDoxBridge` nem proibir seu uso direto indiscriminadamente.
- Não migrar `diff_engine` por substituição mecânica.
- Não reintroduzir `InferQueue` como segundo serializador em torno da facade.
- Não criar `RuntimeManager`, `BackendManager` ou singleton global sem lacuna demonstrada e ADR.
- Não misturar a auditoria de ownership com correções das 18 falhas preexistentes da suíte completa.

**Gate desta continuação:** inventário completo e classificado, responsabilidades de criação/fechamento explícitas e testes de caracterização aprovados para os caminhos que serão modificados.

**Nota de nomenclatura:** esta continuação é parte da consolidação arquitetural de RH-01/ADR-002. O identificador RH-03 da branch `feat/rh-03-executive-facade` é o nome do trabalho/branch de implementação do Executive; não substitui nem encerra o bloco original RH-03 — Backend e runtime lifecycle, definido na seção 6. RH-04 permanece reservado à instalação e dependências.


### RH-02 — Configuração, modelo e capacidades da máquina [P0]

**Objetivo:** tornar configuração e seleção de modelo explícitas e inspecionáveis.

Tarefas:
- mapear todos os campos de `BridgeConfig`, variáveis `ORN_*`, defaults e fontes de configuração;
- propor precedência única entre defaults, perfil de hardware, arquivo, ambiente e argumentos CLI;
- reportar valor efetivo e sua origem;
- usar ModelRegistry/model_catalog existentes antes de criar outro catálogo;
- validar arquivo, tamanho, metadados, checksum opcional e caminho;
- separar modelo inexistente, alias inválido, arquivo inválido e incompatibilidade de runtime;
- definir perfis de capacidade (genérico/otimizado/GPU futuro), sem fixar ainda os nomes definitivos.

**Gate RH-02:** configuração determinística, validada e explicável por diagnóstico.

### RH-03 — Backend e runtime lifecycle [P0]

**Objetivo:** garantir seleção, carga, inferência e liberação segura.

Tarefas:
- definir nomes sem ambiguidade para wheel genérico, wheel CPU otimizado e backend `orn.dll`;
- detectar ISA e capacidades realmente disponíveis;
- escolher backend seguro em modo automático;
- preservar fallback genérico;
- separar falha de detecção, incompatibilidade, falha de biblioteca, modelo inválido e erro de inferência;
- definir estados do runtime: offline, disponível, carregando, pronto, inferindo, descarregando e falha;
- garantir shutdown idempotente e ownership único;
- testar TTL, reload, memoização, rotação de contexto e chamadas simultâneas.

**Gate RH-03:** ciclo de vida observável e sem crash, deadlock ou fallback silencioso.

### RH-04 — Instalação e dependências [P0]

**Objetivo:** instalar o ORN sem copiar ambiente de desenvolvimento ou instalar pacotes não utilizados.

Tarefas:
- classificar dependências por CLI base, inferência, servidor/web, recursos opcionais e desenvolvimento;
- reconciliar `pyproject.toml`, `requirements.txt` e imports reais;
- manter PyTorch fora do ambiente mínimo enquanto não houver requisito demonstrado no caminho selecionado;
- determinar estratégia de wheel/build para Windows, Linux glibc e Alpine/musl;
- separar instalador Windows atual de provisionamento Linux, sem executar caminhos específicos de Windows no Alpine;
- testar instalação em venv novo, `pip check`, upgrade e recuperação;
- manter GGUF, wheels e cache fora do pacote fonte por padrão.

**Gate RH-04:** instalação reproduzível em cada plataforma declarada como suportada.

### RH-05 — CLI e diagnóstico de produto [P0]

**Objetivo:** fazer a experiência operacional ser compreensível sem abrir código ou logs internos.

Tarefas:
- preservar comandos existentes e seus contratos;
- distinguir diagnóstico do ambiente (`doctor`, candidato) de `orn diagnose`, que atualmente analisa código Python;
- consolidar `orn config --show`, `orn models`, `orn server status`, `orn brain` e `orn probe status`;
- adicionar somente os comandos/aliases que cobrirem lacunas comprovadas;
- padronizar saída humana, JSON, códigos de saída e mensagens de erro;
- garantir que `orn --help` e diagnóstico básico não carreguem GGUF nem backend;
- incluir instruções de recuperação com comando concreto.

**Gate RH-05:** usuário consegue identificar o estado e corrigir os bloqueios comuns sem conhecimento de implementação.

### RH-06 — Confiabilidade e regressão [P0]

**Objetivo:** demonstrar estabilidade em uso repetido.

Matriz mínima:
- 1 processo: carga, uma inferência, shutdown;
- 10 prompts diferentes com modelo residente;
- 20 requisições sequenciais pelo caminho operacional principal;
- chamadas concorrentes testadas de acordo com a política de serialização;
- TTL e reload;
- modelo inexistente ou corrompido;
- wheel/backend incompatível;
- dependência ausente;
- falta de memória/erro de alocação;
- reboot/restart do serviço;
- execução sem internet e sem diretório Doxoade presente.

Coletar RSS, tempos, estado do runtime, reloads, exceções e OOM. Não transformar throughput medido em Alpine/QEMU em SLO universal.

**Gate RH-06:** critérios funcionais aprovados e falhas previsíveis com erro recuperável.

### RH-07 — API de desenvolvedor e documentação [P1]

**Objetivo:** permitir integração por outros programas e plugins.

Tarefas:
- documentar import path público, contratos, ciclo de vida e exemplos;
- padronizar tipos de configuração, retorno, eventos e exceções;
- documentar inferência síncrona, streaming, status e shutdown;
- registrar limites de thread safety e concorrência;
- documentar como adicionar um backend sem alterar CLI/UI;
- publicar exemplos mínimos e testes de compatibilidade;
- revisar README e specs para não prometer recursos que ainda não passaram pelos gates.

**Gate RH-07:** desenvolvedor externo consegue criar uma integração mínima sem importar módulos privados ou ler o código interno.

### RH-08 — Empacotamento de release [P1]

**Objetivo:** produzir uma instalação repetível e verificável.

Tarefas:
- definir matriz de plataformas e versões Python suportadas;
- criar artefatos por ABI/arquitetura;
- validar checksum dos artefatos;
- testar instalação limpa e atualização;
- documentar remoção, rollback e preservação de modelos/configurações;
- não publicar wheel `-march=native` como universal.

**Gate RH-08:** release de teste instalável e reversível nas plataformas declaradas.

### RH-09 — Otimização posterior [P2]

Somente depois de RH-06:
- separar O2/O3/ISA genérica/x86-64-v3/`-march=native`;
- testar 2 vs. 4 vCPUs, threads e OpenMP em rodadas independentes;
- considerar SYCL/Iris Xe no Windows host;
- considerar ARM/Android como trilha própria.

**Gate RH-09:** melhoria demonstrada sem comprometer compatibilidade, estabilidade ou memória.

## 7. Critérios de aceite do Runtime v1

### Usuário
- instalação a partir de ambiente limpo;
- `orn --help` funcional sem modelo;
- diagnóstico de ambiente independente da inferência;
- modelo ausente ou inválido explicado claramente;
- modelo local selecionável e verificável;
- comando de inferência real funciona;
- status e logs acessíveis;
- nenhuma instalação silenciosa de dependências ou downloads inesperados.

### Desenvolvedor
- contrato público documentado;
- ciclo de vida e concorrência definidos;
- streaming com schema estável;
- erros e status estruturados;
- exemplo de integração executável;
- testes de compatibilidade para mudanças da API.

### Sistema
- 20 chamadas sequenciais sem falha no ambiente de referência;
- shutdown repetível;
- ausência de OOM nos parâmetros aprovados;
- fallback genérico disponível;
- nenhuma violação dos limites do sandbox `code`.

## 8. Plataformas e níveis de suporte propostos

| Plataforma | Papel nesta fase | Nível inicial |
|---|---|---|
| Windows x64 | Ambiente primário de usuário e desenvolvimento | alvo de homologação |
| Alpine x86_64 no QEMU | Laboratório reprodutível de Linux/musl e CPU | experimental até RH-04/RH-06 |
| Linux glibc x86_64 | Portabilidade Linux mais ampla | validar antes de declarar suporte |
| Android/ARM | Portabilidade futura | fora do aceite Runtime v1 |
| GPU Intel/SYCL | Otimização opcional posterior | fora do gate P0 |

## 9. Guardrails

- Não sobrescrever a cópia Alpine antiga antes de fixar e comparar a revisão.
- Não instalar o wheel otimizado no venv principal antes do aceite.
- Não distribuir artefato `-march=native` sem validação de CPU.
- Não instalar `requirements.txt` inteiro sem mapa de dependências.
- Não incluir GGUF, wheel, venv ou artefatos temporários no Git.
- Não criar `RuntimeManager`, `BackendManager` ou segunda API pública sem ADR e lacuna demonstrada.
- Não mudar defaults globais do Bridge por causa de um benchmark.
- Não misturar OMP, vCPU, RAM e flags de build em um único experimento.
- Não modificar políticas do sandbox de código para acomodar inferência.
- Cada etapa termina com evidência, testes e atualização documental.

## 10. Decisões abertas antes da implementação

1. Como configuração persistente e opções explícitas chegam à facade sem expor `BridgeConfig` como contrato público?
2. Qual schema de status/diagnóstico será estabilizado para direct e server?
3. Qual conjunto de plataformas entra efetivamente no Runtime v1?
4. Qual é o pacote mínimo de dependências de CLI, inferência e servidor?
5. O backend `orn.dll` continua como backend opcional Windows ou será formalmente isolado como plugin?
6. Quais comandos existentes serão mantidos, renomeados ou apenas documentados?

Decisões aceitas: [ADR-001 — InferenceFacade como fronteira pública](../decisions/ADR-001-inference-facade.md) e [ADR-002 — ownership da sessão e ciclo de vida](../decisions/ADR-002-runtime-ownership.md).

## 11. Ordem de execução

A ordem proposta é RH-00 → RH-01 → RH-02/RH-03 → RH-04 → RH-05 → RH-06 → RH-07/RH-08. RH-09 fica bloqueado até RH-06.

Nenhum código deve ser refatorado antes de RH-00 e do ADR de RH-01. O desenho associado registra as hipóteses atuais, mas não substitui a decisão técnica baseada no inventário.

## 12. Documentos relacionados

- [Rascunho de arquitetura Runtime Hardening](orn_runtime_hardening_design_draft_2026-11-28.md)
- [ADR-001 — InferenceFacade como fronteira pública](../decisions/ADR-001-inference-facade.md)
- [ADR-002 — Ownership da sessão de inferência e ciclo de vida](../decisions/ADR-002-runtime-ownership.md)
- [EXP-012 — integração SiCDoxBridge](../research/alpine_orn_bridge_perf_2026-11-28.md)
- [EXP-010 — benchmark CPU/SIMD isolado](../research/alpine_qwen_cpu_simd_benchmark_2026-11-27.md)
- [Plano Alpine — próximos passos](alpine_orn_next_steps_2026-11-28.md)
- [Blitz Alpine original](alpine_orn_blitz.md)
- [Especificação atual de inferência](../specs/inference_api.md)
- [Arquitetura atual — visão geral](../Architecture/overview.md)


## RH-R1 — consolidação de ownership (2026-12-21)

- Executive: facade própria lazy ou emprestada por injeção; shutdown não encerra a emprestada.
- Goals do mesmo Executive são serializados para não compartilhar simultaneamente a lousa e o contexto.
- Task factory: cliente padrão é InferenceFacade (auto), não uma Bridge direta; cliente injetado permanece emprestado.
- TaskRunner: execução e close coordenados pelo mesmo lock; close é idempotente.
- Bridges especializadas e seleção de transporte permanecem fora desta rodada.
- Validação automatizada adiada para RH-QA; alterações ainda não validadas em execução.

## RH-R2 — ciclo de vida do backend (2026-12-21)

- TTL passa a considerar também o backend nativo; o instante de carga é registrado após inicialização.
- Falha de tokenização durante carga Python libera o backend parcialmente inicializado.
- A facade coordena requisições server, inclusive streaming, com shutdown; não encerra o servidor remoto.
- Mantida a política de fallback existente. Não há replay automático de stream parcial.
- Validação integrada adiada para RH-QA; alterações ainda não testadas.


## RH-R3 — precedência e diagnóstico de seleção (2026-12-21)

- `model_catalog.explain_active_model()` expõe origem, caminho e tentativas da resolução, sem carregar backend ou calcular hash.
- Mantida a precedência legada: ORN_MODEL_PATH > ORN_MODEL_ALIAS > active_alias; tentativas ausentes permanecem visíveis no diagnóstico, mesmo quando há fallback.
- Alias desconhecido é distinguido de caminho ausente. A validação de integridade continua em `verify_entry`.
- Normalização booleana distingue explicitamente off/disable/disabled de ausência (none/null); preserva false em configurações como flash attention.
- Ainda não há garantia de precedência unificada para todos os campos de BridgeConfig nem exposição completa das origens no CLI. O diagnóstico de seleção não substitui validação de formato GGUF ou compatibilidade de runtime.
- Validação automatizada e de integração reservada para RH-QA; não executada nesta rodada.


### RH-R3 — continuação (2026-12-21)

- BridgeConfig registra snapshot da origem do caminho selecionado na construção; stats inclui model_selection.
- Caminho explícito não padrão continua tendo precedência sobre o catálogo. Um caminho explicitamente igual ao default ainda é indistinguível do default implícito.
- verify_entry rejeita diretórios e arquivos vazios e reporta falha de leitura do checksum.
- Não há ainda proveniência completa dos demais campos, validação de cabeçalho GGUF ou detecção de ISA nesta rodada. Gate permanece aberto.
- Testes não executados; validação reservada para RH-QA.


### RH-R4 — CLI, servidor e telemetria (2026-12-21)

- `orn server status --json-output` consulta o status remoto sem inicializar modelo local; em offline retorna JSON com erro e código 1. A saída humana existente foi preservada.
- A consulta de status rejeita respostas JSON que não sejam objetos.
- A agregação de telemetria Vulcan ignora linhas JSON incompletas e registros sem objeto de estatísticas, preservando registros anteriores válidos.
- Escopo parcial: ainda faltam auditoria dos contratos de saída e códigos de retorno dos demais comandos, diagnóstico de recuperação e verificação de drenagem do servidor. Não declarar gate RH-R4 aprovado.
- Testes não executados; validação reservada para RH-QA.


### RH-R4 — continuação

- First contact verifica presença do pacote llama_cpp sem importá-lo; presença não comprova compatibilidade de ABI/ISA.
- Inspeção do modelo distingue arquivo ausente, vazio, pequeno e erro de acesso.
- Loop do servidor deixa de aceitar conexões ao encerrar e aguarda os handlers ativos antes de liberar o runtime. A espera não possui prazo máximo; requisições bloqueadas podem atrasar o encerramento.
- Pendentes: política de timeout/cancelamento de drenagem, padronização dos demais códigos de saída, diagnóstico de recuperação e validação integrada.
- Gate aberto; testes reservados para RH-QA.


### RH-R4 — ajuste de encerramento e CLI

- Commit 0549fcd: Ctrl+C durante o loop de aceitação sinaliza encerramento e drena handlers antes da liberação do modelo.
- `orn-server ask` remove `--tokens N` do prompt e rejeita valores ausentes ou não positivos.
- No Windows, falha de taskkill não remove o PID; no Unix, o servidor remove o PID ao concluir shutdown.
- Limitações: interrupção durante join e handlers bloqueados ainda exigem política de prazo; taskkill /F não é encerramento gracioso. Não liberar o backend à força enquanto houver inferência ativa.
- Gate RH-R4 permanece aberto para auditoria de códigos de saída e validação integrada em RH-QA. Nenhum teste executado nesta rodada.


### RH-R5 — empacotamento e documentação

- Grupos opcionais declarados em pyproject.toml: inference, telemetry, vector, web, build-tools e dev. A CLI base mantém Click; PyTorch não é dependência obrigatória.
- README distingue instalação mínima, extras e provisionamento nativo. requirements.txt permanece legado de desenvolvimento, sem ser executado automaticamente.
- install.py bloqueia --fix e --recompile fora do Windows; a verificação manual continua disponível.
- Limitações: classificação de imports e reconciliação completa de requirements.txt ainda pendentes; extras não garantem disponibilidade de wheel, ABI ou ISA. Não há instalador Linux/musl homologado nesta rodada.
- Matriz de wheels, checksums, rollback e instalação limpa/upgrade ainda exigem implementação e validação. Nenhum artefato foi publicado.
- Gate RH-R5 aberto. Testes e validação de instalação reservados para RH-QA; não executados nesta rodada.
