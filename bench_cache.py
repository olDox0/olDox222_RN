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
    p.add_argument("--dropout", type=float, default=0.05, help="lora_dropout")
    p.add_argument("--full-loss", action="store_true",
                   help="treina com a loss no texto inteiro (padrão: só na resposta)")
    return p.parse_args()


def answer_start(ids, header):
    """Posição do primeiro token da resposta (após o último cabeçalho assistant)."""
    n = len(header)
    for i in range(len(ids) - n, -1, -1):
        if ids[i:i + n] == header:
            if i + n < len(ids):
                return i + n
            break
    raise SystemExit("amostra sem resposta (truncada?): aumente --max-len")


def compute_loss(model, inputs, ids, start_at):
    """start_at=None: loss no texto todo. Senão o lm_head só roda na resposta."""
    target = torch.tensor([ids])
    if start_at is None:
        return model(**inputs, labels=target, use_cache=False).loss
    keep = len(ids) - start_at + 1
    logits = model(**inputs, logits_to_keep=keep, use_cache=False).logits
    if logits.shape[1] != keep:
        raise SystemExit("o modelo ignorou logits_to_keep")
    return nn.functional.cross_entropy(logits[0, :-1], target[0, start_at:])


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
        task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=a.dropout,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        layers_to_transform=list(range(start, total)),
    ))
    body = model.get_base_model().model  # embeddings + camadas + norm
    layers, norm = body.layers, body.norm

    rows, _ = encode(a.data, tokenizer, a.max_len, a.samples)
    pad_id = tokenizer.pad_token_id
    if pad_id is None:
        pad_id = tokenizer.eos_token_id or 0

    header = tokenizer("<|im_start|>assistant\n", add_special_tokens=False)["input_ids"]
    starts = [answer_start(ids, header) for ids in rows]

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
        for ids, path, s0 in zip(rows, files, starts):
            loss = compute_loss(
                model, {"inputs_embeds": torch.load(path)}, ids,
                None if a.full_loss else s0,
            )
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

    # 4) comparação justa: os modos intercalados, amostra a amostra,
    # para que variações da máquina pesem igual em todos
    modes = {
        "sem_cache": (False, False),
        "com_cache": (True, False),
        "com_cache_so_resposta": (True, True),
    }

    def run_step(mode, i):
        cached, only_answer = modes[mode]
        body.layers, body.norm = (layers[start:] if cached else layers), norm
        if cached:
            inputs = {"inputs_embeds": torch.load(files[i])}
        else:
            inputs = {"input_ids": torch.tensor([rows[i]])}
        compute_loss(model, inputs, rows[i], starts[i] if only_answer else None).backward()
        model.zero_grad(set_to_none=True)

    names = list(modes)
    spent = dict.fromkeys(names, 0.0)
    for i in range(len(rows)):
        shift = i % len(names)
        for mode in names[shift:] + names[:shift]:
            t0 = time.perf_counter()
            run_step(mode, i)
            spent[mode] += time.perf_counter() - t0

    # 5) perfil: fora da cronometragem, porque o profiler atrasa a execução
    top = {}
    for mode in names:
        with torch.profiler.profile(activities=[torch.profiler.ProfilerActivity.CPU]) as prof:
            for i in range(min(3, len(rows))):
                run_step(mode, i)
        events = sorted(prof.key_averages(), key=lambda e: e.self_cpu_time_total, reverse=True)
        all_time = sum(e.self_cpu_time_total for e in events)
        top[mode] = [{
            "operacao": e.key, "chamadas": e.count,
            "tempo_s": round(e.self_cpu_time_total / 1e6, 3),
            "pct": round(100 * e.self_cpu_time_total / all_time, 1),
        } for e in events[:3]]

    size = sum(f.stat().st_size for f in set(files))
    mean_epoch = sum(e["seg_por_passo"] for e in epochs) / len(epochs)
    print(json.dumps({
        "dropout": a.dropout,
        "camadas_em_cache": start, "camadas_treinadas": a.last_layers,
        "amostras": len(rows), "amostras_reaproveitadas": reused,
        "cache_s": round(cache_s, 2),
        "cache_mb": round(size / 2**20, 1),
        "mb_por_amostra": round(size / 2**20 / len(set(files)), 3),
        "conferencia_loss": [round(reference, 4), round(split, 4)],
        "epocas": epochs,
        "loss_no_treino": "texto inteiro" if a.full_loss else "só resposta",
        "tokens_de_resposta_pct": round(
            100 * sum(len(r) - s0 for r, s0 in zip(rows, starts)) / sum(map(len, rows)), 1),
        "seg_por_passo": {m: round(v / len(rows), 3) for m, v in spent.items()},
        "ganho_vs_sem_cache": {m: round(spent["sem_cache"] / v, 2) for m, v in spent.items()},
        "top3_operacoes": top,
    }, ensure_ascii=False, indent=2))
    # uma linha só, fácil de filtrar com findstr
    print(f"RESUMO dropout={a.dropout} seg_por_passo_nas_epocas={mean_epoch:.3f}")


if __name__ == "__main__":
    main()
