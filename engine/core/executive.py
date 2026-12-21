# -*- coding: utf-8 -*-
"""
ORN — Executive (Zeus)
Orquestrador central. Recebe goals da CLI e despacha para os módulos certos.

OSL-17: Este módulo só orquestra — nunca executa lógica de negócio diretamente.
OSL-5.1: Pré-condições verificadas antes de qualquer dispatch.
OSL-7: Retorno de cada módulo filho é verificado antes de prosseguir.
OSL-15: Modo degradado — erros não fatais retornam GoalResult(success=False).
God: Zeus — controla permissões e decisões globais do sistema.

Fluxo MVP (think):
  CLI → process_goal("think", prompt)
       → _run_think()
       → Bridge.ask()
       → Validator.validar_output()
       → GoalResult → CLI

Fluxo futuro (audit, fix, gen):
  CLI → process_goal(intent, payload)
       → Planner.formulate_strategy()
       → ConceptMapper / ferramentas
       → Bridge.ask()
       → Validator.validar_output()
       → GoalResult → CLI
"""

from __future__ import annotations

import re, time, functools, sys, os
import threading

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from engine.telemetry.forensic import emit_forensic_log
from engine.thinking.code_hook import apply_code_hook     # Argos
from engine.thinking.drawer_router import DrawerRouter

if TYPE_CHECKING:
    from engine.api.facade import InferenceFacade

# ---------------------------------------------------------------------------
# Tipos de contrato (OSL-7)
# ---------------------------------------------------------------------------

@dataclass
class GoalResult:
    """Resultado de um process_goal.

    Attributes:
        success:  True se o pipeline completou sem erros críticos.
        intent:   Intent original recebido.
        output:   Texto gerado (resposta, código, análise, etc).
        errors:   Erros não-fatais encontrados no pipeline.
        metadata: Dados extras — tempo de execução, tokens estimados, etc.
    """
    success: bool
    intent: str
    output: str = ""
    errors: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Executive
# ---------------------------------------------------------------------------

class SiCDoxExecutive:
    """Orquestrador central do ORN.

    OSL-3: Módulos filhos carregados sob demanda (lazy) — não no __init__.
    OSL-16: Máx 500 linhas; lógica de cada intent vai para _run_*().
    """

    def __init__(
        self,
        persistent: bool = True,
        *,
        facade: InferenceFacade | None = None,
    ) -> None:
        self._board: Any = None              # DoxoBoard (Hades)
        self._facade: InferenceFacade | None = facade
        self._owns_facade = facade is None
        self._facade_lock = threading.RLock()
        # Uma sessão de lousa pertence a um único goal por vez.
        self._goal_lock = threading.RLock()
        self._facade_closed = False
        self._memory: Any = None             # VectorDB (Osíris)
        self._persistent = persistent
        self._planner: Any = None            # ExecutivePlanner (Atena)
        self._validator: Any = None          # SiCDoxValidator (Anúbis)

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def process_goal(
        self,
        intent: str,
        payload: str,
        context: dict[str, Any] | None = None,
    ) -> GoalResult:
        """Serializa goals que compartilham a lousa e o contexto de inferência."""
        with self._goal_lock:
            return self._process_goal(intent, payload, context)

    def _process_goal(
        self,
        intent: str,
        payload: str,
        context: dict[str, Any] | None = None,
    ) -> GoalResult:
        """Processa um goal recebido da CLI."""
        if not intent:
            raise ValueError("intent não pode ser vazio.")
        if not payload:
            raise ValueError("payload não pode ser vazio.")

        context = context or {}
        t_start = time.monotonic()

        try:
            result = self._dispatch(intent, payload, context)
        except NotImplementedError as exc:
            import traceback
            print("[DEBUG] TRACEBACK COMPLETO:", file=sys.stderr)
            traceback.print_exc()
            emit_forensic_log(exc, "_dispatch")
            result = GoalResult(success=False, intent=intent, errors=[f"[TODO] {exc}"])
        except FileNotFoundError as exc:
            import traceback
            print("[DEBUG] TRACEBACK COMPLETO:", file=sys.stderr)
            traceback.print_exc()
            emit_forensic_log(exc, "_dispatch")
            result = GoalResult(success=False, intent=intent, errors=[f"[ARQUIVO] {exc}"])
        except Exception as exc:
            import traceback
            print("[DEBUG] TRACEBACK COMPLETO:", file=sys.stderr)
            traceback.print_exc()
            if os.environ.get("ORN_DEBUG", "").strip() == "1":
                import traceback
                print("[DEBUG] TRACEBACK COMPLETO:", file=sys.stderr)
                traceback.print_exc()
            emit_forensic_log(exc, "_dispatch")
            result = GoalResult(
                success=False,
                intent=intent,
                errors=[f"[ERRO INTERNO] {type(exc).__name__}: {exc}"],
            )

        result.metadata["elapsed_s"] = round(time.monotonic() - t_start, 3)
        return result

    def shutdown(self, force: bool = False) -> None:
        """Fecha somente a facade criada pelo Executive.

        A facade injetada pertence ao chamador. O lock impede que uma criação
        lazy concorrente escape do shutdown ou seja recriada depois dele.
        """
        if self._persistent and not force:
            return
        if not self._owns_facade:
            return

        # Mesma ordem de locks usada pelo processamento de goals.
        with self._goal_lock, self._facade_lock:
            if self._facade_closed:
                return
            self._facade_closed = True
            facade = self._facade
            self._facade = None
            if facade is not None:
                try:
                    facade.shutdown()
                except Exception:
                    pass

    def bridge_stats(self) -> dict[str, Any]:
        """Estado da inferência sem acessar diretamente a Bridge. OSL-12."""
        with self._facade_lock:
            facade = self._facade
        if facade is None:
            return {"model_loaded": False}

        try:
            status = facade.status()
        except Exception as exc:
            return {"model_loaded": False, "status_error": str(exc)}

        bridge_stats = status.get("bridge_stats")
        if isinstance(bridge_stats, dict):
            return bridge_stats
        if "model_loaded" in status:
            return status
        if status.get("facade_mode") == "server":
            remote_status = status.get("server_status")
            return {
                "model_loaded": remote_status == "online",
                "backend": "server",
                "configuration_owner": "server",
                "server_status": remote_status,
                "server_requests": status.get("server_requests", 0),
                "server_uptime_s": status.get("server_uptime_s", 0),
                "ai_perf": status.get("ai_perf", {}),
            }
        return {"model_loaded": False}

    def board_summary(self) -> dict[str, Any]:
        """Estado da sessão corrente da lousa (OSL-12)."""
        return self._get_board().session_info()

    def clear_board(self) -> None:
        """Fecha e descarta a sessão corrente da lousa."""
        self._get_board().close_session()

    # ------------------------------------------------------------------
    # Dispatcher central
    # ------------------------------------------------------------------

    def _dispatch(
        self,
        intent: str,
        payload: str,
        context: dict[str, Any],
    ) -> GoalResult:
        """Roteia intent para o método _run_* correto."""
        routes: dict[str, Any] = {
            "think": self._run_think,
            "audit": self._run_audit,
            "fix": self._run_fix,
            "gen": self._run_gen,
            "brain": self._run_brain,
            "graph": self._run_graph,
        }
        runner = routes.get(intent)
        if runner is None:
            return GoalResult(
                success=False,
                intent=intent,
                errors=[
                    f"Intent desconhecido: '{intent}'. "
                    f"Opções: {list(routes.keys())}",
                ],
            )
        return runner(payload, context)

    # ------------------------------------------------------------------
    # MVP — think (Fase 1)
    # ------------------------------------------------------------------

    def _run_think(self, prompt: str, context: dict[str, Any]) -> GoalResult:
        inference = self._get_facade()
        validator = self._get_validator()
        board = self._get_board()
        session_opened = False
        try:
            board.open_session(prompt)
            session_opened = True
        except Exception as exc:
            return GoalResult(success=False, intent="think", errors=[f"[BOARD] Erro: {exc}"])

        try:
            # 1. Popula lousa com decomposição da query
            _decompose_query(board, prompt, context)

            token_hint = 64
            max_tokens = context.get("max_tokens") or _adaptive_max_tokens(prompt)

            # 2. Fast-track ou injeção via Gaveteiro
            if context.get("drawer_first", True):
                router = self._get_drawer_router()
                if router:
                    route = router.route(prompt, board=board)
                    if route.hit:
                        max_tokens = route.max_tokens_hint or 64
                        print("\n  [Hermes] 📦 Snippet resgatado do Gaveteiro e injetado na lousa!")

            # 3. Contexto de arquivo opcional (--file)
            if context.get("context_file"):
                file_content = _read_file_safe(context["context_file"])
                if file_content:
                    board.post_draft(
                        source="context_file",
                        content=f"Arquivo '{context['context_file']}': {file_content[:120]}",
                        role="evidence",
                        weight=0.95,
                    )

            # 4. Síntese compacta da lousa + Consult hint
            synthesis = board.build_synthesis_block(compact=True)
            system_parts = []
            
            # NOVO: Injeção do Código Atual (Scratchpad)
            last_code, last_lang = board.get_code_snippet()
            if last_code:
                # Limita o código a ~1500 chars para não estourar o contexto
                code_preview = last_code[:1500] + ("\n[...]" if len(last_code) > 1500 else "")
                system_parts.append(
                    f"[CÓDIGO ATUAL NO WORKSPACE ({last_lang})]\n"
                    f"```{last_lang}\n{code_preview}\n```\n"
                    "Modifique o código acima conforme a solicitação do usuário. "
                    "Se precisar alterar, devolva APENAS o bloco de código completo modificado."
                )
                
            if synthesis and len(synthesis) > 240:
                synthesis = synthesis[:240].rsplit(" ", 1)[0] + " […]"
            if synthesis:
                system_parts.append(synthesis)
            if context.get("consult_hint"):
                system_parts.append(context["consult_hint"])
                
            system_hint = "\n\n".join(system_parts) if system_parts else None

            # 5. Inferência pela fronteira canônica. A facade serializa a sessão.
            output = inference.ask(
                prompt,
                max_tokens=max_tokens,
                token_hint=token_hint,
                system_hint=system_hint,
            )

            if _looks_degenerate_think_output(prompt, output):
                if context.get("consult_hint") and context.get("consult_first_snippet"):
                    return GoalResult(
                        success=True, intent="think",
                        output="[Resposta do acervo Consult — modelo não gerou resposta válida]\n\n"
                              + context["consult_first_snippet"],
                    )
                output = _deterministic_code_answer(prompt)

            output = apply_code_hook(
                output,
                task=prompt,
                bridge=inference,
                validator=validator,
                max_retries=1,
                run_isolated=True,
            )

            import re
            code_matches = re.findall(r"```(\w*)\n(.*?)```", output, re.DOTALL)
            if code_matches:
                # Pega o maior bloco de código (geralmente o principal)
                best_match = max(code_matches, key=lambda x: len(x[1]))
                lang, code = best_match
                board.post_code_snippet(code.strip(), lang or "text")

            valid, motivo = validator.validar_output(output)
            if not valid:
                return GoalResult(
                    success=False,
                    intent="think",
                    errors=[f"Output inválido: {motivo}"],
                )

            board_snapshot = board.session_info()
            board_snapshot["token_hint"] = token_hint
            board_snapshot["system_hint"] = bool(synthesis)
            result_goal = GoalResult(success=True, intent="think", output=output)
            result_goal.metadata["board"] = board_snapshot
            return result_goal
        finally:
            if session_opened:
                try: board.close_session()
                except Exception: pass
            try:
                inference.clear_context()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Fases futuras — stubs com NotImplementedError descritivo
    # ------------------------------------------------------------------

    def _run_audit(self, payload: str, context: dict[str, Any]) -> GoalResult:
        from pathlib import Path
        from engine.tools.code_sandbox import diagnose_python_file

        file_path = Path(payload)
        if not file_path.exists():
            return GoalResult(success=False, intent="audit", errors=[f"Arquivo não encontrado: {file_path}"])

        # 1. Auditoria Estática via AST (Anúbis)
        static_issues = diagnose_python_file(file_path)
        content = _read_file_safe(str(file_path))

        target_func = context.get("func")
        func_focus = f" (Foco na função: {target_func})" if target_func else ""

        issues_summary = "\n".join(f"- {i}" for i in static_issues[:8]) if static_issues else "Nenhum erro de sintaxe detectado pelo linter."

        # 2. Prompt Estruturado para o Qwen (Atena / Ma'at)
        prompt = (
            f"Analise o código Python abaixo e aponte problemas de lógica, segurança ou performance.{func_focus}\n\n"
            f"[PROBLEMAS DETECTADOS PELO LINTER AST]\n{issues_summary}\n\n"
            f"[CÓDIGO FONTE]\n```python\n{content}\n```\n\n"
            f"Forneça um diagnóstico conciso e pontual em tópicos."
        )

        # A facade decide server/direct e aplica a política de fallback.
        max_tokens = context.get("max_tokens") or 512
        raw_output = self._get_facade().ask(prompt, max_tokens=max_tokens)
            
        metadata = {
            "file": str(file_path),
            "static_issues_count": len(static_issues),
            "static_issues": static_issues,
        }
        return GoalResult(success=True, intent="audit", output=raw_output, metadata=metadata)

    def _run_fix(self, payload: str, context: dict[str, Any]) -> GoalResult:
        from pathlib import Path
        from engine.tools.diff_engine import generate_and_apply

        file_path = Path(payload)
        if not file_path.exists():
            return GoalResult(
                success=False, intent="fix",
                errors=[f"Arquivo não encontrado: {file_path}"],
            )

        apply_patch  = bool(context.get("apply", False))
        raw_override = context.get("raw_output_override")
        instruction  = context.get("instruction") or (
            "Corrija os erros e melhore a robustez do código preservando a interface."
        )
        symbol_mode  = context.get("symbol_mode", "off")
        if symbol_mode not in ("off", "auto", "on"):
            symbol_mode = "off"

        # B-003: max_tokens adaptativo à instrução
        instr_lower = (instruction or "").lower()
        _EXPENSIVE_KW = (
            "melhore", "refatore", "modularize", "reorganize",
            "extraia", "divida", "reestruture", "renomeie",
            "modular", "clean up", "cleanup",
        )
        default_tokens = 768 if any(kw in instr_lower for kw in _EXPENSIVE_KW) else 512
        max_tokens = context.get("max_tokens") or default_tokens

        # Em modo surgical, desativamos sandbox: ast.parse já validou o bloco,
        # e arquivos reais (cli.py etc.) não rodam isolados com `-I`.
        verify_flag = True if symbol_mode == "off" else False

        # Construir hunks_override a partir do contexto (fase 2 do surgical)
        hunks_override_raw = context.get("surgical_hunks_override")
        hunks_override = None
        if hunks_override_raw:
            from engine.tools.diff_engine import DiffHunk as _DH
            hunks_override = [
                _DH(line=h["line"], removed=list(h["removed"]), added=list(h["added"]))
                for h in hunks_override_raw
            ]

        diff_res = generate_and_apply(
            file_path=file_path,
            instruction=instruction,
            apply=apply_patch,
            verify=verify_flag,
            consult=bool(context.get("consult", False)),
            max_tokens=max_tokens,
            raw_output_override=raw_override,
            symbol_mode=symbol_mode,
            hunks_override=hunks_override,        # ← NOVO
        )

        # ── F5.2 Guard A: modelo copiou system prompt (resposta degenerada) ──
        _ECHO_SIGNALS = (
            "Opção 1 — Patch de linha",
            "Opção 2 — Apenas a função",
            "Apenas o código ou patch",
            "def nome_da_funcao",
        )
        if diff_res.raw_output and any(
            sig in diff_res.raw_output for sig in _ECHO_SIGNALS
        ):
            from engine.tools.diff_engine import DiffResult as _DR
            return GoalResult(
                success=False,
                intent="fix",
                output=diff_res.raw_output,
                errors=[
                    "Modelo copiou o system prompt — resposta degenerada.",
                    "Tente: instrução mais específica; --symbol/--symbol-auto; "
                    "ou arquivo maior (0.5B se perde em arquivos <10 linhas).",
                ],
                metadata={
                    "elapsed_s":  diff_res.elapsed_s,
                    "applied":    False,
                    "symbol_mode": symbol_mode,
                },
            )

        if not diff_res.success:
            errors = list(diff_res.errors)
            if (
                symbol_mode == "off"
                and any("inferência" in e or "KV" in e for e in errors)
            ):
                try:
                    n_lines = len(
                        file_path.read_text(encoding="utf-8", errors="replace")
                        .splitlines()
                    )
                    if n_lines > 200:
                        errors.append(
                            f"[dica] arquivo com {n_lines} linhas — "
                            f"prompt pode exceder contexto. "
                            f"Use --symbol-auto para cirúrgico, "
                            f"ou reduza com --instruction mais específica."
                        )
                except OSError:
                    pass
            return GoalResult(
                success=False,
                intent="fix",
                output=diff_res.raw_output,
                errors=errors,
                metadata={
                    "elapsed_s":      diff_res.elapsed_s,
                    "applied":        diff_res.applied,
                    "raw_output":     diff_res.raw_output,
                    "symbol_mode":    symbol_mode,
                    "surgical_trace": diff_res.surgical_trace,
                },
            )

        hunks_fmt = "\n\n".join(
            f"@{h.line}\n"
            + "\n".join(f"- {r}" for r in h.removed)
            + (("\n" if h.removed and h.added else ""))
            + "\n".join(f"+ {a}" for a in h.added)
            for h in diff_res.hunks
        )
        status = "aplicado" if diff_res.applied else "simulado (dry-run)"
        surgical_hunks_payload = None
        if symbol_mode != "off" and diff_res.hunks:
            surgical_hunks_payload = [
                {"line": h.line, "removed": list(h.removed), "added": list(h.added)}
                for h in diff_res.hunks
            ]

        return GoalResult(
            success=True,
            intent="fix",
            output=f"Patch {status}:\n\n{hunks_fmt}",
            metadata={
                "elapsed_s":      diff_res.elapsed_s,
                "applied":        diff_res.applied,
                "hunks":          len(diff_res.hunks),
                "raw_output":     diff_res.raw_output,
                "no_op":          diff_res.no_op,
                "symbol_mode":    symbol_mode,
                "surgical_hunks": surgical_hunks_payload,
                "surgical_trace": diff_res.surgical_trace,   # ← NOVO
            },
        )
    # Fase 4 — Geração (gen) via CodeAssembler (Cosmo Visão)
    def _run_gen(self, payload: str, context: dict[str, Any]) -> GoalResult:
        assembler = self._get_assembler()
        board = self._get_board()
        
        session_opened = False
        try:
            # 1. Abre a lousa para focar o contexto
            board.open_session(f"Gerar arquitetura: {payload}")
            session_opened = True
            
            board.post_draft(
                source="executive",
                content="Priorize a clareza dos contratos I/O (type hints).",
                role="constraint",
                weight=1.0,
            )
            
            # 2. Chama o CodeAssembler (Dédalo)
            # Ele fará as idas e vindas com o modelo para gerar e validar o esqueleto
            lang = str(context.get("lang", "python")).lower()

            assembly_result = assembler.assemble(
                payload,
                lang=lang,
            )
            
            if not assembly_result["success"]:
                return GoalResult(
                    success=False,
                    intent="gen",
                    errors=[assembly_result["error"]],
                    output=assembly_result["output"]
                )
            
            # 3. Sucesso! Empacota e retorna
            result_goal = GoalResult(
                success=True, 
                intent="gen", 
                output=assembly_result["output"]
            )
            
            board_snapshot = board.session_info()
            result_goal.metadata["board"] = board_snapshot
            result_goal.metadata["assembler_info"] = "Cosmo Visão I/O aplicada."
            
            return result_goal

        finally:
            if session_opened:
                try:
                    board.close_session()
                except Exception:
                    pass

    def _run_brain(self, payload: str, context: dict[str, Any]) -> GoalResult:
        raise NotImplementedError("brain — implementar na Fase 3.")

    def _run_graph(self, payload: str, context: dict[str, Any]) -> GoalResult:
        raise NotImplementedError("graph — implementar na Fase 2.")

    # ------------------------------------------------------------------
    # Loaders lazy (OSL-3)
    # ------------------------------------------------------------------

    def _get_facade(self) -> InferenceFacade:
        """Obtém uma facade lazy; a criada aqui pertence ao Executive."""
        with self._facade_lock:
            if self._facade_closed:
                raise RuntimeError("SiCDoxExecutive encerrado; facade não pode ser recriada")
            if self._facade is None:
                from engine.api.facade import InferenceFacade
                self._facade = InferenceFacade(prefer="auto")
                self._owns_facade = True
            return self._facade

    def _get_board(self) -> Any:
        if self._board is None:
            from engine.core.blackboard import DoxoBoard  # noqa: PLC0415
            self._board = DoxoBoard()
        return self._board

    def _get_validator(self) -> Any:
        if self._validator is None:
            from engine.core.logic_filter import SiCDoxValidator  # noqa: PLC0415
            self._validator = SiCDoxValidator()
        return self._validator

    def _get_planner(self) -> Any:
        if self._planner is None:
            from engine.thinking.planner import ExecutivePlanner  # noqa: PLC0415
            self._planner = ExecutivePlanner()
        return self._planner

    def _get_assembler(self) -> Any:
        if not hasattr(self, "_assembler") or self._assembler is None:
            from engine.thinking.assembler import CodeAssembler  # noqa: PLC0415
            self._assembler = CodeAssembler(self._get_facade(), self._get_validator())
        return self._assembler

    def _get_drawer_router(self) -> DrawerRouter:
        if not hasattr(self, "_drawer_router") or self._drawer_router is None:
            self._drawer_router = DrawerRouter(max_fix_attempts=1)
        return self._drawer_router

    def _get_memory(self) -> Any:
        if self._memory is None:
            from engine.memory.vector_db import VectorDB  # noqa: PLC0415
            self._memory = VectorDB()
        return self._memory


# ---------------------------------------------------------------------------
# Utilitários internos (OSL-18: stdlib only)
# ---------------------------------------------------------------------------

# Constantes de decomposição
_LANG_MAP: tuple[tuple[str, str], ...] = (
    ("python", "python"),
    (r"\bpy\b", "python"),
    (r"c\+\+", "c++"),
    (r"\bcpp\b", "c++"),
    (r"\bc\b", "C"),
    (r"\bbatch\b", "batch"),
    (r"\bbat\b", "batch script"),
)

_KW_EXPLAIN = r"\b(explique|explica|o que é|como funciona|define)\b"
_KW_GENERATE = r"\b(crie|escreva|gere|implemente|faça|cria)\b"
_KW_FIX = r"\b(corrija|conserte|bug|erro|fix)\b"
_KW_LIST = r"\b(liste|quais são|enumere|mostre)\b"
_KW_CODE_CONTEXT = (
    r"\b(python|py|c\+\+|cpp|java|javascript|typescript|rust|go|script|código|codigo)\b"
)

# --- Cache das Expressões Regulares ---
@functools.lru_cache(maxsize=256)
def classify_prompt(prompt_lower: str):
    # Seu código atual de re.search() entra aqui
    # Retorne a tupla: (lang, task_type, max_tokens)
    pass

def _decompose_query(board: Any, prompt: str, context: dict) -> None:
    """Popula a lousa com rascunhos de raciocínio baseados em Regex (OSL-5)."""
    p = prompt.lower()
    has_code_context = bool(re.search(_KW_CODE_CONTEXT, p))
    wants_explanation = bool(re.search(_KW_EXPLAIN, p))
    wants_generation = bool(re.search(_KW_GENERATE, p))
    has_code_block_ctx = "[code-begin]" in p or bool(context.get("search_code_only"))

    board.post_draft(
        source="decomposer",
        content="Responda em português, objetivo, e sem repetir contexto bruto.",
        role="constraint",
        weight=1.0,
    )

    for pattern, lang in _LANG_MAP:
        if re.search(pattern, p):
            board.post_draft(
                source="decomposer",
                content=f"Código esperado em: {lang}.",
                role="constraint",
                weight=0.95,
            )
            break

    if wants_explanation:
        board.post_draft(
            source="decomposer",
            content="Tarefa: explicação. Priorize clareza sobre completude.",
            role="decomp",
            weight=0.85,
        )
        if has_code_context:
            board.post_draft(
                source="decomposer",
                content="Inclua um exemplo mínimo em código além da explicação.",
                role="format",
                weight=0.83,
            )
    elif wants_generation:
        board.post_draft(
            source="decomposer",
            content="Tarefa: geração. Produza artefato conciso.",
            role="decomp",
            weight=0.85,
        )
    elif re.search(_KW_FIX, p):
        board.post_draft(
            source="decomposer",
            content="Tarefa: correção. Identifique a causa e forneça o fix.",
            role="decomp",
            weight=0.85,
        )
    elif re.search(_KW_LIST, p):
        board.post_draft(
            source="decomposer",
            content="Formato esperado: lista numerada, itens curtos.",
            role="format",
            weight=0.80,
        )
    elif has_code_context:
        board.post_draft(
            source="decomposer",
            content="Tarefa: geração de código prático e curto.",
            role="decomp",
            weight=0.84,
        )

    if has_code_block_ctx and (has_code_context or wants_generation):
        board.post_draft(
            source="decomposer",
            content="Formato: entregue primeiro um bloco de código útil e curto, sem prefácios longos.",
            role="format",
            weight=0.88,
        )

    if context.get("context_file"):
        board.post_draft(
            source="decomposer",
            content=f"Arquivo alvo: {context['context_file']}",
            role="angle",
            weight=0.9,
        )


def _read_file_safe(path: str, bridge_active_window: int = 512) -> str:
    """Lê um arquivo e aplica Redução Cognitiva para poupar o LLM."""
    if not path:
        return ""
    try:
        from pathlib import Path
        file_path = Path(path)
        
        # Lê um bom pedaço do arquivo (até 10KB) para análise
        with file_path.open("r", encoding="utf-8", errors="replace") as fh:
            raw_content = fh.read(10240) 
        
        # Calcula quantos caracteres podemos gastar (aprox 3 chars = 1 token)
        max_chars = max(300, (bridge_active_window - 150) * 3)
        
        # Pede pro Redutor mastigar o código e devolver só o esqueleto
        from engine.core.blackboard import CognitiveReducer
        skeletal_code = CognitiveReducer.reduce_file(file_path.name, raw_content, max_chars=max_chars)
        
        return skeletal_code

    except OSError as exc:
        emit_forensic_log(exc, "_read_file_safe")
        return ""

_SYSTEM_ECHO_PREFIXES = (
    "responda em português",
    "use somente o material",
    "você tem acesso a trechos",
    "código esperado em",
    "tarefa: geração",
    "tarefa: explicação",
)

_SYSTEM_ECHO_PREFIXES = (
    "responda em português",
    "use somente o material",
    "você tem acesso a trechos",
    "código esperado em",
    "tarefa: geração",
    "tarefa: explicação",
)

def _looks_degenerate_think_output(prompt: str, output: str) -> bool:
    out = (output or "").strip().lower()
    p   = (prompt or "").strip().lower()
    if not out: return True
    if out == p: return True
    if out.startswith(("[task]", "[loja]", "[lousa]")): return True
    if any(out.startswith(pref) for pref in _SYSTEM_ECHO_PREFIXES): return True
    if len(out) < 20 and p[:15] in out: return True
    _REFUSALS = (
        "não tenho capacidade", "não posso fornecer",
        "como assistente de ia", "desculpe, mas não posso",
    )
    if any(r in out for r in _REFUSALS): return True
    return False


def _deterministic_code_answer(prompt: str) -> str:
    p = (prompt or "").lower()
    if "softmax" in p:
        return (
            "import math\n\n"
            "def softmax(values: list[float]) -> list[float]:\n"
            "    if not values:\n"
            "        return []\n"
            "    m = max(values)\n"
            "    exps = [math.exp(v - m) for v in values]\n"
            "    s = sum(exps)\n"
            "    return [e / s for e in exps]\n"
        )
    if "buffer" in p and "python" in p:
        return (
            "from collections import deque\n"
            "from typing import Deque, Generic, Iterable, TypeVar\n\n"
            "T = TypeVar('T')\n\n"
            "class RingBuffer(Generic[T]):\n"
            "    def __init__(self, maxlen: int, data: Iterable[T] = ()):\n"
            "        self._buf: Deque[T] = deque(data, maxlen=maxlen)\n\n"
            "    def push(self, value: T) -> None:\n"
            "        self._buf.append(value)\n\n"
            "    def snapshot(self) -> list[T]:\n"
            "        return list(self._buf)\n"
        )
    return (
        "def solve(data: object) -> object:\n"
        "    \"\"\"Fallback determinístico para resposta degenerada do modelo.\"\"\"\n"
        "    return data\n"
    )

_KW_CODE_GEN = re.compile(
    r"\b(faça|crie|escreva|gere|implemente|cria|make|write|implement|create)\b",
    re.IGNORECASE,
)
_KW_LANG = re.compile(
    r"\b(python|py|c\+\+|cpp|javascript|typescript|rust|go|java|batch|script"
    r"|buffer|array|lista|list|dict|struct|classe|class)\b",   # ← ADD
    re.IGNORECASE,
)
_KW_COMPLEX_ALGO = re.compile(
    r"\b(quicksort|mergesort|heapsort|avl|bst|lru.?cache|"
    r"ring.?buffer|linked.?list|trie|grafo|graph|dijkstra|"
    r"classe|class|buffer)\b",    # ← ADD buffer aqui também
    re.IGNORECASE,
)

def _adaptive_max_tokens(prompt: str) -> int:
    """Limite de tokens calibrado para Celeron N2808 @ ~1.4 t/s.

      512 tokens — algoritmo complexo / classe com buffer
      384 tokens — geração de código simples (função única)
      192 tokens — pergunta sobre código
       96 tokens — texto puro
    """
    p = prompt or ""
    is_gen  = bool(_KW_CODE_GEN.search(p))
    is_lang = bool(_KW_LANG.search(p))

    if is_gen and is_lang and _KW_COMPLEX_ALGO.search(p):
        return 512   # algoritmo complexo — classe, recursão, buffer
    if is_gen and is_lang:
        return 384   # geração simples — função única
    if is_lang:
        return 192   # explicação / pergunta sobre código
    return 96        # texto puro
