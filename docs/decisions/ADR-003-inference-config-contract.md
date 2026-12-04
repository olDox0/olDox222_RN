# RH-ADR-03 — Contrato público de configuração da inferência

**Estado:** Implementada parcialmente; RH-02A e RH-02B validados no Windows; integração Alpine/Linux pendente  
**Data:** 2026-11-28  
**Branch de referência:** `linux-alpine-sicdox-bridge`  
**Branch da implementação registrada:** `feat/runtime-ownership-stage-1-alpine`  
**Baseline inspecionada:** `0778dbf`  
**Relacionados:** [ADR-001 — InferenceFacade como fronteira pública](https://github.com/olDox0/olDox222_RN/blob/main/docs/decisions/ADR-001-inference-facade.md), [ADR-002 — Ownership da sessão e ciclo de vida](https://github.com/olDox0/olDox222_RN/blob/main/docs/decisions/ADR-002-runtime-ownership.md)

---

## 1. Problema

A `InferenceFacade` ainda não recebe configuração. Seu `_ensure_bridge()` instancia sempre `SiCDoxBridge()`, que cria uma `BridgeConfig` a partir de defaults, ambiente e catálogo.

O `BridgeConfig` atual tem responsabilidades misturadas:

- representa dezenas de parâmetros do runtime e da geração;
- lê variáveis globais `ORN_*` durante `__post_init__()`;
- aplica o perfil de memória;
- resolve o modelo pelo ambiente e pelo catálogo;
- normaliza e limita alguns valores.

Isso torna a construção da configuração dependente do ambiente do processo e obriga consumidores internos a conhecerem `BridgeConfig` para configurar uma sessão.

Também há diferença entre os transportes:

- no modo `direct`, a facade cria a Bridge dentro do processo cliente;
- no modo `server`, o modelo e a configuração efetiva pertencem ao processo `orn-server`;
- o protocolo atual não transmite uma configuração completa do cliente para o servidor.

A configuração pública precisa respeitar o ownership definido em ADR-002 e não pode fingir que um cliente TCP configura o modelo remoto.

## 2. Inventário observado na branch

### 2.1 Configuração efetiva de BridgeConfig

Campos observados em `engine/core/llm_bridge.py`:

| Grupo | Campos atuais |
|---|---|
| Modelo | `model_path` |
| Perfil e recursos | `memory_profile`, `n_ctx`, `active_window`, `n_batch`, `n_threads`, `n_threads_batch`, `n_gpu_layers`, `ttl_seconds` |
| Memória/backend | `use_mmap`, `use_mlock`, `no_alloc`, `pin_threads`, `cont_batching`, `cpu_mask`, `cpuset` |
| Geração | `max_tokens`, `response_hard_limit`, `temperature`, `top_p`, `top_k`, `repeat_penalty`, `min_p` |
| Contexto e memoização | `repetition_memo_enabled`, `repetition_memo_size`, `context_rotation`, `context_compact_ratio` |
| Opções avançadas | `cache_type_k`, `cache_type_v`, `rope_freq_base`, `rope_freq_scale`, `flash_attn` |
| Prompt | `system_prompt` |

### 2.2 Variáveis de ambiente atualmente lidas

A branch reconhece, entre outras, as seguintes variáveis:

- Modelo: `ORN_MODEL_PATH`, `ORN_MODEL_ALIAS`.
- Perfil/contexto: `ORN_MEMORY_PROFILE`, `ORN_ACTIVE_WINDOW`.
- Cache/RoPE: `ORN_CACHE_TYPE_K`, `ORN_CACHE_TYPE_V`, `ORN_ROPE_FREQ_BASE`, `ORN_ROPE_FREQ_SCALE`, `ORN_FLASH_ATTN`.
- Memória/execução: `ORN_USE_MMAP`, `ORN_USE_MLOCK`, `ORN_NO_ALLOC`, `ORN_PIN_THREADS`, `ORN_CONT_BATCHING`, `ORN_CPU_MASK`, `ORN_CPUSET`.
- Geração/estado: `ORN_MIN_P`, `ORN_RESPONSE_HARD_LIMIT`, `ORN_REPETITION_MEMO`, `ORN_REPETITION_MEMO_SIZE`, `ORN_CONTEXT_ROTATION`, `ORN_CONTEXT_COMPACT_RATIO`.
- Seleção do backend nativo: `ORN_NATIVE_BACKEND`.

Não há atualmente variável de ambiente para todos os campos; por exemplo, `n_ctx`, `n_threads`, `n_batch`, `n_gpu_layers` e os parâmetros principais de sampling não têm override ambiental explícito neste arquivo.

### 2.3 Seleção e persistência do modelo

O caminho atual é:

1. `ORN_MODEL_PATH`, quando informado, é preservado mesmo se o arquivo não existir; a falha ocorre no carregamento.
2. Caso contrário, tenta-se `ORN_MODEL_ALIAS`.
3. Depois, usa-se o `active_alias` de `data/model_catalog.json`.
4. Sem resolução, permanece o caminho default definido em `BridgeConfig`.

O catálogo é a única persistência atual relacionada à seleção do modelo. `orn models use <alias>` altera o `active_alias`; `data/model_catalog.local.json` guarda metadados locais, como hash e tamanho.

O comando `orn config --model/--threads/--gpu-layers` ainda não persiste nem aplica esses valores: o próprio CLI informa que essa persistência ficou para uma fase futura. `orn config --show` instancia `BridgeConfig()` e exibe a configuração resultante.

### 2.4 Configuração do servidor

`orn-server start` aceita atualmente um subconjunto de opções de tuning e as converte em variáveis de ambiente no processo servidor. O servidor cria seu próprio `BridgeConfig` ao carregar o modelo.

Portanto, parâmetros do runtime remoto pertencem ao processo servidor. A facade em modo `server` não pode aplicar alterações de modelo, threads ou memória a um servidor que já está em execução.

### 2.5 Particularidade do backend nativo Alpine/Windows

A branch possui descoberta multiplataforma em `_find_native_library()`, procurando `orn.dll`, `liborn.dylib`/ `orn.dylib` ou `liborn.so`.

Entretanto, quando `ORN_NATIVE_BACKEND` assume valor verdadeiro, o construtor atual tenta criar `NativeBackend` diretamente com o caminho `native/orn.dll`. Esse ramo não usa o localizador multiplataforma. O caminho de autodetecção posterior usa `_find_native_library()`.

Isso é uma inconsistência da seleção atual e deve ser corrigida em trabalho próprio de seleção de backend; não se deve converter o booleano atual em uma opção pública estável antes disso.

## 3. Decisão proposta

### 3.1 Criar um tipo público de configuração

Criar `InferenceConfig` em `engine/api/config.py`, exportado por `engine.api`.

O tipo será:

- imutável (`frozen=True`);
- validado na criação;
- independente de `BridgeConfig`, `llama_cpp` e `NativeBackend`;
- um conjunto de overrides parciais: campo `None` significa herdar a configuração existente;
- limitado aos parâmetros estáveis de ORN necessários aos consumidores comuns.

A interface pública pretendida:

```python
@dataclass(frozen=True)
class InferenceConfig:
    model_path: Path | None = None
    model_alias: str | None = None
    memory_profile: Literal["default", "low"] | None = None

    n_ctx: int | None = None
    active_window: int | None = None
    n_batch: int | None = None
    n_threads: int | None = None
    n_threads_batch: int | None = None
    n_gpu_layers: int | None = None
    ttl_seconds: int | None = None

    default_max_tokens: int | None = None
    temperature: float | None = None
    top_p: float | None = None
    top_k: int | None = None
    repeat_penalty: float | None = None
    min_p: float | None = None
```

A lista é uma proposta de superfície v1, não uma obrigação de copiar todos os campos internos. A implementação deve validar limites e combinações, incluindo `model_path` e `model_alias` mutuamente exclusivos.

### 3.2 Injeção na InferenceFacade

A assinatura pública proposta:

```python
InferenceFacade(
    prefer: Prefer = "auto",
    direct_config: InferenceConfig | None = None,
)
```

O argumento chama-se `direct_config` deliberadamente:

- `prefer="direct"`: a configuração é aplicada à sessão direta criada pela facade;
- `prefer="auto"`: a facade continua preferindo o servidor online; `direct_config` é usada somente se houver fallback para direct;
- `prefer="server"`: fornecer `direct_config` deve gerar erro de validação, em vez de ignorar silenciosamente as opções.

A configuração não é transmitida pelo protocolo TCP atual. Uma configuração remota é aplicada no processo `orn-server`, por seus argumentos de inicialização e ambiente.

### 3.3 Separar contrato público e representação interna

`InferenceConfig` não será convertido em alias, subclasse ou exportação de `BridgeConfig`.

Uma camada interna de adaptação/resolução deverá:

1. materializar os defaults e a configuração ambiental/catálogo já suportados;
2. aplicar os overrides explicitamente fornecidos em `InferenceConfig`;
3. validar e normalizar os valores finais;
4. construir a `BridgeConfig` interna;
5. entregar a configuração à Bridge criada pela facade.

Os campos avançados que não fizerem parte da superfície pública v1 continuam disponíveis pelas variáveis `ORN_*` existentes e por integrações internas especializadas. Não serão removidos nem renomeados nesta etapa.

### 3.4 Precedência proposta

Para seleção do modelo:

1. `InferenceConfig.model_path` ou `InferenceConfig.model_alias` explicitamente fornecido;
2. `ORN_MODEL_PATH`;
3. `ORN_MODEL_ALIAS`;
4. `active_alias` do catálogo;
5. caminho default do ORN.

Para os demais campos:

1. defaults do ORN;
2. perfil de memória e configuração ambiental legada;
3. overrides não-`None` de `InferenceConfig`;
4. parâmetros explícitos da chamada, quando o método permitir override por requisição.

Um caminho explicitamente escolhido que não exista deve produzir erro identificável; não deve trocar silenciosamente para outro modelo. Um alias explicitamente escolhido que não exista ou não resolva para arquivo deve igualmente falhar de forma explícita.

Quando `direct_config=None`, a construção da Bridge deve preservar o comportamento ambiental/catálogo atual, para não quebrar consumidores existentes.

### 3.5 Persistência

Não criar nesta etapa um segundo arquivo persistente de configuração, como `orn_config.json`.

- A seleção persistente de modelo continua no catálogo existente.
- Overrides de uma aplicação vivem no objeto `InferenceConfig`.
- Configuração de processo/implantação continua em variáveis `ORN_*`.
- Opções do servidor continuam pertencendo à inicialização do servidor.

A persistência de threads, contexto, memória e opções gerais pelo comando `orn config` fica para uma decisão específica de CLI, com precedência e migração próprias.

### 3.6 Diagnóstico e procedência

A futura `InferenceFacade.status()` deve apresentar:

- modo efetivo (`direct`, `server` ou `offline`);
- estado do backend/modelo sem forçar carregamento;
- valores efetivos da configuração disponível;
- origem dos valores, ao menos para modelo, perfil de memória e principais limites;
- distinção entre configuração local da sessão direta e configuração reportada pelo servidor.

Não carregar o modelo apenas para exibir status.

## 4. Consequências

### Positivas

- Consumidores usam uma configuração pública estável sem importar `BridgeConfig`.
- O caminho direto pode ser configurado por injeção, sem mutar `os.environ` globalmente.
- Opções avançadas já existentes continuam operacionais.
- O modelo remoto não recebe configuração local que não pode aplicar.
- O catálogo continua sendo a fonte persistente da seleção de modelo, sem duplicação de estado.

### Custos e limitações

- Será necessário adaptar `BridgeConfig` para receber valores já resolvidos sem reaplicar overrides de ambiente fora de ordem.
- A superfície pública v1 exigirá validação e testes de conversão.
- O modo server terá status próprio e não aceitará configuração direta local.
- Configuração persistente geral continua fora deste escopo.

## 5. Testes exigidos antes de aceitar a implementação

1. `InferenceConfig()` mantém exatamente o comportamento atual de `BridgeConfig()` quando nenhum override é passado.
2. Cada campo público é transferido para o valor interno correto.
3. Override explícito prevalece sobre variável ambiental para os campos definidos na ADR.
4. Variáveis `ORN_*` avançadas continuam funcionando quando não houver override público.
5. `model_path` e `model_alias` simultâneos são rejeitados.
6. Caminho e alias explicitamente inválidos produzem erro claro e não selecionam outro modelo silenciosamente.
7. `prefer="server"` com `direct_config` é rejeitado.
8. `prefer="auto"` usa a configuração direta apenas no fallback; servidor online continua com sua configuração própria.
9. O status não carrega o modelo e diferencia direct de server.
10. Windows e Alpine/Linux mantêm seleção/fallback corretos de backend; `ORN_NATIVE_BACKEND` não pode forçar um nome de biblioteca exclusivo do Windows em sistemas Linux.
11. Testes existentes de `BridgeConfig`, catálogo, servidor e opções KV-cache continuam passando.

### 5.1 Regra de implementação acompanhada de testes

**Nenhuma mudança de implementação desta ADR será considerada concluída sem testes automatizados correspondentes no mesmo conjunto de commits.** A abordagem preferencial será TDD: primeiro adicionar o teste que caracteriza o contrato esperado, confirmar que ele falha pelo motivo correto e então implementar a menor mudança necessária.

A cobertura será separada por responsabilidade:

| Arquivo de teste | Responsabilidade |
|---|---|
| `tests/test_inference_config.py` | Defaults, validação, resolução de modelo, precedência entre ambiente e overrides explícitos, tradução de `InferenceConfig` para configuração interna |
| `tests/test_inference_facade_config.py` | Injeção da configuração na sessão direct, modo auto/fallback, rejeição no modo server, status sem carregamento, uso de Bridge fake |
| `tests/test_native_backend_selection.py` | Descoberta de biblioteca por plataforma e fallback, simulando Windows e Linux sem exigir uma DLL/SO real |
| `tests/test_kv_cache_options.py` | Regressão das variáveis `ORN_*`, perfil low-memory, opções KV-cache e compatibilidade do servidor já existentes |

Regras dos testes:

1. Testes unitários de configuração e facade não podem baixar nem carregar GGUF, inicializar llama.cpp ou exigir uma DLL/SO real; devem usar mocks/fakes e diretórios temporários.
2. Testes de precedência devem limpar e definir explicitamente as variáveis de ambiente com `monkeypatch`, para não depender da máquina do desenvolvedor.
3. A seleção multiplataforma deve ser testada por simulação de plataforma e caminhos disponíveis, não somente executada na plataforma atual.
4. Os testes antigos devem permanecer ativos; não substituir testes de regressão por testes novos equivalentes sem justificar a mudança.
5. Falhas dos testes devem ser corrigidas no código, não contornadas enfraquecendo as asserções.
6. Cada commit de implementação deve incluir os testes que cobrem o comportamento alterado e registrar o comando executado e o resultado.

Sequência de validação prevista:

- **Gate A — caracterização:** executar os testes atuais de `BridgeConfig`, catálogo, facade e servidor antes da alteração.
- **Gate B — configuração:** executar `python -m pytest tests/test_inference_config.py tests/test_kv_cache_options.py -q`.
- **Gate C — facade:** executar `python -m pytest tests/test_inference_facade_config.py tests/test_inference_config.py -q`.
- **Gate D — regressão:** executar a suíte completa com `python -m pytest`; nenhum teste existente pode ser removido para obter aprovação.
- **Gate E — integração de plataforma:** executar os testes relevantes em Windows e Alpine/Linux. A simulação unitária não substitui pelo menos um teste real de importação/carregamento do backend em cada ambiente suportado.

Os arquivos de teste indicados são destinos propostos. Se a auditoria da árvore de testes revelar convenção já estabelecida para esses contratos, manter a convenção existente sem duplicar suites.

## 6. Fora do escopo

- Implementar persistência geral de `orn config`.
- Substituir o catálogo de modelos.
- Alterar o protocolo TCP para enviar configuração remota.
- Renomear variáveis `ORN_*`.
- Definir a matriz completa de wheels/ISA ou a política definitiva de backend nativo; isso pertence à fase de backend.
- Migrar o `diff_engine` e demais ferramentas especializadas nesta ADR.

---

## 7. Registro de implementação — 2026-12-04

**Branch:** `feat/runtime-ownership-stage-1-alpine`

Implementação presente na branch:

- `engine/api/config.py`: `InferenceConfig` imutável, com validação de tipos, limites e combinações.
- `engine/api/_config_resolver.py`: adaptação de configuração pública para `BridgeConfig`, preservando o caminho legado quando não há overrides.
- `engine/api/facade.py`: parâmetro `direct_config`, aplicação apenas na sessão direta/fallback e rejeição quando `prefer="server"`.
- `InferenceFacade.status()`: distingue a propriedade da configuração local e remota e expõe configuração/origem disponível sem carregar o modelo.
- `tests/test_inference_config.py`, `tests/test_inference_facade_config.py`, `tests/test_native_backend_selection.py` e `tests/test_kv_cache_options.py` cobrem configuração, precedência, fallback, compatibilidade ambiental e seleção do caminho de biblioteca.

**Validação registrada no Windows / Python 3.12.4 (2026-12-04):** os testes direcionados de configuração passaram (66/66). A suíte completa coletou 221 testes, com 206 aprovados e 15 falhas. As 15 falhas são exatamente as mesmas do baseline anterior (217 coletados, 202 aprovados, 15 falhas); os quatro testes adicionais passaram, sem regressão nova identificada.

**Limites que permanecem:**

- executar a validação de integração real em Alpine/Linux;
- concluir a rastreabilidade da origem de todos os valores relevantes no status;
- decidir separadamente a eventual persistência de opções gerais por `orn config`;
- não transmitir configuração de sessão direta para o processo remoto pelo protocolo TCP atual.

A ADR-003 está implementada no caminho direto com cobertura unitária; não está homologada como contrato multiplataforma final até o gate de integração.


## 8. RH-02A — Procedência e metadados de modelo (2026-12-04)

Na branch `feat/runtime-ownership-stage-1-alpine` foi acrescentado:

- `resolve_bridge_config_with_sources()`, que retorna a configuração efetiva e a origem de cada campo público inspecionado;
- distinção entre valores solicitados (`requested_inference_config`) e efetivos (`inference_config`);
- `model_metadata` em status direto, com alias, caminho, natureza absoluta/relativa, estado do arquivo e tamanho;
- metadados de catálogo e SHA-256 previamente armazenado no cache local, sempre sinalizado como não verificado;
- testes para seleção por alias ativo, perfil de memória, variáveis ambientais e prioridade de overrides explícitos.

A implementação não calcula hash, não carrega o modelo e não altera o protocolo remoto. No Windows/Python 3.12.4, os testes direcionados passaram (66/66) e a suíte completa terminou com 206/221 aprovados; as 15 falhas são idênticas ao baseline anterior, sem regressões novas identificadas. Portanto, RH-02A está validado no Windows, mas ainda não homologado em Alpine/Linux.

Permanecem para RH-02: definir o tratamento de alias ambiental inválido, permitir que status apresente configurações/modelos explicitamente inválidos sem mascarar a causa, documentar a resolução de caminhos relativos ao diretório de trabalho e decidir se o catálogo é local por instalação ou se haverá um template versionado. A pasta `data/` está excluída pelo `.gitignore`, embora o comentário de `model_catalog.py` descreva `data/model_catalog.json` como versionado; não se deve alterar essa política sem decisão explícita.

## 9. RH-02B — Seleção estrita de aliases (2026-12-04)

A implementação em `feat/runtime-ownership-stage-1-alpine` passou a tratar seleção explícita inválida como erro, em vez de continuar silenciosamente para outra fonte:

- `ORN_MODEL_PATH` mantém a precedência e é preservado mesmo se o arquivo não existir; não deve ser substituído por alias.
- `ORN_MODEL_ALIAS`, quando definido, precisa resolver para arquivo. Alias desconhecido, caminho ausente ou diretório gera `ValueError` com a origem e o alias.
- `active_alias` do catálogo, quando definido, também precisa resolver para arquivo. Um alias obsoleto não volta ao modelo default.
- A função genérica `resolve_alias()` não teve sua semântica alterada, pois também é utilizada por fluxos que não representam seleção de modelo GGUF.
- `BridgeConfig` deixa de capturar e ocultar erros de seleção lançados pelo catálogo.
- `_config_resolver` resolve e valida a seleção antes de construir a Bridge. Um parâmetro interno evita nova resolução automática, preservando a precedência do `InferenceConfig` explícito.
- `InferenceFacade.status()` retorna configuração inválida, causa, alias e origem sem carregar o backend.
- Um `InferenceConfig.model_path` ou `model_alias` válido continua prevalecendo sobre alias ambiental inválido.

Foram acrescentados 11 testes para alias ambiental inválido sem fallback para alias ativo válido, alias ativo obsoleto, caminho explícito ausente, precedência de `ORN_MODEL_PATH`, alias ambiental válido e overrides de `InferenceConfig`, além do diagnóstico da facade.

**Validação Windows / Python 3.12.4:** 77/77 testes direcionados aprovados; suíte completa 232 coletados, 217 aprovados e 15 falhas. As 15 falhas correspondem exatamente à lista preexistente do baseline RH-02A, sem novas falhas. O teste de shutdown que apresentou timeout adicional passou em quatro execuções individuais registradas, e `tests/test_server_shutdown.py` passou 5/5 após o teste aceitar erros de socket no wake-up. RH-02B está validado no Windows; a homologação real em Alpine/Linux permanece pendente.

