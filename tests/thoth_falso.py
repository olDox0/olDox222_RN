# -*- coding: utf-8 -*-
"""THOTH de mentira: fala o mesmo contrato que o ORN espera do THOTH real.

Uso: set ORN_THOTH_CMD=python tests\\thoth_falso.py
O primeiro argumento opcional força um comportamento de falha (usado nos testes).
"""
import json
import sys
import time

modo = sys.argv[1] if len(sys.argv) > 1 else "ok"
pedido = json.loads(sys.stdin.buffer.read().decode("utf-8"))

if modo == "quebra":
    sys.exit("banco corrompido")
if modo == "lixo":
    print("aviso: isto não é JSON")
    sys.exit(0)
if modo == "lento":
    time.sleep(10)

itens = [] if modo == "vazio" else [
    {
        "title": "Como inverter uma lista",
        "path": "stackoverflow/3940128",
        "passage": f"Pergunta: {pedido['query']}\nUse reversed(lista) ou lista[::-1]. " + "x" * 900,
        "score": 0.9,
        "source": "stackoverflow",
    },
    {"title": "sem trecho", "path": "a/1", "passage": "  "},
    "item que não é objeto",
    {"title": "Listas", "path": "docs/listas", "passage": "lista.reverse() altera a própria lista.",
     "score": "n/a", "source": "python"},
]
sys.stdout.buffer.write(json.dumps({"results": itens[:]}, ensure_ascii=False).encode("utf-8"))
