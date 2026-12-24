"""Teste curto de treino LoRA em CPU com telemetria por etapa.

Uso:
  python bench_treino.py --data data/processed/orn_bench/train.jsonl
  python bench_treino.py --data ... --model Qwen/Qwen2.5-Coder-0.5B-Instruct

Gera telemetria_passos.csv e telemetria_resumo.json na pasta --out.
Requer: torch, transformers, peft, psutil.
"""
import argparse
import csv
import json
import os
import platform
import time
from pathlib import Path

import psutil
import torch
from peft import LoraConfig, TaskType, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    p.add_argument("--model", default="HuggingFaceTB/SmolLM2-135M-Instruct")
    p.add_argument("--steps", type=int, default=20)
    p.add_argument("--batch", type=int, default=1)
    p.add_argument("--max-len", type=int, default=768)
    p.add_argument("--threads", type=int, default=os.cpu_count())
    p.add_argument("--dtype", choices=["float32", "bfloat16"], default="float32")
    p.add_argument("--last-layers", type=int, default=0, help="LoRA só nas N últimas camadas (0 = todas)")
    p.add_argument("--out", default="bench_out")
    return p.parse_args()


def encode(path, tokenizer, max_len, needed):
    """ChatML que termina na resposta, sem turno 'assistant' vazio no fim."""
    rows, truncated = [], 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            msgs = json.loads(line)["messages"]
            text = "".join(
                f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in msgs
            )
            ids = tokenizer(text, add_special_tokens=False)["input_ids"]
            truncated += len(ids) > max_len
            rows.append(ids[:max_len])
            if len(rows) >= needed:
                break
    if not rows:
        raise SystemExit(f"dataset vazio: {path}")
    return rows, truncated


def collate(batch, pad_id):
    """Mascara só o preenchimento (por posição), nunca o <|im_end|> real."""
    width = max(len(r) for r in batch)
    ids = torch.tensor([r + [pad_id] * (width - len(r)) for r in batch])
    mask = torch.tensor([[1] * len(r) + [0] * (width - len(r)) for r in batch])
    labels = ids.masked_fill(mask == 0, -100)
    return {"input_ids": ids, "attention_mask": mask, "labels": labels}


def main():
    a = parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(42)
    torch.set_num_threads(a.threads)
    proc = psutil.Process()
    rss_mb = lambda: proc.memory_info().rss / 2**20

    t = time.perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(a.model)
    # sem isto o transformers 5 mantém o tipo do checkpoint (ex.: bfloat16)
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=getattr(torch, a.dtype))
    layers = None
    if a.last_layers:
        total_layers = model.config.num_hidden_layers
        layers = list(range(max(0, total_layers - a.last_layers), total_layers))
    model = get_peft_model(model, LoraConfig(
        layers_to_transform=layers,
        task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    ))
    model.train()
    load_s, rss_load = time.perf_counter() - t, rss_mb()

    t = time.perf_counter()
    rows, truncated = encode(a.data, tokenizer, a.max_len, a.steps * a.batch)
    token_s = time.perf_counter() - t

    pad_id = tokenizer.pad_token_id
    if pad_id is None:
        pad_id = tokenizer.eos_token_id or 0
    opt = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad], lr=5e-5
    )

    log, peak = [], rss_load
    for step in range(a.steps):
        start = (step * a.batch) % len(rows)
        batch = collate(rows[start:start + a.batch], pad_id)
        tokens = int(batch["attention_mask"].sum())
        cpu0 = sum(proc.cpu_times()[:2])
        t0 = time.perf_counter()
        loss = model(**batch, use_cache=False).loss
        t1 = time.perf_counter()
        loss.backward()
        t2 = time.perf_counter()
        opt.step()
        opt.zero_grad()
        t3 = time.perf_counter()
        total = t3 - t0
        peak = max(peak, rss_mb())  # amostrado ao fim do passo
        log.append({
            "passo": step + 1, "tokens": tokens, "loss": round(loss.item(), 4),
            "forward_s": round(t1 - t0, 4), "backward_s": round(t2 - t1, 4),
            "optim_s": round(t3 - t2, 4), "total_s": round(total, 4),
            "tok_s": round(tokens / total, 1), "rss_mb": round(rss_mb()),
            "nucleos_usados": round((sum(proc.cpu_times()[:2]) - cpu0) / total, 2),
        })
        print(log[-1], flush=True)

    with open(out / "telemetria_passos.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=log[0].keys())
        w.writeheader()
        w.writerows(log)

    steady = log[1:] or log  # o 1º passo inclui aquecimento
    total = sum(r["total_s"] for r in steady)
    summary = {
        "modelo": a.model, "cpu": platform.processor(), "threads": a.threads,
        "torch": torch.__version__, "dtype": str(next(model.parameters()).dtype),
        "simd": torch.backends.cpu.get_cpu_capability(),
        "ultimas_camadas": a.last_layers or "todas", "passos": a.steps, "batch": a.batch, "max_len": a.max_len,
        "amostras_truncadas": f"{truncated}/{len(rows)}",
        "carga_s": round(load_s, 2), "tokenizacao_s": round(token_s, 2),
        "rss_apos_carga_mb": round(rss_load), "rss_pico_amostrado_mb": round(peak),
        "tok_s": round(sum(r["tokens"] for r in steady) / total, 1),
        "seg_por_passo": round(total / len(steady), 3),
        "pct_forward": round(100 * sum(r["forward_s"] for r in steady) / total, 1),
        "pct_backward": round(100 * sum(r["backward_s"] for r in steady) / total, 1),
        "pct_optim": round(100 * sum(r["optim_s"] for r in steady) / total, 1),
    }
    (out / "telemetria_resumo.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()