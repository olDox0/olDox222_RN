# ORN — Roadmap consolidado da refatoração do Runtime

**Versão:** 1.4 — RH-02 em execução  
**Data:** 2026-12-04  
**Branch de referência:** `feat/runtime-ownership-stage-1-alpine`  
**Último HEAD de código validado no Windows:** `a48adbeb0f36bbfb3dff1562172f0c0258762b0a` (RH-02B + correção do teste de shutdown)  
**Estado atual:** RH-02B validado no Windows; suíte completa retornou ao baseline de 15 falhas; integração Alpine/Linux pendente  
**Plano de execução histórico:** [ORN Runtime Hardening Blitz](orn_runtime_hardening_blitz_2026-11-28.md)  
**Decisões:** [ADR-001](../decisions/ADR-001-inference-facade.md), [ADR-002](../decisions/ADR-002-runtime-ownership.md), [ADR-003](../decisions/ADR-003-inference-config-contract.md)

---

## 1. Objetivo

Consolidar o ORN como um runtime local previsível e instalável, com uma única fronteira pública de inferência, ownership explícito, seleção segura de backend, configuração rastreável, diagnóstico útil e validação reproduzível.

A refatoração não tem como objetivo reescrever o ORN nem criar uma arquitetura paralela. O trabalho deve consolidar os componentes existentes e remover divergências comprovadas, preservando os contratos úteis.

### Resultado esperado — ORN Runtime v1

- CLI, aplicações Python e WebServer usam a mesma fronteira pública de inferência.
- O modelo tem um único proprietário por sessão/processo.
- Backend e modelo são selecionados por regras explícitas e compatíveis com o host.
- Configuração efetiva e procedência podem ser inspecionadas sem carregar o modelo.
- Instalação e dependências são separadas por capacidade e plataforma.
- Erros, status, streaming e shutdown têm comportamento documentado.
- A instalação limpa e o fluxo operacional são testados em cada plataforma declarada como suportada.

## 2. Estado consolidado

### 2.1 Entregue e validado

As cinco etapas de ownership e migração da fronteira de inferência foram implementadas na branch de referência:

| Etapa | Escopo | Situação |
|---|---|---|
| 1 | InferenceFacade: lifecycle, lock, streaming, fallback e shutdown | Validada |
| 2 | Executive migrado para InferenceFacade; InferQueue removida do fluxo principal | Validada |
| 3 | Protocol estrutural InferenceClient para CodeHook e CodeAssembler | Validada |
| 4 | Ownership e encerramento de WebServer e TaskRunner | Validada |
| 5 | Drenagem de handlers, serialização e shutdown de orn-server | Validada |

**Evidência mais recente fornecida pelo ambiente Windows / Python 3.12.4 (2026-12-04):**

- Testes do servidor: `16 passed`.
- Testes direcionados de configuração: `66 passed`.
- Suíte completa: `221 collected, 206 passed, 15 failed`.
- As 15 falhas são exatamente as mesmas do baseline anterior (`217 collected, 202 passed, 15 failed`). Os quatro testes adicionais passaram; não foi observada regressão nova.

A validação confirma os testes executados no Windows. Não equivale à homologação completa do runtime em Alpine/Linux nem a uma instalação limpa de release.

### 2.2 Configuração pública: implementação parcial já existente

A ADR-003 deixou de ser apenas uma proposta. A branch contém:

- `InferenceConfig` imutável e validada em `engine/api/config.py`;
- `InferenceFacade(..., direct_config=...)`;
- resolução interna para `BridgeConfig` em `engine/api/_config_resolver.py`;
- validação de caminho/alias explícitos e precedência dos overrides públicos;
- rejeição de `direct_config` quando `prefer="server"`;
- uso da configuração direta apenas no modo direct ou no fallback do modo auto;
- testes em `test_inference_config.py`, `test_inference_facade_config.py`, `test_native_backend_selection.py` e `test_kv_cache_options.py`.

Os testes direcionados e a suíte completa foram executados no Windows/Python 3.12.4: 66/66 testes direcionados passaram; na suíte completa, 206/221 passaram e as 15 falhas permaneceram idênticas ao baseline anterior. Ainda falta o gate de integração real em Alpine/Linux e a conclusão do diagnóstico de procedência para todos os valores relevantes. A persistência geral de `orn config` continua fora do contrato aprovado pela ADR-003.

### 2.3 Dívida de testes conhecida

A suíte tem 15 falhas repetidas desde o baseline anterior à Etapa 2. Elas não devem ser consideradas automaticamente defeitos confirmados: cada uma precisa ser comparada ao contrato e à implementação atuais antes de alterar o código ou o teste.

| Grupo | Testes | Falha observada | Tratamento |
|---|---:|---|---|
| Blackboard | 1 | `DoxoBoard(store_path=...)` não é aceito | Verificar contrato atual de persistência e chamada esperada |
| CLI/tutorial | 1 | tutorial não lista `orn web start` | Conferir comandos reais e atualizar tutorial/teste |
| CLI/think | 2 | marcador drawer-only divergente; default code-only 192 vs. 96 | Decidir e documentar contrato de saída/default |
| CodeAssembler | 4 | sucesso, retry, fallback e diagnóstico não atendem às asserções | Auditar fluxo e formato de retorno antes de corrigir |
| Índice local | 1 | ausência de sugestão próxima para ZIM inexistente | Verificar se a sugestão pertence ao contrato atual |
| Probe CLI | 3 | JSON contaminado por texto e exit code offline divergente | Corrigir separação stdout/stderr e contrato de exit code |
| Web stream cache | 3 | testes esperam funções globais antigas que não existem no módulo atual | Comparar com a classe `StreamCache`; decidir compatibilidade ou atualizar testes obsoletos |

Essa dívida terá trilha própria de triagem. Não deve bloquear alterações de ownership já validadas, nem ser “resolvida” enfraquecendo asserções.

## 3. Arquitetura-alvo e invariantes

Fluxo principal:

```text
CLI ---> SiCDoxExecutive ----+
                              |
API Python -------------------+----> InferenceFacade
                              |          /       \
Web ---> ORNHandler ----------+         /         \
                                      direct     server
                                        |           |
                                        v           v
                                   SiCDoxBridge  orn-server
                                        |           |
                                        v           v
                                   Backend local  Backend do processo
```

### Invariantes obrigatórios

1. **Uma fronteira pública:** consumidores comuns usam `InferenceFacade`; `SiCDoxBridge` permanece implementação interna ou ferramenta especializada.
2. **Um proprietário por recurso:** uma facade fecha somente a Bridge que criou. Recursos injetados são emprestados.
3. **Servidor remoto independente:** facade em modo server é cliente; não encerra o processo nem o modelo remoto.
4. **Serialização por sessão:** facade direta serializa operações da própria sessão; `orn-server` serializa o backend que possui. Não envolver a facade com um segundo lock/fila concorrente.
5. **InferQueue preservada temporariamente:** o Executive não a usa. O módulo só será removido após varredura completa dos consumidores na branch e decisão de compatibilidade.
6. **Sem camada redundante:** não criar `RuntimeManager`, `BackendManager`, singleton global ou segunda facade sem lacuna demonstrada e ADR.
7. **Configuração separada por ownership:** `direct_config` configura a sessão direta. A configuração do processo remoto pertence à inicialização do `orn-server`.
8. **Status sem side effects:** ajuda e diagnóstico básico não carregam GGUF nem inicializam backend.
9. **Fallback visível:** modo auto pode fazer fallback; seleção explícita incompatível deve falhar com causa identificável.
10. **Compatibilidade comprovada:** wheel otimizado por ISA não pode ser tratado como universal.

## 4. Sequência de execução

### RH-02 — Configuração, modelo e capacidades da máquina [P0]

**Estado:** implementação parcial de procedência e metadados publicada; validação local pendente.

**Concluído antes deste checkpoint:**
- contrato público `InferenceConfig` e injeção `direct_config`;
- adaptação interna para `BridgeConfig`;
- validações dos campos e precedência de overrides explícitos;
- caminho/alias explicitamente fornecidos por `InferenceConfig` sem fallback silencioso;
- seleção persistente de modelo continua no `model_catalog`, com `ModelRegistry` como facade interna sobre o mesmo catálogo.

**Checkpoint RH-02A — procedência e inspeção de modelo (2026-12-04):**
- `resolve_bridge_config_with_sources()` agora resolve a configuração efetiva e registra a origem dos campos públicos: `direct_config`, ambiente, perfil de memória, defaults da Bridge ou default da facade.
- `InferenceFacade.status()` passa a separar `requested_inference_config` de `inference_config` efetiva e inclui `configuration_valid`.
- O status direto registra alias selecionado, caminho do modelo, se é absoluto ou relativo ao diretório corrente, existência do arquivo e tamanho.
- Caminho/alias explicitamente inválido retorna `configuration_valid=false` e `configuration_error`, sem esconder a causa; a criação da sessão continua rejeitando a seleção inválida.
- Quando o alias possui metadados, o status pode exibir base/quantização e SHA-256 armazenado no cache local, marcado explicitamente como **não verificado**. O status não calcula hash nem carrega o modelo.
- Foram adicionados testes em `tests/test_inference_facade_config.py` para precedência e procedência por ambiente/perfil, modelo ativo de catálogo, metadados e overrides explícitos.
- A mudança de código e os testes foram executados no ambiente local Windows/Python 3.12.4. Os 66 testes direcionados passaram; a suíte completa terminou com 206/221 aprovados e as mesmas 15 falhas preexistentes do baseline. RH-02A está validado no Windows, sem regressões novas identificadas. Isso não substitui a integração real em Alpine/Linux.

**RH-02B — seleção estrita de alias (validado no Windows / Python 3.12.4):**

- `ORN_MODEL_PATH` continua tendo precedência sobre `ORN_MODEL_ALIAS` e é preservado mesmo quando o caminho ainda não existe.
- Um `ORN_MODEL_ALIAS` definido, mas não catalogado, sem arquivo ou apontando para diretório, agora gera erro identificável; não cai no `active_alias` nem no caminho default.
- Um `active_alias` configurado no catálogo, mas inválido, também gera erro em vez de ser ignorado.
- `resolve_alias()` mantém seu comportamento genérico; a validação de arquivo é específica da seleção de modelo.
- `BridgeConfig` não engole mais erros de seleção do catálogo. O adaptador público valida a seleção antes de construir a Bridge e evita uma segunda resolução implícita.
- `InferenceFacade.status()` informa alias, origem, caminho conhecido e estado (`unresolved-alias`, `missing` ou `not-a-file`) sem carregar o modelo.
- Overrides válidos de `InferenceConfig.model_path` ou `model_alias` continuam acima das variáveis ambientais, inclusive quando `ORN_MODEL_ALIAS` é inválido.

Foram acrescentados 11 testes em `test_inference_config.py` e `test_inference_facade_config.py`. A validação local concluiu com 77/77 testes direcionados aprovados. A suíte completa terminou com 217 aprovados e 15 falhas, exatamente a mesma lista de falhas do baseline histórico; não foram identificadas regressões novas atribuíveis ao RH-02B.

**Inventário observado de configuração:**
- Modelo: `ORN_MODEL_PATH`, `ORN_MODEL_ALIAS`, alias ativo em `model_catalog`, caminho default da Bridge.
- Perfil/limite: `ORN_MEMORY_PROFILE`, `ORN_ACTIVE_WINDOW`.
- Sampling: `ORN_MIN_P`; temperatura, top-p, top-k e repeat-penalty não possuem override ambiental neste arquivo e permanecem nos defaults da Bridge ou em `InferenceConfig`.
- KV/RoPE: `ORN_CACHE_TYPE_K`, `ORN_CACHE_TYPE_V`, `ORN_ROPE_FREQ_BASE`, `ORN_ROPE_FREQ_SCALE`, `ORN_FLASH_ATTN`.
- Memória/execução: `ORN_USE_MMAP`, `ORN_USE_MLOCK`, `ORN_NO_ALLOC`, `ORN_PIN_THREADS`, `ORN_CONT_BATCHING`.
- CPU: `ORN_CPU_MASK`, `ORN_CPUSET`.
- Contexto/memoização: `ORN_REPETITION_MEMO`, `ORN_REPETITION_MEMO_SIZE`, `ORN_CONTEXT_ROTATION`, `ORN_CONTEXT_COMPACT_RATIO`.
- Limite de resposta interno: `ORN_RESPONSE_HARD_LIMIT`.
- Seleção de backend `ORN_NATIVE_BACKEND` fica para RH-03, não deve ser confundida com configuração de modelo.

**Pendências restantes:**
- executar os testes de configuração e a integração real no Alpine/QEMU;
- decidir/documentar a semântica de caminhos relativos. O comportamento atual do catálogo usa caminhos relativos ao diretório de trabalho do processo; o status agora explicita essa base, mas não a altera;
- executar validação de integração real em Alpine/QEMU para alias ambiental inválido, alias ativo obsoleto e precedência de `InferenceConfig`;
- fechar o contrato de metadados locais e de verificação: status só informa hash armazenado; `model_catalog.verify_entry()` é que calcula e compara o arquivo;
- resolver a discrepância de distribuição: o código comenta que `data/model_catalog.json` é versionado, mas `.gitignore` exclui `data/` e não há catálogo presente na branch. Decidir se o catálogo deve continuar por instalação ou se haverá somente um template versionado sem caminhos locais;
- separar claramente seleção persistente de modelo (`orn models use`) de overrides temporários (`InferenceConfig`);
- decidir, em trabalho separado, se `orn config` ganhará persistência para opções além do modelo.

**Validação Windows — RH-02A (Python 3.12.4; histórico):**
```cmd
python -m pytest tests/test_inference_config.py tests/test_inference_facade_config.py tests/test_kv_cache_options.py tests/test_native_backend_selection.py -q
# 66 passed — RH-02A

python -m pytest tests/ -q
# 221 collected, 206 passed, 15 failed — RH-02A
```
As 15 falhas eram idênticas ao baseline anterior. RH-02B acrescentou 11 testes e foi validado separadamente abaixo. **Validação Alpine/QEMU pendente.**

**Comandos para validar RH-02B no Windows:**

```cmd
git pull --ff-only
python -m pytest tests/test_inference_config.py tests/test_inference_facade_config.py tests/test_kv_cache_options.py tests/test_native_backend_selection.py -q
python -m pytest tests/ -q
```
A execução RH-02B deve coletar 11 testes a mais que RH-02A. Registrar o resultado real e comparar os IDs de falha antes de atualizar o baseline.

**Validação Windows — RH-02B (Python 3.12.4):**

```cmd
python -m pytest tests/test_inference_config.py tests/test_inference_facade_config.py tests/test_kv_cache_options.py tests/test_native_backend_selection.py -q
# 77 passed

python -m pytest tests/test_server_shutdown.py::test_serve_waits_for_active_handler_before_returning -q
# 4 execuções individuais mostradas: todas 1 passed

python -m pytest tests/test_server_shutdown.py -q
# 5 passed

python -m pytest tests/ -q
# 232 collected, 217 passed, 15 failed
```

A suíte completa voltou ao baseline histórico de 15 falhas: DoxoBoard (1), tutorial/think (3), CodeAssembler (4), índice local (1), probe CLI (3) e web stream cache (3). O teste adicional de shutdown não falhou após a tolerância a erros de socket no wake-up. Não houve novas falhas em relação ao baseline de 15.

**Não fazer nesta etapa:** criar `orn_config.json`, duplicar o catálogo ou transmitir configuração local pelo protocolo TCP.

**Gate RH-02:** configuração determinística e inspecionável; modelo escolhido, origem, validade e metadados explicados; testes Windows e Alpine aprovados.

### RH-03 — Backend, compatibilidade e lifecycle restante [P0]

**Estado:** ownership/lifecycle principal validado; seleção por capacidade ainda requer homologação.

**Concluído:**
- serialização da facade direta;
- serialização de operações no servidor;
- shutdown idempotente e drenagem de handlers;
- uso multiplataforma de `_find_native_library()` coberto por testes simulados;
- lock mantido durante streaming e liberado em cancelamento/erro nos cenários testados.

**Pendente:**
- documentar a distinção entre llama.cpp genérico, build CPU otimizado e ORN DLL;
- auditar a detecção das capacidades reais da CPU antes de carregar backend otimizado;
- definir política de fallback para biblioteca ausente, ISA incompatível e erro de carga;
- tornar estados de runtime e motivos de fallback observáveis;
- exercitar TTL, reload, memoização, rotação de contexto e falhas de alocação;
- validar uma carga real do backend em Windows e Alpine/Linux;
- confirmar que `ORN_NATIVE_BACKEND` permanece uma opção legada interna, não um contrato público ambíguo.

**Gate RH-03:** seleção segura, fallback rastreável e lifecycle validado em ambientes reais suportados.

### RH-04 — Instalação e dependências [P0]

**Estado:** pendente de auditoria.

O `pyproject.toml` apresenta Click como dependência base e `llama-cpp-python` como extra `llm`; `requirements.txt` ainda declara dependências adicionais, incluindo NumPy, Cython, psutil, BeautifulSoup, toml e PyTorch. A diferença precisa ser reconciliada por imports e recursos reais, não por suposição.

**Tarefas:**
- classificar dependências em CLI base, inferência CPU, servidor/web, recursos opcionais e desenvolvimento/testes;
- identificar quais módulos realmente exigem NumPy, BeautifulSoup, psutil, Cython e PyTorch;
- manter PyTorch fora da instalação mínima enquanto não houver caminho obrigatório que o justifique;
- definir estratégia de wheels/build por SO, arquitetura, ABI/libc e versão Python;
- separar provisionamento Windows, Alpine/musl e Linux glibc;
- testar instalação em venv limpo, `pip check`, atualização e rollback;
- manter GGUFs, wheels, venvs e caches fora do pacote de código.

**Gate RH-04:** instalação mínima repetível e extras opcionais coerentes nas plataformas declaradas.

### RH-05 — CLI, diagnóstico e contratos operacionais [P0]

**Estado:** pendente; deve receber parte da triagem das falhas conhecidas.

**Tarefas:**
- documentar os comandos efetivamente existentes antes de adicionar aliases;
- distinguir `orn diagnose` (análise de código Python) de diagnóstico do ambiente/runtime;
- mapear `orn config --show`, `orn models`, `orn server status`, `orn brain` e `orn probe status`;
- definir se há lacuna real para `orn doctor`; não o criar apenas para renomear funcionalidades existentes;
- garantir JSON puro em stdout quando `--json` for pedido;
- padronizar stderr, exit codes e mensagens de erro;
- garantir que help e diagnóstico não inicializem modelo;
- incluir ações de recuperação com comandos concretos.

**Gate RH-05:** contratos de CLI e JSON reproduzíveis e compatíveis com automação.

### RH-06 — Confiabilidade e validação de integração [P0]

**Estado:** parcialmente validado por testes unitários/fakes; matriz operacional pendente.

**Matriz mínima:**
- processo isolado: inicializar, carregar modelo real, uma inferência e shutdown;
- 10 prompts diferentes com modelo residente;
- pelo menos 20 requisições sequenciais pelo caminho operacional escolhido;
- requisições concorrentes de acordo com a política serial;
- streaming completo e desconexão do cliente;
- TTL e reload;
- modelo inexistente/corrompido;
- backend ausente/incompatível;
- dependência ausente;
- falta de memória/erro de alocação;
- restart do serviço;
- execução sem internet e sem diretório Doxoade;
- confirmação de que shutdown não deixa PID, worker ou processo órfão.

Coletar versão/commit, RSS, tempo de carga, tempo de inferência, lock wait, erros, reloads e estado final. Os números do Alpine/QEMU são medições daquele ambiente, não SLO universal.

**Gate RH-06:** cenários reais aprovados em cada plataforma candidata, com consumo de memória e falhas recuperáveis documentados.

### RH-07 — API para desenvolvedores e documentação [P1]

**Estado:** pendente de consolidação documental.

**Tarefas:**
- atualizar `docs/specs/inference_api.md`, hoje incompatível com a arquitetura atual;
- revisar `docs/Architecture/overview.md`, que ainda apresenta o caminho histórico Executive → Bridge;
- documentar imports públicos, `InferenceConfig`, `InferenceClient`, `StreamEvent`, `GoalResult`, estados e exceções;
- definir semântica de streaming, cancelamento, timeout e thread safety;
- documentar ownership, direct/server/auto e shutdown;
- fornecer um exemplo mínimo executável de integração;
- revisar README e especificações para não prometer capacidades não homologadas.

**Gate RH-07:** consumidor externo integra via API pública sem depender de módulos privados.

### RH-08 — Empacotamento e release [P1]

**Dependência:** RH-04, RH-05 e RH-06.

**Tarefas:**
- declarar matriz efetiva de plataformas/Python;
- produzir artefatos por ABI/arquitetura e backend;
- registrar checksum e proveniência dos artefatos;
- testar instalação limpa, atualização, remoção e rollback;
- documentar preservação de modelos/configuração/cache;
- oferecer build genérico como fallback seguro;
- nunca distribuir `-march=native` como artefato universal.

**Gate RH-08:** release de teste instalável e reversível nas plataformas declaradas.

### RH-09 — Otimização posterior [P2]

**Bloqueio:** só iniciar depois do gate RH-06.

- comparar build genérico, ISA otimizada e `-march=native` em condições controladas;
- testar threads, OpenMP e vCPU em rodadas separadas;
- medir desempenho e RSS simultaneamente;
- avaliar SYCL/Iris Xe e ARM/Android como trilhas independentes;
- não alterar defaults globais a partir de benchmark isolado.

**Gate RH-09:** ganho reproduzível sem regressão de compatibilidade, memória ou estabilidade.

## 5. Triagem separada das 15 falhas de baseline

Criar uma trilha `RH-TRIAGE-01`, sem misturar seu resultado à validação das etapas de ownership.

Ordem sugerida de investigação:

1. **CodeAssembler (4):** entender o contrato de retorno, heurísticas, retry e diagnóstico; é a maior concentração de falhas.
2. **Probe CLI (3):** separar JSON de mensagens humanas e estabilizar exit code offline.
3. **Web stream cache (3):** comparar o teste legado com a classe `StreamCache`; decidir se falta adaptador compatível ou se o teste deve refletir a API atual.
4. **CLI/think (2):** decidir e documentar o marcador drawer-only e o default de tokens para code-only.
5. **DoxoBoard (1):** confirmar assinatura pública esperada para persistência.
6. **Índice local (1):** validar o comportamento esperado para nome de arquivo inexistente.
7. **Tutorial (1):** alinhar o guia com os comandos presentes.

Cada item deve terminar classificado como: defeito confirmado, contrato alterado intencionalmente, teste obsoleto ou comportamento ainda indefinido. Só então alterar código/teste.

## 6. Ordem e paralelismo

Sequência principal:

```text
RH-02 Configuração e modelos
        |
        v
RH-03 Backend e compatibilidade
        |
        +-------> RH-04 Instalação
        |              |
        v              v
RH-05 CLI e diagnóstico
        |
        v
RH-06 Integração e confiabilidade
        |
        +-------> RH-07 API e documentação
        |
        v
RH-08 Release
        |
        v
RH-09 Otimização
```

A triagem `RH-TRIAGE-01` pode ocorrer em paralelo, desde que cada correção tenha escopo e baseline próprios. Não iniciar otimização enquanto instalação e integração ainda não estiverem estáveis.

## 7. Guardrails de implementação

- Trabalhar na branch `feat/runtime-ownership-stage-1-alpine` ou em feature branches derivadas; não mesclar na `main` sem decisão explícita.
- Manter `research/numpyless-llama-backend` isolada.
- Fazer alterações pequenas, acompanhadas de testes que caracterizem o comportamento.
- Rodar testes direcionados antes da suíte completa.
- Comparar cada suíte completa com o baseline histórico de 217 coletados / 202 aprovados / 15 falhas e com a execução atual de 221 coletados / 206 aprovados / 15 falhas; exigir ausência de novas falhas até a triagem documentada alterar o baseline.
- Não remover falhas preexistentes do teste apenas para obter aprovação.
- Não criar abstrações de runtime redundantes.
- Não alterar limites ou políticas do sandbox `code` para resolver problemas da inferência.
- Não colocar modelo GGUF, wheel, venv ou artefato temporário no Git.
- Não misturar alterações de ISA, OMP, vCPU, RAM e threads no mesmo experimento.
- Cada gate deve registrar comando, ambiente, commit e resultado.

## 8. Critérios globais de aceite do Runtime v1

**Usuário:** instalação limpa, help sem modelo, diagnóstico independente, seleção de modelo verificável, inferência funcional, logs acessíveis e sem downloads/dependências inesperados.

**Desenvolvedor:** API pública documentada, configuração rastreável, streaming e erros estáveis, concorrência/ownership claros e exemplo executável.

**Sistema:** 20 chamadas sequenciais sem falha no host de referência, shutdown/restart repetíveis, ausência de OOM nos parâmetros aprovados, fallback genérico funcional e sandbox inalterado.

**Plataformas:** nenhuma plataforma será declarada suportada apenas por simulação de testes. Deve existir pelo menos uma validação de instalação e backend real por plataforma declarada.

## 9. Documentos normativos e históricos

- **Normativos:** ADR-001, ADR-002 e ADR-003.
- **Roadmap operacional atual:** este documento.
- **Histórico de execução e evidências:** [ORN Runtime Hardening Blitz](orn_runtime_hardening_blitz_2026-11-28.md).
- **Desenho inicial, não normativo:** [rascunho arquitetural](orn_runtime_hardening_design_draft_2026-11-28.md).
- **Especificação a atualizar em RH-07:** [Inference API](../specs/inference_api.md).
- **Visão arquitetural a atualizar em RH-07:** [Architecture Overview](../Architecture/overview.md).
