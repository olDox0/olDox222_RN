"""Diz quais pesos mudaram entre dois arquivos .gguf.

Uso (na pasta do ORN):
    python comparar_modelos.py base.gguf treinado.gguf
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "thirdparty" / "llama.cpp" / "gguf-py"))

import gguf  # noqa: E402
import numpy as np  # noqa: E402


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return
    base = {t.name: t for t in gguf.GGUFReader(sys.argv[1]).tensors}
    novo = {t.name: t for t in gguf.GGUFReader(sys.argv[2]).tensors}
    mudaram = []
    for nome, a in base.items():
        b = novo.get(nome)
        if b is None:
            continue
        if a.tensor_type != b.tensor_type:
            print(f"formatos diferentes em {nome}: {a.tensor_type.name} e {b.tensor_type.name}")
            return
        if np.array_equal(a.data, b.data):
            continue
        tamanho = None
        if a.tensor_type.name in ("F16", "F32"):
            x = np.asarray(a.data, dtype=np.float32)
            y = np.asarray(b.data, dtype=np.float32)
            tamanho = float(np.linalg.norm(y - x) / max(float(np.linalg.norm(x)), 1e-9))
        mudaram.append((nome, tamanho))

    print(f"tensores: {len(base)} | mudaram: {len(mudaram)}")
    if not mudaram:
        print("Os pesos são IGUAIS: o treino não está neste arquivo.")
        return
    medidos = [t for _, t in mudaram if t is not None]
    if medidos:
        print(f"mudança relativa: média {np.mean(medidos):.4%} | maior {max(medidos):.4%}")
    for nome, _ in mudaram[:6]:
        print(f"  {nome}")


if __name__ == "__main__":
    main()
