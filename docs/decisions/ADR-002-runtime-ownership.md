# ADR-002 — Ownership da sessão de inferência e ciclo de vida

**Estado:** Aceita; Etapas 1–4 implementadas e validadas; Etapa 5 em validação  
**Data da decisão:** 2026-11-28  
**Fase:** ORN Runtime Hardening  
**Relacionados:** [ADR-001 — InferenceFacade como fronteira pública](ADR-001-inference-facade.md), RH-01, RH-02, RH-03

---

## 1. Contexto observado

A auditoria do código atual identificou quatro padrões diferentes de propriedade e concorrência:

1. **Executive / fluxo think:** `SiCDoxExecutive._get_bridge()` cria um `SiCDoxBridge` e uma `InferQueue`. O método `_run_think()` realmente chama `_infer_queue.submit()`; a fila está em modo síncrono (`async_mode=False`) e usa um lock próprio para serializar chamadas à Bridge.
2. **InferenceFacade / modo direct:** a facade cria sua própria `SiCDoxBridge` e usa `_infer_lock` para serializar `ask()` e o streaming direto. O fallback síncrono de streaming não usa esse lock; o shutdown também não espera explicitamente por uma inferência em curso.
3. **orn-server:** o processo carrega um único backend em variáveis do módulo e protege as chamadas com `_lock`. Clientes em modo `server` enviam requisições TCP; não devem possuir nem encerrar o modelo remoto.
4. **Usos especializados:** `diff_engine`, `tasks.factory` e `benchmark_tuner` ainda constroem Bridges diretamente. O motor de diff fecha a Bridge temporária em `finally`; o benchmark também fecha cada instância. A factory pode criar uma Bridge para o `TaskRunner`, mas o runner atualmente não oferece um método explícito de encerramento.

A existência simultânea de `InferQueue._lock` e `InferenceFacade._infer_lock` não significa que ambos protejam a mesma instância hoje: Executive e Facade criam Bridges distintas. A duplicação arquitetural surgiria ao migrar o Executive para a facade mantendo a fila como outro serializador ao redor dela.

## 2. Decisão

### 2.1 Dono da sessão

| Escopo | Dono | Regras |
|---|---|---|
| Sessão direta criada pelo Executive | `SiCDoxExecutive` é dono da facade que cria; `InferenceFacade` é dona da Bridge/backend direto | Criação lazy; Executive não instancia nem encerra Bridge diretamente |
| Facade injetada no Executive | O chamador que a forneceu | Executive a utiliza como recurso emprestado e não a encerra no shutdown normal |
| Sessão direta do WebServer | `WebServer` é dono da facade que cria; a facade é dona do backend direto | Uma instância por WebServer, compartilhada por todos os handlers; nunca criar uma facade por requisição |
| Facade injetada no WebServer | O chamador que a forneceu | WebServer não encerra recurso emprestado |
| Runtime em modo `server` | Processo `orn-server` | O servidor possui modelo, backend, configuração efetiva, lock, estado e shutdown |
| Cliente em modo `server` | `InferenceFacade` cliente | Pode consultar e enviar requisições; shutdown local nunca encerra o processo remoto |

A facade será criada lazy pelo proprietário da aplicação. Ela não será um singleton global implícito. Quando dois consumidores no mesmo processo precisarem compartilhar o mesmo modelo direto, o proprietário deverá injetar a mesma instância de facade em ambos. Instâncias diretas independentes só serão permitidas quando o isolamento for intencional, como em testes ou benchmarks.

### 2.2 Serialização e fila

**A `InferenceFacade` será o único serializador da sessão direta.**

- O lock interno da facade protege chamadas diretas, streaming, limpeza de contexto e shutdown.
- O lock permanece adquirido durante toda a geração/iteração de streaming; o encerramento do gerador deve liberar o lock em `finally`.
- O fallback síncrono de `ask_stream()` também deve passar pelo mesmo lock.
- Shutdown aguarda a operação direta em andamento, marca a sessão como encerrada e impede novas chamadas. Deve ser idempotente.
- O modo `server` não cria um segundo lock de inferência no cliente: a serialização do modelo remoto pertence ao lock do processo servidor.

A `InferQueue` **não será mantida como segunda camada de serialização no fluxo principal**. Na migração do Executive, sua chamada em `think` será substituída por `InferenceFacade.ask()`. A classe atual poderá permanecer temporariamente por compatibilidade interna enquanto seus imports e testes forem auditados, mas não deverá envolver a facade nem manter um lock concorrente. Não será adicionada uma fila assíncrona à facade nesta fase: o uso atual do Executive é síncrono e não demonstra necessidade de agendamento assíncrono.

### 2.3 Contrato necessário para o Executive

A migração não pode remover capacidades utilizadas pelo código atual:

- `InferenceFacade.ask()` deverá aceitar os parâmetros de requisição `token_hint` e `system_hint`, além de `prompt` e `max_tokens`, para preservar o fluxo `think`.
- A facade deverá expor uma operação pública de limpeza de contexto, sem exigir acesso a `bridge._ctx`. No modo direct, a operação delega ao backend próprio; no modo server, deverá respeitar a semântica de sessão definida pelo protocolo do servidor.
- `status()` deverá consultar a Bridge somente se ela já existir; diagnóstico não pode carregar o modelo como efeito colateral.
- `apply_code_hook` e `CodeAssembler` deverão depender de um contrato mínimo de inferência (`ask` e, quando necessário, limpeza de contexto), não do tipo concreto `SiCDoxBridge`.
- `SiCDoxExecutive.bridge_stats()` deverá usar o status da facade, mantendo a compatibilidade da saída CLI durante a migração.

A configuração de modelo/backend não será exposta como `BridgeConfig` na API pública. O formato de configuração e sua precedência ficam para RH-ADR-03. Parâmetros por chamada, como `max_tokens`, `token_hint` e `system_hint`, não devem ser confundidos com configuração persistente do runtime.

### 2.4 Ferramentas especializadas e ownership de recursos

- **`diff_engine`:** permanece como exceção interna temporária. Hoje cria uma Bridge com temperatura específica, usa métodos privados (`_ensure_loaded` e `_call_engine`) e encerra a instância em `finally`. A migração para a facade depende do contrato público de configuração/opções por chamada (RH-ADR-03); não fazer uma substituição cega que perca esse comportamento.
- **`benchmark_tuner`:** pode manter Bridges efêmeras por candidato, pois o isolamento de configuração faz parte do experimento. Cada instância criada pelo benchmark continua sendo responsabilidade do próprio benchmark e deve ser encerrada em `finally`.
- **`tasks.factory` / `TaskRunner`:** o contrato de entrada deve evoluir para aceitar o cliente de inferência por interface, sem exigir Bridge concreta. Um recurso injetado é emprestado e não deve ser encerrado pelo runner. Quando a factory criar automaticamente o recurso, o runner/factory deverá registrar essa propriedade e oferecer `close()`/ `shutdown()` para liberá-lo deterministicamente. A criação automática atual sem API de fechamento é uma pendência de ciclo de vida.
- **Testes e ferramentas de diagnóstico de baixo nível:** podem instanciar Bridge diretamente quando o objetivo for testar especificamente o backend; devem declarar e cumprir o próprio encerramento.

### 2.5 Shutdown por proprietário

1. **Executive:** preserva a regra `persistent`. Se a facade foi criada pelo Executive, `shutdown(force=False)` respeita `persistent`; com encerramento autorizado, fecha somente a facade própria. Se a facade foi injetada, não a encerra.
2. **InferenceFacade direct:** fecha somente a Bridge que criou, uma vez, depois de operações ativas terminarem. Chamadas posteriores retornam erro de sessão encerrada.
3. **WebServer:** interrompe a aceitação de novas requisições, permite que handlers em andamento terminem e então fecha a facade própria. Uma facade emprestada não é fechada.
4. **orn-server:** drena requisições/threads em andamento e só então fecha o backend. O código atual cria threads daemon para clientes e precisa de validação/ajuste para garantir essa ordem.
5. **Facade server:** nunca envia comando implícito de stop/shutdown ao servidor remoto.

### 2.6 TTL e estado

O estado de contexto, cache, modelo e TTL pertence à sessão/backend proprietário. No modo direct, a facade é a fronteira responsável por administrar esse estado; no modo server, a administração é do processo servidor. O cliente não deve duplicar TTL nem manter uma cópia do estado do modelo remoto.

Não será introduzido `RuntimeManager`, `BackendManager` ou singleton global. A arquitetura será consolidada com os componentes existentes.

## 3. Consequências

### Positivas

- Um único proprietário fica responsável por fechar cada recurso.
- Uma sessão direta tem um único mecanismo de serialização.
- CLI/Executive, WebServer e plugins podem compartilhar uma facade por injeção, sem compartilhar detalhes do backend.
- O encerramento de um cliente não derruba um servidor remoto.
- Ferramentas de benchmark e tarefas especializadas preservam isolamento quando isso é intencional.

### Custos e riscos

- A facade precisará ampliar seu contrato de requisição e de ciclo de vida.
- A migração exige adaptar Executive, code hook, assembler, factory e testes.
- O servidor remoto precisa de uma etapa explícita de drenagem antes de fechar o modelo.
- A compatibilidade temporária com código que importa Bridge diretamente deve ser monitorada; a classe não será removida nesta ADR.

## 4. Sequência de implementação

1. Acrescentar testes de concorrência, streaming, fallback, limpeza de contexto e shutdown à facade.
2. Implementar na facade os parâmetros e operações necessários ao Executive, sem expor `BridgeConfig`.
3. Migrar o Executive para uma facade lazy, com distinção entre recurso próprio e injetado.
4. Substituir o uso de `InferQueue` no fluxo `think`; manter a classe até concluir auditoria de compatibilidade e testes.
5. Adaptar `apply_code_hook` e `CodeAssembler` para interface estrutural de inferência.
6. Garantir que WebServer compartilhe uma única facade pelos handlers e feche apenas recursos próprios.
7. Corrigir o encerramento do `TaskRunner` quando a factory criar o cliente automaticamente.
8. Ajustar o shutdown do `orn-server` para drenar operações em curso antes de fechar o backend.
9. Migrar `diff_engine` somente depois da decisão de configuração/opções por chamada.
10. Atualizar specs, arquitetura e exemplos após os testes de regressão.

## 5. Critérios para considerar a decisão implementada

- Executive cria no máximo uma facade lazy por instância e não instancia Bridge diretamente.
- Uma facade direta cria no máximo uma Bridge e serializa ask/stream/clear/shutdown pelo mesmo mecanismo.
- Streaming normal e fallback síncrono liberam o lock mesmo em erro ou cancelamento do gerador.
- Shutdown direto é idempotente, aguarda chamadas ativas e rejeita novas chamadas.
- Executive e WebServer não encerram facades injetadas.
- WebServer usa uma única facade compartilhada entre handlers.
- Facade server não fecha nem reinicia `orn-server`.
- O processo servidor fecha seu backend somente depois de finalizar as requisições ativas.
- `think` preserva `token_hint`, `system_hint`, limpeza de contexto e `GoalResult`.
- O fluxo principal não mantém `InferQueue` e lock da facade como serializadores duplicados.
- TaskRunner distingue recurso emprestado de recurso criado pela factory e consegue fechar o recurso próprio.
- `diff_engine` conserva a configuração de temperatura e o encerramento de sua sessão até sua migração testada.

## 6. Pontos deliberadamente adiados

1. Schema final de configuração pública, precedência de arquivo/ambiente/CLI e tradução para BridgeConfig: RH-ADR-03.
2. Contrato de timeout, cancelamento e eventual API assíncrona: somente se um caso de uso real exigir.
3. Protocolo remoto de sessão/limpeza de contexto, caso se decida manter contexto conversacional no servidor.
4. Política de múltiplas sessões diretas simultâneas no mesmo processo: por padrão compartilhar uma facade; sessões independentes exigem justificativa e limites de memória explícitos.
5. Migração integral das ferramentas especializadas que usam métodos privados de Bridge.

## 7. Referências do código inspecionado

- `engine/api/facade.py`
- `engine/api/events.py`
- `engine/core/executive.py`
- `engine/core/llm_bridge.py`
- `engine/runtime/infer_queue.py`
- `engine/web/server.py`
- `engine/server/server.py`
- `engine/tasks/factory.py`
- `engine/tasks/runner.py`
- `engine/tools/diff_engine.py`
- `engine/tools/benchmark_tuner.py`
- `engine/thinking/code_hook.py`
- `engine/thinking/assembler.py`

---

**Esta ADR fixa a propriedade e o ciclo de vida pretendidos. Não altera código nem afirma que a migração já foi implementada.**
