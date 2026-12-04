# ORN Runtime Hardening — Blitz de desenvolvimento

**Versão do plano:** 0.2 — histórico de execução alinhado ao roadmap consolidado  
**Data:** 2026-11-28  
**Fase:** refatoração incremental / ORN Runtime v1  
**Estado:** Etapas 1–5 implementadas e validadas; RH-02 é o próximo gate ativo; ver roadmap consolidado  
**Roadmap operacional atual:** [Roadmap consolidado da refatoração](orn_runtime_refactor_roadmap_2026-12-04.md)  
**Desenho histórico:** [Rascunho de arquitetura e contratos](orn_runtime_hardening_design_draft_2026-11-28.md)  
**Evidência técnica:** [EXP-012 — SiCDoxBridge no Alpine/QEMU](../research/alpine_orn_bridge_perf_2026-11-28.md)  
**Experimento de backend:** [EXP-010 — CPU genérico vs. otimizado](../research/alpine_qwen_cpu_simd_benchmark_2026-11-27.md)  
**Contrato de configuração:** [ADR-003 — InferenceConfig](../decisions/ADR-003-inference-config-contract.md)

---

## Nota de atualização — 2026-12-04

Este documento preserva o histórico dos gates e dos checkpoints de implementação. O plano operacional corrente foi consolidado em [orn_runtime_refactor_roadmap_2026-12-04.md](orn_runtime_refactor_roadmap_2026-12-04.md).

- As Etapas 1–5 do núcleo de ownership foram implementadas e validadas no Windows / Python 3.12.4.
- A configuração pública `InferenceConfig` da ADR-003 já possui implementação e testes unitários na branch atual; a validação real em Alpine/Linux continua pendente.
- A última suíte conhecida contém 217 testes: 202 aprovados e 15 falhas preexistentes, sem regressões novas identificadas.
- As 15 falhas devem ser triadas separadamente; não são tratadas automaticamente como defeitos confirmados.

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

### RH-01 — Arquitetura atual e contrato de inferência [P0] — fronteira, ownership e fluxo principal validados; documentação final pendente

**Objetivo:** transformar a decisão de usar `InferenceFacade` em um fluxo coerente entre CLI, Executive, servidor, web e integrações, sem duplicar recursos.

**Decisões já aceitas:** `InferenceFacade` será a fronteira pública canônica de inferência ([ADR-001](../decisions/ADR-001-inference-facade.md)); ownership da sessão, serialização e shutdown estão definidos ([ADR-002](../decisions/ADR-002-runtime-ownership.md)).

Tarefas:
- [x] Definir `InferenceFacade` como contrato público de inferência.
- [x] Mapear chamadas e ownership entre CLI, Executive, InferenceFacade, InferQueue, Bridge, Server e Web.
- [x] Localizar os pontos relevantes que instanciam diretamente `SiCDoxBridge` e classificar usos públicos, internos e especializados.
- [x] Definir quem possui sessão direct, Bridge, modelo, fila/lock, TTL e shutdown em [ADR-002](../decisions/ADR-002-runtime-ownership.md).
- [x] Definir o contrato público `InferenceConfig` e sua injeção via `InferenceFacade(direct_config=...)`, sem expor `BridgeConfig`, conforme ADR-003; a homologação de integração multiplataforma permanece em RH-02/RH-03.
- [x] Fixar a preservação inicial de `SiCDoxBridge.ask() -> str`, `GoalResult` e `StreamEvent`.
- [ ] Documentar erros, estado, fallback e semântica de streaming.
- [x] Definir uma facade por escopo de aplicação, compartilhada por injeção quando vários consumidores precisarem da mesma sessão; Executive, WebServer, TaskRunner e orn-server foram migrados/ajustados nos checkpoints das Etapas 2, 4 e 5.

**Inventário inicial (28-11-2026; histórico):** o parágrafo acima descrevia o estado anterior às Etapas 1–5. O estado atual e as exceções ainda existentes estão registrados nos checkpoints das Etapas 2–5 e no [roadmap consolidado](orn_runtime_refactor_roadmap_2026-12-04.md). Ferramentas especializadas como `diff_engine` e `benchmark_tuner` continuam sujeitas à auditoria própria; não devem ser migradas cegamente.

**Entregáveis:** ADR-001 e ADR-002 aceitos; ADR-003 aprovada e implementada parcialmente; caminho principal da facade e ownership das Etapas 1–5 implementados e validados. A estabilização integral da API e da documentação permanece em RH-07.

**Gate RH-01:** validado quanto à fronteira pública e ownership dos caminhos principais. Permanecem em aberto a documentação final de erros/estado/streaming e a auditoria de ferramentas especializadas; acompanhar em RH-02, RH-03 e RH-07.

### Registro inicial de implementação — 2026-11-29 (histórico, branch derivada de main)

**Branch:** `feat/runtime-ownership-stage-1`  
**Escopo:** implementação inicial da Etapa 1, baseada em `main`; posteriormente portada para a branch Alpine integrada.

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

**Nota de histórico:** esta primeira branch não foi validada no checkout Alpine do usuário. A validação válida e comparável está registrada no checkpoint de integração Alpine abaixo.

**Fora do escopo desta etapa:** configuração pública (RH-ADR-03), ownership de WebServer/TaskRunner, drenagem do `orn-server` e migração do `diff_engine`. A migração do Executive está registrada em checkpoint separado abaixo.



### Checkpoint de integração com a linha Alpine — 2026-11-29

**Branch:** `feat/runtime-ownership-stage-1-alpine`  
**Base:** `linux-alpine-sicdox-bridge`  
**Estado:** Etapa 1 implementada e validada na linha Alpine (Windows / Python 3.12.4).

A primeira branch de implementação havia sido criada sobre `main`, que divergiu da linha Alpine e não continha parte dos testes e ajustes recentes. Para evitar sobrescrever trabalho da linha Alpine, foi criada esta branch separada a partir de `linux-alpine-sicdox-bridge`.

A integração preserva a API `InferenceConfig` da facade e a continuação de geração por `finish_reason="length"` existente no bridge Alpine. Foram portados o lifecycle da facade, o cancelamento determinístico do streaming nativo, a limpeza de backend nativo parcialmente carregado, o encaminhamento de `system_hint` e a suíte de 14 testes de lifecycle.

**Validação concluída na linha Alpine integrada (Windows / Python 3.12.4):**

- Testes focados: `tests/test_inference_facade_lifecycle.py`, `tests/test_inference_facade_config.py` e `tests/test_inference_config.py`: **52 aprovados, 0 falhas**.
- Suíte completa: **195 coletados, 180 aprovados, 15 falhas**.
- Baseline medido na branch Alpine antes da integração: **181 coletados, 166 aprovados, 15 falhas**.
- As 15 falhas da suíte completa são as mesmas observadas no baseline. Os 14 testes novos foram aprovados, portanto não foi detectada regressão adicional.
- A falha inicial de `threading` no streaming nativo foi corrigida; `test_native_stream_close_signals_callback_and_joins_worker` passou na repetição.
- O teste de continuação de geração por `finish_reason="length"` também passou nesta branch, preservando o comportamento que já existia na linha Alpine.

**Conclusão do gate da Etapa 1:** validado no ambiente Windows/Python 3.12.4 para os testes focados e para a suíte atual, sem aumento das falhas existentes. As 15 falhas remanescentes permanecem fora do escopo das alterações da Etapa 1 e devem ser acompanhadas separadamente.

**Próximo estágio:** a migração do Executive e a retirada do uso de `InferQueue` no fluxo principal estão em andamento; ver checkpoint seguinte.

**Transição:** a validação foi concluída sem regressões adicionais. A migração do Executive começou em seguida e está registrada no checkpoint da Etapa 2 abaixo.


### Checkpoint de implementação — Etapa 2: Executive — 2026-11-29

**Branch:** `feat/runtime-ownership-stage-1-alpine`  
**Estado:** implementação publicada e validada na linha Alpine (Windows / Python 3.12.4).

Implementado em `engine/core/executive.py`:

- O Executive aceita uma facade injetada ou cria uma única facade lazy com `prefer="auto"`.
- Ownership explícito: a facade criada pelo Executive é fechada por `shutdown(force=True)` (respeitando `persistent`); uma facade injetada nunca é fechada pelo Executive.
- O atributo e o fluxo de uso de `InferQueue` foram removidos do Executive; a classe `engine/runtime/infer_queue.py` permanece no repositório até concluir auditoria de imports/compatibilidade.
- `think` envia `max_tokens`, `token_hint` e `system_hint` por `InferenceFacade.ask()`; a limpeza final usa `clear_context()`, sem acessar `bridge._ctx`.
- `audit` usa a mesma facade, removendo a seleção manual entre cliente TCP e Bridge local.
- `CodeHook` e `CodeAssembler` recebem a facade como cliente de inferência por meio de seu método `ask()`; a anotação estrutural formal será consolidada na etapa de Protocol.
- `bridge_stats()` consulta `facade.status()`, preservando o formato de `Bridge.stats()` em direct e expondo estado/ownership remoto em server.
- Adicionada `tests/test_executive_inference_facade.py` cobrindo hints de think, lazy creation, ownership, persistência, status direct/server, audit e injeção no CodeAssembler.

**Validação direcionada (Windows / Python 3.12.4, 2026-11-29):**

- Comando: `python -m pytest tests/test_executive_inference_facade.py tests/test_executive_decompose.py tests/test_inference_facade_lifecycle.py tests/test_inference_facade_config.py -q`
- Resultado: **33 testes aprovados, 0 falhas**.

**Validação completa (Windows / Python 3.12.4, 2026-12-04):**

- Testes direcionados: **33/33 aprovados**.
- Suíte completa: **203 coletados, 188 aprovados, 15 falhas**.
- As 15 falhas coincidem com as 15 falhas do baseline Alpine anterior à Etapa 2: DoxoBoard (1), CLI (3), CodeAssembler (4), índice local (1), probe CLI (3) e cache de streaming web (3).
- Os oito novos testes de `test_executive_inference_facade.py` passaram; os três testes de decomposição do Executive e os testes de facade/lifecycle também passaram.
- Nenhuma falha nova foi observada após a migração do Executive.
- A pesquisa Numpyless estava isolada em outra branch durante esta execução; a branch Runtime foi atualizada por fast-forward e não contém as alterações experimentais.

**Conclusão do gate da Etapa 2:** validado quanto aos testes direcionados e à ausência de novas regressões na suíte completa. As 15 falhas preexistentes continuam abertas e devem ser tratadas separadamente.

**Próximo estágio:** consolidar os Protocols/interfaces estruturais de inferência para CodeHook e CodeAssembler, após inventariar os consumidores e chamadas existentes. `InferQueue` permanece no repositório até auditoria de imports/compatibilidade. WebServer, TaskRunner e drenagem do `orn-server` continuam fora desta etapa.


### Checkpoint de implementação — Etapa 3: Protocol estrutural — 2026-12-04

**Branch:** `feat/runtime-ownership-stage-1-alpine`  
**Estado:** implementação publicada e validada no ambiente Windows / Python 3.12.4 em 2026-12-04.

**Inventário e decisão de contrato:**

- `engine/thinking/code_hook.py`: `_run_c_fix_loop`, `_run_assembler_fix` e `apply_code_hook` usam somente `ask(prompt, max_tokens=...)`.
- `engine/thinking/assembler.py`: `_refine_loop` usa somente `ask(prompt, max_tokens=...)`.
- `engine/core/executive.py` injeta a `InferenceFacade`; `engine/web/handler.py` usa adaptadores locais sobre a facade; `engine/tools/server_client.py` oferece um adaptador TCP; `engine/tasks/hooks.py` encaminha o cliente recebido. Esses consumidores não exigem operações de lifecycle do cliente.
- Foi criado `engine/api/protocols.py`, com o Protocol estrutural `InferenceClient`. O contrato exige apenas `ask(prompt, max_tokens=...) -> str`; não presume `stats`, `clear_context` ou `shutdown`.
- `InferenceClient` foi exportado pela API pública `engine.api`.
- As anotações de `apply_code_hook` e `CodeAssembler` foram migradas de `SiCDoxBridge` para `InferenceClient`. Os parâmetros públicos continuam chamados `bridge` para preservar chamadas existentes por palavra-chave.
- `InferQueue`, `WebServer`, `TaskRunner` e a drenagem de `orn-server` não foram alterados nesta etapa.

**Validação (Windows / Python 3.12.4, 2026-12-04):**

- Testes direcionados: `python -m pytest tests/test_inference_client_protocol.py tests/test_assembler_task_parts.py tests/test_executive_inference_facade.py -q` — **13 aprovados, 0 falhas**.
- Suíte completa: `python -m pytest tests/ -q` — **205 coletados, 190 aprovados, 15 falhas**.
- As 15 falhas são as mesmas do baseline anterior à Etapa 3: DoxoBoard (1), CLI/tutorial e defaults do think (3), CodeAssembler (4), índice local (1), probe CLI (3) e cache de streaming web (3).
- As duas novas verificações em `tests/test_inference_client_protocol.py` passaram. O total de testes aprovados cresceu de 188 para 190, acompanhando o acréscimo de dois testes; nenhuma falha nova foi observada.
- Resultado de CI não consultado; esta validação foi executada localmente no Windows/Python 3.12.4.

**Conclusão do gate da Etapa 3:** validada. A interface estrutural mínima `InferenceClient` está aplicada a `CodeHook` e `CodeAssembler`, preservando o argumento público `bridge=` e sem regressões novas na suíte completa.

**Próximo gate:** auditoria e implementação de ownership do `WebServer` e do `TaskRunner`, registradas no checkpoint da Etapa 4 abaixo. A drenagem do `orn-server` e a remoção de `InferQueue` continuam fora deste estágio.


### Checkpoint de implementação — Etapa 4: WebServer e TaskRunner — 2026-12-04

**Branch:** `feat/runtime-ownership-stage-1-alpine`  
**Estado:** implementação publicada e validada no Windows / Python 3.12.4 em 2026-12-04.

**Auditoria e implementação — WebServer:**

- `engine/web/server.py`: o construtor agora aceita `facade: InferenceFacade | None`. Facade criada internamente é própria; facade injetada é emprestada.
- `ORNHandler` continua recebendo a mesma facade e o mesmo `StreamCache` por meio de `functools.partial`, compartilhados pelos handlers.
- `stop()` é idempotente. Quando chamado por outra thread durante `serve_forever()`, chama `shutdown()`; em seguida `server_close()` espera os handlers, porque `daemon_threads=False` e `block_on_close=True`. Só depois limpa o cache e encerra a facade própria.
- O timer de abertura do navegador é guardado e cancelado no encerramento.
- `start()` captura SIGTERM em POSIX e SIGBREAK no Windows para executar o caminho de limpeza. `engine/web/cli.py` envia CTRL_BREAK_EVENT no Windows e deixa o próprio servidor remover o PID file após encerrar.

**Auditoria e implementação — TaskRunner:**

- `TaskRunner` agora recebe `InferenceClient`; `owns_inference=False` é o padrão, mantendo o cliente injetado como recurso emprestado.
- `close()` e `shutdown()` são idempotentes e encerram somente o cliente marcado como próprio. Um lock serializa `run()` e `close()`, fazendo o fechamento aguardar a execução ativa e impedir novas execuções depois do fechamento.
- `clear_context()` continua uma capacidade opcional, consultada estruturalmente; não foi acrescentada ao Protocol mínimo.
- `build_default_runner()` cria `InferenceFacade(prefer="auto")` quando não recebe cliente e transfere explicitamente a propriedade ao runner. Se a construção falhar depois da criação da facade, a factory tenta encerrá-la.
- `engine/tasks/cli.py`: `task run` e `task resume` fecham o runner em `finally`. O parâmetro histórico `bridge=` e o atributo `runner.bridge` foram preservados.

**Testes adicionados:**

- `tests/test_runtime_ownership_stage4.py`: sete verificações para facade emprestada/própria no WebServer, ordem de drenagem dos handlers, compartilhamento de facade/cache, flags do servidor HTTP, espera de run ativo pelo TaskRunner e ownership da factory.

**Validação (Windows / Python 3.12.4, 2026-12-04):**

- Testes direcionados: `python -m pytest tests/test_runtime_ownership_stage4.py tests/test_server_web_entrypoints.py -q` — **12 aprovados, 0 falhas**.
- Testes embutidos da factory: `python -m engine.tasks.factory --test` — **8 testes aprovados**.
- Suíte completa: `python -m pytest tests/ -q` — **212 coletados, 197 aprovados, 15 falhas**.
- As 15 falhas são idênticas às 15 falhas do baseline da Etapa 3 (205 coletados, 190 aprovados): DoxoBoard (1), CLI/tutorial e defaults do think (3), CodeAssembler (4), índice local (1), probe CLI (3) e cache de streaming web (3).
- Nenhuma falha nova foi observada após a implementação de ownership do WebServer e TaskRunner.

**Conclusão do gate da Etapa 4:** validada. A ownership da facade injetada/própria, a drenagem dos handlers HTTP e o fechamento de inferência do TaskRunner foram testados no Windows/Python 3.12.4.

**Próxima etapa:** auditar o ciclo de vida do processo `orn-server` e concluir o inventário de imports/usos de `InferQueue`. Preservar a classe até demonstrar que não há consumidores nem contratos de compatibilidade pendentes.


### Checkpoint de implementação — Etapa 5: orn-server e InferQueue — 2026-12-04

**Estado:** auditoria concluída nos caminhos de runtime, drenagem implementada e validada no Windows / Python 3.12.4 (2026-12-04).

**Achados em `engine/server/server.py`:**

- `_serve()` criava uma thread daemon para cada conexão e não guardava referência aos handlers ativos. Após receber sinal de parada, o loop deixava de aceitar novas conexões, mas `_start()` podia chamar `_shutdown()` enquanto os handlers ainda usavam o backend.
- `_infer()` serializava o backend Python, mas a chamada nativa não usava o mesmo lock. `_infer_stream()` não mantinha lock compartilhado com inferência síncrona; requisições simultâneas podiam acessar o mesmo backend concorrencialmente.
- A tokenização interna e os endpoints tokenize/detokenize também acessam o objeto de modelo.
- No Windows, `ServerCLI._stop()` usava `taskkill /F`, impedindo a execução de um shutdown limpo.

**Implementação publicada:**

- `engine/server/server.py`: adicionado `_active_handlers` protegido por `Condition`; cada worker é não-daemon, registra-se antes de iniciar e remove-se em `finally`.
- `_serve()` fecha o listener quando o sinal é recebido e aguarda o conjunto de handlers ativos ficar vazio antes de retornar.
- `_shutdown()` tornou-se idempotente, define o evento de parada e aguarda `_inference_lock` antes de liberar backend nativo/Python e recursos de sandbox.
- `_inference_lock` agora protege inferência Python, inferência nativa, streaming durante toda a iteração, tokenização e detokenização.
- O handler do stream fecha explicitamente o iterador em `finally`, inclusive quando o cliente desconecta, para liberar o lock.
- `ServerCLI._stop()` usa `SIGTERM` em POSIX e `CTRL_BREAK_EVENT` no Windows; o PID file é removido pelo próprio processo depois da drenagem.
- A inicialização agora coloca carga do modelo e abertura do listener sob `try/finally`, para que uma falha de startup também percorra `_shutdown()`.

**Auditoria de `InferQueue`:**

- `engine/core/executive.py` na branch atual não contém import, atributo ou chamada de `InferQueue`/`_infer_queue`.
- `tests/test_executive_inference_facade.py` verifica explicitamente que o Executive não possui `_infer_queue`.
- `engine/runtime/infer_queue.py` permanece como único módulo de implementação encontrado nos caminhos de runtime inspecionados; não foi removido nem alterado.
- As referências restantes em ADRs e documentos de arquitetura descrevem o estado histórico anterior à migração do Executive. A busca do código-base padrão também mostra a referência antiga no Executive de `main`; ela não corresponde à versão atual da branch de feature.
- A classe será preservada até a decisão explícita de compatibilidade/API e uma varredura final de todos os consumidores da branch.

**Testes adicionados:**

- `tests/test_server_shutdown.py`: drenagem de handlers ativos; worker não-daemon; lock mantido durante streaming; shutdown espera inferência nativa ativa e é idempotente; stream interrompido libera o lock; `orn-server stop` usa o sinal Windows esperado e preserva o PID file até a saída do servidor.

**Validação concluída (Windows / Python 3.12.4, 2026-12-04):**

- Testes direcionados: `python -m pytest tests/test_server_shutdown.py tests/test_server_telemetry.py tests/test_server_web_entrypoints.py -q` — **16 aprovados, 0 falhas**.
- Suíte completa: `python -m pytest tests/ -q` — **217 coletados, 202 aprovados, 15 falhas**.
- As 15 falhas são idênticas às do baseline validado da Etapa 4: DoxoBoard (1), CLI/tutorial e defaults do think (3), CodeAssembler (4), índice local (1), probe CLI (3) e cache de streaming web (3).
- Os cinco testes novos de `test_server_shutdown.py` passaram. Nenhuma falha nova foi observada após a drenagem do `orn-server`.
- O resultado foi obtido no Windows com Python 3.12.4.

**Conclusão do gate da Etapa 5:** validada. O servidor aguarda handlers e inferências ativos antes de liberar o backend, serializa o acesso ao modelo e mantém shutdown limpo/idempotente nos cenários cobertos. As 15 falhas preexistentes permanecem fora do escopo desta etapa. `InferQueue` continua preservada.

### Registro de isolamento da pesquisa Numpyless — 2026-12-04

A pesquisa de backend Numpyless foi isolada da implementação Runtime Ownership:

- Branch de pesquisa: `research/numpyless-llama-backend`, preservando os commits `ae08e95` e `849bec7`.
- Branch Runtime: `feat/runtime-ownership-stage-1-alpine`, com commit de reversão `4d6d56f` que restaura o conteúdo da árvore ao estado de `4562e54` (Etapa 2 após os testes direcionados), sem apagar o histórico.
- O resultado intermediário de suíte executado enquanto os commits de pesquisa estavam presentes foi 187/203 aprovados e 16 falhas. Não foi usado como validação da Etapa 2.
- A falha adicional em `test_bridge_memo_put_first_insert_does_not_emit_forensic` foi rastreada à pesquisa: `_memo_order_discard()` passou a imprimir o `ValueError` capturado em vez de ignorá-lo. Essa mudança está preservada apenas na branch de pesquisa.
- O usuário confirmou o checkout da branch Runtime após o isolamento, repetiu a suíte e obteve 188/203 aprovados com as mesmas 15 falhas do baseline. A falha de memoização deixou de ocorrer.

A pesquisa mantém seus experimentos, benchmarks, wrapper C, bridge nativa, testes e documentos na branch própria. Não incorporá-los ao fluxo Runtime Ownership até revisão independente.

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

1. A persistência geral de opções via `orn config` deve existir além do modelo? Se sim, qual escopo e precedência? O contrato temporário de sessão `InferenceConfig` já está aprovado e parcialmente implementado pela ADR-003.
2. Qual schema de status/diagnóstico será estabilizado para direct e server?
3. Qual conjunto de plataformas entra efetivamente no Runtime v1?
4. Qual é o pacote mínimo de dependências de CLI, inferência e servidor?
5. O backend `orn.dll` continua como backend opcional Windows ou será formalmente isolado como plugin?
6. Quais comandos existentes serão mantidos, renomeados ou apenas documentados?

Decisões aceitas: [ADR-001 — InferenceFacade como fronteira pública](../decisions/ADR-001-inference-facade.md) e [ADR-002 — ownership da sessão e ciclo de vida](../decisions/ADR-002-runtime-ownership.md).

## 11. Ordem de execução

A sequência operacional revisada é RH-02 → RH-03 → RH-04 → RH-05 → RH-06 → RH-07/RH-08. RH-TRIAGE-01 pode ocorrer em paralelo; RH-09 permanece bloqueado até RH-06. Ver [roadmap consolidado](orn_runtime_refactor_roadmap_2026-12-04.md).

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
