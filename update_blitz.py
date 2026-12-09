# -*- coding: utf-8 -*-
"""Atualiza blitz_numpyless.md com o estado validado da sessão 2026-12-09."""
from pathlib import Path
import shutil, time

DOC = Path("blitz_numpyless.md")

CONTENT = '''# Blitz NumPyLess — Inferência nativa via ctypes (zero numpy)

**Status**: M1–M6 concluídos + integração CLI/REPL validada
**Atualização**: 2026-12-09
**Branch**: research/numpyless-llama-backend
**Commits**: 2e8fb9a (recover) -> 657e248 (feat M5/M6) -> f24b984 (chore)

---

## Status

| Marco | Estado | Evidência |
|---|---|---|
| M1 wrapper C | OK | orn.dll, SSE4.2, ABI estável |
| M2 inferência síncrona | OK | orn_infer |
| M3 streaming callback | OK | orn_infer_stream + CFUNCTYPE |
| M4 streaming CLI | PARCIAL | flag --stream sumiu de think.params (regressão) |
| M5 KV cache | OK | save/load + CRC32 + hash guards |
| M6 hot-reload | OK | orn_reload_model + reset de estado |
| A cache-file CLI | OK | orn think --cache-file |
| B /model + /think REPL | OK | reload real, isolamento cross-model |

---

## Métricas validadas (2026-12-09)

### M5 — persistência e integridade (test_m5_full.py)

| Verificação | Resultado |
|---|---|
| Estado serializado | 345.113 bytes |
| Reuso após load | history=12 reuse=11 new=1 |
| Modelo errado | rc=-5 HASH_MISMATCH |
| Arquivo corrompido | rc=-6 CRC_MISMATCH |
| Reload invalida hash | _model_hash_16 = None |

### M6 — hot-reload (test_m6_reload.py)

| Etapa | Tempo |
|---|---|
| init SmolLM2 (84 MB) | 0.495s |
| reload -> Qwen (396 MB) | 0.955s |
| inferência pós-reload | 1.471s |
| reload -> SmolLM2 | rc=0 |

### M6 — isolamento cross-model (test_m6_cross_model.py)

Mesmo prompt através de modelos diferentes: history=0 reuse=0 new=12
em ambos. g_last_hash zerado após reload. Sem contaminação.

### A — cache-file no CLI (test_a_cache_cli.py)

| Métrica | Frio | Quente |
|---|---|---|
| infer | 16.735s | 0.682s (-96%) |
| KV em disco | 14.972 KB | 14.972 KB |

Prefixo estável via --file: [CTX-BEGIN] ... [CTX-END] + [TASK].
Sem prefixo comum o reuso é zero — o cache só vale com contexto repetido.

### B — REPL (test_b_repl_model.py)

/model + /think --stream: TTFT 0.033s, 32.5 tok/s, 128 tokens em 3.935s.
Duas inferências com history=0 reuse=0 (isolamento correto pós-reload).

---

## Arquitetura
