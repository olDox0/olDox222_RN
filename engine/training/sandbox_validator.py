# engine/training/sandbox_validator.py
# -*- coding: utf-8 -*-
"""
Validador de código via Sandbox (QEMU/Alpine).
Executa o código gerado; se falhar, usa o LLM para corrigir com base no stderr/stdout.
Deus: Anúbis (validação) + Hefesto (construção via feedback).
"""
from __future__ import annotations
import re
from typing import Any, Callable

_CODE_BLOCK_RE = re.compile(r"```([^\n`]*)\n(.*?)```", re.DOTALL)
_FEEDBACK_CAP = 2000

Lang = str  # "python" | "c" | "cpp"


def extract_code(text: str, default_lang: str = "python") -> tuple[str, str]:
    if not text:
        return "", default_lang
    matches = _CODE_BLOCK_RE.findall(text)
    if not matches:
        return text.strip(), default_lang
    lang, body = max(matches, key=lambda p: len(p[1]))   # ← corrigido
    lang = (lang or default_lang).strip().lower()
    aliases = {"py": "python", "python3": "python", "cpp": "c++", "cxx": "c++"}
    lang = aliases.get(lang, lang)
    return body.strip(), lang or default_lang             # ← sem `target`


def _build_feedback(stdout: str, stderr: str, exit_code: int) -> str:
    parts: list[str] = []
    if exit_code is not None:
        parts.append(f"exit_code={exit_code}")
    if stderr.strip():
        parts.append(f"[STDERR]\n{stderr.strip()}")
    if stdout.strip():
        parts.append(f"[STDOUT]\n{stdout.strip()}")
    fb = "\n".join(parts) if parts else "(sandbox sem output)"
    if len(fb) > _FEEDBACK_CAP:
        fb = fb[:_FEEDBACK_CAP] + "\n[... truncado]"
    return fb


def _build_correction_prompt(
    instruction: str,
    current_code: str,
    lang: str,
    feedback: str,
) -> str:
    return (
        "Você é um corretor de código. O código abaixo falhou na execução.\n\n"
        f"Instrução original: {instruction}\n"
        f"Linguagem: {lang}\n\n"
        f"Código atual:\n```{lang}\n{current_code}\n```\n\n"
        f"Feedback de execução do sandbox:\n{feedback}\n\n"
        "Regras:\n"
        "- Forneça APENAS o bloco de código corrigido, dentro de ```<lang> ... ```.\n"
        "- Sem texto explicativo antes ou depois.\n"
        "- Preserve a estrutura funcional; corrija apenas o erro reportado.\n"
        "- Para C/C++: garanta #include e int main() quando aplicável.\n"
        "- Para Python: sem input() interativo; use dados fixos de teste."
    )


def _default_runner(code: str, lang: str, timeout: int) -> dict[str, Any]:
    """Runner real via SandboxController. Retorna dict com success/stdout/stderr/exit_code."""
    from engine.tools.sandbox_controller import SandboxController
    sb = SandboxController()
    r = sb.run(code, args=[], timeout=timeout, lang=lang)
    return {
        "success": bool(r.success),
        "stdout": r.stdout or "",
        "stderr": r.stderr or "",
        "exit_code": int(r.exit_code),
    }


def refine_with_sandbox_feedback(
    instruction: str,
    initial_code: str,
    *,
    lang: str = "python",
    max_retries: int = 2,
    timeout_s: int = 30,
    ask_fn: Callable[[str, int], str] | None = None,
    runner_fn: Callable[[str, str, int], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Executa o código no sandbox. Se falhar, pede ao LLM para corrigir com base no feedback.
    
    ask_fn:    (prompt, max_tokens) -> str. Default: SiCDoxBridge().ask()
    runner_fn: (code, lang, timeout) -> dict. Default: SandboxController().run()
    
    Retorna:
        {
            "success": bool,
            "final_code": str,
            "final_lang": str,
            "attempts": int,         # 1 = passou de primeira; 2+ = precisou corrigir
            "history": [             # histórico de tentativas
                {"code": str, "lang": str, "ok": bool, "feedback": str},
                ...
            ],
            "error": str | None,     # motivo do fracasso final (se success=False)
        }
    """
    if not instruction or not instruction.strip():
        return _fail("instrução vazia")
    if not initial_code or not initial_code.strip():
        return _fail("código inicial vazio")

    runner = runner_fn or _default_runner
    ask = ask_fn or _default_ask
    current_code = initial_code.strip()
    current_lang = (lang or "python").lower()
    history: list[dict[str, Any]] = []

    for attempt in range(max_retries + 1):
        try:
            result = runner(current_code, current_lang, timeout_s)
        except Exception as exc:
            fb = f"sandbox exceção: {type(exc).__name__}: {exc}"
            history.append({
                "code": current_code, "lang": current_lang,
                "ok": False, "feedback": fb,
            })
            if attempt == max_retries:
                return _fail_final(current_code, current_lang, history, fb)
            current_code, current_lang = _ask_correction(
                ask, instruction, current_code, current_lang, fb,
            )
            continue

        ok = bool(result.get("success", False))
        fb = _build_feedback(
            str(result.get("stdout", "")),
            str(result.get("stderr", "")),
            result.get("exit_code"),
        )
        history.append({
            "code": current_code, "lang": current_lang,
            "ok": ok, "feedback": fb,
        })

        if ok:
            return {
                "success": True,
                "final_code": current_code,
                "final_lang": current_lang,
                "attempts": attempt + 1,
                "history": history,
                "error": None,
            }

        if attempt == max_retries:
            return _fail_final(current_code, current_lang, history, fb)

        current_code, current_lang = _ask_correction(
            ask, instruction, current_code, current_lang, fb,
        )

    return _fail_final(current_code, current_lang, history, "retries esgotados")


def _default_ask(prompt: str, max_tokens: int) -> str:
    from engine.core.llm_bridge import SiCDoxBridge
    bridge = SiCDoxBridge()
    try:
        return bridge.ask(prompt, max_tokens=max_tokens)
    finally:
        try:
            bridge.shutdown()
        except Exception:
            pass


def _ask_correction(
    ask: Callable[[str, int], str],
    instruction: str,
    current_code: str,
    current_lang: str,
    feedback: str,
) -> tuple[str, str]:
    prompt = _build_correction_prompt(instruction, current_code, current_lang, feedback)
    try:
        raw = ask(prompt, max_tokens=1024)
    except Exception:
        return current_code, current_lang
    new_code, new_lang = extract_code(raw or "", current_lang)
    if not new_code.strip():
        return current_code, current_lang
    return new_code, new_lang or current_lang


def _fail(msg: str) -> dict[str, Any]:
    return {
        "success": False, "final_code": "", "final_lang": "",
        "attempts": 0, "history": [], "error": msg,
    }


def _fail_final(
    code: str, lang: str, history: list[dict], error: str,
) -> dict[str, Any]:
    return {
        "success": False,
        "final_code": code,
        "final_lang": lang,
        "attempts": len(history),
        "history": history,
        "error": error,
    }


# ─────────────────────────────────────────────────────────────
# Testes embutidos
# ─────────────────────────────────────────────────────────────
def _run_tests() -> int:
    passed = failed = 0
    def _chk(name: str, cond: bool, detail: str = "") -> None:
        nonlocal passed, failed
        if cond:
            print(f"  [OK] {name}"); passed += 1
        else:
            print(f"  [X]  {name}" + (f" — {detail}" if detail else "")); failed += 1

    # extract_code
    c, l = extract_code("```python\ndef f(): pass\n```", "python")
    _chk("extract: python fence", c == "def f(): pass" and l == "python")
    c, l = extract_code("```py\ndef f(): pass\n```", "python")
    _chk("extract: py alias", l == "python")
    c, l = extract_code("```c\nint main(){return 0;}\n```", "c")
    _chk("extract: c fence", "int main" in c and l == "c")
    c, l = extract_code("```cpp\nint main(){}\n```", "c++")
    _chk("extract: cpp → c++", l == "c++")
    c, l = extract_code("texto sem fence", "python")
    _chk("extract: sem fence → cru", c == "texto sem fence" and l == "python")
    c, l = extract_code("", "python")
    _chk("extract: vazio", c == "" and l == "python")
    c, l = extract_code("```python\ndef a(): pass\n```\n\n```python\ndef b(): pass\nmais longo```", "python")
    _chk("extract: escolhe maior", "def b" in c)

    # _build_feedback
    fb = _build_feedback("out", "err", 1)
    _chk("feedback: exit_code + stderr + stdout",
         "exit_code=1" in fb and "[STDERR]" in fb and "[STDOUT]" in fb)
    fb = _build_feedback("", "", 0)
    _chk("feedback: só exit_code", fb == "exit_code=0")
    fb = _build_feedback("", "", None)
    _chk("feedback: sem output", "sem output" in fb)
    fb = _build_feedback("x" * 5000, "", 1)
    _chk("feedback: trunca", len(fb) <= _FEEDBACK_CAP + 50 and "[... truncado]" in fb)

    # _build_correction_prompt
    p = _build_correction_prompt("soma", "def f(): return 1", "python", "NameError")
    _chk("prompt: contém instrução", "soma" in p)
    _chk("prompt: contém código", "def f" in p)
    _chk("prompt: contém feedback", "NameError" in p)
    _chk("prompt: contém lang", "python" in p)

    # refine: passa de primeira (runner fake ok)
    def runner_ok(code, lang, timeout):
        return {"success": True, "stdout": "ok", "stderr": "", "exit_code": 0}
    res = refine_with_sandbox_feedback("tarefa", "code", runner_fn=runner_ok)
    _chk("refine: ok de primeira", res["success"] and res["attempts"] == 1)
    _chk("refine: history tem 1 entrada", len(res["history"]) == 1)
    _chk("refine: error=None", res["error"] is None)

    # refine: falha uma vez, corrige, passa
    calls = {"n": 0}
    def runner_flaky(code, lang, timeout):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"success": False, "stdout": "", "stderr": "NameError: x", "exit_code": 1}
        return {"success": True, "stdout": "ok", "stderr": "", "exit_code": 0}
    def ask_ok(prompt, max_tokens):
        return "```python\ndef f(): return 2\n```"
    res = refine_with_sandbox_feedback(
        "tarefa", "def f(): return x",
        runner_fn=runner_flaky, ask_fn=ask_ok,
    )
    _chk("refine: corrige após 1 falha", res["success"] and res["attempts"] == 2)
    _chk("refine: final_code é o corrigido", "return 2" in res["final_code"])
    _chk("refine: history[0] ok=False", res["history"][0]["ok"] is False)
    _chk("refine: history[1] ok=True", res["history"][1]["ok"] is True)
    _chk("refine: feedback da falha contém NameError",
         "NameError" in res["history"][0]["feedback"])

    # refine: falha sempre → success=False
    def runner_always_fail(code, lang, timeout):
        return {"success": False, "stdout": "", "stderr": "boom", "exit_code": 1}
    def ask_bad(prompt, max_tokens):
        return "```python\ndef f(): still broken\n```"
    res = refine_with_sandbox_feedback(
        "tarefa", "code", max_retries=2,
        runner_fn=runner_always_fail, ask_fn=ask_bad,
    )
    _chk("refine: falha total → success=False", not res["success"])
    _chk("refine: attempts = max_retries+1", res["attempts"] == 3)
    _chk("refine: error presente", res["error"] is not None)
    _chk("refine: history tem 3 entradas", len(res["history"]) == 3)

    # refine: ask levanta exceção → mantém código atual
    def runner_once_fail(code, lang, timeout):
        return {"success": False, "stdout": "", "stderr": "err", "exit_code": 1}
    def ask_boom(prompt, max_tokens):
        raise RuntimeError("bridge offline")
    res = refine_with_sandbox_feedback(
        "tarefa", "code_original", max_retries=1,
        runner_fn=runner_once_fail, ask_fn=ask_boom,
    )
    _chk("refine: ask boom → mantém código",
         res["final_code"] == "code_original")

    # refine: ask retorna vazio → mantém código
    def ask_empty(prompt, max_tokens):
        return "   "
    res = refine_with_sandbox_feedback(
        "tarefa", "code_original", max_retries=1,
        runner_fn=runner_once_fail, ask_fn=ask_empty,
    )
    _chk("refine: ask vazio → mantém código",
         res["final_code"] == "code_original")

    # refine: runner levanta exceção → trata como falha
    def runner_boom(code, lang, timeout):
        raise RuntimeError("sandbox morreu")
    res = refine_with_sandbox_feedback(
        "tarefa", "code", max_retries=0,
        runner_fn=runner_boom, ask_fn=ask_empty,
    )
    _chk("refine: runner exceção → falha",
         not res["success"] and "sandbox morreu" in res["history"][0]["feedback"])

    # refine: input inválido
    res = refine_with_sandbox_feedback("", "code", runner_fn=runner_ok)
    _chk("refine: instrução vazia → fail",
         not res["success"] and "instrução vazia" in res["error"])
    res = refine_with_sandbox_feedback("tarefa", "", runner_fn=runner_ok)
    _chk("refine: código vazio → fail",
         not res["success"] and "código inicial vazio" in res["error"])

    # refine: lang é normalizado
    res = refine_with_sandbox_feedback("t", "code", lang="PY", runner_fn=runner_ok)
    _chk("refine: lang normalizado", res["final_lang"] == "py")

    print()
    if failed == 0:
        print(f"  {passed} teste(s) OK"); return 0
    print(f"  {passed}/{passed + failed} — {failed} falha(s)"); return 1


if __name__ == "__main__":
    import sys
    if "--test" in sys.argv:
        raise SystemExit(_run_tests())
    print("Uso: python -m engine.training.sandbox_validator --test")
    raise SystemExit(1)
