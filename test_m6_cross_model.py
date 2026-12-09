# -*- coding: utf-8 -*-
"""M6: mesmo prompt através de modelos diferentes (caminho de risco)."""
from engine.core.llm_bridge_native import NativeLLMBridge

QWEN = "models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf"
SMOL = "models/smolm_sys/smollm2-135m-instruct-q2_k.gguf"
PROMPT = "Explique recursao em C em 3 linhas."   # IDÊNTICO nos dois modelos
results = []

def check(n, ok):
    results.append((n, ok)); print(f"  {'✓' if ok else '✗'} {n}")

b = NativeLLMBridge(QWEN)
print("\n[1] Qwen, prompt P")
b.generate_stream(PROMPT, max_tokens=16, callback=lambda p: 0)

print("\n[2] reload → SmolLM")
check("reload rc=0", b.reload_model(SMOL) == 0)
info = b.kv_info()
check("g_last_hash zerado pós-reload", info["model_hash_16"] == "00" * 16)

print("\n[3] SmolLM, MESMO prompt P  → observe history=0 reuse=0")
b.generate_stream(PROMPT, max_tokens=16, callback=lambda p: 0)

print("\n[4] reload → Qwen, MESMO prompt P")
check("reload rc=0", b.reload_model(QWEN) == 0)
out = b.generate(PROMPT, max_tokens=32)
check("inferência pós-reload não vazia", len(out.strip()) > 0)
print(f"  {out[:100]!r}")

print("\n" + "=" * 60)
for n, ok in results: print(f"  {'✓' if ok else '✗'} {n}")
print("✅ sem contaminação cross-model" if all(o for _, o in results) else "❌ falhas")