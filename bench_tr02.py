"""TR-02: benchmark controlado de cache e loss de resposta (CPU)."""
import argparse
import json
import statistics
import tempfile
import time
from pathlib import Path

import psutil
import torch
from torch import nn
from peft import LoraConfig, TaskType, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

from bench_cache import answer_start, compute_loss
from bench_treino import encode


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    p.add_argument("--model", default="HuggingFaceTB/SmolLM2-135M-Instruct")
    p.add_argument("--samples", type=int, default=10)
    p.add_argument("--last-layers", type=int, default=8)
    p.add_argument("--max-len", type=int, default=768)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--repeats", type=int, default=5)
    p.add_argument("--out", default="tr02_resultado.json")
    a = p.parse_args()
    if min(a.samples, a.threads, a.repeats) < 1:
        p.error("samples, threads e repeats devem ser positivos")
    torch.manual_seed(42)
    torch.set_num_threads(a.threads)
    proc = psutil.Process()
    peak = 0

    def sample_ram():
        nonlocal peak
        peak = max(peak, proc.memory_info().rss)

    t = time.perf_counter()
    tok = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.float32)
    total = model.config.num_hidden_layers
    if not 0 < a.last_layers < total:
        p.error("last-layers deve ser menor que o total de camadas")
    start = total - a.last_layers
    model = get_peft_model(model, LoraConfig(
        task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        layers_to_transform=list(range(start, total)),
    ))
    load_s = time.perf_counter() - t
    body = model.get_base_model().model
    layers, norm = body.layers, body.norm
    rows, truncated = encode(a.data, tok, a.max_len, a.samples)
    header = tok("<|im_start|>assistant\\n".replace("\\n", "\n"), add_special_tokens=False)["input_ids"]
    starts = [answer_start(r, header) for r in rows]
    sample_ram()
    model.eval()
    modes = ("sem_cache_resposta", "cache_resposta", "cache_texto")
    params = [v for v in model.parameters() if v.requires_grad]

    def select(cached):
        body.layers = layers[start:] if cached else layers
        body.norm = norm

    with tempfile.TemporaryDirectory(prefix="orn_tr02_") as tmp:
        paths = []
        select(False)
        body.layers, body.norm = layers[:start], nn.Identity()
        t = time.perf_counter()
        with torch.no_grad():
            for i, row in enumerate(rows):
                h = body(input_ids=torch.tensor([row]), use_cache=False).last_hidden_state
                path = Path(tmp) / f"{i}.pt"
                torch.save(h.clone(), path)
                paths.append(path)
                sample_ram()
        build_s = time.perf_counter() - t
        cache_bytes = sum(f.stat().st_size for f in paths)

        def loss_for(mode, i):
            cached = mode != "sem_cache_resposta"
            select(cached)
            inputs = ({"inputs_embeds": torch.load(paths[i], weights_only=True)}
                      if cached else {"input_ids": torch.tensor([rows[i]])})
            return compute_loss(model, inputs, rows[i],
                                None if mode == "cache_texto" else starts[i])

        # Mesma função objetivo, dropout desligado; compara gradientes LoRA.
        def gradients(mode, i):
            model.zero_grad(set_to_none=True)
            loss = loss_for(mode, i)
            loss.backward()
            grads = [v.grad.detach().clone() if v.grad is not None else None for v in params]
            return loss.item(), grads

        checks = []
        for i in range(len(rows)):
            la, ga = gradients("sem_cache_resposta", i)
            lb, gb = gradients("cache_resposta", i)
            diff2 = norm2 = max_abs = 0.0
            missing = 0
            for x, y in zip(ga, gb):
                if x is None or y is None:
                    missing += int((x is None) != (y is None))
                    continue
                d = x - y
                diff2 += d.double().square().sum().item()
                norm2 += x.double().square().sum().item()
                max_abs = max(max_abs, d.abs().max().item())
            checks.append({"amostra": i, "loss_abs": abs(la-lb),
                           "grad_max_abs": max_abs,
                           "grad_rel_l2": (diff2 / max(norm2, 1e-30)) ** 0.5,
                           "grad_ausentes_diferentes": missing})
            del ga, gb
        model.zero_grad(set_to_none=True)
        # Benchmark de forward/backward; sem optimizer. Dropout ativo.
        model.train()
        def step(mode, i):
            model.zero_grad(set_to_none=True)
            loss_for(mode, i).backward()
            model.zero_grad(set_to_none=True)

        for mode in modes:
            step(mode, 0)
        measurements = {m: [] for m in modes}
        for rep in range(a.repeats):
            for i in range(len(rows)):
                shift = (rep + i) % len(modes)
                for mode in modes[shift:] + modes[:shift]:
                    t = time.perf_counter()
                    step(mode, i)
                    measurements[mode].append(time.perf_counter() - t)
                    sample_ram()
        # Isola o custo aproximado do dropout; objetivo de treino diferente.
        drops = [m for m in model.modules() if isinstance(m, nn.Dropout) and m.p > 0]
        original = [m.p for m in drops]
        try:
            for m in drops:
                m.p = 0.0
            step("cache_resposta", 0)
            no_dropout = []
            for i in range(len(rows)):
                t = time.perf_counter()
                step("cache_resposta", i)
                no_dropout.append(time.perf_counter() - t)
        finally:
            for m, p in zip(drops, original):
                m.p = p
        stats = {m: {"mediana_s": statistics.median(v), "min_s": min(v),
                     "max_s": max(v), "media_s": statistics.mean(v),
                     "n": len(v)} for m, v in measurements.items()}
        report = {"experimento": "TR-02", "modelo": a.model,
                  "threads": a.threads, "amostras": len(rows), "repeticoes": a.repeats,
                  "camadas_cache": start, "camadas_treinadas": a.last_layers,
                  "truncadas": truncated, "carga_s": load_s,
                  "cache_construcao_s": build_s, "cache_mib": cache_bytes / 2**20,
                  "rss_pico_amostrado_mib": peak / 2**20,
                  "gradientes_eval": checks, "tempos": stats,
                  "cache_resposta_dropout_zero_mediana_s": statistics.median(no_dropout),
                  "ganho_mediana_mesma_loss": stats[modes[0]]["mediana_s"] / stats[modes[1]]["mediana_s"],
                  "nota": "Tempos incluem leitura do cache, forward e backward; sem optimizer. cache_texto usa objetivo diferente."}
    Path(a.out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
