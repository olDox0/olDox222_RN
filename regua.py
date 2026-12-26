"""Régua: quantos bugs do QuixBugs o modelo corrige?

Uso:
  git clone https://github.com/jkoppel/QuixBugs
  python regua.py --check
  python regua.py --gguf models/sicdox/SEU_MODELO.gguf --out regua_base.jsonl
  python regua.py --backend hf --adapter adaptador_qwen --out regua_adapt.jsonl

Interrompido? Rode o mesmo comando: as tarefas já gravadas são puladas.
Os 40 programas são só para medir: não os use como dados de treino.
Requer: pytest, psutil e llama-cpp-python (gguf) ou torch+transformers+peft (hf).
"""
import argparse
import json
import time
from pathlib import Path

import psutil

from sandbox import evaluate, extract_code, programs, similarity

SYSTEM = ("You fix bugs in Python code. Reply with only the corrected code "
          "in one ```python block.")
USER = ("The function below has a bug. Fix it, keeping the same names and "
        "signature.\n\n```python\n{code}\n```")


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--quix", default="QuixBugs")
    p.add_argument("--check", action="store_true", help="valida a sandbox, sem modelo")
    p.add_argument("--backend", choices=["gguf", "hf"], default="gguf")
    p.add_argument("--gguf")
    p.add_argument("--model", default="Qwen/Qwen2.5-Coder-0.5B-Instruct")
    p.add_argument("--adapter")
    p.add_argument("--attempts", type=int, default=1, help="1ª sem sorteio, demais com")
    p.add_argument("--temp", type=float, default=0.7)
    p.add_argument("--max-tokens", type=int, default=768)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--cpus", default="0,2", help="vazio = não prender")
    p.add_argument("--timeout", type=int, default=20)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--out", default="regua.jsonl")
    return p.parse_args()


def check(quix, names, timeout):
    """A referência deve passar e o programa com bug deve falhar."""
    bad = []
    for name in names:
        fixed = (quix / "correct_python_programs" / f"{name}.py").read_text(encoding="utf-8")
        buggy = (quix / "python_programs" / f"{name}.py").read_text(encoding="utf-8")
        ok = evaluate(quix, name, fixed, timeout)[0]
        ko = evaluate(quix, name, buggy, timeout)[0]
        good = ok == "passou" and ko != "passou"
        print(f"{'OK ' if good else 'XX '} {name:<28} referencia={ok:<8} com_bug={ko}", flush=True)
        if not good:
            bad.append(name)
    print(f"\n{len(names) - len(bad)}/{len(names)} tarefas confiáveis; problema em: {bad}")


def load_gguf(a):
    from llama_cpp import Llama

    if not a.gguf:
        raise SystemExit("informe --gguf CAMINHO (ou use --backend hf)")
    llm = Llama(model_path=a.gguf, n_ctx=4096, n_threads=a.threads,
                n_threads_batch=a.threads, verbose=False)

    def generate(messages, temp):
        out = llm.create_chat_completion(
            messages=messages, temperature=temp, max_tokens=a.max_tokens)
        return out["choices"][0]["message"]["content"]

    return generate, a.gguf


def load_hf(a):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.set_num_threads(a.threads)
    tokenizer = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.float32)
    if a.adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, a.adapter).merge_and_unload()
    model.eval()
    end = tokenizer.convert_tokens_to_ids("<|im_end|>")

    def generate(messages, temp):
        text = tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(text, return_tensors="pt", add_special_tokens=False)
        extra = {"do_sample": True, "temperature": temp} if temp > 0 else {"do_sample": False}
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=a.max_tokens, eos_token_id=end,
                                 pad_token_id=end, **extra)
        return tokenizer.decode(out[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True)

    return generate, f"{a.model}+{a.adapter}" if a.adapter else a.model


def main():
    a = parse_args()
    quix = Path(a.quix)
    if not (quix / "python_testcases").is_dir():
        raise SystemExit("QuixBugs não encontrado: git clone https://github.com/jkoppel/QuixBugs")
    names = programs(quix)
    if a.limit:
        names = names[:a.limit]
    if a.check:
        return check(quix, names, a.timeout)

    out = Path(a.out)
    done = {}
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            done[row["tarefa"]] = row

    if a.cpus:
        try:
            psutil.Process().cpu_affinity([int(c) for c in a.cpus.split(",")])
        except (AttributeError, ValueError, OSError) as err:
            print(f"[aviso] não foi possível prender os núcleos: {err}")
    generate, label = (load_gguf if a.backend == "gguf" else load_hf)(a)
    if any(r["modelo"] != label for r in done.values()):
        raise SystemExit(f"{out} é de outro modelo; use outro --out")

    for n, name in enumerate(names, 1):
        if name in done:
            continue
        buggy = (quix / "python_programs" / f"{name}.py").read_text(encoding="utf-8")
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": USER.format(code=buggy.strip())}]
        attempts = []
        for k in range(a.attempts):
            t = time.perf_counter()
            reply = generate(messages, 0.0 if k == 0 else a.temp)
            gen_s = time.perf_counter() - t
            code = extract_code(reply)
            status, detail = evaluate(quix, name, code, a.timeout)
            attempts.append({"status": status, "detalhe": detail, "codigo": code,
                             "similaridade": similarity(buggy, code), "geracao_s": round(gen_s, 1)})
            print(f"[{n}/{len(names)}] {name:<28} {k + 1}: {status:<14} {gen_s:5.1f}s", flush=True)
        done[name] = {"tarefa": name, "modelo": label, "prompt": messages, "tentativas": attempts}
        with out.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(done[name], ensure_ascii=False) + "\n")

    rows = [done[n] for n in names]
    first = sum(r["tentativas"][0]["status"] == "passou" for r in rows)
    any_ok = sum(any(t["status"] == "passou" for t in r["tentativas"]) for r in rows)
    status = {}
    for r in rows:
        key = r["tentativas"][0]["status"]
        status[key] = status.get(key, 0) + 1
    print(f"\nRESUMO modelo={label}")
    print(f"  resolvidas na 1a tentativa: {first}/{len(rows)}")
    print(f"  resolvidas em {a.attempts} tentativa(s): {any_ok}/{len(rows)}")
    print(f"  status da 1a tentativa: {status}")


if __name__ == "__main__":
    main()