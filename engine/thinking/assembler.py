# -*- coding: utf-8 -*-
"""
ORN — CodeAssembler (Dédalo / Cosmo Visão)
Gera código, diagnostica no sandbox e itera até passar ou esgotar tentativas.

OSL-3:  CodeDrawer e sandbox importados lazy.
OSL-4:  Cada método faz uma coisa; loop em _refine_loop().
OSL-7:  assemble() sempre retorna dict com 'success', 'output', 'error'.
OSL-15: Erros de execução não derrubam o pipeline — viram feedback.
OSL-18: stdlib only (subprocess, ast, hashlib, time — tudo stdlib).
God: Dédalo — constrói o labirinto do código até ele funcionar.

Fluxo:
    assemble(task)
        ├─ bridge.ask(PROMPT_GERAR)      # 1ª geração
        ├─ _extract_code(output)         # extrai bloco python
        ├─ stage_code(code)              # .orn/sandbox_codegen/candidate_*.py
        ├─ _diagnose(path)               # lint + execução isolada
        ├─ se issues → bridge.ask(PROMPT_FIX + erros + esqueleto)
        └─ repete max_retries vezes
        └─ sucesso → CodeDrawer.upsert_snippet()
"""

from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from engine.core.llm_bridge import SiCDoxBridge


_PROMPT_PYTHON = """\
[TASK] Escreva código Python correto e funcional para: {task}
Plano de execução em partes:
{parts_plan}

Regras:
- Apenas código Python válido.
- Envolva o código em [code-begin] ... [code-end].
- Sem eval/exec ou bare except.
- Type hints obrigatórios em funções públicas.
"""

_PROMPT_C = """\
Gere um programa completo em C11.

ESPECIFICAÇÃO:
{task}

REGRAS:
- A especificação contém requisitos, não texto para imprimir.
- Não reproduza a descrição nem o plano de execução em printf.
- Implemente efetivamente todos os requisitos.
- Inclua os cabeçalhos necessários.
- Não invente variáveis ou símbolos externos.
- Não use errno ou strerror sem necessidade.
- Trate entradas inválidas e erros de alocação.
- Evite double-free, vazamentos e comportamento indefinido.
- Inclua main() com testes independentes da implementação.
- Libere cada alocação bem-sucedida exatamente uma vez.
- Use C11.
- Retorne somente código entre [code-begin] e [code-end].
"""

_PROMPT_FIX_PYTHON = """\
[TASK] Corrija o código Python abaixo.

Tarefa original: {task}
Esqueleto:
{skeleton}

Erros:
{errors}

Retorne somente código Python entre [code-begin] e [code-end].
"""

_PROMPT_FIX_C = """\
A geração anterior falhou na compilação ou execução.

TENTATIVA DE REPARO: {attempt}

TAREFA ORIGINAL:
{task}

CÓDIGO ANTERIOR:
{skeleton}

DIAGNÓSTICO DO COMPILADOR/EXECUTOR:
{errors}

INSTRUÇÕES:
- Corrija os problemas apontados no diagnóstico.
- Não repita o código anterior sem alterações.
- Preserve todos os requisitos originais.
- Não remova testes para conseguir exit code 0.
- Não substitua a implementação por um programa vazio.
- Verifique os cabeçalhos e declarações necessários.
- Retorne o programa completo em C11.
- Retorne somente código entre [code-begin] e [code-end].
"""

_RUN_TIMEOUT = 8
_C_TIMEOUT = 30
_ASSEMBLER_MAX_TOKENS = 640

_RE_TAGGED = re.compile(
    r"\[code-begin\](.*?)\[code-end\]",
    re.IGNORECASE | re.DOTALL,
)

_RE_MARKDOWN = re.compile(
    r"```([A-Za-z0-9_+#.-]*)[ \t]*\r?\n(.*?)```",
    re.DOTALL,
)


class CodeAssembler:
    """Geração e validação de código Python e C."""

    def __init__(
        self,
        bridge: "SiCDoxBridge",
        validator: Any,
        max_retries: int = 2,
        run_isolated: bool = True,
        sandbox: Any = None,
        c_timeout: int = _C_TIMEOUT,
    ) -> None:
        self._bridge = bridge
        self._validator = validator
        self._max_retries = max(1, int(max_retries))
        self._run_isolated = run_isolated
        self._sandbox = sandbox
        self._c_timeout = max(1, min(300, int(c_timeout)))

    def assemble(self, task: str, lang: str = "python") -> dict[str, Any]:
        if not task or not task.strip():
            return self._failure("task vazio.", attempts=0)

        lang = lang.strip().lower()

        if lang == "python":
            return self._refine_python(task.strip())

        if lang == "c":
            return self._refine_c(task.strip())

        return self._failure(
            f"Linguagem não suportada: {lang}",
            attempts=0,
        )

    def _refine_python(self, task: str) -> dict[str, Any]:
        from engine.tools.code_sandbox import (
            diagnose_python_file,
            stage_code,
        )

        parts_plan = _render_parts_plan(_decompose_task_parts(task))
        code = ""
        issues: list[str] = []
        staged_path = None

        for attempt in range(1, self._max_retries + 2):
            if attempt == 1:
                prompt = _PROMPT_PYTHON.format(
                    task=task,
                    parts_plan=parts_plan,
                )
            else:
                prompt = _PROMPT_FIX_PYTHON.format(
                    task=task,
                    skeleton=code[:1200],
                    errors="\n".join(issues[:10]),
                )

            raw = self._bridge.ask(
                prompt,
                max_tokens=_ASSEMBLER_MAX_TOKENS,
            )

            print(
                f"\n[GEN DEBUG] attempt={attempt} "
                f"raw_chars={len(raw)}\n{raw[:2000]!r}\n",
                flush=True,
            )

            code = _extract_generated_code(raw, "python")

            if not code:
                issues = ["LLM não gerou código Python reconhecível."]
                continue

            try:
                staged_path = stage_code(code, stem="candidate")
            except OSError as exc:
                return self._failure(
                    f"Falha ao gravar código: {exc}",
                    code,
                    attempt,
                )

            issues = diagnose_python_file(staged_path)

            if self._run_isolated and not issues:
                issues.extend(
                    _run_isolated_script(
                        staged_path,
                        timeout=_RUN_TIMEOUT,
                    )
                )

            if not issues:
                _save_to_drawer(task, code, "python")
                return {
                    "success": True,
                    "output": code,
                    "error": "",
                    "attempts": attempt,
                    "strategy": "python_lint_run",
                    "staged_path": str(staged_path),
                    "diagnostic_issues": [],
                }

        return self._failure(
            self._summarize_issues(issues),
            code,
            self._max_retries + 1,
            strategy="python_lint_run",
            staged_path=str(staged_path) if staged_path else None,
            diagnostic_issues=issues,
        )

    def _refine_c(self, task: str) -> dict[str, Any]:
        from engine.tools.sandbox_controller import SandboxController

        parts_plan = _render_parts_plan(_decompose_task_parts(task))
        code = ""
        issues: list[str] = []
        staged_path = None
        sandbox = self._sandbox or SandboxController()
        last_raw_output = ""
        failure_stage = "generation"

        for attempt in range(1, self._max_retries + 2):
            if attempt == 1:
                prompt = _PROMPT_C.format(task=task)
            else:
                prompt = _PROMPT_FIX_C.format(
                    task=task,
                    skeleton=code[:1800],
                    errors="\n".join(issues[:10]),
                    attempt=attempt - 1,
                )

            raw = self._bridge.ask(
                prompt,
                max_tokens=_ASSEMBLER_MAX_TOKENS,
            )

            last_raw_output = raw or ""
            code = _extract_generated_code(last_raw_output, "c")

            skeleton = code or last_raw_output

            prompt = _PROMPT_FIX_C.format(
                task=task,
                skeleton=skeleton[:1800],
                errors="\n".join(issues[:10]),
                attempt=attempt - 1,
            )

            if not code:
                failure_stage = "extraction"
                issues = [
                    "Resposta do modelo não contém um bloco C reconhecível."
                ]
                continue

            failure_stage = "alpine_validation"

            code = _extract_generated_code(raw, "c")

            if not code:
                issues = ["LLM não gerou código C reconhecível."]
                continue

            try:
                staged_path = _stage_c_code(code)
            except OSError as exc:
                return self._failure(
                    f"Falha ao gravar código C: {exc}",
                    code,
                    attempt,
                )

            try:
                result = sandbox.run(
                    code,
                    lang="c",
                    timeout=self._c_timeout,
                )
            except Exception as exc:
                issues = [f"Falha no SandboxController: {exc}"]
                continue

            if not result.success:
                issues = []

                if result.stderr.strip():
                    issues.append(result.stderr.strip())

                if result.stdout.strip():
                    issues.append(result.stdout.strip())

                issues.append(
                    f"Execução terminou com exit_code={result.exit_code}"
                )
                continue

            _save_to_drawer(task, code, "c")

            return {
                "success": True,
                "output": code,
                "error": "",
                "attempts": attempt,
                "strategy": "alpine_gcc_run",
                "staged_path": str(staged_path),
                "diagnostic_issues": [],
                "run_stdout": result.stdout,
                "run_stderr": result.stderr,
                "exit_code": result.exit_code,
            }

        return self._failure(
            self._summarize_issues(issues),
            code,
            self._max_retries + 1,
            strategy="alpine_gcc_run",
            staged_path=str(staged_path) if staged_path else None,
            diagnostic_issues=issues,
        )

    @staticmethod
    def _summarize_issues(issues: list[str]) -> str:
        if not issues:
            return "Validação não concluída."
        return "Não resolvido: " + "; ".join(issues[:3])

    @staticmethod
    def _failure(
        error: str,
        output: str = "",
        attempts: int = 0,
        **metadata: Any,
    ) -> dict[str, Any]:
        return {
            "success": False,
            "output": output,
            "error": error,
            "attempts": attempts,
            **metadata,
        }


def _decompose_task_parts(task: str) -> list[str]:
    normalized = " ".join((task or "").strip().split())
    if not normalized:
        return []

    chunks = re.split(
        r"[;\n]|(?:\s+e\s+)|(?:\s+then\s+)|(?:\s+depois\s+)",
        normalized,
        flags=re.IGNORECASE,
    )

    parts = []
    for idx, chunk in enumerate(chunks):
        part = chunk.strip(" ,.-")
        if part and (len(part) >= 6 or idx == 0):
            parts.append(part)

    return parts[:6] or [normalized]


def _render_parts_plan(parts: list[str]) -> str:
    if not parts:
        return "- Parte 1: resolver a tarefa principal."
    return "\n".join(
        f"- Parte {i + 1}: {part}"
        for i, part in enumerate(parts)
    )


def _extract_code(text: str) -> str:
    match = _RE_TAGGED.search(text or "")
    return match.group(1).strip() if match else ""


def _extract_markdown_code(text: str, lang: str = "") -> str:
    matches = list(_RE_MARKDOWN.finditer(text or ""))

    for match in matches:
        fence_lang = match.group(1).lower()
        if fence_lang == lang or not fence_lang:
            return match.group(2).strip()

    return ""


def _extract_generated_code(text: str, lang: str) -> str:
    code = _extract_code(text)

    if not code:
        code = _extract_markdown_code(text, lang)

    if code:
        return code

    raw = (text or "").strip()

    if lang == "python":
        prefixes = ("def ", "class ", "import ", "from ")
    else:
        prefixes = (
            "#include",
            "int main",
            "int ",
            "void ",
            "static ",
            "typedef ",
        )

    return raw if raw.startswith(prefixes) else ""


def _stage_c_code(code: str) -> Path:
    root = Path(".orn") / "sandbox_codegen"
    root.mkdir(parents=True, exist_ok=True)

    digest = __import__("hashlib").sha1(
        code.encode("utf-8")
    ).hexdigest()[:10]

    path = root / f"candidate_{int(time.time() * 1000)}_{digest}.c"
    path.write_text(code.rstrip() + "\n", encoding="utf-8")
    return path


def _run_isolated_script(
    path: Path,
    timeout: int = _RUN_TIMEOUT,
) -> list[str]:
    try:
        result = subprocess.run(
            [sys.executable, "-I", str(path)],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return [f"Timeout de execução ({timeout}s)."]
    except OSError as exc:
        return [f"Falha ao executar Python isolado: {exc}"]

    if result.returncode != 0:
        lines = [
            line.strip()
            for line in result.stderr.splitlines()
            if line.strip()
        ]
        return [f"Python exit={result.returncode}"] + lines[-3:]

    return []


def _save_to_drawer(task: str, code: str, lang: str) -> None:
    try:
        from engine.tools.code_drawer import CodeDrawer

        name = re.sub(
            r"[^\w]+",
            "_",
            task.strip().lower(),
        )[:40].strip("_")

        CodeDrawer().upsert_snippet(
            name=name or "generated",
            lang=lang,
            inputs=[],
            outputs=[],
            code=code,
            tags=["assembler", "auto", lang],
        )
    except Exception:
        pass

