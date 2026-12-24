"""Treino com cache das camadas congeladas.

As camadas sem LoRA são calculadas uma vez por amostra e gravadas em disco.
Nas épocas seguintes só as últimas N camadas são executadas.
Precisa do bench_treino.py na mesma pasta.

Uso:
  python bench_cache.py --data data/processed/orn_bench/train.jsonl
"""
import argparse
import hashlib
import json
import time
from pathlib import Path

import torch
from peft import LoraConfig, TaskType, get_peft_model
from torch import nn
from transformers import AutoModelForCausalLM, AutoTokenizer

from bench_treino import collate, encode


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    p.add_argument("--model", default="HuggingFaceTB/SmolLM2-135M-Instruct")
    p.add_argument("--samples", type=int, default=10)
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--last-layers", type=int, default=8)
    p.add_argument("--max-len", type=int, default=768)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--cache", default="cache_ativacoes")
    return p.parse_args()


def main():
    a = parse_args()
    torch.manual_seed(42)
    torch.set_num_threads(a.threads)

    tokenizer = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.float32)
    total = model.config.num_hidden_layers
    if not 0 < a.last_layers < total:
        raise SystemExit(f"--last-layers deve ficar entre 1 e {total - 1}")
    start = total - a.last_layers
    model = get_peft_model(model, LoraConfig(
        task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        layers_to_transform=list(range(start, total)),
    ))
    body = model.get_base_model().model  # embeddings + camadas + norm
    layers, norm = body.layers, body.norm

    rows, _ = encode(a.data, tokenizer, a.max_len, a.samples)
    pad_id = tokenizer.pad_token_id
    if pad_id is None:
        pad_id = tokenizer.eos_token_id or 0

    def use_prefix():
        body.layers, body.norm = layers[:start], nn.Identity()

    def use_suffix():
        body.layers, body.norm = layers[start:], norm

    # referência com o modelo inteiro, para conferir a divisão
    model.eval()
    with torch.no_grad():
        reference = model(**collate(rows[:1], pad_id), use_cache=False).loss.item()

    # 1) cache: cada amostra é gravada ao ficar pronta; reiniciar retoma daqui
    cache_dir = Path(a.cache)
    cache_dir.mkdir(parents=True, exist_ok=True)
    files, reused = [], 0
    t = time.perf_counter()
    use_prefix()
    for ids in rows:
        key = hashlib.sha256(f"{a.model}|{start}|{ids}".encode()).hexdigest()[:24]
        path = cache_dir / f"{key}.pt"
        if path.exists():
            reused += 1
        else:
            with torch.no_grad():
                hidden = body(input_ids=torch.tensor([ids]), use_cache=False).last_hidden_state
            tmp = path.with_suffix(".tmp")
            torch.save(hidden.clone(), tmp)
            tmp.replace(path)
        files.append(path)
    cache_s = time.perf_counter() - t

    # 2) confere: cache + últimas camadas deve dar o mesmo que o modelo inteiro
    use_suffix()
    with torch.no_grad():
        split = model(
            inputs_embeds=torch.load(files[0]),
            labels=torch.tensor([rows[0]]), use_cache=False,
        ).loss.item()
    if abs(split - reference) > 1e-3:
        raise SystemExit(f"divisão incorreta: inteiro={reference} cache={split}")

    # 3) treino só nas últimas camadas
    model.train()
    opt = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad], lr=5e-5
    )
    epochs = []
    for epoch in range(a.epochs):
        t, losses = time.perf_counter(), []
        for ids, path in zip(rows, files):
            loss = model(
                inputs_embeds=torch.load(path),
                labels=torch.tensor([ids]), use_cache=False,
            ).loss
            loss.backward()
            opt.step()
            opt.zero_grad()
            losses.append(loss.item())
        secs = time.perf_counter() - t
        tokens = sum(len(r) for r in rows)
        epochs.append({
            "epoca": epoch + 1, "seg_por_passo": round(secs / len(rows), 3),
            "tok_s": round(tokens / secs, 1),
            "loss_media": round(sum(losses) / len(losses), 4),
        })
        print(epochs[-1], flush=True)

    # 4) comparação justa: os dois modos intercalados, amostra a amostra,
    # para que variações da máquina pesem igual nos dois
    def timed_step(cached, ids, path):
        body.layers, body.norm = (layers[start:] if cached else layers), norm
        t0 = time.perf_counter()
        if cached:
            inputs = {"inputs_embeds": torch.load(path)}
        else:
            inputs = {"input_ids": torch.tensor([ids])}
        model(**inputs, labels=torch.tensor([ids]), use_cache=False).loss.backward()
        secs = time.perf_counter() - t0
        model.zero_grad(set_to_none=True)
        return secs

    spent = {False: 0.0, True: 0.0}
    for i, (ids, path) in enumerate(zip(rows, files)):
        for cached in ((False, True) if i % 2 == 0 else (True, False)):
            spent[cached] += timed_step(cached, ids, path)

    size = sum(f.stat().st_size for f in set(files))
    print(json.dumps({
        "camadas_em_cache": start, "camadas_treinadas": a.last_layers,
        "amostras": len(rows), "amostras_reaproveitadas": reused,
        "cache_s": round(cache_s, 2),
        "cache_mb": round(size / 2**20, 1),
        "mb_por_amostra": round(size / 2**20 / len(set(files)), 3),
        "conferencia_loss": [round(reference, 4), round(split, 4)],
        "epocas": epochs,
        "comparacao": {
            "seg_por_passo_sem_cache": round(spent[False] / len(rows), 3),
            "seg_por_passo_com_cache": round(spent[True] / len(rows), 3),
            "ganho": round(spent[False] / spent[True], 2),
        },
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()