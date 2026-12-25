# -*- coding: utf-8 -*-
# engine/training/error_harvest.py
"""
ErrorHarvest — colhe erros do modelo verificados na sandbox e vira dataset.

Loop (treinar onde o modelo erra):
  1. Código candidato passa pelo lint AST (barato; SyntaxError nem sobe a VM).
  2. Sandbox executa código + testes (asserts) -> (ok, feedback).
  3. Passou  -> amostra de replay (retenção; mistura no treino).
     Falhou  -> correção via ground_truth conhecido ou corrector(task, code, fb).
                A correção roda de novo na sandbox; só entra no dataset se passar.
  4. Saída train.jsonl/val.jsonl em ChatML (compatível com train.py).

RunnerFn tem a mesma assinatura de engine.tasks.sandbox_step:
    (code, args, timeout) -> (ok, stdout, stderr)
Runner default usa SandboxController (QEMU/Alpine); em testes, injete um fake.

Uso (CLI):
  python -m engine.training.error_harvest --input itens.jsonl --name orn_errors
  # itens.jsonl: {"task": "...", "code": "...", "tests": "assert ...",
  #               "ground_truth": "...", "source": "..."}

God: Anúbis (verificação) + Deméter (colheita).
OSL-4:  funções <=60 linhas.
OSL-15: item/runner com falha -> contado e skipado, nunca derruba a colheita.
OSL-17: só colhe e grava dataset; treino fica em train.py.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from engine.tools.code_sandbox import lint_python_text

_PROCESSED_DIR = Path("data") / "processed"
_FEEDBACK_MAX  = 3000
_MIN_SUFFICIENT = 100

FIX_SYSTEM_PROMPT = (
    "Você é um assistente de correção de código Python. Responda em português. "
    "Receba a tarefa, o código com bug e o erro observado. "
    "Responda apenas com o código Python corrigido, completo e executável."
)
REPLAY_SYSTEM_PROMPT = (
    "Você é um assistente de programação Python. Responda em português. "
    "Responda apenas com o código Python completo e executável."
)

RunnerFn = Callable[[str, list[str], int], tuple[bool, str, str]]
CorrectorFn = Callable[[str, str, str], "str | None"]

_RE_EXC = re.compile(r"\b([A-Z][A-Za-z0-9_]*(?:Error|Exception))\b")
_RE_TIMEOUT = re.compile(
    r"timed out|excedeu o tempo|loop infinito|infinite loop|\bKilled\b|\bTerminated\b",
    re.IGNORECASE,
)


@dataclass
class HarvestItem:
    task:         str
    code:         str
    tests:        str = ""   # asserts anexados ao código na verificação
    ground_truth: str = ""   # correção conhecida (ex.: bug sintético do diff_gen)
    source:       str = ""


@dataclass
class HarvestConfig:
    name:         str
    out_root:     Path = _PROCESSED_DIR
    timeout_s:    int = 30
    replay_ratio: float = 0.2   # replays mantidos por amostra de fix
    split_ratio:  float = 0.9
    seed:         int = 42


@dataclass
class HarvestResult:
    success:    bool
    output_dir: Path | None = None
    stats:      dict = field(default_factory=dict)
    errors:     list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Verificação
# ---------------------------------------------------------------------------

def _default_runner(code: str, args: list[str], timeout: int) -> tuple[bool, str, str]:
    from engine.tools.sandbox_controller import SandboxController
    r = SandboxController().run(code, args=args, timeout=timeout, lang="python")
    return bool(r.success), r.stdout or "", r.stderr or ""


def _syntax_feedback(code: str) -> str | None:
    """Gate barato: só SyntaxError bloqueia a ida à sandbox (lint é heurístico)."""
    try:
        issues = lint_python_text(code)
    except Exception:
        return None
    syntax = [i for i in issues if "SyntaxError" in i]
    return "\n".join(syntax) if syntax else None


def _format_feedback(out: str, err: str) -> str:
    parts = []
    if (out or "").strip():
        parts.append("[STDOUT]\n" + out.strip())
    if (err or "").strip():
        parts.append("[STDERR]\n" + err.strip())
    fb = "\n".join(parts) if parts else "(sandbox sem output)"
    if len(fb) > _FEEDBACK_MAX:
        fb = fb[:_FEEDBACK_MAX] + "\n[... truncado]"
    return fb


def _run_verified(
    code: str, tests: str, runner: RunnerFn, timeout: int,
) -> tuple[bool, str]:
    syntax = _syntax_feedback(code)
    if syntax:
        return False, syntax
    full = code if not tests.strip() else code.rstrip() + "\n\n" + tests.strip()
    try:
        ok, out, err = runner(full, [], timeout)
    except Exception as exc:
        return False, f"sandbox exceção: {type(exc).__name__}: {exc}"
    return bool(ok), _format_feedback(out, err)


def _classify_error(feedback: str) -> str:
    if _RE_TIMEOUT.search(feedback):
        return "Timeout"
    matches = _RE_EXC.findall(feedback)
    if matches:
        return matches[-1]
    return "Runtime"


# ---------------------------------------------------------------------------
# Amostras
# ---------------------------------------------------------------------------

def _user_content(item: HarvestItem, feedback: str | None = None) -> str:
    parts = [f"Tarefa: {item.task}"]
    if feedback is not None:
        parts.append(f"Código com bug:\n```python\n{item.code}\n```")
    if item.tests.strip():
        parts.append(
            f"Testes que o código deve passar:\n```python\n{item.tests.strip()}\n```"
        )
    if feedback is not None:
        parts.append(f"Erro observado:\n{feedback}")
    return "\n\n".join(parts)


def _fix_sample(item: HarvestItem, feedback: str, fixed: str) -> dict:
    return {
        "messages": [
            {"role": "system", "content": FIX_SYSTEM_PROMPT},
            {"role": "user", "content": _user_content(item, feedback)},
            {"role": "assistant", "content": fixed.strip()},
        ],
        "kind": "fix",
        "error_type": _classify_error(feedback),
        "source": item.source,
    }


def _replay_sample(item: HarvestItem) -> dict:
    return {
        "messages": [
            {"role": "system", "content": REPLAY_SYSTEM_PROMPT},
            {"role": "user", "content": _user_content(item)},
            {"role": "assistant", "content": item.code.strip()},
        ],
        "kind": "replay",
        "error_type": "",
        "source": item.source,
    }


def _process_item(
    item: HarvestItem, cfg: HarvestConfig,
    runner: RunnerFn, corrector: CorrectorFn | None,
) -> tuple[str, dict | None, str]:
    """Retorna (outcome, amostra, error_type).

    outcome: replay | fix | failed | discarded | invalid.
    """
    if not item.task.strip() or not item.code.strip():
        return "invalid", None, ""
    ok, feedback = _run_verified(item.code, item.tests, runner, cfg.timeout_s)
    if ok:
        return "replay", _replay_sample(item), ""
    etype = _classify_error(feedback)
    fixed = item.ground_truth if item.ground_truth.strip() else None
    if fixed is None and corrector is not None:
        try:
            fixed = corrector(item.task, item.code, feedback)
        except Exception:
            fixed = None
    if not fixed or not fixed.strip():
        return "failed", None, etype
    ok_fix, _ = _run_verified(fixed, item.tests, runner, cfg.timeout_s)
    if not ok_fix:
        return "discarded", None, etype
    return "fix", _fix_sample(item, feedback, fixed), etype


def _dedup(samples: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out: list[dict] = []
    for s in samples:
        key = json.dumps(s["messages"], ensure_ascii=False, sort_keys=True)
        h = hashlib.sha256(key.encode("utf-8")).hexdigest()
        if h in seen:
            continue
        seen.add(h)
        out.append(s)
    return out


# ---------------------------------------------------------------------------
# Colheita + escrita
# ---------------------------------------------------------------------------

def harvest(
    items: list[HarvestItem], cfg: HarvestConfig,
    runner: RunnerFn | None = None, corrector: CorrectorFn | None = None,
) -> HarvestResult:
    runner = runner or _default_runner
    counts = {"items": 0, "invalid": 0, "passed": 0, "failed": 0,
              "fixed_verified": 0, "fix_discarded": 0}
    by_error: dict[str, int] = {}
    fixes: list[dict] = []
    replays: list[dict] = []

    for item in items:
        counts["items"] += 1
        outcome, sample, etype = _process_item(item, cfg, runner, corrector)
        if outcome == "invalid":
            counts["invalid"] += 1
            continue
        if outcome == "replay":
            counts["passed"] += 1
            replays.append(sample)
            continue
        counts["failed"] += 1
        by_error[etype] = by_error.get(etype, 0) + 1
        if outcome == "fix":
            counts["fixed_verified"] += 1
            fixes.append(sample)
        elif outcome == "discarded":
            counts["fix_discarded"] += 1

    fixes = _dedup(fixes)
    replays = _dedup(replays)
    rng = random.Random(cfg.seed)
    keep = (len(replays) if not fixes
            else min(len(replays), int(len(fixes) * cfg.replay_ratio)))
    kept = replays if keep >= len(replays) else rng.sample(replays, keep)
    samples = fixes + kept
    stats = {**counts, "replay_kept": len(kept),
             "by_error_type": by_error, "total": len(samples)}
    if not samples:
        return HarvestResult(False, None, stats,
                             ["nenhuma amostra verificada gerada"])

    out_dir = Path(cfg.out_root) / cfg.name
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n_train, n_val = _split_write(out_dir, samples, cfg)
    stats["train"], stats["val"] = n_train, n_val
    manifest = _manifest(cfg, stats, files)
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return HarvestResult(True, out_dir, stats, [])


def _split_write(
    out_dir: Path, samples: list[dict], cfg: HarvestConfig,
) -> tuple[dict, int, int]:
    shuffled = list(samples)
    random.Random(cfg.seed).shuffle(shuffled)
    n_train = max(1, int(len(shuffled) * cfg.split_ratio))
    train, val = shuffled[:n_train], shuffled[n_train:]
    for fname, rows in (("train.jsonl", train), ("val.jsonl", val)):
        with (out_dir / fname).open("w", encoding="utf-8", newline="\n") as fh:
            for s in rows:
                fh.write(json.dumps(s, ensure_ascii=False) + "\n")
    files = {
        "train_jsonl": str(out_dir / "train.jsonl"),
        "val_jsonl":   str(out_dir / "val.jsonl"),
    }
    return files, len(train), len(val)


def _manifest(cfg: HarvestConfig, stats: dict, files: dict) -> dict:
    total = stats.get("total", 0)
    return {
        "name":       cfg.name,
        "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "mode":       "error_harvest",
        "config": {
            "timeout_s":    cfg.timeout_s,
            "replay_ratio": cfg.replay_ratio,
            "split_ratio":  cfg.split_ratio,
            "seed":         cfg.seed,
        },
        "stats":      stats,
        "files":      files,
        "sufficient": total >= _MIN_SUFFICIENT,
        "warning":    None if total >= _MIN_SUFFICIENT
                      else f"dataset com {total} amostra(s) (<{_MIN_SUFFICIENT})",
    }


# ---------------------------------------------------------------------------
# Entrada / CLI
# ---------------------------------------------------------------------------

def items_from_jsonl(path: Path | str) -> list[HarvestItem]:
    """Lê itens de um jsonl; linha malformada -> skip (OSL-15)."""
    p = Path(path)
    items: list[HarvestItem] = []
    if not p.exists():
        return items
    with p.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            items.append(HarvestItem(
                task=str(obj.get("task", "")),
                code=str(obj.get("code", "")),
                tests=str(obj.get("tests", "")),
                ground_truth=str(obj.get("ground_truth", "")),
                source=str(obj.get("source", p.name)),
            ))
    return items


def main() -> int:
    import argparse
    p = argparse.ArgumentParser(
        description="Colhe erros verificados na sandbox e gera dataset bug->fix.",
    )
    p.add_argument("--input", required=True, help="jsonl de HarvestItem")
    p.add_argument("--name", required=True, help="nome do dataset de saída")
    p.add_argument("--timeout", type=int, default=30)
    p.add_argument("--replay-ratio", type=float, default=0.2)
    p.add_argument("--out-root", default=str(_PROCESSED_DIR))
    a = p.parse_args()

    items = items_from_jsonl(Path(a.input))
    cfg = HarvestConfig(
        name=a.name, out_root=Path(a.out_root),
        timeout_s=a.timeout, replay_ratio=a.replay_ratio,
    )
    result = harvest(items, cfg)
    print(json.dumps({
        "success":    result.success,
        "output_dir": str(result.output_dir) if result.output_dir else None,
        "stats":      result.stats,
        "errors":     result.errors,
    }, ensure_ascii=False, indent=2))
    return 0 if result.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
