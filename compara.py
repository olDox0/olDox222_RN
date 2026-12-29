# -*- coding: utf-8 -*-
"""Compara duas medidas do ciclo.py, tarefa a tarefa.

  python compara.py medida_antes medida_depois

Reexecuta o código gerado (NA SUA MÁQUINA, sem isolamento).
"""
import json
import sys
from math import comb
from pathlib import Path

from ciclo import local_runner


def resultados(nome: str) -> dict[str, bool]:
    saida = {}
    arq = Path("data") / "processed" / nome / "itens.jsonl"
    for linha in arq.read_text(encoding="utf-8").splitlines():
        it = json.loads(linha)
        ok, _, _ = local_runner(it["code"].rstrip() + "\n\n" + it["tests"], [], 10)
        saida[it["source"]] = ok
    return saida


def p_sinal(ganhos: int, perdas: int) -> float:
    """Teste do sinal bilateral: chance de uma diferença assim por puro acaso."""
    n = ganhos + perdas
    if n == 0:
        return 1.0
    cauda = sum(comb(n, k) for k in range(min(ganhos, perdas) + 1))
    return min(1.0, 2 * cauda / 2 ** n)


def main() -> None:
    antes, depois = resultados(sys.argv[1]), resultados(sys.argv[2])
    comuns = sorted(antes.keys() & depois.keys())
    ganhos = [t for t in comuns if depois[t] and not antes[t]]
    perdas = [t for t in comuns if antes[t] and not depois[t]]
    print(f"tarefas={len(comuns)} antes={sum(antes[t] for t in comuns)} "
          f"depois={sum(depois[t] for t in comuns)}")
    print(f"ganhou ({len(ganhos)}): {', '.join(ganhos) or '-'}")
    print(f"perdeu ({len(perdas)}): {', '.join(perdas) or '-'}")
    print(f"p={p_sinal(len(ganhos), len(perdas)):.3f}  (menor que 0.05 = dificilmente é acaso)")


if __name__ == "__main__":
    main()