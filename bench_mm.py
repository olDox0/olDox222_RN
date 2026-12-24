"""Mede só a multiplicação de matrizes, nos formatos usados pelo SmolLM2-135M.

Uso: python bench_mm.py
"""
import time

import torch

# (nome, linhas, meio, colunas)
FORMATOS = [
    ("lm_head (texto todo)", 320, 576, 49152),
    ("lm_head (so resposta)", 40, 576, 49152),
    ("mlp sobe", 320, 576, 1536),
    ("mlp desce", 320, 1536, 576),
    ("atencao 576x576", 320, 576, 576),
    ("lora A (rank 8)", 320, 576, 8),
]


def gflops(linhas, meio, colunas, segundos_min=1.0):
    a, b = torch.randn(linhas, meio), torch.randn(meio, colunas)
    torch.mm(a, b)  # aquecimento
    n, inicio = 0, time.perf_counter()
    while time.perf_counter() - inicio < segundos_min:
        torch.mm(a, b)
        n += 1
    return 2 * linhas * meio * colunas * n / (time.perf_counter() - inicio) / 1e9


def main():
    cfg = torch.__config__.show()
    print("torch", torch.__version__)
    for linha in cfg.splitlines():
        if any(k in linha for k in ("Math Kernel", "MKL-DNN", "BLAS_INFO", "OpenMP")):
            print(linha.strip()[:160])
    for threads in (1, 2):
        torch.set_num_threads(threads)
        print(f"\n== {threads} thread(s)")
        for nome, *forma in FORMATOS:
            print(f"{nome:<24} {str(tuple(forma)):<20} {gflops(*forma):7.1f} GFLOPS", flush=True)


if __name__ == "__main__":
    main()