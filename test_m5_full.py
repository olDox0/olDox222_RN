# -*- coding: utf-8 -*-
"""M5 — validação completa: round-trip, reuso, guardas de integridade."""
from pathlib import Path
from engine.core.llm_bridge_native import NativeLLMBridge

QWEN = "models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf"
SMOL = "models/smolm_sys/smollm2-135m-instruct-q2_k.gguf"
KV = Path("test_m5.kv")
PROMPT = "Explique recursao em C em 3 linhas."
results = []

def check(name, ok):
    results.append((name, ok))
    print(f"  {'✓' if ok else '✗'} {name}")

print("[A] save com estado real")
b = NativeLLMBridge(QWEN)
b.generate(PROMPT, max_tokens=16)
b.save_cache(str(KV))
size = KV.stat().st_size
print(f"  arquivo: {size} bytes")
check("arquivo > 1KB (estado real, não vazio)", size > 1024)
info = b.kv_info()
check("hash preenchido pós-save", info["model_hash_16"] != "00"*16)
check("state_size > 1KB pós-inferência", info["state_size"] > 1024)

print("\n[B] bridge novo + load + reuso de prefixo")
b2 = NativeLLMBridge(QWEN)
check("load rc=0", b2.load_cache(str(KV)) == 0)
print("  → observe a linha [ORN_NATIVE] stream abaixo: reuse deve ser > 0")
b2.generate_stream(PROMPT, max_tokens=8, callback=lambda p: 0)

print("\n[C] guarda: modelo errado → -5")
b3 = NativeLLMBridge(SMOL)
rc = b3.load_cache(str(KV))
check(f"hash mismatch rc=-5 (obtido {rc})", rc == -5)

print("\n[D] guarda: corrupção → -6")
data = bytearray(KV.read_bytes())
data[-1] ^= 0xFF
bad = Path("test_m5_bad.kv"); bad.write_bytes(data)
rc = b2.load_cache(str(bad))
check(f"CRC mismatch rc=-6 (obtido {rc})", rc == -6)

print("\n[E] reload invalida hash")
b3.reload_model(QWEN)
check("_model_hash_16 resetado após reload", b3._model_hash_16 is None)
check("hash recomputado == hash do Qwen",
      b3._compute_model_hash_16() == b._compute_model_hash_16())

bad.unlink(missing_ok=True)
print("\n" + "="*60)
for n, ok in results: print(f"  {'✓' if ok else '✗'} {n}")
print("✅ M5 VALIDADO" if all(o for _, o in results) else "❌ falhas — me envie o output")