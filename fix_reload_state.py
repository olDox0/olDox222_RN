# -*- coding: utf-8 -*-
"""M6: estado por-modelo não pode vazar entre reloads."""
import shutil, subprocess, time
from pathlib import Path

C = Path("native/orn_llama_wrapper.c")
src = C.read_text(encoding="utf-8")
SENTINEL = "memset(g_last_hash, 0"

if SENTINEL in src:
    print("[i] guards já presentes — nada a fazer")
else:
    n = src.count("llama_backend_free();")
    print(f"âncora llama_backend_free(): {n} (esperado 1)")
    if n != 1:
        raise SystemExit("❌ contagem inesperada — abortando")
    out = []
    for ln in src.splitlines(keepends=True):
        if "llama_backend_free();" in ln:
            ind = ln[:len(ln) - len(ln.lstrip())]
            out.append(f"{ind}/* M6: estado e por-modelo — nao vazar entre reloads */\n")
            out.append(f"{ind}g_history_len = 0;\n")
            out.append(f"{ind}g_n_ctx = 0;\n")
            out.append(f"{ind}memset(g_last_hash, 0, sizeof(g_last_hash));\n")
        out.append(ln)
    src = "".join(out)
    bak = Path("native") / f"_reloadstate_{time.strftime('%Y%m%d_%H%M%S')}"
    bak.mkdir(exist_ok=True)
    shutil.copy2(C, bak / C.name)
    C.write_text(src, encoding="utf-8")
    print(f"✓ patch aplicado | backup: {bak}")

for bad in ("llama_model_n_vocab", "llama_batch_add(", "llama_batch_clear(", "orn_token_callback"):
    assert bad not in src, f"❌ API inválida: {bad}"
print("✓ sanidade de API OK")

if subprocess.run(["doxoade", "metal", "build", "--force"]).returncode != 0:
    raise SystemExit("❌ build falhou")
out = subprocess.run(["objdump", "-p", "native/orn.dll"], capture_output=True, text=True).stdout
need = ["orn_init","orn_free","orn_infer","orn_infer_stream","orn_reload_model","orn_save_kv","orn_load_kv","orn_kv_info"]
miss = [f for f in need if f not in out]
print("✅ exports OK" if not miss else f"❌ faltando: {miss}")