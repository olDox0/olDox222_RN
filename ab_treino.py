"""Compara afinidade e dropout alternando passo a passo no mesmo processo.

A oscilação da máquina pesa igual em todas as configurações.
Precisa de bench_treino.py, bench_cache.py e do cache já criado.

Uso: python ab_treino.py --data data/processed/orn_bench/train.jsonl
"""
import argparse
import hashlib
import statistics
import time
from pathlib import Path

import psutil
import torch
from peft import LoraConfig, TaskType, get_peft_model
from torch import nn
from transformers import AutoModelForCausalLM, AutoTokenizer

from bench_cache import answer_start, compute_loss
from bench_treino import encode

# nome: (preso nos núcleos escolhidos, dropout)
MODOS = {
    "livre  d=0.05": (False, 0.05),
    "preso  d=0.05": (True, 0.05),
    "livre  d=0": (False, 0.0),
    "preso  d=0": (True, 0.0),
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    p.add_argument("--model", default="HuggingFaceTB/SmolLM2-135M-Instruct")
    p.add_argument("--samples", type=int, default=10)
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--cpus", default="0,2")
    p.add_argument("--cache", default="cache_ativacoes")
    a = p.parse_args()

    torch.manual_seed(42)
    torch.set_num_threads(2)
    proc = psutil.Process()
    free = proc.cpu_affinity()
    pinned = [int(c) for c in a.cpus.split(",")]
    if not set(pinned) <= set(free):
        raise SystemExit(f"processadores {pinned} indisponíveis; há {free}")

    tokenizer = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.float32)
    total = model.config.num_hidden_layers
    start = total - 8
    model = get_peft_model(model, LoraConfig(
        task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        layers_to_transform=list(range(start, total)),
    ))
    model.train()
    dropouts = [m for m in model.modules() if isinstance(m, nn.Dropout)]
    body = model.get_base_model().model
    layers = body.layers

    rows, _ = encode(a.data, tokenizer, 768, a.samples)
    header = tokenizer("<|im_start|>assistant\n", add_special_tokens=False)["input_ids"]
    starts = [answer_start(ids, header) for ids in rows]
    files = []
    for ids in rows:  # mesma chave do bench_cache.py
        key = hashlib.sha256(f"{a.model}|{start}|{ids}".encode()).hexdigest()[:24]
        path = Path(a.cache) / f"{key}.pt"
        if not path.exists():
            raise SystemExit("cache ausente: rode antes o bench_cache.py")
        files.append(path)
    body.layers = layers[start:]

    def step(i):
        loss = compute_loss(model, {"inputs_embeds": torch.load(files[i])}, rows[i], starts[i])
        loss.backward()
        model.zero_grad(set_to_none=True)

    names = list(MODOS)
    times = {m: [] for m in names}
    try:
        for r in range(a.rounds):
            began = time.perf_counter()
            for i in range(len(rows)):
                shift = (r + i) % len(names)
                for mode in names[shift:] + names[:shift]:
                    pin, drop = MODOS[mode]
                    proc.cpu_affinity(pinned if pin else free)
                    for d in dropouts:
                        d.p = drop
                    step(i)  # aquecimento após a troca, sem cronometrar
                    t0 = time.perf_counter()
                    step(i)
                    times[mode].append(time.perf_counter() - t0)
            print(f"rodada {r + 1}/{a.rounds}: {time.perf_counter() - began:.1f} s", flush=True)
    finally:
        proc.cpu_affinity(free)

    base = times[names[0]]
    print(f"\n{'modo':<15} {'mediana s':>10} {'ganho':>7} {'venceu':>8}")
    for mode in names:
        # razão par a par: mesma amostra e mesma rodada
        ratios = [b / t for b, t in zip(base, times[mode])]
        wins = sum(x > 1 for x in ratios) / len(ratios)
        print(f"{mode:<15} {statistics.median(times[mode]):>10.3f} "
              f"{statistics.median(ratios):>6.2f}x {wins:>7.0%}")


if __name__ == "__main__":
    main()