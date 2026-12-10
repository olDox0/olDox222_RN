# -*- coding: utf-8 -*-
"""Opção A: valida ChatML no NativeLLMBridge."""
import subprocess, sys
from engine.core.llm_bridge_native import NativeLLMBridge

QWEN = "models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf"


def _self_test() -> int:
    r = subprocess.run([sys.executable, "-m", "engine", "think", "oi", "--tokens", "4"],
                       capture_output=True, text=True, timeout=300)
    ok = r.returncode == 0 and len((r.stdout + r.stderr).strip()) > 20
    print(f"{'✓' if ok else '✗'} entry -m engine")
    if not ok:
        print(r.stdout + r.stderr)
    return 0 if ok else 1


def main() -> int:
    b = NativeLLMBridge(QWEN)

    print("\n[1] generate() — prompt curto que antes degenerava")
    out = b.generate("conte até 3", max_tokens=48)
    print(f"  {out!r}")

    print("\n[2] generate_stream() — mesmo prompt")
    pieces = []
    def cb(p):
        pieces.append(p)
        return 0
    b.generate_stream("conte até 3", max_tokens=48, callback=cb)
    streamed = "".join(pieces)
    print(f"  {streamed!r}")

    checks = [
        ("sem vazamento de <|im_end|>", "<|im_end|>" not in out and "<|im_end|>" not in streamed),
        ("sem vazamento de <|im_start|>", "<|im_start|>" not in out and "<|im_start|>" not in streamed),
        ("output não vazio (sync)", len(out.strip()) > 0),
        ("output não vazio (stream)", len(streamed.strip()) > 0),
        ("resposta plausível (contém dígito)", any(c.isdigit() for c in out + streamed)),
    ]
    print("\n" + "=" * 60)
    for n, ok in checks:
        print(f"  {'✓' if ok else '✗'} {n}")

    ok_all = all(o for _, o in checks)
    if not ok_all:
        print("\nOUTPUT INTEGRAL sync:\n" + out)
        print("\nOUTPUT INTEGRAL stream:\n" + streamed)
    print("\n✅ ChatML VALIDADO" if ok_all else "\n❌ falhas")
    return 0 if ok_all else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        raise SystemExit(_self_test())
    raise SystemExit(main())