# -*- coding: utf-8 -*-
"""Ciclo prático: tarefa MBPP -> modelo gera -> sandbox testa -> ErrorHarvest vira dataset.

  python ciclo.py --mbpp mbpp.json --sandbox local --n 20
  python ciclo.py --mbpp mbpp.json --sandbox server --server --n 30 --name srv

Interrompeu? Rode o mesmo comando: as tarefas já geradas são aproveitadas.
--server gera pelo orn server ligado (modelo GGUF, sem --adapter); os números
não são comparáveis com os de uma rodada sem --server.

--sandbox local roda o código gerado pelo modelo NA SUA MÁQUINA (processo à parte,
pasta temporária). NÃO é isolamento. --sandbox qemu usa o Alpine do ORN.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from engine.training.error_harvest import (
    REPLAY_SYSTEM_PROMPT, HarvestConfig, harvest, items_from_jsonl,
)

_RE_BLOCK = re.compile(r"```(?:python|py)?[ \t]*\r?\n(.*?)(?:```|\Z)", re.DOTALL)


def local_runner(code: str, args: list[str], timeout: int) -> tuple[bool, str, str]:
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH") if k in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "main.py").write_text(code, encoding="utf-8")
        try:
            r = subprocess.run(
                [sys.executable, "-I", "main.py", *args], cwd=tmp, env=env,
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=timeout, stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired:
            return False, "", "timed out"
    return r.returncode == 0, r.stdout, r.stderr


def server_runner(code: str, args: list[str], timeout: int) -> tuple[bool, str, str]:
    """Sandbox QEMU através do orn server (que é o dono da VM)."""
    from engine.tools.server_client import sandbox_run
    r = sandbox_run(code, args=args, timeout=timeout)
    if r.get("error"):
        # erro de infraestrutura não é erro do modelo: parar em vez de treinar nele
        raise SystemExit(f"sandbox do server falhou: {r['error']}")
    return bool(r.get("success")), r.get("stdout") or "", r.get("stderr") or ""


def extract(reply: str) -> str:
    blocks = _RE_BLOCK.findall(reply)
    return (blocks[0] if blocks else reply).strip()


def generate_server(task: str, max_tokens: int) -> str:
    from engine.tools.server_client import query
    r = query(task, max_tokens=max_tokens, system_hint=REPLAY_SYSTEM_PROMPT)
    if not r or r.get("error"):
        raise SystemExit(f"orn server sem resposta: {(r or {}).get('error', 'está ligado?')}")
    return extract(r.get("output", ""))


def load_model(a):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    torch.set_num_threads(a.threads)
    tok = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.float32)
    if a.adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, a.adapter).merge_and_unload()
    return tok, model.eval()


def generate(tok, model, task: str, max_tokens: int) -> str:
    import torch
    messages = [
        {"role": "system", "content": REPLAY_SYSTEM_PROMPT},
        {"role": "user", "content": task},
    ]
    text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    enc = tok(text, return_tensors="pt", add_special_tokens=False)
    with torch.inference_mode():
        out = model.generate(**enc, max_new_tokens=max_tokens, do_sample=False,
                             pad_token_id=tok.eos_token_id)
    reply = tok.decode(out[0, enc["input_ids"].shape[1]:], skip_special_tokens=True)
    return extract(reply)


def read_done(path: Path) -> set[str]:
    """Tarefas já geradas; ignora linha cortada por uma interrupção."""
    done = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                done.add(json.loads(line)["source"])
            except (json.JSONDecodeError, KeyError, TypeError):
                pass
    return done


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--mbpp", required=True)
    p.add_argument("--sandbox", required=True, choices=["local", "qemu", "server"])
    p.add_argument("--n", type=int, default=20)
    p.add_argument("--start", type=int, default=0, help="pula N tarefas (separar treino/medição)")
    p.add_argument("--model", default="Qwen/Qwen2.5-Coder-0.5B-Instruct")
    p.add_argument("--adapter")
    p.add_argument("--server", action="store_true", help="gerar pelo orn server")
    p.add_argument("--max-tokens", type=int, default=384)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--name", default="mbpp_erros")
    a = p.parse_args()
    if a.server and a.adapter:
        p.error("--adapter não vale com --server (o server usa o GGUF dele)")
    if a.adapter and not Path(a.adapter, "adapter_config.json").exists():
        p.error(f"adaptador não encontrado em '{a.adapter}': treine antes")

    tasks = json.loads(Path(a.mbpp).read_text(encoding="utf-8"))
    random.Random(42).shuffle(tasks)
    tasks = tasks[a.start:a.start + a.n]
    out_dir = Path("data") / "processed" / a.name
    out_dir.mkdir(parents=True, exist_ok=True)
    itens = out_dir / "itens.jsonl"

    # não misturar gerações de modelos diferentes no mesmo --name
    meta = {"server": a.server, "model": None if a.server else a.model,
            "adapter": a.adapter, "max_tokens": a.max_tokens}
    meta_path = out_dir / "ciclo_meta.json"
    done = read_done(itens)
    if done:
        old = (json.loads(meta_path.read_text(encoding="utf-8"))
               if meta_path.exists() else None)
        if (old is None and a.server) or (old is not None and old != meta):
            p.error(f"'{a.name}' já tem gerações de outra configuração; use outro --name")
    meta_path.write_text(json.dumps(meta), encoding="utf-8")

    pending = [t for t in tasks if f"mbpp/{t['task_id']}" not in done]
    if len(pending) < len(tasks):
        print(f"retomando: {len(tasks) - len(pending)} já geradas, faltam {len(pending)}")
    tok = model = None
    if pending and not a.server:
        tok, model = load_model(a)

    t0 = time.monotonic()
    cut = itens.exists() and itens.stat().st_size and not itens.read_bytes().endswith(b"\n")
    with itens.open("a", encoding="utf-8") as fh:
        if cut:
            fh.write("\n")
        for i, t in enumerate(pending, 1):
            tests = "\n".join(t["test_imports"] + t["test_list"])
            # mesmo formato das amostras de treino, mostrando só o 1º teste
            prompt = (f"Tarefa: {t['prompt']}\n\nTestes que o código deve passar:\n"
                      f"```python\n{t['test_list'][0]}\n```")
            code = (generate_server(prompt, a.max_tokens) if a.server
                    else generate(tok, model, prompt, a.max_tokens))
            row = {"task": t["prompt"], "code": code or "pass", "tests": tests,
                   "ground_truth": t["code"], "source": f"mbpp/{t['task_id']}"}
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            print(f"[{i}/{len(pending)}] mbpp/{t['task_id']} gerado", flush=True)
    gen_s = time.monotonic() - t0

    runner = {"local": local_runner, "server": server_runner, "qemu": None}[a.sandbox]
    cfg = HarvestConfig(name=a.name, timeout_s=10)
    t0 = time.monotonic()
    wanted = {f"mbpp/{t['task_id']}" for t in tasks}
    items = [it for it in items_from_jsonl(itens) if it.source in wanted]
    r = harvest(items, cfg, runner=runner)
    s = r.stats
    print(f"\nRESUMO n={s['items']} passou={s['passed']} falhou={s['failed']} "
          f"correcoes={s['fixed_verified']} erros={s['by_error_type']} "
          f"geracao={gen_s:.0f}s sandbox={time.monotonic() - t0:.0f}s")
    print(f"dataset: {r.output_dir}" if r.success else f"sem dataset: {r.errors}")
    return 0 if r.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
