# -*- coding: utf-8 -*-
# engine/tools/thoth_bridge.py
"""
Thoth Bridge — RAG consultando o THOTH (Doxarchives) como processo separado.

Desligado por padrão. Liga quando ORN_THOTH_CMD está definida:

    ORN_THOTH_CMD      comando que atende a busca (ex.: python thoth_api.py;
                       no Windows aponte para o python, não para um .bat,
                       senão o tempo limite não encerra o processo filho)
    ORN_THOTH_CWD      pasta onde o comando roda (opcional)
    ORN_THOTH_TIMEOUT  segundos de espera (padrão 20)
    ORN_THOTH_RESULTS  quantos trechos vão para o modelo (padrão 1)

CONTRATO (o que o THOTH precisa cumprir):

  entrada (stdin, UTF-8):  {"query": "how do I reverse a list", "limit": 3}
  saída   (stdout, UTF-8): {"results": [{"title": "...", "path": "...",
                            "passage": "...", "score": 0.9, "source": "..."}]}

  - a query chega como o usuário digitou: tirar stopwords e combinar os termos
    com OR (ou relaxar quando o AND não achar nada) é trabalho do THOTH;
  - "passage" é o trecho que contém a resposta, não o começo do documento;
    o ORN usa no máximo 500 caracteres;
  - "results" já vem do melhor para o pior;
  - stdout só com o JSON; avisos e logs vão para stderr.

Teste manual:  python -m engine.tools.thoth_bridge "reverse list"
"""

from __future__ import annotations

import json
import logging
import os
import shlex
import subprocess
import sys

from engine.tools.consult_bridge import ConsultBridge, ConsultResult

logger = logging.getLogger(__name__)

_MAX_PASSAGE_CHARS = 500
_DEFAULT_TIMEOUT = 20.0


def _split_command(text: str) -> list[str]:
    """Separa o comando sem destruir as barras invertidas do Windows."""
    if os.name == "nt":
        parts = shlex.split(text, posix=False)
        return [p[1:-1] if len(p) > 1 and p[0] == p[-1] == '"' else p for p in parts]
    return shlex.split(text)


class ThothBridge:
    """Mesma interface de leitura do ConsultBridge, servida pelo THOTH."""

    def __init__(self, command: list[str] | None = None,
                 cwd: str | None = None, timeout: float | None = None) -> None:
        self.last_error = ""
        if command is None:
            try:
                command = _split_command(os.environ.get("ORN_THOTH_CMD", "").strip())
            except ValueError as exc:  # aspas sem fechar
                self.last_error = f"ORN_THOTH_CMD inválida: {exc}"
                command = []
        if timeout is None:
            try:
                timeout = float(os.environ.get("ORN_THOTH_TIMEOUT", _DEFAULT_TIMEOUT))
            except ValueError:
                timeout = _DEFAULT_TIMEOUT
        self.command = list(command)
        self.cwd = cwd or os.environ.get("ORN_THOTH_CWD") or None
        self.timeout = timeout

    def is_available(self) -> bool:
        return bool(self.command)

    def _call(self, query: str, limit: int) -> list:
        request = json.dumps({"query": query, "limit": limit}, ensure_ascii=False)
        proc = subprocess.run(
            self.command,
            input=request.encode("utf-8"),
            capture_output=True,
            cwd=self.cwd,
            timeout=self.timeout,
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
        )
        if proc.returncode != 0:
            tail = proc.stderr.decode("utf-8", "replace").strip()[-300:]
            raise RuntimeError(f"saiu com código {proc.returncode}: {tail}")
        data = json.loads(proc.stdout.decode("utf-8-sig"))
        items = data.get("results") if isinstance(data, dict) else None
        if not isinstance(items, list):
            raise ValueError('JSON sem a lista "results"')
        return items

    def search(self, query: str, limit: int = 5,
               category: str | None = None) -> list[ConsultResult]:
        """Nunca propaga erro: falha vira [] e o motivo fica em last_error."""
        if not self.command or not (query or "").strip() or limit <= 0:
            return []
        self.last_error = ""
        try:
            items = self._call(query, limit)
        except subprocess.TimeoutExpired:
            self.last_error = f"tempo esgotado ({self.timeout:g}s)"
            items = []
        except json.JSONDecodeError as exc:
            self.last_error = f"resposta não é JSON: {exc}"
            items = []
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc)
            items = []
        if self.last_error:
            logger.warning("[THOTH] %s", self.last_error)

        results: list[ConsultResult] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            passage = str(item.get("passage") or "").strip()
            source = str(item.get("source") or "")
            if not passage or (category and source.lower() != category.lower()):
                continue
            if len(passage) > _MAX_PASSAGE_CHARS:
                passage = passage[:_MAX_PASSAGE_CHARS] + "..."
            score = item.get("score")
            results.append(ConsultResult(
                path=str(item.get("path") or ""),
                title=str(item.get("title") or ""),
                snippet=passage,
                category=source,
                rank=float(score) if isinstance(score, (int, float)) else 0.0,
            ))
            if len(results) >= limit:
                break
        return results


class KnowledgeBridge:
    """THOTH primeiro; o acervo consult cobre quando ele não traz nada."""

    format_context = staticmethod(ConsultBridge.format_context)

    def __init__(self, thoth: ThothBridge, consult: ConsultBridge) -> None:
        self.thoth = thoth
        self.consult = consult

    def is_available(self) -> bool:
        return self.thoth.is_available() or self.consult.is_available()

    def search(self, query: str, limit: int = 5,
               category: str | None = None) -> list[ConsultResult]:
        # Um modelo de 0,5B se perde com vários trechos (e copia o que foi
        # cortado no meio): do THOTH vai só o melhor, a menos que se peça mais.
        try:
            cap = max(int(os.environ.get("ORN_THOTH_RESULTS", "1")), 1)
        except ValueError:
            cap = 1
        return (self.thoth.search(query, min(limit, cap), category)
                or self.consult.search(query, limit, category))


def get_bridge() -> ConsultBridge | KnowledgeBridge:
    """Sem ORN_THOTH_CMD, o comportamento é exatamente o de antes."""
    if not os.environ.get("ORN_THOTH_CMD", "").strip():
        return ConsultBridge()
    return KnowledgeBridge(ThothBridge(), ConsultBridge())


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except AttributeError:
            pass
    query = " ".join(argv).strip()
    tb = ThothBridge()
    if not tb.is_available():
        print(tb.last_error or "ORN_THOTH_CMD não está definida.")
        return 1
    if not query:
        print('uso: python -m engine.tools.thoth_bridge "sua busca"')
        return 1
    results = tb.search(query, limit=3)
    if not results:
        print(f"Sem resultados. {tb.last_error}".strip())
        return 1
    print(tb_context := ConsultBridge.format_context(results, max_chars=1200))
    print(f"{len(results)} resultado(s), {len(tb_context)} caracteres de contexto")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
