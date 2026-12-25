"""Treino LoRA rápido em CPU para o ORN, com telemetria.

LoRA só nas últimas N camadas, camadas congeladas em cache no disco (retoma se
interrompido), loss só na resposta, float32, dropout 0 e processo preso nos
núcleos escolhidos.

Uso:
  python treino_rapido.py --data data/processed/orn_bench/train.jsonl
  python treino_rapido.py --data ... --samples 0 --epochs 3     (dataset todo)

Requer: torch, transformers, peft, psutil.
"""
import argparse
import hashlib
import json
import random
import time
from pathlib import Path

import psutil
import torch
from peft import LoraConfig, TaskType, get_peft_model
from torch import nn
from transformers import AutoModelForCausalLM, AutoTokenizer


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    p.add_argument("--model", default="HuggingFaceTB/SmolLM2-135M-Instruct")
    p.add_argument("--samples", type=int, default=40, help="0 = todas")
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--last-layers", type=int, default=8)
    p.add_argument("--max-len", type=int, default=768)
    p.add_argument("--lr", type=float, default=5e-5)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--cpus", default="0,2", help="vazio = não prender")
    p.add_argument("--cache", default="cache_ativacoes")
    p.add_argument("--out", default="adaptador_rapido")
    p.add_argument("--every", type=int, default=50, help="registrar a cada N passos")
    p.add_argument("--flush-denormal", action="store_true",
                   help="trata números denormais como zero (teste de diagnóstico)")
    return p.parse_args()


def pin(proc, cpus):
    if not cpus:
        return "livre"
    wanted = [int(c) for c in cpus.split(",")]
    try:
        proc.cpu_affinity(wanted)
    except (AttributeError, ValueError, OSError) as err:
        print(f"[aviso] não foi possível prender em {wanted}: {err}")
        return "livre"
    return cpus


def load_samples(path, tokenizer, max_len, limit):
    """ChatML terminando na resposta. Devolve (ids, início da resposta)."""
    header = tokenizer("<|im_start|>assistant\n", add_special_tokens=False)["input_ids"]
    n, samples, skipped = len(header), [], 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            text = "".join(
                f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n"
                for m in json.loads(line)["messages"]
            )
            ids = tokenizer(text, add_special_tokens=False)["input_ids"][:max_len]
            start = next(
                (i + n for i in range(len(ids) - n - 1, -1, -1) if ids[i:i + n] == header),
                None,
            )
            if start is None:  # a resposta ficou fora do limite
                skipped += 1
                continue
            samples.append((ids, start))
            if limit and len(samples) >= limit:
                break
    if not samples:
        raise SystemExit(f"nenhuma amostra utilizável em {path}")
    return samples, skipped


def answer_loss(model, inputs, ids, start):
    """O lm_head só roda nas posições que preveem a resposta."""
    keep = len(ids) - start + 1
    logits = model(**inputs, logits_to_keep=keep, use_cache=False).logits
    if logits.shape[1] != keep:
        raise SystemExit("o modelo ignorou logits_to_keep")
    return nn.functional.cross_entropy(logits[0, :-1], torch.tensor(ids[start:]))


def probe(x, y):
    """Trabalho fixo, igual do começo ao fim: se ficar lento, é a máquina."""
    times = []
    for _ in range(5):
        t = time.perf_counter()
        torch.mm(x, y)
        times.append(time.perf_counter() - t)
    return 1000 * sorted(times)[2]


def main():
    a = parse_args()
    began = time.perf_counter()
    random.seed(42)
    torch.manual_seed(42)
    proc = psutil.Process()
    cpus = pin(proc, a.cpus)  # antes de criar as threads do torch
    if a.flush_denormal and not torch.set_flush_denormal(True):
        print("[aviso] flush denormal não suportado nesta CPU")
    torch.set_num_threads(a.threads)
    io_start = proc.io_counters() if hasattr(proc, "io_counters") else None

    t = time.perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.float32)
    total = model.config.num_hidden_layers
    if not 0 < a.last_layers < total:
        raise SystemExit(f"--last-layers deve ficar entre 1 e {total - 1}")
    first = total - a.last_layers
    model = get_peft_model(model, LoraConfig(
        task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=0.0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        layers_to_transform=list(range(first, total)),
    ))
    load_s = time.perf_counter() - t
    body = model.get_base_model().model
    layers, norm = body.layers, body.norm

    samples, skipped = load_samples(a.data, tokenizer, a.max_len, a.samples)

    # referência com o modelo inteiro, para conferir o cache
    model.eval()
    ids0, start0 = samples[0]
    with torch.no_grad():
        reference = answer_loss(model, {"input_ids": torch.tensor([ids0])}, ids0, start0).item()

    # 1) cache das camadas congeladas; cada arquivo é gravado por inteiro
    cache_dir = Path(a.cache)
    cache_dir.mkdir(parents=True, exist_ok=True)
    body.layers, body.norm = layers[:first], nn.Identity()
    files, reused = [], 0
    t = time.perf_counter()
    for n, (ids, _) in enumerate(samples, 1):
        key = hashlib.sha256(f"{a.model}|{first}|{ids}".encode()).hexdigest()[:24]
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
        if n % 25 == 0:
            print(f"cache {n}/{len(samples)}", flush=True)
    cache_s = time.perf_counter() - t

    body.layers, body.norm = layers[first:], norm
    with torch.no_grad():
        split = answer_loss(model, {"inputs_embeds": torch.load(files[0])}, ids0, start0).item()
    if abs(split - reference) > 1e-3:
        raise SystemExit(f"cache incorreto: inteiro={reference} cache={split}")

    # 2) treino
    model.train()
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr)
    order = list(range(len(samples)))
    stage = dict.fromkeys(("leitura_cache", "forward", "backward", "otimizador"), 0.0)
    epochs, peak = [], proc.memory_info().rss
    gen = torch.Generator().manual_seed(0)  # não altera o sorteio do treino
    x, y = torch.randn(320, 576, generator=gen), torch.randn(576, 1536, generator=gen)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    progress = Path(a.out, "progresso.csv")
    progress.write_text("hora;epoca;passo;seg_por_passo;sonda_ms\n", encoding="utf-8")
    for epoch in range(1, a.epochs + 1):
        random.shuffle(order)
        t, losses = time.perf_counter(), []
        block, block_steps = time.perf_counter(), 0
        for step, i in enumerate(order, 1):
            ids, start = samples[i]
            t0 = time.perf_counter()
            hidden = torch.load(files[i])
            t1 = time.perf_counter()
            loss = answer_loss(model, {"inputs_embeds": hidden}, ids, start)
            t2 = time.perf_counter()
            loss.backward()
            t3 = time.perf_counter()
            opt.step()
            opt.zero_grad()
            t4 = time.perf_counter()
            for name, secs in zip(stage, (t1 - t0, t2 - t1, t3 - t2, t4 - t3)):
                stage[name] += secs
            losses.append(loss.item())
            peak = max(peak, proc.memory_info().rss)
            block_steps += 1
            if block_steps == a.every or step == len(order):
                per_step = (time.perf_counter() - block) / block_steps
                line = (f"{time.strftime('%H:%M:%S')};{epoch};{step};"
                        f"{per_step:.3f};{probe(x, y):.2f}")
                print(line, flush=True)
                with progress.open("a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
                block, block_steps = time.perf_counter(), 0
        secs = time.perf_counter() - t
        epochs.append({
            "epoca": epoch, "segundos": round(secs, 1),
            "seg_por_passo": round(secs / len(order), 3),
            "loss_resposta": round(sum(losses) / len(losses), 4),
        })
        print(epochs[-1], flush=True)
        # pitstop: o adaptador é salvo a cada época
        # salvar com o modelo inteiro: fatiado, as camadas seriam numeradas de 0
        body.layers = layers
        model.save_pretrained(a.out)
        tokenizer.save_pretrained(a.out)
        body.layers = layers[first:]

    mem = proc.memory_info()
    peak = max(peak, getattr(mem, "peak_wset", 0))  # pico real no Windows
    spent = sum(stage.values())
    report = {
        "amostras": len(samples), "amostras_sem_resposta": skipped,
        "epocas_pedidas": a.epochs, "camadas_treinadas": a.last_layers,
        "threads": a.threads, "nucleos": cpus, "flush_denormal": a.flush_denormal,
        "carga_modelo_s": round(load_s, 1),
        "cache_s": round(cache_s, 1), "cache_reaproveitado": reused,
        "cache_mb": round(sum(f.stat().st_size for f in set(files)) / 2**20, 1),
        "etapas_pct": {k: round(100 * v / spent, 1) for k, v in stage.items()},
        "ram_pico_mb": round(peak / 2**20),
        "epocas": epochs,
        "tempo_total_s": round(time.perf_counter() - began, 1),
    }
    if io_start:
        io = proc.io_counters()
        report["disco_lido_mb"] = round((io.read_bytes - io_start.read_bytes) / 2**20, 1)
        report["disco_escrito_mb"] = round((io.write_bytes - io_start.write_bytes) / 2**20, 1)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    Path(a.out, "telemetria.json").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()