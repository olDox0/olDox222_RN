# ORN Runtime Hardening — rascunho de arquitetura e contratos

**Versão:** 0.1 — desenho inicial histórico  
**Data:** 2026-11-28  
**Fase:** referência conceitual; decisões e implementação evoluíram  
**Blitz:** [ORN Runtime Hardening](orn_runtime_hardening_blitz_2026-11-28.md)
**Decisões arquiteturais registradas:** [ADR-001 — InferenceFacade como fronteira pública](../decisions/ADR-001-inference-facade.md) e [ADR-002 — Ownership da sessão e ciclo de vida](../decisions/ADR-002-runtime-ownership.md)  

> **Nota de status (2026-12-04):** este arquivo registra o desenho inicial e o inventário de 2026-11-28. Não é a fonte operacional atual. As decisões normativas estão nas ADR-001/002/003 e a sequência vigente está em [Roadmap consolidado da refatoração](orn_runtime_refactor_roadmap_2026-12-04.md). Os checkpoints do plano Runtime Hardening registram o que já foi implementado e validado.

---

## 1. Objetivo de arquitetura

Separar a experiência de utilização, a orquestração de tarefas, a gestão do runtime e a implementação concreta de inferência.

A plataforma deve permitir substituir o mecanismo de inferência sem obrigar a reescrever a CLI, o Executive, a interface web ou plugins. Ao mesmo tempo, não deve criar camadas abstratas redundantes quando o repositório já possui componentes que cumprem parte dessas funções.

O desenho precisa servir dois contratos:

- **Contrato de usuário:** instalar, configurar, diagnosticar, selecionar modelo e executar.
- **Contrato de desenvolvedor:** integrar por API estável, observar estado, consumir eventos e encerrar recursos de forma previsível.

## 2. Inventário arquitetural confirmado

### 2.1 Entrada e distribuição

- `pyproject.toml` declara o pacote `orn`, Python `>=3.10` e Click como dependência base.
- Entry points existentes: `orn = engine.__main__:main`, `orn-server = engine.server.__main__:main`, `orn-web = engine.web.__main__:main`, `orn-probe = engine.telemetry.cli:main`.
- `requirements.txt` contém dependências adicionais, inclusive NumPy, psutil, BeautifulSoup, Cython, toml e PyTorch.
- `engine/__main__.py` tenta inicializar bootstrap Doxoade/Vulcan antes de carregar a CLI. O código faz descoberta dinâmica e captura algumas falhas silenciosamente.
- `install.py` e o README possuem instruções historicamente direcionadas ao Windows; Linux/Alpine precisa de caminho de instalação validado separadamente.

### 2.2 CLI e aplicação

- `engine/cli.py` é a superfície Click principal e contém comandos para think, config, session, diagnose, audit, fix, gen, brain, graph, server, web, probe, models, data, tools, train, consult e symbol.
- `orn diagnose` atualmente analisa arquivos Python e pode executar um script de forma isolada. Não é um diagnóstico completo do runtime.
- `SiCDoxExecutive.process_goal()` é a entrada de alto nível para goals e retorna `GoalResult`.
- O Executive mantém referências a Bridge e InferQueue e define a política de shutdown conforme `persistent`/force.

### 2.3 Inferência e runtime

- `SiCDoxBridge` contém `BridgeConfig`, resolução de modelo, variáveis `ORN_*`, carregamento, TTL, contexto e chamada ao backend.
- `SiCDoxBridge._load()` tenta `native/orn.dll` quando o arquivo existe e, no caminho Python, carrega `llama_cpp.Llama`.
- `NativeBackend` usa ctypes para chamar `orn.dll`; esse nome não deve ser confundido com wheel de llama.cpp compilado para CPU nativa.
- `InferQueue` serializa inferências com lock e pode usar ThreadPoolExecutor; no Executive é criado com `async_mode=False` e `_run_think()` realmente chama `submit()`.
- `InferQueue.shutdown()` encerra o executor e descarta sua referência à Bridge, mas não fecha o backend; o Executive fecha a Bridge separadamente. ADR-002 decide retirar a fila do caminho principal e concentrar a serialização na facade.

### 2.4 API e transporte

- `engine/api/facade.py` define `InferenceFacade`, com `ask()`, `ask_stream()`, `status()` e `shutdown()`.
- A facade oferece modos `auto`, `server` e `direct`.
- O modo server conversa com `orn-server`; o modo direct cria e deve possuir sua própria `SiCDoxBridge`.
- `engine/web/server.py` cria uma facade por WebServer e injeta a mesma instância nos handlers.
- O Executive ainda usa Bridge + InferQueue; a fronteira pública está decidida, mas a migração ainda não foi feita.
- `engine/api/events.py` define `StreamEvent`, incluindo eventos de inferência e de tarefa, além de serialização NDJSON.

### 2.5 Modelos e telemetria

- Existem `engine.tools.model_catalog` e `engine.training.registry.ModelRegistry`; devem ser avaliados como fontes atuais de resolução e gestão de modelos.
- Existem telemetria direta, telemetria de servidor, arquivos JSON/JSONL e o comando `orn probe status`.
- O schema de telemetria e as métricas atuais precisam ser alinhados entre direct, server e CLI.

## 3. Problemas arquiteturais a resolver

1. **Mais de um caminho de inferência:** Executive → Bridge/InferQueue e InferenceFacade → server/direct coexistem no código; a migração precisa convergir para a fronteira pública decidida.
2. **Ownership distribuído:** o modelo de propriedade por sessão foi definido em ADR-002, mas ainda precisa ser implementado e testado no código.
3. **Abstração de backend pouco explícita:** o Bridge mistura seleção de DLL Windows e llama-cpp-python; o nome "nativo" é ambíguo.
4. **Configuração dispersa:** `BridgeConfig`, variáveis de ambiente, catálogo de modelos e opções CLI atuam em diferentes pontos. A precedência e a origem dos valores precisam ser observáveis.
5. **Dependências inconsistentes:** manifesto base e requirements não descrevem com clareza recursos opcionais e plataformas.
6. **Diagnóstico fragmentado:** `config --show`, `server status`, `brain`, `probe status` e `first_contact` cobrem partes diferentes.
7. **Bootstrap externo:** o bootstrap Vulcan pode afetar startup e imports em instalações sem a árvore Doxoade; precisa ser testado como recurso opcional.
8. **Documentação defasada:** algumas specs apresentam assinaturas e defaults antigos em relação ao Bridge atual.

## 4. Arquitetura-alvo — proposta conceitual

A proposta inicial é organizar responsabilidades, não criar imediatamente uma classe por caixa.

```text
                    USUÁRIO / DESENVOLVEDOR
                             |
           +-----------------+------------------+
           |                 |                  |
          CLI             API Python        IDE / Plugin
           |                 |                  |
           +-----------------+------------------+
                             |
                 Aplicação / Use Cases
                   SiCDoxExecutive
                 GoalResult / intents
                             |
                 Fronteira de Inferência
            InferenceFacade (candidata a API pública)
           ask / stream / status / shutdown
                             |
                Runtime Session / Scheduler
          propriedade única de estado, fila e ciclo de vida
                             |
                  Seleção de Backend
               capacidades + compatibilidade
                  /         |          \
                 /          |           \
      llama.cpp genérico  llama.cpp     ORN DLL
                          otimizado     Windows
                 \
                  \
             SYCL / GPU (futuro)
                             |
                  Catálogo e artefatos
              ModelRegistry / model_catalog
                             |
                 Telemetria e diagnóstico
             status / logs / métricas / erros
```

### Diretriz principal

**Preferir consolidar o que já existe antes de introduzir uma nova camada de runtime.**

`InferenceFacade` é candidata natural a contrato de inferência porque já tem métodos síncronos, streaming, status e seleção server/direct. A implementação atual cria a Bridge diretamente em modo direct e não recebe explicitamente um objeto de configuração. ADR-002 definiu que a facade possui a sessão direta e seu lock; o Executive e o WebServer devem compartilhar uma instância por injeção quando operarem sobre a mesma sessão.

Não criar `RuntimeManager`, `BackendManager` ou uma segunda facade antes de RH-01 produzir um ADR que mostre a lacuna.

## 5. Responsabilidades propostas

| Camada | Deve responder por | Não deve responder por |
|---|---|---|
| CLI / entry point | parsing, ajuda, saída e exit code | carregar diretamente DLL ou configurar llama.cpp |
| Executive | orquestrar intents e montar GoalResult | conhecer detalhes de SIMD, wheel ou ABI |
| Fronteira de inferência | contrato ask/stream/status e seleção de transporte | lógica específica de cada comando CLI |
| Sessão/runtime | estado do modelo, serialização, TTL e shutdown | apresentação e mensagens Click |
| Adaptador de backend | mapear config e request para uma engine | persistência de configuração do usuário |
| Catálogo/model store | alias, caminhos, metadados e integridade | inicializar engine por conta própria |
| Telemetria | registrar estado, tempo, falhas e recursos | alterar resultado de inferência |
| Distribuição | instalar código, dependências e backend compatível | embutir modelo GGUF no pacote base |

## 6. Contratos públicos — rascunho

Não introduzir breaking changes nesta fase inicial.

### 6.1 Contratos existentes a preservar durante a transição

| Elemento | Estado atual observado | Diretriz |
|---|---|---|
| `SiCDoxBridge.ask(prompt, ...)` | Retorna texto | Preservar compatibilidade enquanto migra consumidores |
| `SiCDoxExecutive.process_goal()` | Retorna `GoalResult` | Preservar para os casos de uso do ORN |
| `InferenceFacade.ask()` | Retorna texto | Candidata a API simples para consumidores |
| `InferenceFacade.ask_stream()` | Retorna `StreamEvent` | Manter o schema de eventos compatível |
| `InferenceFacade.status()` | Retorna dict | Padronizar schema e indicar fonte/nível de completude |
| `StreamEvent` | dataclass + NDJSON | Versionar mudanças de campos e eventos |

### 6.2 Operações necessárias

O contrato de runtime deve cobrir conceitualmente:

- `initialize/configure`: validar configuração e preparar runtime;
- `ask`: inferência síncrona;
- `ask_stream`: inferência por eventos;
- `status`: estado, modelo, backend, capacidades e recursos;
- `shutdown`: encerrar sessão e liberar engine;
- `diagnostics`: verificar pré-condições sem forçar carga do modelo.

Os nomes e assinaturas finais dependem do ADR. Não é obrigatório criar todos como métodos novos; alguns podem ser compostos com APIs existentes.

### 6.3 Erros

Definir categorias estáveis, traduzidas para mensagens de usuário e códigos de saída:

- ambiente/dependência ausente;
- configuração inválida;
- modelo ausente, inacessível ou inválido;
- backend indisponível ou incompatível;
- falha ao carregar;
- falta de recursos (RAM/CPU/GPU);
- inferência falhou ou retornou vazio;
- operação concorrente/cancelamento;
- encerramento/reload falhou.

A camada interna pode manter exceções específicas. CLI e APIs não devem depender de interpretar texto livre de traceback.

## 7. Configuração e seleção de backend

### 7.1 Precedência candidata

Proposta para discussão:

1. defaults seguros do produto;
2. perfil derivado do hardware/plataforma;
3. arquivo de configuração do usuário;
4. variáveis de ambiente;
5. argumentos explícitos do comando.

A implementação atual de `BridgeConfig.__post_init__` aplica variáveis de ambiente após a construção do objeto. Antes de adotar a precedência proposta, precisamos inventariar todos os pontos de criação e evitar que variáveis de ambiente sobrescrevam silenciosamente uma opção explícita de CLI.

O diagnóstico deverá mostrar, para cada valor relevante, o valor efetivo e sua origem.

### 7.2 Nomes de backend

Evitar o termo isolado "nativo". Os perfis precisam distinguir:

- **llama.cpp genérico:** wheel/build compatível com CPU x86-64 base definida;
- **llama.cpp CPU otimizado:** wheel/build contendo ISA específica do host (ex.: AVX2/FMA/F16C), não universal;
- **ORN DLL:** backend `orn.dll` via ctypes, caminho distinto e potencialmente específico do Windows;
- **SYCL/GPU:** candidato futuro, não parte do aceite inicial.

A seleção automática deve validar capacidades antes de carregar bibliotecas. A seleção explícita deve falhar claramente quando incompatível. O fallback deve ser visível em status e log.

### 7.3 Modelo

Usar os registries existentes como ponto inicial. O modelo é artefato separado do pacote.

Status proposto para cada modelo:
- alias;
- caminho resolvido;
- existência e acesso;
- tamanho;
- metadados;
- checksum quando fornecido;
- compatibilidade conhecida;
- estado de carga (não carregado/carregando/pronto/falha).

Não baixar modelo automaticamente sem consentimento e sem registrar origem/checksum.

## 8. Instalação e distribuição

### 8.1 Separar tipos de dependência

Classificação proposta, ainda sujeita ao mapa de imports:

- base CLI;
- runtime de inferência CPU;
- servidor/web;
- recursos opcionais (RAG, indexação, treinamento);
- desenvolvimento/testes.

O pacote base não deve instalar dependência pesada apenas porque algum módulo opcional existe. PyTorch fica fora do runtime mínimo até que um fluxo obrigatório demonstre sua necessidade.

### 8.2 Builds por plataforma

Wheel C/C++ precisa corresponder a:
- sistema operacional;
- arquitetura;
- ABI/libc;
- versão Python;
- extensões ISA usadas.

Wheels compilados com `-march=native` são artefatos específicos e não devem ser apresentados como pacote genérico. O fallback genérico continua necessário.

### 8.3 Caminhos de instalação

A instalação não deve copiar venv, DLL ou bibliotecas de outra plataforma. Modelos, configuração, cache e telemetria devem residir em diretórios apropriados à plataforma, sem depender do diretório corrente do processo.

O instalador Windows atual deve ser auditado antes de ser refatorado. Alpine/musl precisa de estratégia própria ou wheel comprovadamente compatível.

## 9. CLI e experiência de usuário

### 9.1 Comandos existentes a consolidar

- `orn config --show`: configuração e verificação atual;
- `orn models list/show/use/scan/verify`: catálogo;
- `orn server start/stop/status/ask`: processo persistente;
- `orn probe status`: telemetria do servidor;
- `orn brain`: estado da memória/bridge;
- `orn diagnose`: análise de código Python, não diagnóstico do runtime.

### 9.2 Diagnóstico do ambiente

Um comando `orn doctor` é candidato para uma visão integrada, mas só deve ser criado após mapear `config --show`, `first_contact`, `probe` e `server status`.

O diagnóstico deve ser seguro e de leitura por padrão:
- SO, arquitetura, Python e ABI;
- pacote ORN e entry points;
- dependências obrigatórias e opcionais;
- CPU flags/capacidades;
- backend disponível e motivo de seleção;
- catálogo e caminho do modelo;
- memória/recursos observáveis;
- servidor/runtime e telemetria;
- avisos e ações recomendadas.

Não carregar o modelo apenas para executar `--help` ou diagnóstico básico.

### 9.3 Saída

- saída humana legível para operação cotidiana;
- JSON versionado para scripts, plugins e suporte;
- códigos de saída estáveis;
- mensagens com causa, impacto e ação seguinte;
- logs detalhados em arquivo, sem exigir que o usuário cole tracebacks completos.

## 10. Ciclo de vida e concorrência

O runtime precisa ter uma máquina de estados observável. Estado conceitual:

```text
OFFLINE
  -> VALIDATING
  -> LOADING
  -> READY
  -> INFERENCING
  -> READY
  -> UNLOADING
  -> OFFLINE

Qualquer estágio pode produzir FAILED, com motivo recuperável ou terminal.
```

Regras propostas:
- uma sessão possui um dono único;
- inferência concorrente segue política explícita (serial inicial);
- shutdown é idempotente;
- chamadas após shutdown retornam erro tipado;
- TTL não pode descarregar modelo durante uma chamada em andamento;
- reload deve registrar motivo e tempo;
- falhas de telemetria não alteram o resultado da operação;
- cancelamento deve ser definido para inferência e streaming, não presumido.

O ownership e a serialização foram decididos em [ADR-002](../decisions/ADR-002-runtime-ownership.md): a facade serializa a sessão direta; o processo `orn-server` serializa o runtime remoto. `InferQueue` sai do fluxo principal para não duplicar locks. A implementação ainda precisa cobrir streaming, fallback, limpeza de contexto e shutdown.

## 11. Telemetria e suporte

Reaproveitar `engine.telemetry`, `direct_runtime.jsonl`, telemetria do servidor e `orn probe`.

Campos mínimos propostos:
- request ID;
- versão/commit do ORN;
- backend e versão da engine;
- alias/model hash;
- estado inicial/final;
- load e infer elapsed;
- prompt/decode token counts e sua semântica;
- RSS antes/pico/depois, quando possível;
- lock wait, reload, TTL, fallback;
- código de erro e mensagem curta.

Não registrar prompt/conteúdo do usuário por padrão. Detalhes sensíveis precisam de opção explícita de diagnóstico.

## 12. Testes de contrato

| Camada | Testes mínimos |
|---|---|
| Entry point | `orn --help` sem modelo, sem Doxoade presente e fora do diretório do repo |
| Configuração | precedência, valores inválidos, path relativo/absoluto, migração |
| Catálogo | alias ausente, arquivo ausente, checksum divergente |
| Backend | genérico, otimizado compatível, otimizado incompatível, DLL ausente, fallback |
| Bridge | ask, resposta vazia, erro de load, TTL, shutdown idempotente |
| Facade | auto/server/direct, streaming, offline, status e shutdown |
| Executive | GoalResult, error handling, shutdown persistente/force |
| Fila | serialização, concorrência, shutdown e chamadas após close |
| CLI | exit codes, human output, JSON schema, sem side effects para help/doctor |
| Instalação | venv limpo por plataforma, import, pip check, upgrade/rollback |
| Operação | 20 requests sequenciais, reload e restart do processo |

Os testes sem modelo devem usar doubles/fakes. Testes de integração com GGUF ficam separados e marcados por disponibilidade de artefato.

## 13. Compatibilidade e migração

- Preservar primeiro as APIs existentes; introduzir adaptadores de compatibilidade se necessário.
- Não renomear comandos CLI sem aliases e depreciação.
- Não mover modelos ou configurações sem migração reversível.
- Não remover telemetria existente antes de equivalência de campos.
- Registrar alterações de comportamento e versão mínima de backend.
- Se um contrato público precisar mudar, versionar eventos/config e oferecer período de transição.

## 14. Decisão aceita e ADRs restantes

### RH-ADR-01 — Aceita para planejamento: InferenceFacade como fronteira pública

A `InferenceFacade` será a API pública canônica para operações de inferência. A decisão está registrada em [ADR-001](../decisions/ADR-001-inference-facade.md).

Consequências arquiteturais:

- CLI continua sendo interface; não carrega backend.
- `SiCDoxExecutive` continua orquestrando objetivos e passa a delegar inferência à facade no fluxo principal.
- `InferenceFacade` concentra o contrato ask/stream/status e a seleção de transporte server/direct/auto.
- `SiCDoxBridge` permanece detalhe interno do caminho direct nesta fase.
- O servidor mantém a propriedade do modelo no processo remoto.
- Ferramentas especializadas que ainda instanciam Bridge precisam de inventário e migração gradual; não será feita substituição global cega.

A decisão define a fronteira pública. ADR-002 também fixou o ownership arquitetural; ambas continuam sem equivaler a uma migração de código implementada.

### RH-ADR-02 — Aceita para arquitetura: ownership e ciclo de vida

O ownership da sessão e do backend está definido em [ADR-002](../decisions/ADR-002-runtime-ownership.md):

- A facade possui a sessão direta e concentra sua serialização; o Executive ou WebServer possui a facade que cria.
- Uma facade injetada é emprestada: o consumidor não a encerra. O WebServer compartilha uma única instância entre handlers.
- O processo `orn-server` é proprietário do runtime remoto; clientes não desligam o servidor.
- `InferQueue` deixa o fluxo principal após a migração do Executive, evitando um segundo lock. A fila atual é usada em modo síncrono por `think`.
- Ferramentas especializadas podem manter sessões próprias e explícitas enquanto preservarem configuração e encerramento determinísticos.

A ADR define o destino arquitetural, mas ainda não implementa a migração nem os testes de concorrência e shutdown.

### ADRs restantes

| ADR | Pergunta | Pré-requisito |
|---|---|---|
| RH-ADR-03 | Como configuração efetiva chega à facade sem expor BridgeConfig? | inventário BridgeConfig/CLI/env |
| RH-ADR-04 | Como distribuir wheels e selecionar backend? | matriz de plataformas e ISA |
| RH-ADR-05 | Quais comandos CLI novos são realmente necessários? | inventário dos comandos atuais |
| RH-ADR-06 | Quais plataformas entram no Runtime v1? | testes de instalação e operação |

## 15. Critério de aprovação deste rascunho

A fronteira pública de inferência está decidida em nível arquitetural. O desenho completo só deve ser convertido em especificação de implementação depois de:

1. RH-00 fixar fonte, checkout e baseline.
2. RH-01 mapear todos os consumidores de Bridge/Facade/InferQueue.
3. RH-ADR-02 já definiu ownership de sessão, modelo, serialização e encerramento; falta aplicar e testar a decisão.
4. RH-ADR-03 estabelecer como a configuração é fornecida à facade.
5. O usuário aprovar a matriz de plataformas e os contratos públicos finais.

Até então, nomes de novos módulos e métodos são conceituais. A intenção é estabilizar a arquitetura existente, não recomeçar o ORN do zero.
