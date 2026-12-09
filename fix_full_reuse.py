# -*- coding: utf-8 -*-
"""Fix: full-prefix reuse sem logits → re-decode do último token."""
import shutil, subprocess, time
from pathlib import Path

C = Path("native/orn_llama_wrapper.c")
src = C.read_text(encoding="utf-8")

ANCHOR = "int n_past = reuse.reused_tokens;"
GUARD  = "if (n_past >= n_tokens) n_past = n_tokens - 1;"

if GUARD in src:
    print("[i] guard já presente — nada a fazer")
else:
    n = src.count(ANCHOR)
    print(f"ocorrências de âncora: {n} (esperado 2: orn_infer + orn_infer_stream)")
    if n != 2:
        raise SystemExit("❌ contagem inesperada — abortando, me envie este número")
    src = src.replace(
        ANCHOR,
        ANCHOR + "\n    " + GUARD + "  /* full reuse: re-decode p/ gerar logits */",
    )
    bak = Path("native") / f"_fullreuse_{time.strftime('%Y%m%d_%H%M%S')}"
    bak.mkdir(exist_ok=True)
    shutil.copy2(C, bak / C.name)
    C.write_text(src, encoding="utf-8")
    print(f"✓ patch aplicado (2 sítios) | backup: {bak}")

for bad in ("llama_model_n_vocab", "llama_batch_add(", "llama_batch_clear(", "orn_token_callback"):
    assert bad not in src, f"❌ API inválida detectada: {bad}"
print("✓ sanidade de API OK")

print("\n--- BUILD ---")
if subprocess.run(["doxoade", "metal", "build", "--force"]).returncode != 0:
    raise SystemExit("❌ build falhou")

out = subprocess.run(["objdump", "-p", "native/orn.dll"], capture_output=True, text=True).stdout
need = ["orn_init", "orn_free", "orn_infer", "orn_infer_stream",
        "orn_reload_model", "orn_save_kv", "orn_load_kv", "orn_kv_info"]
miss = [f for f in need if f not in out]
print("✅ exports OK" if not miss else f"❌ faltando: {miss}")