\# 📜 BLITZPLAN — ORN\_RELAY: Inferência ORN via Doxcom P2P (v1.0)



\*\*Protocolo:\*\* ProDeNov 1.2.1 | PASC-6.1 | W5H

\*\*Subsistema:\*\* `orn\_relay` (host Bluebaby) + modo `relay` (painel Amaranth)

\*\*Transporte:\*\* doxcom\_sys (UDP 47880 discovery + TCP 47881 framing DOXN)

\*\*Data:\*\* 2026-12-12

\*\*Host:\*\* Bluebaby (i5 Inspiron — ORN instalado)

\*\*Cliente:\*\* Amaranth (Celeron — Doxly editor, sem ORN)



\---



\## 1. Decisões Travadas



| # | Decisão | Valor |

|---|---|---|

| 1 | Host ORN | \*\*Bluebaby\*\* (Amaranth é cliente puro) |

| 2 | Modelo produção | \*\*Qwen2.5-Coder\*\* |

| 3 | Modo inferência | \*\*batch\*\* (1 req → 1 resp, não streaming) |

| 4 | Autenticação | SHA-256 do commit git (sem auth completa) |

| 5 | Peer ausente | informa-e-para (sem retry automático) |

| 6 | Nome | `orn\_relay` |



\---



\## 2. Arquitetura



AMARANTH (Celeron — Doxly)                 BLUEBABY (i5 — ORN host)

┌──────────────────────────────┐           ┌──────────────────────────────┐

│ 14\_orn\_ai\_panel.lua          │           │ orn\_relay daemon             │

│  mode="relay"                │           │  DiscoveryBeacon (meta orn)  │

│  chip: ORN @ bluebaby 🟢/🔴  │           │  NodeServer TCP 47881        │

│       ↓                      │           │  Handler ORN\_\*               │

│  OrnTransport relay →        │  LAN      │    ↓                         │

│   bridge Python (orn-ask)    │◄─────────►│  to\_thread(server\_client.query) │

│   poll resp file (250ms)     │           │   → orn-server 8371 (Qwen)   │

└──────────────────────────────┘           └──────────────────────────────┘



Princípio: relay NUNCA carrega modelo. É proxy para o orn-server.

Modelo quente no server (load 391ms só no start\_server).



\---



\## 3. Protocolo (extensão do framing DOXN)



MsgType novos (10–14, aditivos, não quebram FILE/TEXT/PING):



&#x20; ORN\_HELLO=10      {sha256, node\_id, codename, ts, model\_wanted}

&#x20; ORN\_HELLO\_ACK=11  {sha\_ok, model\_alias, server\_online, n\_ctx}

&#x20; ORN\_INFER\_REQ=12  {req\_id, prompt, max\_tokens, timeout\_s}

&#x20; ORN\_INFER\_RESP=13 {req\_id, text, elapsed\_s, tokens}

&#x20; ORN\_INFER\_ERR=14  {req\_id?, code, msg}



Códigos de erro: SHA\_DRIFT · SERVER\_OFFLINE · SERVER\_ERROR

&#x20;               TIMEOUT · QUOTA · PROTOCOL



SHA = HEAD git do repo Sysutils\_proj (Python puro, lê .git/HEAD).



Sequência: HELLO → ACK → REQ → query(8371) → RESP|ERR → fecha.



\---



\## 4. Política informa-e-para (D5)



\- ERR → bridge escreve `ERROR:<code>: <msg>` no resp file

\- Painel renderiza ❌ nomeado, estado `stopped`

\- ZERO retry automático, ZERO reabertura de conexão

\- Rearme apenas explícito (comando `doxoade:orn-rearm`)



\---



\## 5. Fases (DoD por fase)



\### F0 — Fundação (pré-requisitos, sem código novo)

&#x20; \[ ] T0.1 patch config.py → STORAGE\_DIR home-based + DOXCOM\_HOME

&#x20; \[ ] T0.2 firewall UDP 47880 + TCP 47881 (ambos nós)

&#x20; \[ ] T0.3 `doxnet peers` cruza nós na LAN ≤ 5s

&#x20; \[ ] T0.4 SHA idêntico em ambos nós (repos sincronizados)

&#x20; DoD: peers se descobrem, identidade estável, sha igual.



\### F1 — Protocolo (doxcom\_sys)

&#x20; \[ ] T1.1 MsgType 10–14 em framing.py

&#x20; \[ ] T1.2 NodeServer.register\_handler(MsgType, coro)

&#x20; \[ ] T1.3 orn\_client.py + self-test loopback

&#x20; DoD: loopback verde; hello ok; SHA\_DRIFT rejeita.



\### F2 — Relay host (ORN\_proj)

&#x20; \[ ] T2.1 engine/tools/orn\_relay/daemon.py

&#x20;       (beacon+meta, server, handler, to\_thread query,

&#x20;        timeouts, códigos, pid lock)

&#x20; \[ ] T2.2 CLI `orn relay start|stop|status`

&#x20; \[ ] T2.3 self-test loopback no Bluebaby

&#x20; DoD: orn-ask local → texto Qwen ≤ 5s (server quente).



\### F3 — Cliente + painel

&#x20; \[ ] T3.1 `sysutils doxnet orn-ask` (pré-check sha

&#x20;        via beacon meta, exit codes mapeados)

&#x20; \[ ] T3.2 OrnTransport mode="relay" + chip de estado

&#x20;        + comando `doxoade:orn-rearm`

&#x20; \[ ] T3.3 harness Lua: stubs do modo relay (28+ checks)

&#x20; DoD: painel Amaranth responde via Bluebaby.



\### F4 — Validação (matriz de falhas)

&#x20; \[ ] kill relay → PEER\_GONE

&#x20; \[ ] sha divergente → SHA\_DRIFT

&#x20; \[ ] firewall off → TIMEOUT nomeado

&#x20; \[ ] AP-isolation → pino host\_ip no contrato

&#x20; DoD: todos erros nomeados, zero loop, zero spawn de janela.



\---



\## 6. Matriz Typhon (riscos)



| Risco | P | I | Mitigação |

|---|---|---|---|

| SHA drift falso (repo não syncado) | Média | Médio | ERR nomeado com "git pull" |

| Relay duplicado (2 daemons) | Baixa | Alto | pid file + lock, start idempotente |

| Celeron: spawn python \~1s/req | Alta | Baixo | aceitável em batch, chip mostra latência |

| Prompt gigante satura LAN | Baixa | Médio | QUOTA ≤ 256KB no HELLO/REQ |

| git ausente no Amaranth | Média | Médio | leitura pura de .git (sem binário) |

| query() bloqueia event loop | Alta | Alto | asyncio.to\_thread obrigatório |

| AP-isolation no roteador | Média | Alto | pino host\_ip no contrato |



\---



\## 7. Fronteiras (NÃO faz)



\- Streaming de tokens

\- Auth além do SHA de commit

\- Retry/reconexão automática

\- Transferência de arquivos (doxcom já faz)

\- Multi-host ou balanceamento

\- ORN instalado no Amaranth

\- Dependência de `git` binário



\---



\## 8. Status



\- \*\*F0:\*\* pendente (ground truth antes de qualquer patch)

\- \*\*F1–F4:\*\* bloqueados por F0

