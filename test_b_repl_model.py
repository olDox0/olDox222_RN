# -*- coding: utf-8 -*-
"""B: /model + /think no REPL — reload real e isolamento cross-model."""
import re, subprocess, sys
from pathlib import Path

P    = "Explique recursao em C em 3 linhas."
SMOL = "smollm2-135m-q2k"
QWEN = "qwen2.5-coder-q2k"


def _repl(stdin: str, timeout: int = 900):
    r = subprocess.run(
        [sys.executable, "-m", "engine", "session"],
        input=stdin, capture_output=True, text=True, timeout=timeout,
    )
    return r.returncode, r.stdout + "\n" + r.stderr


def _self_test() -> int:
    rc, out = _repl("/exit\n", timeout=180)
    ok = rc == 0 and len(out.strip()) > 20
    print(f"{'✓' if ok else '✗'} REPL por stdin ({len(out.strip())} chars, rc={rc})")
    if not ok:
        print(out)
    return 0 if ok else 1


def main() -> int:
    from engine.training.registry import ModelRegistry
    original = ModelRegistry().active_alias() or QWEN
    print(f"alias original: {original} (restaurado ao final)")

    seq = "\n".join([
        "/model list",
        f"/model {SMOL}",
        f"/think {P} --stream",
        f"/model {QWEN}",
        f"/think {P} --stream",          # MESMO prompt, modelo diferente
        f"/model {original}",
        "/exit",
    ]) + "\n"

    rc, out = _repl(seq)
    Path("test_b_repl.log").write_text(out, encoding="utf-8")
    reuse = re.findall(r"history=(\d+) reuse=(\d+) new=(\d+)", out)
    final = ModelRegistry().active_alias()

    checks = [
        ("rc=0",                        rc == 0),
        ("output não vazio",            len(out.strip()) > 50),
        ("MODEL LIST presente",         "MODEL LIST" in out),
        ("active_alias trocado 2x",     out.count("active_alias =") >= 2),
        ("hot-reload executado",        "Hot-reload" in out),
        ("bridge sem erro de carga",    "Falha ao carregar bridge" not in out),
        ("2 inferências nativas",       len(reuse) >= 2),
        ("sem contaminação cross-model", bool(reuse) and all(h == "0" for h, _, _ in reuse)),
        ("alias restaurado no registro", final == original),
    ]
    print("\n" + "=" * 64)
    for n, ok in checks:
        print(f"  {'✓' if ok else '✗'} {n}")
    print(f"\n  history/reuse/new observados: {reuse}")

    ok_all = all(o for _, o in checks)
    if not ok_all:
        print("\n" + "=" * 64)
        print("OUTPUT INTEGRAL")
        print("=" * 64)
        print(out)
    else:
        print("\n  log salvo: test_b_repl.log")
    print("\n✅ B VALIDADO" if ok_all else "\n❌ falhas")
    return 0 if ok_all else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        raise SystemExit(_self_test())
    raise SystemExit(main())