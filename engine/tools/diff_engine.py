# -*- coding: utf-8 -*-
"""
Diff engine — gera e aplica patches cirúrgicos em arquivos Python.
Deus: Hefesto (forja) + Apolo (precisão cirúrgica).
Melhorias implementadas:
#1: Few-shot examples nos prompts (melhora qualidade do modelo)
#5: Sandbox Feedback Loop (auto-correção baseada em stderr)
"""
from __future__ import annotations
import ast, os, time, re
from dataclasses import dataclass, field
from pathlib import Path

@dataclass
class DiffHunk:
    line: int
    removed: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)

@dataclass
class DiffResult:
    success: bool
    raw_output: str = ""
    hunks: list[DiffHunk] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    elapsed_s: float = 0.0
    applied: bool = False
    no_op: bool = False
    surgical_trace: dict | None = None
    attempts: int = 1  # #5: tracking de tentativas

#============================================================================
#1: PROMPTS COM FEW-SHOT EXAMPLES
#============================================================================
def build_prompt(file_content: str, instruction: str, context: str = "") -> str:
    """Prompt whole-file com few-shot examples claros."""
    system = (
        "Você é um assistente de edição de código Python. "
        "Sua tarefa é modificar o código conforme a instrução.\n\n"
        "REGRAS:\n"
        "- Devolva APENAS o código Python modificado dentro de ```python ... ```\n"
        "- Mantenha a estrutura original (imports, classes, funções)\n"
        "- Preserve type hints e docstrings existentes\n"
        "- Sem explicações antes ou depois do código\n"
        "- O código deve ser sintaticamente válido\n\n"
        "EXEMPLO 1:\n"
        "Instrução: 'adicione type hints para int'\n"
        "Código original:\n```python\ndef soma(a, b):\n    return a + b\n```\n"
        "Resposta:\n```python\ndef soma(a: int, b: int) -> int:\n    return a + b\n```\n\n"
        "EXEMPLO 2:\n"
        "Instrução: 'adicione condição de parada para recursão'\n"
        "Código original:\n```python\ndef fatorial(n):\n    return n * fatorial(n)\n```\n"
        "Resposta:\n```python\ndef fatorial(n: int) -> int:\n    if n <= 1:\n        return 1\n    return n * fatorial(n - 1)\n```\n"
    )
    user_parts = []
    if context:
        user_parts.append(context)
    user_parts.append(f"Código:\n```python\n{file_content.strip()}\n```")
    user_parts.append(f"Tarefa: {instruction}")
    user = "\n\n".join(user_parts)
    return (
        f"<|im_start|>system\n{system}<|im_end|>\n"
        f"<|im_start|>user\n{user}<|im_end|>\n"
        f"<|im_start|>assistant\n"
    )

def build_prompt_surgical(
    snippet: str,
    symbol_name: str,
    symbol_kind: str,
    instruction: str,
    start_line: int = 1,
    end_line: int = 0,
) -> str:
    """Prompt cirúrgico com few-shot examples."""
    if not end_line:
        end_line = start_line + len(snippet.splitlines()) - 1
    system = (
        "Você é um assistente de edição de código Python. "
        f"Vou te dar o {symbol_kind} `{symbol_name}` extraído de um "
        "arquivo maior. Reescreva-o conforme a instrução.\n\n"
        "REGRAS OBRIGATÓRIAS:\n"
        "- Devolva APENAS o bloco Python dentro de ```python ... ```\n"
        f"- Mantenha o MESMO nome `{symbol_name}` e assinatura\n"
        "- Preserve docstring e type hints quando existirem\n"
        "- Sem explicações antes ou depois\n"
        "- Sem `print(...)` fora da função\n"
        "- Sem `if __name__` ou `# Example usage:`\n"
        "- NUNCA duplique a definição\n"
        "- O bloco deve ser sintaticamente válido\n\n"
        "EXEMPLO:\n"
        "Símbolo: `fatorial`\n"
        "Instrução: 'adicione condição de parada'\n"
        "Código original:\n"
        "```python\n"
        "def fatorial(n):\n"
        "    return n * fatorial(n)\n"
        "```\n"
        "Resposta:\n"
        "```python\n"
        "def fatorial(n: int) -> int:\n"
        "    if n <= 1:\n"
        "        return 1\n"
        "    return n * fatorial(n - 1)\n"
        "```\n"
    )
    user = (
        f"```python\n{snippet.strip()}\n```\n\n"
        f"Tarefa: {instruction}"
    )
    return (
        f"<|im_start|>system\n{system}<|im_end|>\n"
        f"<|im_start|>user\n{user}<|im_end|>\n"
        f"<|im_start|>assistant\n"
    )

#============================================================================
#5: PROMPT DE CORREÇÃO BASEADO EM SANDBOX FEEDBACK
#============================================================================
def build_correction_prompt(
    original_code: str,
    failed_code: str,
    stderr: str,
    instruction: str,
) -> str:
    """
    Constrói prompt de correção usando o erro do sandbox como feedback.
    Usado no loop de auto-correção (#5).
    """
    system = (
        "Você é um assistente de correção de código Python. "
        "O código anterior falhou na execução. Corrija-o usando o erro como guia.\n\n"
        "REGRAS:\n"
        "- Devolva APENAS o código corrigido dentro de ```python ... ```\n"
        "- Corrija APENAS o erro reportado, mantendo o resto do código\n"
        "- Se o erro for de sintaxe, corrija a sintaxe\n"
        "- Se o erro for de runtime (NameError, TypeError, etc), corrija a lógica\n"
        "- Se o erro for de lógica (resultado errado), ajuste o algoritmo\n"
        "- Sem explicações antes ou depois do código\n"
        "- O código deve ser sintaticamente válido\n\n"
        "EXEMPLO:\n"
        "Erro: `TypeError: isinstance expected 2 arguments, got 1`\n"
        "Código com erro:\n```python\ndef fatorial(n):\n    if not isinstance(n):\n        return 0\n    return n * fatorial(n - 1)\n```\n"
        "Código corrigido:\n```python\ndef fatorial(n: int) -> int:\n    if not isinstance(n, int):\n        return 0\n    if n <= 1:\n        return 1\n    return n * fatorial(n - 1)\n```\n"
    )
    user = (
        f"Instrução original: {instruction}\n\n"
        f"Código original (antes da modificação):\n"
        f"```python\n{original_code.strip()}\n```\n\n"
        f"Código gerado (com erro):\n"
        f"```python\n{failed_code.strip()}\n```\n\n"
        f"Erro do sandbox:\n```\n{stderr.strip()}\n```\n\n"
        f"Corrija o código para resolver o erro acima."
    )
    return (
        f"<|im_start|>system\n{system}<|im_end|>\n"
        f"<|im_start|>user\n{user}<|im_end|>\n"
        f"<|im_start|>assistant\n"
    )

#============================================================================
# PARSING E APLICAÇÃO (código existente, mantido)
#============================================================================
def _extract_python_block(raw: str) -> str:
    """Extrai bloco Python de ```python```, [code-begin]...[code-end]
    ou código bare começando com def/class/@."""
    from engine.thinking.code_hook import _extract_code, _extract_markdown_code
    code = _extract_code(raw) or _extract_markdown_code(raw)
    if code:
        return code
    stripped = (raw or "").strip()
    if stripped.startswith(("def ", "class ", "async def ", "import ", "from ", "@")):
        return stripped
    return ""

def _clean_model_output(raw: str) -> str:
    txt = (raw or "").strip()
    if "```" in txt:
        m = re.search(r"```(?:diff|python)?\s*\n?(.*?)```", txt, re.DOTALL)
        if m and m.group(1).strip():
            return m.group(1).strip()
        parts = txt.split("```", 1)
        if len(parts) > 1:
            after = parts[1].strip()
            after = re.sub(r"^(?:diff|python)\s*\n?", "", after, flags=re.IGNORECASE)
            if after:
                return after
    return txt

def _parse_line_hunks(text: str) -> list[DiffHunk]:
    hunks: list[DiffHunk] = []
    current: DiffHunk | None = None
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        stripped = line.strip()
        if stripped.startswith("@"):
            m = re.match(r"^@+?\s*(\d+)", stripped)
            if m:
                n = int(m.group(1))
                if current is not None and (current.removed or current.added):
                    hunks.append(current)
                current = DiffHunk(line=n)
                continue
        if current is not None:
            if stripped.startswith("-") and not stripped.startswith("---"):
                current.removed.append(line[1:].lstrip("  "))
            elif stripped.startswith("+") and not stripped.startswith("+++"):
                current.added.append(line[1:].lstrip("  "))
    if current is not None and (current.removed or current.added):
        hunks.append(current)
    return hunks

def _parse_ast_replacements(text: str, original_content: str) -> list[DiffHunk]:
    """Modelo reescreveu função → localiza via AST e cria o hunk."""
    clean_code = _clean_model_output(text)
    _BAD_MARKERS = (
        "@N", "@n\n", "linha antiga", "linha nova",
        "Formato OBRIGATÓRIO", "═══ EXEMPLO", "Devolva o patch",
    )
    if any(m in clean_code for m in _BAD_MARKERS):
        return []
    try:
        model_tree = ast.parse(clean_code)
        orig_tree = ast.parse(original_content)
    except SyntaxError:
        return []
    for stmt in model_tree.body:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            func = stmt.value.func
            if isinstance(func, ast.Name) and func.id == "print":
                return []
        if isinstance(stmt, ast.If):
            return []
    model_defs: dict[str, int] = {}
    for stmt in model_tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            model_defs[stmt.name] = model_defs.get(stmt.name, 0) + 1
    for name, count in model_defs.items():
        if count > 1:
            return []
    orig_map: dict[str, tuple[int, int, bool]] = {}
    for parent in ast.walk(orig_tree):
        if not isinstance(parent, ast.ClassDef):
            continue
        for child in parent.body:
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                orig_map[child.name] = (
                    child.lineno, getattr(child, "end_lineno", child.lineno), True
                )
    for node in orig_tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name not in orig_map:
                orig_map[node.name] = (
                    node.lineno, getattr(node, "end_lineno", node.lineno), False
                )
    orig_lines = original_content.splitlines()
    model_lines = clean_code.splitlines()
    hunks: list[DiffHunk] = []
    for node in model_tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if node.name not in orig_map:
            continue
        start_l, end_l, is_method = orig_map[node.name]
        new_start = node.lineno - 1
        new_end = getattr(node, "end_lineno", len(model_lines))
        new_func_lines = model_lines[new_start:new_end]
        if is_method and new_func_lines:
            first = new_func_lines[0]
            if first and not first.startswith((" ", "\t")):
                return []
        hunks.append(DiffHunk(
            line=start_l,
            removed=orig_lines[start_l - 1 : end_l],
            added=new_func_lines,
        ))
    return hunks

def parse_diff(text: str, original_content: str = "") -> list[DiffHunk]:
    clean = _clean_model_output(text)
    if not clean:
        return []
    hunks = _parse_line_hunks(clean)
    if hunks:
        return hunks
    if original_content:
        hunks = _parse_ast_replacements(text, original_content)
        if hunks:
            return hunks
    return []

def apply_hunks(lines: list[str], hunks: list[DiffHunk]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    for hunk in sorted(hunks, key=lambda h: h.line, reverse=True):
        idx = hunk.line - 1
        if idx < 0 or idx >= len(lines):
            errors.append(f"@{hunk.line}: fora do arquivo")
            continue
        n_removed = len(hunk.removed)
        if n_removed > 0 and not hunk.added:
            lines = lines[:idx] + hunk.removed + lines[idx + n_removed:]
            continue
        actual = lines[idx:idx + n_removed] if n_removed > 0 else []
        if n_removed > 0 and [l.rstrip() for l in actual] != [l.rstrip() for l in hunk.removed]:
            errors.append(f"@{hunk.line}: conteúdo original não bate")
            continue
        lines = lines[:idx] + hunk.added + lines[idx + n_removed:]
    return lines, errors

def _line_ending(content: str) -> tuple[str, bool]:
    has_trailing = content.endswith(("\n", "\r\n"))
    return ("\r\n" if "\r\n" in content else "\n"), has_trailing

#============================================================================
# INFERÊNCIA
#============================================================================
def _infer_prompt(
    prompt: str,
    max_tokens: int,
    temperature: float,
    bridge=None,
) -> tuple[str, str | None]:
    """Chama o modelo. Se `bridge` for passado, reusa (sem shutdown)."""
    from engine.tools.server_client import is_server_online, query as server_query
    if is_server_online():
        s_resp = server_query(prompt, max_tokens=max_tokens)
        if not s_resp or s_resp.get("error"):
            err = s_resp.get("error") if s_resp else "servidor offline"
            return "", f"inferência no servidor falhou: {err}"
        return str(s_resp.get("output", "")).strip(), None
    own_bridge = bridge is None
    if own_bridge:
        from engine.core.llm_bridge import BridgeConfig, SiCDoxBridge
        cfg = BridgeConfig()
        cfg.temperature = temperature
        bridge = SiCDoxBridge(cfg)
    try:
        bridge._ensure_loaded()
        call_res = bridge._call_engine(prompt, max_tokens=max_tokens)
        return str(call_res.get("text", "")).strip(), None
    except Exception as exc:
        return "", f"inferência falhou: {exc}"
    finally:
        if own_bridge:
            try:
                bridge.shutdown()
            except Exception:
                pass

#============================================================================
#5: APLICAÇÃO COM FEEDBACK LOOP
#============================================================================
def _check_undefined_names(code: str) -> list[str]:
    """Detecta nomes usados mas não definidos no código Python.
    Retorna lista de mensagens de erro. Lista vazia = tudo OK.
    Usa AST para análise estática — não executa o código.
    """
    import ast
    import builtins
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return [f"SyntaxError: {e}"]
    builtins_set = set(dir(builtins))
    declared: set[str] = set()
    used: dict[str, int] = {}
    class _Visitor(ast.NodeVisitor):
        def visit_Import(self, node: ast.Import) -> None:
            for alias in node.names:
                declared.add(alias.asname or alias.name.split(".")[0])
            self.generic_visit(node)
        def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
            for alias in node.names:
                if alias.name == "*":
                    continue
                declared.add(alias.asname or alias.name)
            self.generic_visit(node)
        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            declared.add(node.name)
            for arg in [*node.args.args, *node.args.kwonlyargs, *node.args.posonlyargs]:
                declared.add(arg.arg)
            if node.args.vararg:
                declared.add(node.args.vararg.arg)
            if node.args.kwarg:
                declared.add(node.args.kwarg.arg)
            self.generic_visit(node)
        visit_AsyncFunctionDef = visit_FunctionDef
        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            declared.add(node.name)
            self.generic_visit(node)
        def visit_Assign(self, node: ast.Assign) -> None:
            for t in node.targets:
                for name in _extract_names(t):
                    declared.add(name)
            self.generic_visit(node)
        def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
            for name in _extract_names(node.target):
                declared.add(name)
            self.generic_visit(node)
        def visit_AugAssign(self, node: ast.AugAssign) -> None:
            for name in _extract_names(node.target):
                declared.add(name)
            self.generic_visit(node)
        def visit_For(self, node: ast.For) -> None:
            for name in _extract_names(node.target):
                declared.add(name)
            self.generic_visit(node)
        def visit_With(self, node: ast.With) -> None:
            for item in node.items:
                if item.optional_vars:
                    for name in _extract_names(item.optional_vars):
                        declared.add(name)
            self.generic_visit(node)
        def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
            if node.name:
                declared.add(node.name)
            self.generic_visit(node)
        def visit_Global(self, node: ast.Global) -> None:
            for name in node.names:
                declared.add(name)
            self.generic_visit(node)
        def visit_Nonlocal(self, node: ast.Nonlocal) -> None:
            for name in node.names:
                declared.add(name)
            self.generic_visit(node)
        def visit_Name(self, node: ast.Name) -> None:
            if isinstance(node.ctx, ast.Load):
                used.setdefault(node.id, node.lineno)
            elif isinstance(node.ctx, (ast.Store, ast.Del)):
                declared.add(node.id)
            self.generic_visit(node)
        def visit_Attribute(self, node: ast.Attribute) -> None:
            self.generic_visit(node)
    def _extract_names(target: ast.AST) -> list[str]:
        names: list[str] = []
        if isinstance(target, ast.Name):
            names.append(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                names.extend(_extract_names(elt))
        elif isinstance(target, ast.Starred):
            names.extend(_extract_names(target.value))
        return names
    _Visitor().visit(tree)
    skip_names = {"self", "cls", "__name__", "_", "True", "False", "None"}
    issues: list[str] = []
    for name, lineno in sorted(used.items(), key=lambda x: x[1]):
        if name in declared or name in builtins_set or name in skip_names:
            continue
        if name.startswith("_"):
            continue
        issues.append(f"L{lineno}: nome possivelmente indefinido: '{name}'")
        if len(issues) >= 5:
            break
    return issues

def _apply_and_finalize(
    *,
    path: Path,
    content: str,
    hunks: list[DiffHunk],
    raw: str,
    t0: float,
    apply: bool,
    verify: bool,
    verify_ast: bool = False,
) -> tuple[DiffResult, str | None]:
    """
    Pipeline de aplicação compartilhado.
    Retorna (DiffResult, stderr) para permitir feedback loop (#5).
    """
    if not hunks:
        preview = (raw or "").strip()
        if len(preview) > 400:
            preview = preview[:400] + "\n[...truncado]"
        
        # NOVO: Tenta verificar se o código gerado tem erro de sintaxe
        clean_code = _clean_model_output(raw)
        syntax_err = None
        if clean_code:
            try:
                ast.parse(clean_code)
            except SyntaxError as e:
                syntax_err = f"SyntaxError na linha {e.lineno}: {e.msg}"
        
        if syntax_err:
            # Retorna o erro de sintaxe como sandbox_stderr para alimentar o feedback loop
            return DiffResult(
                success=False,
                raw_output=raw,
                errors=[syntax_err],
                elapsed_s=round(time.monotonic() - t0, 2),
            ), syntax_err

        return DiffResult(
            success=False,
            raw_output=raw,
            errors=[
                "Modelo gerou resposta, mas não foi possível extrair "
                "um patch ou função reconhecível.",
                f"--- raw_output do modelo ({len(raw)} chars) ---\n{preview}",
            ],
            elapsed_s=round(time.monotonic() - t0, 2),
        ), f"Não foi possível extrair patch. Raw: {preview}"

    def _norm(lines: list[str]) -> list[str]:
        return [re.sub(r"\s+", " ", l.strip()) for l in lines]

    if all(_norm(h.removed) == _norm(h.added) for h in hunks):
        return DiffResult(
            success=True,
            raw_output=raw,
            hunks=hunks,
            errors=[],
            elapsed_s=round(time.monotonic() - t0, 2),
            applied=False,
            no_op=True,
        ), None

    line_ending, has_trailing = _line_ending(content)
    lines = content.splitlines()
    new_lines, errors = apply_hunks(lines, hunks)
    applied = False
    sandbox_stderr = None

    # Verificação AST de nomes indefinidos (antes de aplicar)
    if verify_ast and not errors and new_lines != lines:
        new_content_preview = line_ending.join(new_lines)
        if has_trailing:
            new_content_preview += line_ending
        ast_issues = _check_undefined_names(new_content_preview)
        if ast_issues:
            errors.append("Verificação AST detectou nomes indefinidos:")
            errors.extend(f"  - {i}" for i in ast_issues)
            sandbox_stderr = "\n".join(ast_issues)
            return DiffResult(
                success=False,
                raw_output=raw,
                hunks=hunks,
                errors=errors,
                elapsed_s=round(time.monotonic() - t0, 2),
                applied=False,
            ), sandbox_stderr

    if apply and not errors and new_lines != lines:
        new_content = line_ending.join(new_lines)
        if has_trailing:
            new_content += line_ending
        try:
            backup_content = path.read_text(encoding="utf-8", errors="replace")
            bak_path = path.with_suffix(path.suffix + ".bak")
            bak_path.write_text(backup_content, encoding="utf-8")
            path.write_text(new_content, encoding="utf-8")
            applied = True
            if verify:
                from engine.tools.sandbox import run_in_sandbox
                sb_res = run_in_sandbox(new_content, timeout_s=5)
                if not sb_res.success:
                    sandbox_stderr = sb_res.stderr.strip()
                    errors.append(f"Sandbox falhou: {sandbox_stderr}")
                    path.write_text(backup_content, encoding="utf-8")
                    applied = False
        except OSError as exc:
            errors.append(f"escrita falhou: {exc}")

    return DiffResult(
        success=not errors,
        raw_output=raw,
        hunks=hunks,
        errors=errors,
        elapsed_s=round(time.monotonic() - t0, 2),
        applied=applied,
    ), sandbox_stderr

def generate_and_apply(
    file_path: Path | str,
    instruction: str,
    *,
    apply: bool = False,
    verify: bool = False,
    verify_ast: bool = False,
    consult: bool = False,
    max_tokens: int = 512,
    temperature: float = 0.2,
    model_alias: str | None = None,
    raw_output_override: str | None = None,
    symbol_mode: str = "off",
    hunks_override: list[DiffHunk] | None = None,
    max_retries: int = 2,
) -> DiffResult:
    t0 = time.monotonic()
    path = Path(file_path)
    if not path.exists():
        return DiffResult(success=False, errors=[f"arquivo não existe: {path}"])
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return DiffResult(success=False, errors=[f"leitura falhou: {exc}"])

    if model_alias:
        os.environ["ORN_MODEL_ALIAS"] = model_alias

    if hunks_override is not None:
        result, _ = _apply_and_finalize(
            path=path, content=content, hunks=hunks_override,
            raw=raw_output_override or "[surgical — hunks pré-computados]",
            t0=t0, apply=apply, verify=False, verify_ast=verify_ast,
        )
        result.attempts = 1
        return result

    if raw_output_override is not None:
        hunks = parse_diff(raw_output_override, original_content=content)
        result, _ = _apply_and_finalize(
            path=path, content=content, hunks=hunks, raw=raw_output_override,
            t0=t0, apply=apply, verify=verify, verify_ast=verify_ast,
        )
        result.attempts = 1
        return result

    from engine.tools.server_client import is_server_online
    shared_bridge = None
    if not is_server_online():
        try:
            from engine.core.llm_bridge import BridgeConfig, SiCDoxBridge
            cfg = BridgeConfig()
            cfg.temperature = temperature
            shared_bridge = SiCDoxBridge(cfg)
        except Exception:
            shared_bridge = None

    surgical_trace: dict | None = None

    try:
        if symbol_mode in ("auto", "on"):
            surgical_trace = {}
            surgical = _try_surgical_path(
                path=path, content=content, instruction=instruction,
                symbol_mode=symbol_mode, max_tokens=max_tokens,
                temperature=temperature, t0=t0,
                bridge=shared_bridge,
                trace=surgical_trace,
            )
            if isinstance(surgical, DiffResult):
                surgical.attempts = 1
                return surgical
            if isinstance(surgical, list):
                result, _ = _apply_and_finalize(
                    path=path, content=content, hunks=surgical,
                    raw="[surgical — bloco Python substituído]",
                    t0=t0, apply=apply, verify=False, verify_ast=verify_ast,
                )
                result.surgical_trace = surgical_trace
                result.attempts = 1
                return result

        context = ""
        if consult:
            try:
                from engine.tools.consult_bridge import ConsultBridge
                cb = ConsultBridge()
                if cb.is_available():
                    results = cb.search(instruction, limit=2)
                    if results:
                        context = cb.format_context(results, max_chars=1500)
            except Exception:
                pass

        last_raw = ""
        last_stderr = None
        for attempt in range(1, max_retries + 1):
            print(f"\n[DEBUG] Tentativa {attempt}/{max_retries}", flush=True)
            
            if attempt == 1:
                prompt = build_prompt(content, instruction, context=context)
            else:
                print(f"[DEBUG] Usando feedback: {last_stderr[:100] if last_stderr else 'None'}", flush=True)
                prompt = build_correction_prompt(
                    original_code=content,
                    failed_code=last_raw,
                    stderr=last_stderr or "Erro desconhecido",
                    instruction=instruction,
                )
            
            raw, infer_err = _infer_prompt(
                prompt, max_tokens, temperature, bridge=shared_bridge,
            )
            if infer_err:
                res = DiffResult(
                    success=False,
                    errors=[infer_err],
                    elapsed_s=round(time.monotonic() - t0, 2),
                )
                res.surgical_trace = surgical_trace
                res.attempts = attempt
                return res
            
            last_raw = raw
            hunks = parse_diff(raw, original_content=content)
            result, sandbox_stderr = _apply_and_finalize(
                path=path, content=content, hunks=hunks, raw=raw,
                t0=t0, apply=apply, verify=verify, verify_ast=verify_ast,
            )
            result.surgical_trace = surgical_trace
            result.attempts = attempt
            
            print(f"[DEBUG] result.success={result.success}, sandbox_stderr={bool(sandbox_stderr)}", flush=True)
            
            if result.success or attempt == max_retries:
                return result
            
            # Feedback loop: se verify ou verify_ast falharam, usar stderr como feedback
            if (verify or verify_ast) and sandbox_stderr:
                print(f"[DEBUG] Continuando loop com feedback", flush=True)
                last_stderr = sandbox_stderr
            elif sandbox_stderr:
                # NOVO: Se há sandbox_stderr (mesmo sem verify), continua o loop
                print(f"[DEBUG] Continuando loop com feedback (parser falhou)", flush=True)
                last_stderr = sandbox_stderr
            else:
                print(f"[DEBUG] Retornando sem retry", flush=True)
                return result
        
        return result
    finally:
        if shared_bridge is not None:
            try:
                shared_bridge.shutdown()
            except Exception:
                pass

#============================================================================
# CAMINHO CIRÚRGICO (código existente, mantido)
#============================================================================
def _instruction_looks_symbolic(text: str) -> bool:
    """True se instrução menciona identificador que parece nome de símbolo."""
    if not text:
        return False
    try:
        from engine.tools.symbol_resolver import _STOPWORDS
    except ImportError:
        _STOPWORDS = frozenset()
    for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", text):
        low = t.lower()
        if low in _STOPWORDS:
            continue
        if t.startswith("_") and len(t) >= 4:
            return True
        if "_" in t and not t.startswith("__"):
            return True
        if re.search(r"[a-z][A-Z]", t):
            return True
    return False

def _try_surgical_path(
    *,
    path: Path,
    content: str,
    instruction: str,
    symbol_mode: str,
    max_tokens: int,
    temperature: float,
    t0: float,
    bridge=None,
    trace: dict | None = None,
) -> "DiffResult | list[DiffHunk] | None":
    """Tenta resolver símbolo e produzir patch cirúrgico."""
    import ast as _ast
    if trace is None:
        trace = {}
    trace["path"] = str(path)
    trace["instruction"] = instruction
    trace["symbol_mode"] = symbol_mode
    trace["matches_count"] = 0
    trace["resolved"] = None
    trace["resolved_file"] = None
    trace["resolved_lines"] = None
    trace["infer_raw_len"] = 0
    trace["infer_raw_preview"] = ""
    trace["outcome"] = "start"
    try:
        from engine.tools.symbol_indexer import load_or_build as _idx_load_or_build
        from engine.tools.symbol_resolver import (
            resolve, pick_best, source_snippet, format_matches,
        )
    except ImportError:
        trace["outcome"] = "import_error"
        return None
    try:
        index = _idx_load_or_build(path)
    except Exception as exc:
        trace["outcome"] = "index_error"
        trace["error"] = str(exc)
        return None
    matches = resolve(instruction, index, scope=path)
    try:
        _target_resolved = Path(path).resolve()
    except OSError:
        _target_resolved = Path(path)
    matches = [
        m for m in matches
        if Path(m.file_path).resolve() == _target_resolved
    ]
    trace["matches_count"] = len(matches)
    trace["matches"] = [
        (m.symbol.name, round(m.score, 2), m.confidence)
        for m in matches
    ]
    best = pick_best(matches)
    if best is not None:
        trace["resolved"] = best.symbol.name
        trace["resolved_file"] = str(best.file_path)
        trace["resolved_lines"] = (best.symbol.start_line, best.symbol.end_line)
    if best is None or best.confidence != "high":
        if best is None:
            trace["outcome"] = "no_match"
        else:
            trace["outcome"] = f"low_confidence_{best.confidence}"
        if symbol_mode == "on":
            if best is None:
                err_lines = [
                    f"Não identifiquei símbolo-alvo em: '{instruction}'",
                    "Candidatos próximos:",
                    format_matches(matches[:5]) if matches else "  (nenhum)",
                ]
            else:
                err_lines = [
                    f"Match com confiança apenas '{best.confidence}': "
                    f"{best.symbol.name} (score={best.score:.2f})",
                    "Sugestões:",
                    "  • reformule com o nome exato (ex: 'em validar_output')",
                    "  • ou reescreva para aumentar a confiança do match",
                ]
            return DiffResult(
                success=False,
                errors=err_lines,
                elapsed_s=round(time.monotonic() - t0, 2),
                surgical_trace=trace,
            )
        if best is None and _instruction_looks_symbolic(instruction):
            trace["outcome"] = "symbol_not_in_target"
            return DiffResult(
                success=False,
                errors=[
                    f"Instrução menciona símbolo não encontrado em '{path.name}'.",
                    f"  Símbolo citado: {instruction}",
                    "Use `orn grep <nome>` para localizar o arquivo correto.",
                    "Ou reescreva a instrução sem referência a símbolo específico.",
                ],
                elapsed_s=round(time.monotonic() - t0, 2),
                surgical_trace=trace,
            )
        if best is not None:
            return DiffResult(
                success=False,
                errors=[
                    f"Símbolo '{best.symbol.name}' encontrado, mas "
                    f"confiança apenas '{best.confidence}' "
                    f"(score={best.score:.2f}).",
                    "Fallback whole-file é perigoso no Qwen 0.5B.",
                    "Sugestões:",
                    "  • reformule com o nome exato do símbolo",
                    "  • ou use --symbol para forçar o cirúrgico",
                ],
                elapsed_s=round(time.monotonic() - t0, 2),
                surgical_trace=trace,
            )
        return None
    n_lines = best.symbol.end_line - best.symbol.start_line + 1
    trace["resolved_lines_count"] = n_lines
    snippet = source_snippet(best.symbol, path)
    trace["snippet_chars"] = len(snippet)
    if not snippet.strip():
        trace["outcome"] = "empty_snippet"
        return None
    # Template determinístico
    try:
        from engine.tools.fix_templates import apply_template
        tpl = apply_template(
            instruction=instruction,
            snippet=snippet,
            symbol_name=best.symbol.name,
            symbol_kind=best.symbol.kind,
            start_line=best.symbol.start_line,
        )
    except Exception as exc:
        tpl = None
        trace["template_error"] = str(exc)
    if tpl is not None:
        trace["outcome"] = f"ok_template_{tpl.name}"
        trace["template_description"] = tpl.description
        snippet_lines = snippet.splitlines()
        new_lines = tpl.new_code.rstrip("\n").splitlines()
        trace["hunks_count"] = 1
        trace["added_lines"] = len(new_lines)
        trace["removed_lines"] = len(snippet_lines)
        return [DiffHunk(
            line=best.symbol.start_line,
            removed=snippet_lines,
            added=new_lines,
        )]
    # Limite de tamanho
    if n_lines > 100:
        trace["outcome"] = "symbol_too_large"
        if symbol_mode == "on":
            return DiffResult(
                success=False,
                errors=[
                    f"Símbolo {best.symbol.name} tem {n_lines} linhas (>100).",
                    "Cirúrgico não escala para símbolos grandes no Qwen 0.5B.",
                    "Sugestões:",
                    f"  • refatore {best.symbol.name} em subfunções < 60 linhas",
                    "  • ou reformule com template "
                    "(docstring, comentário no topo, rename)",
                    "  • ou use `orn fix <arquivo>` sem --symbol (whole-file)",
                ],
                elapsed_s=round(time.monotonic() - t0, 2),
                surgical_trace=trace,
            )
        return None
    surgical_max = min(1024, max(256, n_lines * 6 + 128))
    trace["surgical_max_tokens"] = surgical_max
    prompt = build_prompt_surgical(
        snippet, best.symbol.name, best.symbol.kind, instruction,
        start_line=best.symbol.start_line,
        end_line=best.symbol.end_line,
    )
    trace["prompt_chars"] = len(prompt)
    raw, err = _infer_prompt(prompt, surgical_max, temperature, bridge=bridge)
    if err:
        trace["outcome"] = "infer_error"
        trace["infer_error"] = err
        if symbol_mode == "on":
            return DiffResult(
                success=False,
                errors=[f"(surgical) {err}"],
                elapsed_s=round(time.monotonic() - t0, 2),
                surgical_trace=trace,
            )
        return None
    trace["infer_raw_len"] = len(raw or "")
    trace["infer_raw_preview"] = (raw or "")[:800]
    # Guard A: regurgitação de template
    if raw:
        _REP_MARKERS = ("linha antiga", "linha nova", "Devolva o patch")
        _rep_hit = any(m in raw for m in _REP_MARKERS)
        if not _rep_hit:
            _rep_hit = bool(re.search(r"^@[A-Za-z]", raw.strip(), re.MULTILINE))
        if _rep_hit:
            trace["outcome"] = "model_regurgitated_template"
            return DiffResult(
                success=False,
                raw_output=raw,
                errors=[
                    "Modelo (Qwen 0.5B) copiou o template do prompt em vez "
                    "de produzir um diff real.",
                    "Limitação do modelo — não é bug do sistema.",
                    "Sugestões:",
                    "  • use templates determinísticos "
                    "(docstring, comentário no topo, rename)",
                    "  • para símbolos pequenos, tente reformular a instrução",
                ],
                elapsed_s=round(time.monotonic() - t0, 2),
                surgical_trace=trace,
            )
    # parse_diff (@N) prioritário
    diff_hunks = parse_diff(raw, original_content=content)
    if diff_hunks:
        s_start = best.symbol.start_line
        s_end = best.symbol.end_line
        in_range = all(s_start <= h.line <= s_end for h in diff_hunks)
        if in_range:
            trace["outcome"] = "ok_diff_format"
            trace["hunks_count"] = len(diff_hunks)
            trace["added_lines"] = sum(len(h.added) for h in diff_hunks)
            trace["removed_lines"] = sum(len(h.removed) for h in diff_hunks)
            return diff_hunks
        trace["outcome"] = "hunk_outside_symbol"
        trace["hunk_out_of_range"] = [
            (h.line, s_start, s_end) for h in diff_hunks
        ]
        if symbol_mode == "on":
            return DiffResult(
                success=False,
                raw_output=raw,
                errors=[
                    f"Modelo gerou @N fora do range do símbolo "
                    f"({s_start}-{s_end}). Provável alucinação.",
                    "Use -v para ver o raw.",
                ],
                elapsed_s=round(time.monotonic() - t0, 2),
                surgical_trace=trace,
            )
        return None
    # Fallback: bloco Python
    trace["diff_format_failed"] = True
    new_code = _extract_python_block(raw)
    if not new_code:
        trace["outcome"] = "no_patch_no_block"
        if symbol_mode == "on":
            return DiffResult(
                success=False,
                raw_output=raw,
                errors=[
                    "Modelo (surgical) não retornou nem patch @N "
                    "nem bloco Python reconhecível.",
                    "Use -v para ver o raw.",
                ],
                elapsed_s=round(time.monotonic() - t0, 2),
                surgical_trace=trace,
            )
        return None
    try:
        _ast.parse(new_code)
    except SyntaxError as exc:
        trace["outcome"] = "syntax_error"
        trace["syntax_error"] = str(exc)
        if symbol_mode == "on":
            return DiffResult(
                success=False,
                raw_output=raw,
                errors=[f"Modelo retornou código inválido: {exc}"],
                elapsed_s=round(time.monotonic() - t0, 2),
                surgical_trace=trace,
            )
        return None
    ratio = len(new_code.strip()) / max(1, len(snippet.strip()))
    trace["output_ratio"] = round(ratio, 3)
    if ratio < 0.30 and n_lines > 3:
        trace["outcome"] = "guard_c_ratio"
        if symbol_mode == "on":
            return DiffResult(
                success=False,
                raw_output=raw,
                errors=[
                    f"Modelo retornou apenas {int(ratio*100)}% do tamanho "
                    f"original de '{best.symbol.name}' ({n_lines} linhas). "
                    "Provável truncamento — tente instrução mais específica."
                ],
                elapsed_s=round(time.monotonic() - t0, 2),
                surgical_trace=trace,
            )
        return None
    trace["outcome"] = "ok_block_format"
    snippet_lines = snippet.splitlines()
    new_lines = new_code.rstrip("\n").splitlines()
    trace["hunks_count"] = 1
    trace["added_lines"] = len(new_lines)
    trace["removed_lines"] = len(snippet_lines)
    if best.symbol.kind == "method" and new_lines:
        if not new_lines[0].startswith((" ", "\t")):
            trace["outcome"] = "lost_method_indent"
            return DiffResult(
                success=False,
                raw_output=raw,
                errors=[f"Método `{best.symbol.name}` sem indent. Aplicar quebraria classe."],
                elapsed_s=round(time.monotonic() - t0, 2),
                surgical_trace=trace,
            )
    return [DiffHunk(
        line=best.symbol.start_line,
        removed=snippet_lines,
        added=new_lines,
    )]
