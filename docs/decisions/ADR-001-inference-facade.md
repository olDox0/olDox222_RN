# ADR-001 — InferenceFacade como fronteira pública de inferência

**Estado:** Aceita para planejamento; implementação pendente  
**Data da decisão:** 2026-11-28  
**Fase:** ORN Runtime Hardening  
**Responsável pela decisão:** projeto ORN  
**Relacionados:** RH-01, RH-ADR-02 (ownership do runtime), [Blitz Runtime Hardening](../plans/orn_runtime_hardening_blitz_2026-11-28.md), [rascunho arquitetural](../plans/orn_runtime_hardening_design_draft_2026-11-28.md)

---

## 1. Contexto

O ORN possui hoje mais de um caminho de acesso à inferência:

- `SiCDoxExecutive` instancia `SiCDoxBridge` diretamente.
- `InferenceFacade` já oferece `ask()`, `ask_stream()`, `status()` e `shutdown()`, com modos `auto`, `server` e `direct`.
- O servidor web instancia `InferenceFacade`.
- `InferQueue` encapsula um Bridge e um lock; o Executive cria essa fila, mas a busca no código atual encontrou referências ao atributo no ciclo de vida do Executive, sem uso de `submit()` nesse caminho.
- Ferramentas especializadas, como fábrica de tarefas e motor de diff, ainda instanciam `SiCDoxBridge` diretamente para configurações e fluxos próprios.

A existência de duas rotas cria risco de duplicação de locks, configuração divergente, ciclos de vida diferentes e comportamento distinto entre CLI, web, servidor e integrações.

## 2. Decisão

**A `InferenceFacade` será a fronteira pública canônica de inferência do ORN.**

A decisão define a direção arquitetural, mas não autoriza uma migração global imediata nem uma refatoração antes dos gates RH-00/RH-01.

### 2.1 Responsabilidades

- **CLI:** recebe argumentos e apresenta resultados; não instancia backend.
- **SiCDoxExecutive:** continua sendo o orquestrador de objetivos/tarefas (`process_goal`, `GoalResult`) e delega operações de inferência à facade.
- **InferenceFacade:** oferece o contrato comum de inferência aos consumidores do ORN; resolve o transporte configurado (`server`, `direct`, `auto`), encaminha requisições, fornece status/eventos e expõe encerramento da sua sessão.
- **SiCDoxBridge:** permanece implementação interna do caminho direto nesta fase; não é a API recomendada para integrações externas.
- **llama-cpp-python, ORN DLL e engines futuras:** permanecem detalhes do backend atrás do caminho de inferência, sujeitos à compatibilidade e seleção definidas em RH-02/RH-03.
- **orn-server:** mantém o ciclo de vida do processo servidor e do runtime nele hospedado; a facade em modo `server` é cliente desse processo, não proprietária do modelo remoto.

### 2.2 Contratos a preservar inicialmente

| Contrato | Diretriz de compatibilidade |
|---|---|
| `InferenceFacade.ask(prompt, max_tokens) -> str` | Preservar semântica síncrona e retorno textual |
| `InferenceFacade.ask_stream(...) -> Iterator[StreamEvent]` | Preservar o schema de eventos e formalizar erros/cancelamento |
| `InferenceFacade.status() -> dict` | Evoluir para schema documentado/versionado sem remover campos sem migração |
| `InferenceFacade.shutdown()` | Definir claramente escopo e idempotência |
| `SiCDoxExecutive.process_goal() -> GoalResult` | Preservar; Executive continua sendo API de orquestração |
| `SiCDoxBridge.ask() -> str` | Preservar inicialmente como compatibilidade interna e para ferramentas especializadas |

A facade é uma fronteira de inferência e transporte; não substitui a API de tarefas do Executive.

## 3. Consequências

### Positivas

- CLI, web, plugins e consumidores Python passam a compartilhar uma fronteira de inferência.
- Consumidores deixam de depender de `llama_cpp`, ctypes, DLL ou classes internas.
- A escolha entre servidor e inferência direta fica concentrada.
- A troca do motor de inferência tende a afetar menos módulos de aplicação.
- O streaming pode usar o contrato comum `StreamEvent`.

### Custos e limitações

- A facade atual precisa ser endurecida antes de ser considerada pública e estável.
- Ela ainda não recebe explicitamente uma configuração de runtime/Bridge no construtor.
- O modo `auto` e o fallback precisam expor a causa e o backend efetivamente utilizado.
- O status atual é mais rico no modo server do que no direct.
- O caminho direto usa `_infer_lock`; o fallback síncrono em `_direct_stream` precisa ser revisado porque o trecho atual pode chamar `bridge.ask()` sem adquirir esse lock.
- O contrato de erro, cancelamento, timeout e thread safety ainda não está formalizado.
- A migração do Executive e de ferramentas que criam Bridges diretamente requer inventário de configuração e testes de regressão.

## 4. Limites da decisão

Esta ADR **não decide ainda**:

1. se `InferQueue` será integrado à facade, adaptado ou removido;
2. se a serialização será controlada por lock interno, fila única ou mecanismo do servidor;
3. como a configuração será injetada na facade sem expor detalhes privados;
4. se todos os usos internos de Bridge serão migrados ou se alguns pipelines especializados continuarão usando um adaptador interno;
5. como será feito o versionamento futuro do schema de status e de eventos.

Esses pontos pertencem ao RH-ADR-02 e aos trabalhos RH-02/RH-03.

## 5. Plano de adoção

1. Fixar baseline e revisão do código (RH-00).
2. Mapear todos os consumidores de `SiCDoxBridge`, `InferenceFacade` e `InferQueue`.
3. Definir ownership de sessão, modelo, fila/lock e shutdown em RH-ADR-02.
4. Acrescentar suporte de configuração à fronteira pública através de um contrato estável, sem exigir que consumidores importem `BridgeConfig`.
5. Migrar primeiro o caminho principal do Executive/CLI para a facade.
6. Validar o servidor/web sem duplicar modelo ou estado.
7. Migrar ou encapsular usos especializados conforme sua necessidade real de configuração.
8. Marcar imports diretos de Bridge como internos; não removê-los até que exista compatibilidade comprovada.
9. Atualizar `docs/specs/inference_api.md`, exemplos e testes após o contrato ser implementado.

## 6. Critérios para considerar a decisão implementada

- O fluxo principal CLI → Executive → InferenceFacade funciona em modo direto.
- O modo server e o modo auto mantêm comportamento documentado e observável.
- Web/server e CLI não criam instâncias diretas conflitantes para a mesma sessão.
- Existe um único mecanismo efetivo de serialização por sessão.
- Status revela modo, engine/backend e estado do modelo sem carregar o modelo indevidamente.
- Shutdown é previsível e idempotente no processo proprietário.
- Ferramentas especializadas preservam suas configurações e testes.
- Nenhum consumidor público precisa importar `SiCDoxBridge` ou `llama_cpp`.

## 7. Referências do código inspecionado

- `engine/api/facade.py`
- `engine/api/events.py`
- `engine/core/executive.py`
- `engine/core/llm_bridge.py`
- `engine/runtime/infer_queue.py`
- `engine/web/server.py`
- `engine/tasks/factory.py`
- `engine/tools/diff_engine.py`
- `engine/tools/benchmark_tuner.py`

Esta ADR registra a decisão de arquitetura. Não modifica nenhum desses módulos.
