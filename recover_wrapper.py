# -*- coding: utf-8 -*-
"""Recuperação determinística do wrapper C + header. Não inventa código."""
import re, subprocess, shutil, time
from pathlib import Path

C = Path("native/orn_llama_wrapper.c")
H = Path("native/orn_llama_wrapper.h")

GOOD = ["orn_optimizer.h", "llama_vocab_n_tokens", "orn_token_cb", "g_history_tokens"]
BAD  = ["llama_model_n_vocab", "llama_batch_add(", "llama_batch_clear(", "orn_token_callback"]

HEADER = r"""#ifndef ORN_LLAMA_WRAPPER_H
#define ORN_LLAMA_WRAPPER_H

#ifdef _WIN32
  #define ORN_API __declspec(dllexport)
#else
  #define ORN_API
#endif

#ifdef __cplusplus
extern "C" {
#endif

ORN_API int  orn_init(const char* model_path, int n_ctx, int n_threads);
ORN_API int  orn_infer(const char* prompt, int max_tokens, char* output, int output_size);

typedef int (*orn_token_cb)(const char* piece, int n_bytes, void* user_data);
ORN_API int  orn_infer_stream(const char* prompt, int max_tokens,
                              orn_token_cb callback, void* user_data);

ORN_API void orn_free(void);
ORN_API int  orn_reload_model(const char* new_model_path, int n_ctx, int n_threads);

ORN_API void* orn_get_ctx(void);
ORN_API int   orn_save_kv(const char* path, const void* model_hash_16);
ORN_API int   orn_load_kv(const char* path, const void* model_hash_16);
ORN_API int   orn_kv_info(int* out_ctx_size,
                          unsigned long long* out_state_size,
                          void* out_model_hash_16);

#ifdef __cplusplus
}
#endif
#endif
"""

DEF = re.compile(r"(?:ORN_API\s+)?int\s+orn_reload_model\s*\(")

def defs(text):
    out = []
    for m in DEF.finditer(text):
        j = text.find(")", m.end())
        if j < 0: continue
        k = j + 1
        while k < len(text) and text[k] in " \t\r\n": k += 1
        if k >= len(text) or text[k] != "{":   # protótipo, ignora
            continue
        d, p = 0, k
        while p < len(text):
            if text[p] == "{": d += 1
            elif text[p] == "}":
                d -= 1
                if d == 0:
                    out.append((m.start(), p + 1)); break
            p += 1
    return out

def git_show(rev):
    r = subprocess.run(["git", "show", f"{rev}:native/orn_llama_wrapper.c"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout if r.returncode == 0 else None

def candidates():
    seen, out = set(), []
    def add(label, txt):
        if txt and txt not in seen:
            seen.add(txt); out.append((label, txt))
    add("worktree", C.read_text(encoding="utf-8", errors="replace") if C.exists() else None)
    add("git:HEAD", git_show("HEAD"))
    log = subprocess.run(["git", "log", "--format=%H", "-n", "15", "--",
                          "native/orn_llama_wrapper.c"],
                         capture_output=True, text=True)
    for h in log.stdout.split():
        add(f"git:{h[:8]}", git_show(h))
    for b in sorted(Path("native").glob("orn_llama_wrapper.c*.bak")):
        add(f"bak:{b.name}", b.read_text(encoding="utf-8", errors="replace"))
    return out

print("=" * 70); print("CANDIDATOS"); print("=" * 70)
best = None
for label, txt in candidates():
    bad = [b for b in BAD if b in txt]
    good = sum(1 for g in GOOD if g in txt)
    ndef = len(defs(txt))
    ok = (not bad) and good >= 3 and "orn_infer_stream" in txt
    score = good * 10 + ("orn_save_kv" in txt) * 5 + ("orn_reload_model" in txt) * 3 - ndef
    print(f"{'OK ' if ok else 'BAD'} {label:<28} good={good} defs_reload={ndef} "
          f"kv={'S' if 'orn_save_kv' in txt else 'N'} bad={bad or '-'}")
    if ok and (best is None or score > best[0]):
        best = (score, label, txt)

if best is None:
    print("\n❌ Nenhuma fonte válida. NÃO compilei nada. Me envie esta tabela.")
    raise SystemExit(1)

_, label, src = best
print(f"\n→ escolhido: {label}")

sp = defs(src)
for a, b in reversed(sp[1:]):                      # mantém a 1ª definição
    src = src[:a] + src[b:]
    print(f"  duplicata removida ({b - a} bytes)")
sp = defs(src)
if sp and not src[sp[0][0]:sp[0][0] + 7].startswith("ORN_API"):
    a = sp[0][0]; src = src[:a] + "ORN_API " + src[a:]
    print("  ORN_API adicionado à definição mantida")

ts = time.strftime("%Y%m%d_%H%M%S")
bak = Path("native") / f"_recover_{ts}"; bak.mkdir(exist_ok=True)
for f in (C, H):
    if f.exists(): shutil.copy2(f, bak / f.name)
print(f"  backup: {bak}")

C.write_text(src, encoding="utf-8")
H.write_text(HEADER, encoding="utf-8")
assert not [b for b in BAD if b in src], "API inválida ainda presente!"
print(f"  .c={C.stat().st_size}B  .h={H.stat().st_size}B  defs_reload={len(defs(src))}")

print("\n" + "=" * 70); print("BUILD (saída ao vivo)"); print("=" * 70)
if subprocess.run(["doxoade", "metal", "build", "--force"]).returncode != 0:
    print("\n❌ build falhou — me envie o bloco acima inteiro."); raise SystemExit(1)

print("\n" + "=" * 70); print("EXPORTS"); print("=" * 70)
out = subprocess.run(["objdump", "-p", "native/orn.dll"],
                     capture_output=True, text=True).stdout
found = sorted(set(re.findall(r"\b(orn_[a-z_]+)\b", out)))
for f in found: print("  ✓", f)
need = ["orn_init", "orn_free", "orn_infer", "orn_infer_stream", "orn_reload_model"]
miss = [n for n in need if n not in found]
print("\n" + ("✅ M6 pronto (reload exportado)" if not miss else f"❌ faltando: {miss}"))
raise SystemExit(0 if not miss else 1)