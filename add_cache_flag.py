# -*- coding: utf-8 -*-
"""A: orn think --cache-file (M5 na UX). Python-only, sem rebuild de DLL."""
import re, shutil, subprocess, time
from pathlib import Path

CLI = Path("engine/cli.py")
src = CLI.read_text(encoding="utf-8")

if "--cache-file" in src:
    print("[i] --cache-file já presente — nada a fazer")
    raise SystemExit(0)

# ── 1. assinatura de think ──────────────────────────────────────────
i = src.find("def think(")
assert i > 0, "def think( não encontrado"
j = src.find(") -> None:", i)
assert j > i, "fim da assinatura não encontrado"
sig = src[i:j]
has_stream = re.search(r"\bstream\b", sig) is not None
has_model  = re.search(r"\bmodel\b",  sig) is not None
print(f"assinatura: stream={has_stream} model={has_model}")

DEC = ('@click.option("--cache-file", type=click.Path(), default=None,\n'
       '              help="KV cache persistente (M5). Ativa fast-path nativo; '
       'use com --file para reuso de prefixo.")\n')

src = src[:i] + DEC + src[i:j] + ", cache_file: str | None = None" + src[j:]

# ── 2. fast-path no topo do corpo (precede o fast-path de --stream) ──
m = re.search(r'"""Pergunta livre ao Qwen[^"]*"""', src)
assert m, "docstring de think não encontrada"
call = (
    "\n\n    # M5: fast-path com KV cache persistente (bypassa Executive)\n"
    "    if cache_file:\n"
    "        _run_think_cache(\n"
    '            " ".join(prompt).strip(), cache_file, context_file, tokens,\n'
    f"            {'stream' if has_stream else 'False'}, "
    f"{'model' if has_model else 'None'},\n"
    "        )\n"
    "        return\n"
)
src = src[:m.end()] + call + src[m.end():]

# ── 3. helpers em nível de módulo ───────────────────────────────────
HELPERS = '''
def _cache_model_path(model_alias):
    """Resolve GGUF: alias/path explícito > ORN_MODEL_ALIAS > ativo > default."""
    from engine.training.registry import ModelRegistry
    reg = ModelRegistry()
    if model_alias:
        entry = reg.get(model_alias)
        if entry is not None:
            return entry.path
        p = Path(model_alias)
        if p.exists():
            return p
        raise click.ClickException(f"modelo não encontrado: {model_alias}")
    env = (os.environ.get("ORN_MODEL_ALIAS") or "").strip()
    if env:
        p = Path(env)
        if p.exists():
            return p
        entry = reg.get(env)
        if entry is not None:
            return entry.path
    active = reg.active_alias()
    if active:
        entry = reg.get(active)
        if entry is not None and entry.path.exists():
            return entry.path
    return Path("models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf")


def _cache_prompt(question, context_file):
    """Prefixo estável (contexto) + tarefa variável = reuso de KV real."""
    if not context_file:
        return question
    try:
        ctx = Path(context_file).read_text(encoding="utf-8", errors="replace")[:3000]
    except OSError:
        return question
    return f"[CTX-BEGIN]\\nscope: {context_file}\\n{ctx}\\n[CTX-END]\\n\\n[TASK]\\n{question}"


def _run_think_cache(question, cache_file, context_file, tokens, stream, model_alias):
    """M5: carrega KV -> infere -> salva KV. Reuso vem do prefixo comum."""
    import time
    from engine.core.llm_bridge_native import NativeLLMBridge
    from engine.core.executive import _adaptive_max_tokens

    model_path = _cache_model_path(model_alias)
    if not model_path.exists():
        raise click.ClickException(f"arquivo ausente: {model_path}")

    max_tokens = tokens or _adaptive_max_tokens(question)
    kv = Path(cache_file)
    if str(kv.parent) not in ("", "."):
        kv.parent.mkdir(parents=True, exist_ok=True)
    prompt = _cache_prompt(question, context_file)

    Display.banner()
    Display.thinking(question)
    Display.separator()

    t0 = time.perf_counter()
    bridge = NativeLLMBridge(str(model_path))
    t_load = time.perf_counter() - t0

    had = kv.exists()
    tk = time.perf_counter()
    rc = bridge.load_cache(str(kv)) if had else -8
    t_kv = (time.perf_counter() - tk) * 1000
    if had and rc == 0:
        Display.success(f"[KV] carregado {kv.stat().st_size/1024:.0f} KB em {t_kv:.0f}ms")
    elif had:
        Display.warn(f"[KV] inválido (rc={rc}) — seguindo com cache frio")
    else:
        Display.info("[KV] sem cache anterior — primeiro uso")

    st = {"n": 0, "first": None, "chars": 0}
    t_inf = time.perf_counter()
    if stream:
        def on_piece(piece):
            if st["first"] is None:
                st["first"] = time.perf_counter()
                print(f"\\n[TTFT: {st['first']-t_inf:.3f}s] ", end="", flush=True)
            print(piece, end="", flush=True)
            st["n"] += 1
            return 0
        try:
            bridge.generate_stream(prompt, max_tokens=max_tokens, callback=on_piece)
        except KeyboardInterrupt:
            print()
            Display.warn("interrompido")
        print()
    else:
        try:
            out = bridge.generate(prompt, max_tokens=max_tokens)
            st["chars"] = len(out)
            print(out)
        except KeyboardInterrupt:
            Display.warn("interrompido")
    t_inf = time.perf_counter() - t_inf

    Display.separator()
    try:
        bridge.save_cache(str(kv))
        Display.success(f"[KV] salvo: {kv} ({kv.stat().st_size/1024:.0f} KB)")
    except Exception as exc:
        Display.warn(f"[KV] save falhou: {exc}")

    parts = [f"model_load {t_load:.3f}s", f"infer {t_inf:.3f}s"]
    if st["first"] is not None:
        ttft = st["first"] - (time.perf_counter() - t_inf)
        parts += [f"TTFT {ttft:.3f}s", f"{st['n']} tokens"]
        if t_inf > 0:
            parts.append(f"{st['n']/t_inf:.1f} tok/s")
    elif st["chars"]:
        parts.append(f"{st['chars']} chars")
    Display.info(" | ".join(parts))


'''
anchor = "def _should_auto_search("
assert src.count(anchor) == 1, f"âncora de helpers: {src.count(anchor)} (esperado 1)"
k = src.find(anchor)
src = src[:k] + HELPERS.lstrip("\n") + src[k:]

bak = Path("engine") / f"_cacheflag_{time.strftime('%Y%m%d_%H%M%S')}"
bak.mkdir(exist_ok=True)
shutil.copy2(CLI, bak / CLI.name)
CLI.write_text(src, encoding="utf-8")
print(f"✓ patch aplicado | backup: {bak}")

r = subprocess.run(["python", "-m", "py_compile", "engine/cli.py"])
raise SystemExit(r.returncode)