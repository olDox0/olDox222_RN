"""TR-03: paired LoRA training with/without frozen-prefix cache (CPU)."""
import argparse
import json
import random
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
    p.add_argument("--samples", type=int, default=10, help="total, including validation")
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--last-layers", type=int, default=8)
    p.add_argument("--max-len", type=int, default=768)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--dropout", type=float, default=0.05)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--lr", type=float, default=5e-5)
    p.add_argument("--order", choices=["baseline", "cached"],
                   default="baseline")
    p.add_argument("--profile-steps", type=int, default=1,
                   help="Amostras por epoca e modo; 0 desativa")
    p.add_argument("--out", default="tr03f_resultado.json")
    a = p.parse_args()
    if a.samples < 3 or min(a.epochs, a.threads, a.max_len) < 1:
        p.error("samples >= 3; epochs, threads e max-len positivos")
    if not 0 <= a.dropout < 1 or a.lr <= 0:
        p.error("dropout em [0,1) e lr positivo")
    if a.profile_steps < 0:
        p.error("profile-steps deve ser >= 0")
    torch.set_num_threads(a.threads)
    torch.manual_seed(a.seed)
    proc = psutil.Process()
    peak = 0

    def rss():
        nonlocal peak
        peak = max(peak, proc.memory_info().rss)

    t = time.perf_counter()
    tok = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.float32)
    total = model.config.num_hidden_layers
    if not 0 < a.last_layers < total:
        p.error("last-layers deve ser menor que o total de camadas")
    # Prefix must be deterministic even while the suffix is training.
    if getattr(model.config, "attention_dropout", 0) != 0:
        p.error("TR-03 exige attention_dropout=0 no modelo base")
    start = total - a.last_layers
    model = get_peft_model(model, LoraConfig(
        task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16,
        lora_dropout=a.dropout, target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        layers_to_transform=list(range(start, total)),
    ))
    load_s = time.perf_counter() - t
    body = model.get_base_model().model
    layers, norm = body.layers, body.norm
    params = [v for v in model.parameters() if v.requires_grad]
    t = time.perf_counter()
    rows, truncated = encode(a.data, tok, a.max_len, a.samples)
    tokenization_s = time.perf_counter() - t
    if len(rows) < 3:
        p.error("sao necessarias ao menos 3 amostras validas")
    header = tok("<|im_start|>assistant\n", add_special_tokens=False)["input_ids"]
    starts = [answer_start(r, header) for r in rows]
    indices = list(range(len(rows)))
    random.Random(a.seed).shuffle(indices)
    nval = max(1, len(rows) // 5)
    val, train = indices[:nval], indices[nval:]
    initial = [v.detach().clone() for v in params]

    def select(cached):
        body.layers = layers[start:] if cached else layers
        body.norm = norm

    with tempfile.TemporaryDirectory(prefix="orn_tr03_") as tmp:
        paths = []
        build_detail = []
        model.eval()
        body.layers, body.norm = layers[:start], nn.Identity()
        t = time.perf_counter()
        with torch.no_grad():
            for i, ids in enumerate(rows):
                t0 = time.perf_counter()
                h = body(input_ids=torch.tensor([ids]), use_cache=False).last_hidden_state
                t1 = time.perf_counter()
                hc = h.clone()
                t2 = time.perf_counter()
                path = Path(tmp) / f"{i}.pt"
                torch.save(hc, path)
                t3 = time.perf_counter()
                build_detail.append(dict(index=i, tokens=len(ids), prefix_s=t1-t0, clone_s=t2-t1, write_s=t3-t2))
                paths.append(path)
                rss()
        build_s = time.perf_counter() - t
        cache_bytes = sum(path.stat().st_size for path in paths)

        def loss_for(cached, i, detail=None):
            select(cached)
            t0 = time.perf_counter()
            inputs = ({"inputs_embeds": torch.load(paths[i], weights_only=True)}
                      if cached else {"input_ids": torch.tensor([rows[i]])})
            t1 = time.perf_counter()
            loss = compute_loss(model, inputs, rows[i], starts[i])
            t2 = time.perf_counter()
            if detail is not None:
                detail.update(input_s=t1-t0, forward_loss_s=t2-t1)
            return loss

        def validate(cached):
            model.eval()
            with torch.no_grad():
                values = [loss_for(cached, i).item() for i in val]
            return statistics.mean(values)

        profiles = []

        def profile_step(cached, epoch, index):
            from contextlib import contextmanager

            @contextmanager
            def capture():
                handles = []
                stacks = {}

                def pre_hook(name):
                    def hook(module, args):
                        scope = torch.profiler.record_function(name)
                        scope.__enter__()
                        stacks.setdefault(name, []).append(scope)
                    return hook

                def post_hook(name):
                    def hook(module, args, output):
                        stacks[name].pop().__exit__(None, None, None)
                    return hook

                try:
                    for name, module in model.named_modules():
                        selected = (
                            name.endswith(".self_attn")
                            or name.endswith(".mlp")
                            or name.endswith(".lm_head")
                            or name.endswith(".input_layernorm")
                            or name.endswith(".post_attention_layernorm")
                            or name.endswith(".model.norm")
                        )
                        if selected:
                            handles.append(module.register_forward_pre_hook(
                                pre_hook("module::" + name)))
                            handles.append(module.register_forward_hook(
                                post_hook("module::" + name)))

                    with torch.profiler.profile(
                        activities=[torch.profiler.ProfilerActivity.CPU],
                        record_shapes=False,
                        profile_memory=True,
                        with_stack=False
                    ) as prof:
                        yield

                    events = prof.key_averages()
                    top = sorted(
                        events,
                        key=lambda e: e.self_cpu_time_total,
                        reverse=True
                    )[:40]

                    modules = [
                        e for e in events
                        if e.key.startswith("module::")
                    ]

                    def serialize(e):
                        return {
                            "name": e.key,
                            "calls": e.count,
                            "cpu_total_ms": e.cpu_time_total / 1000,
                            "cpu_self_ms": e.self_cpu_time_total / 1000,
                            "memory_self_bytes": e.self_cpu_memory_usage
                        }

                    profiles.append({
                        "mode": "cached" if cached else "baseline",
                        "epoch": epoch,
                        "index": index,
                        "tokens": len(rows[index]),
                        "top_operations": [serialize(e) for e in top],
                        "modules": [serialize(e) for e in modules]
                    })
                finally:
                    for handle in handles:
                        handle.remove()

            return capture()

        def run(cached):
            for v, init in zip(params, initial):
                v.data.copy_(init)
            model.zero_grad(set_to_none=True)
            opt = torch.optim.AdamW(params, lr=a.lr)
            history = []
            begin = time.perf_counter()
            for epoch in range(a.epochs):
                model.train()
                # Same RNG stream for the trainable suffix in both variants.
                torch.manual_seed(a.seed + epoch)
                losses, times, steps = [], [], []
                epoch_start = time.perf_counter()
                from contextlib import nullcontext

                for step_number, i in enumerate(train):
                    instrument = step_number < a.profile_steps
                    scope = (
                        profile_step(cached, epoch + 1, i)
                        if instrument else nullcontext()
                    )
                    t = time.perf_counter()
                    with scope:
                        opt.zero_grad(set_to_none=True)
                        detail = dict(
                            index=i,
                            tokens=len(rows[i]),
                            profiled=instrument
                        )
                        loss = loss_for(cached, i, detail)
                        t1 = time.perf_counter()
                        loss.backward()
                        t2 = time.perf_counter()
                        opt.step()
                        t3 = time.perf_counter()
                    detail.update(backward_s=t2-t1, optimizer_s=t3-t2)
                    steps.append(detail)
                    losses.append(loss.item())
                    times.append(time.perf_counter() - t)
                    rss()
                train_s = time.perf_counter() - epoch_start
                val_start = time.perf_counter()
                val_loss = validate(cached)
                val_s = time.perf_counter() - val_start
                history.append({
                    "epoch": epoch + 1,
                    "train_loss": statistics.mean(losses),
                    "train_s": train_s,
                    "step_s": times,
                    "step_detail": steps,
                    "val_loss": val_loss,
                    "val_s": val_s
                })
            elapsed = time.perf_counter() - begin
            return {"elapsed_s": elapsed, "epochs": history}, [v.detach().clone() for v in params]

        if a.order == "cached":
            cached, cp = run(True)
            baseline, bp = run(False)
        else:
            baseline, bp = run(False)
            cached, cp = run(True)
        diff = sum((x.double()-y.double()).square().sum().item() for x,y in zip(bp,cp))
        norm2 = sum(x.double().square().sum().item() for x in bp)
        report = {"experiment": "TR-03F", "tokenization_s": tokenization_s, "cache_build_detail": build_detail, "config": vars(a), "load_s": load_s,
                  "train_indices": train, "validation_indices": val, "truncated": truncated,
                  "cache_build_s": build_s, "cache_bytes": cache_bytes,
                  "rss_peak_sampled_mib": peak / 2**20,
                  "baseline": baseline, "cached": cached,
                  "speedup_including_cache": baseline["elapsed_s"] / (build_s + cached["elapsed_s"]),
                  "parameter_relative_l2": (diff / max(norm2, 1e-30)) ** 0.5,
                  "note": "Validation included in elapsed; cache build includes validation rows. "
                          "Single paired run, baseline first; thermal conditions uncontrolled."}
    report["timing_summary"] = {}
    for mode in ("baseline", "cached"):
        report["timing_summary"][mode] = {
            key: sum(step[key] for ep in report[mode]["epochs"] for step in ep["step_detail"])
            for key in ("input_s", "forward_loss_s", "backward_s", "optimizer_s")
        }
        report["timing_summary"][mode]["validation_s"] = sum(ep["val_s"] for ep in report[mode]["epochs"])
    report["timing_summary"]["build"] = {
        key: sum(row[key] for row in build_detail) for key in ("prefix_s", "clone_s", "write_s")
    }
    report["profiles"] = profiles
    report["profiling_note"] = (
        "Tempos incluem overhead do profiler nos passos marcados. "
        "Tempos de modulos sao inclusivos e nao devem ser somados "
        "aos tempos das operacoes. Memoria self e variacao de "
        "alocacoes, nao pico RSS. Prefixo e validacao nao sao "
        "perfilados internamente nesta versao."
    )
    Path(a.out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
