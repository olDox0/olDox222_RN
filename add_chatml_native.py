# -*- coding: utf-8 -*-
"""Opção A: ChatML + system prompt default no NativeLLMBridge (Python-only)."""
import re, shutil, subprocess, time
from pathlib import Path

F = Path("engine/core/llm_bridge_native.py")
src = F.read_text(encoding="utf-8")

if "_wrap_chatml" in src:
    print("[i] ChatML já presente — nada a fazer")
    raise SystemExit(0)

bak = Path("engine") / f"_chatml_{time.strftime('%Y%m%d_%H%M%S')}"
bak.mkdir(exist_ok=True)
shutil.copy2(F, bak / F.name)
print(f"backup: {bak}")

# ── 1. Constante de sistema (antes da classe) ──────────────────────
CONST = '''
DEFAULT_SYSTEM_PROMPT = (
    "Você é o ORN, um assistente de código. Responda sempre em português do Brasil, "
    "de forma concisa, técnica e direta."
)

'''
anchor = "class NativeLLMBridge"
assert src.count(anchor) == 1, f"âncora classe: {src.count(anchor)}"
src = src.replace(anchor, CONST + anchor, 1)

# ── 2. _wrap_chatml (antes de generate) ────────────────────────────
WRAP = '''    def _wrap_chatml(self, prompt: str, system: str | None = None) -> str:
        """Envolve o prompt no template ChatML que o Qwen-Instruct espera.
        Opt-out: ORN_NATIVE_CHATML=0 (mantém prompt cru, p/ testes/compat)."""
        if os.environ.get("ORN_NATIVE_CHATML", "1").strip().lower() in ("0", "false", "off"):
            return prompt
        sys_text = system if system is not None else DEFAULT_SYSTEM_PROMPT
        parts = []
        if sys_text:
            parts.append(f"<|im_start|>system\\n{sys_text}<|im_end|>\\n")
        parts.append(f"<|im_start|>user\\n{prompt}<|im_end|>\\n")
        parts.append("<|im_start|>assistant\\n")
        return "".join(parts)

'''
anchor = "    def generate(self, prompt: str, max_tokens: int = 128) -> str:"
assert src.count(anchor) == 1, f"âncora generate: {src.count(anchor)}"
src = src.replace(anchor, WRAP + anchor, 1)

# ── 3. generate(): wrap + corte em <|im_end|> ──────────────────────
old = '''        output_buf = ctypes.create_string_buffer(8192)
        n = self.lib.orn_infer(
            prompt.encode('utf-8'),'''
new = '''        wrapped = self._wrap_chatml(prompt)
        output_buf = ctypes.create_string_buffer(8192)
        n = self.lib.orn_infer(
            wrapped.encode('utf-8'),'''
assert src.count(old) == 1, f"âncora generate/infer: {src.count(old)}"
src = src.replace(old, new, 1)

old = '''        return output_buf.value.decode('utf-8', errors='replace')'''
new = '''        text = output_buf.value.decode('utf-8', errors='replace')
        idx = text.find("<|im_end|>")
        if idx >= 0:
            text = text[:idx]
        return text'''
assert src.count(old) == 1, f"âncora generate/return: {src.count(old)}"
src = src.replace(old, new, 1)

# ── 4. generate_stream(): substituição integral do método ─────────
m = re.search(r"^    def generate_stream\(", src, re.M)
assert m, "generate_stream não encontrado"
start = m.start()
m2 = re.search(r"^    def ", src[m.end():], re.M)
end = (m.end() + m2.start()) if m2 else len(src)

NEW_STREAM = '''    def generate_stream(
        self,
        prompt: str,
        max_tokens: int = 128,
        callback: Optional[Callable[[str], int]] = None
    ) -> int:
        """Geração com streaming via callback (template ChatML aplicado)."""
        if not self._initialized:
            raise RuntimeError("Bridge não inicializado")

        wrapped = self._wrap_chatml(prompt)

        if callback is None:
            def default_callback(piece: str) -> int:
                print(piece, end='', flush=True)
                return 0
            callback = default_callback

        im_end = "<|im_end|>"
        pending = ""  # buffer p/ marcador dividido entre peças

        def c_callback(piece_ptr, n_bytes, user_data):
            nonlocal pending
            if n_bytes > 0:
                try:
                    piece = piece_ptr[:n_bytes].decode('utf-8', errors='replace')
                except Exception as e:
                    print(f"\\n[WARN] Erro no callback: {e}", file=sys.stderr)
                    return 1
                pending += piece
                idx = pending.find(im_end)
                if idx >= 0:
                    safe = pending[:idx]
                    pending = ""
                    if safe:
                        callback(safe)
                    return 1  # suprimir marcador e parar
                # flush seguro, retendo sufixo que pode ser início do marcador
                keep = 0
                for size in range(1, min(len(pending), len(im_end) - 1) + 1):
                    if im_end.startswith(pending[-size:]):
                        keep = size
                if keep:
                    safe = pending[:-keep]
                    pending = pending[-keep:]
                else:
                    safe = pending
                    pending = ""
                if safe:
                    try:
                        return callback(safe)
                    except Exception as e:
                        print(f"\\n[WARN] Erro no callback: {e}", file=sys.stderr)
                        return 1
            return 0

        cb = self.CALLBACK_FUNC(c_callback)

        rc = self.lib.orn_infer_stream(
            wrapped.encode('utf-8'),
            max_tokens,
            cb,
            None  # user_data
        )

        return rc

'''
src = src[:start] + NEW_STREAM + src[end:]

F.write_text(src, encoding="utf-8")
print("[OK] ChatML aplicado")

r = subprocess.run(["python", "-m", "py_compile", "engine/core/llm_bridge_native.py"])
if r.returncode != 0:
    print("❌ sintaxe falhou — restaurando backup")
    shutil.copy2(bak / F.name, F)
    raise SystemExit(1)
print("✓ sintaxe OK")