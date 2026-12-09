# -*- coding: utf-8 -*-
"""M6 — Hot-reload via NativeLLMBridge (resolve DLL dirs corretamente)."""
import time
from pathlib import Path
from engine.core.llm_bridge_native import NativeLLMBridge

M1 = Path("models/smolm_sys/smollm2-135m-instruct-q2_k.gguf")
M2 = Path("models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf")

for p in (M1, M2):
    if not p.exists():
        raise SystemExit(f"❌ modelo ausente: {p}")

print("=" * 70); print("M6 — Model Hot-Reload"); print("=" * 70)

print("\n[1/5] init modelo 1 (SmolLM2)")
t = time.perf_counter()
b = NativeLLMBridge(str(M1))
print(f"  ✓ {time.perf_counter()-t:.3f}s")

print("\n[2/5] inferência modelo 1")
t = time.perf_counter()
out1 = b.generate("Explique recursao em C em 3 linhas.", max_tokens=48)
print(f"  ✓ {time.perf_counter()-t:.3f}s | {len(out1)} chars")
print(f"  {out1[:120]!r}")

print("\n[3/5] hot-reload → modelo 2 (Qwen2.5-Coder)")
t = time.perf_counter()
rc = b.reload_model(str(M2))
dt = time.perf_counter() - t
if rc != 0:
    raise SystemExit(f"❌ reload rc={rc}")
print(f"  ✓ {dt:.3f}s | model_path={Path(b.model_path).name}")

print("\n[4/5] inferência modelo 2")
t = time.perf_counter()
out2 = b.generate("def fibonacci(n):", max_tokens=48)
print(f"  ✓ {time.perf_counter()-t:.3f}s | {len(out2)} chars")
print(f"  {out2[:120]!r}")

print("\n[5/5] hot-reload → volta modelo 1")
rc = b.reload_model(str(M1))
if rc != 0:
    raise SystemExit(f"❌ reload rc={rc}")
out3 = b.generate("conte ate 3", max_tokens=24)
print(f"  ✓ {len(out3)} chars")

print("\n" + "=" * 70)
checks = [
    ("reload rc=0 (ida e volta)", True),
    ("model_path atualizado", Path(b.model_path).name == M1.name),
    ("inferência após reload funciona", len(out2) > 0 and len(out3) > 0),
    ("outputs diferentes entre modelos", out1 != out2),
]
for name, ok in checks:
    print(f"  {'✓' if ok else '✗'} {name}")
print("✅ M6 VALIDADO" if all(o for _, o in checks) else "❌ falhas")