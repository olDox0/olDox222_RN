# -*- coding: utf-8 -*-
"""Segunda tentativa: pega o que FALHOU numa medida e pede a correção ao modelo.

  python tentativas.py --de medida_antes --name tent_base
  python tentativas.py --de medida_antes --name tent_40 --adapter adaptador_40
  python compara.py tent_base tent_40

Usa o mesmo formato das amostras "fix" do treino. O modelo vê o erro e só o 1º
teste; o resultado é conferido com todos. Roda código NA SUA MÁQUINA.
Interrompeu? Rode o mesmo comando para continuar.
"""
from __future__ import annotations

import argparse
import json
import time
from dataclasses import replace
from pathlib import Path

from ciclo import extract, load_model, local_runner, read_done
from engine.training.error_harvest import (
    FIX_SYSTEM_PROMPT, _format_feedback, _user_content, items_from_jsonl,
)


def run_item(code: str, tests: str) -> tuple[bool, str]:
    ok, out, err = local_runner(code.rstrip() + "\n\n" + tests, [], 10)
    return ok, _format_feedback(out, err)


def fix(tok, model, item, feedback: str, max_tokens: int) -> str:
    import torch
    first = next(l for l in item.tests.splitlines() if l.startswith("assert"))
    messages = [
        {"role": "system", "content": FIX_SYSTEM_PROMPT},
        {"role": "user", "content": _user_content(replace(item, tests=first), feedback)},
    ]
    text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    enc = tok(text, return_tensors="pt", add_special_tokens=False)
    with torch.inference_mode():
        out = model.generate(**enc, max_new_tokens=max_tokens, do_sample=False,
                             pad_token_id=tok.eos_token_id)
    return extract(tok.decode(out[0, enc["input_ids"].shape[1]:], skip_special_tokens=True))


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--de", required=True, help="medida do ciclo.py (ex.: medida_antes)")
    p.add_argument("--name", required=True)
    p.add_argument("--model", default="Qwen/Qwen2.5-Coder-0.5B-Instruct")
    p.add_argument("--adapter")
    p.add_argument("--max-tokens", type=int, default=384)
    p.add_argument("--threads", type=int, default=2)
    a = p.parse_args()
    if a.adapter and not Path(a.adapter, "adapter_config.json").exists():
        p.error(f"adaptador não encontrado em '{a.adapter}'")
    source = Path("data", "processed", a.de, "itens.jsonl")
    if not source.exists():
        p.error(f"não achei {source}")

    failed = []
    for item in items_from_jsonl(source):
        ok, feedback = run_item(item.code, item.tests)
        if not ok:
            failed.append((item, feedback))

    out = Path("data", "processed", a.name, "itens.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    done = read_done(out)
    pending = [(i, f) for i, f in failed if i.source not in done]
    print(f"falhas em {a.de}: {len(failed)} | faltam tentar: {len(pending)}")
    if pending:
        tok, model = load_model(a)
    t0 = time.monotonic()
    cut = out.exists() and out.stat().st_size and not out.read_bytes().endswith(b"\n")
    with out.open("a", encoding="utf-8") as fh:
        if cut:
            fh.write("\n")
        for n, (item, feedback) in enumerate(pending, 1):
            code = fix(tok, model, item, feedback, a.max_tokens) or "pass"
            fh.write(json.dumps({"source": item.source, "code": code,
                                 "tests": item.tests}, ensure_ascii=False) + "\n")
            fh.flush()
            print(f"[{n}/{len(pending)}] {item.source}", flush=True)

    gen_s = time.monotonic() - t0
    wanted = {i.source for i, _ in failed}
    rows = [i for i in items_from_jsonl(out) if i.source in wanted]
    recovered = sum(run_item(i.code, i.tests)[0] for i in rows)
    print(f"\nRESUMO falhas={len(failed)} recuperadas={recovered} geracao={gen_s:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
