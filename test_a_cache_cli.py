# -*- coding: utf-8 -*-
"""A: orn think --cache-file. Entry real = -m engine. Falha = output integral."""
import re, subprocess, sys
from pathlib import Path

CTX = Path("test_a_ctx.py")
KV  = Path("test_a.kv")


def _ctx_flag() -> str:
    """Nome real da flag de context_file, lido do click (zero chute)."""
    from engine.cli import think
    p = next(p for p in think.params if p.name == "context_file")
    return sorted(p.opts, key=len, reverse=True)[0]


def _self_test() -> int:
    r = subprocess.run(
        [sys.executable, "-m", "engine", "think", "oi", "--tokens", "4"],
        capture_output=True, text=True, timeout=300,
    )
    out = r.stdout + r.stderr
    ok = r.returncode == 0 and len(out.strip()) > 20
    print(f"{'✓' if ok else '✗'} entry -m engine ({len(out.strip())} chars, rc={r.returncode})")
    if not ok:
        print(out)
    return 0 if ok else 1


def _run_cli(q, flag):
    r = subprocess.run(
        [sys.executable, "-m", "engine", "think", q,
         flag, str(CTX), "--cache-file", str(KV), "--tokens", "16"],
        capture_output=True, text=True, timeout=600,
    )
    out = r.stdout + "\n" + r.stderr
    m = re.search(r"infer ([\d.]+)s", out)
    return {
        "rc": r.returncode,
        "chars": len(out.strip()),
        "kv_cold": "sem cache anterior" in out,
        "kv_load": "[KV] carregado" in out,
        "kv_save": "[KV] salvo" in out,
        "infer_s": float(m.group(1)) if m else None,
        "kv_kb": round(KV.stat().st_size / 1024) if KV.exists() else 0,
        "out": out,
    }


def main() -> int:
    flag = _ctx_flag()
    print(f"flag de contexto detectada: {flag}")
    CTX.write_text(
        '"""Modulo de exemplo para teste de cache."""\n' + "".join(
            f"def fn_{i}(a: int, b: int) -> int:\n"
            f'    """Soma {i} com deslocamento."""\n'
            f"    return a + b + {i}\n\n" for i in range(40)),
        encoding="utf-8")
    KV.unlink(missing_ok=True)

    print("\n[1] cache FRIO")
    a = _run_cli("o que faz a funcao fn_0?", flag)
    print({k: v for k, v in a.items() if k != "out"})
    print("\n[2] cache QUENTE — mesmo contexto, pergunta diferente")
    b = _run_cli("o que faz a funcao fn_7?", flag)
    print({k: v for k, v in b.items() if k != "out"})

    checks = [
        ("run1 rc=0",                 a["rc"] == 0),
        ("run2 rc=0",                 b["rc"] == 0),
        ("run1 output não vazio",     a["chars"] > 20),
        ("run2 output não vazio",     b["chars"] > 20),
        ("run1 detectou cache frio",  a["kv_cold"]),
        ("run2 carregou KV",          b["kv_load"]),
        ("KV salvo em disco >1KB",    b["kv_kb"] > 1),
        ("métrica infer presente",    None not in (a["infer_s"], b["infer_s"])),
    ]
    print("\n" + "=" * 64)
    for n, ok in checks:
        print(f"  {'✓' if ok else '✗'} {n}")
    if a["infer_s"] and b["infer_s"]:
        d = 100 * (1 - b["infer_s"] / a["infer_s"])
        print(f"\n  infer: {a['infer_s']:.3f}s → {b['infer_s']:.3f}s ({d:+.0f}%)")

    ok_all = all(o for _, o in checks)
    if not ok_all:
        for tag, res in (("run1", a), ("run2", b)):
            print("\n" + "=" * 64)
            print(f"OUTPUT INTEGRAL {tag}")
            print("=" * 64)
            print(res["out"])
    print("\n✅ A VALIDADO" if ok_all else "\n❌ falhas")
    return 0 if ok_all else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        raise SystemExit(_self_test())
    raise SystemExit(main())