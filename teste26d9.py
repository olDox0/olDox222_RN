# -*- coding: utf-8 -*-
"""Smoke do entry point real."""
import subprocess, sys


def _self_test() -> int:
    r = subprocess.run(
        [sys.executable, "-m", "engine", "think", "oi", "--tokens", "4"],
        capture_output=True, text=True, timeout=300,
    )
    out = r.stdout + r.stderr
    ok = r.returncode == 0 and len(out.strip()) > 20
    print(f"{'✓' if ok else '✗'} -m engine responde ({len(out.strip())} chars, rc={r.returncode})")
    if not ok:
        print(out)          # integral, sem corte
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(_self_test())