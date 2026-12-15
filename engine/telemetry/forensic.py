# -*- coding: utf-8 -*-
"""Stub forense — contract com engine.core.executive (linha 35).

Implementação real (opcional futuro): gravar em telemetry/forensic.jsonl
com timestamp, contexto, tipo de exceção e traceback truncado.
"""
from __future__ import annotations


def emit_forensic_log(exc: BaseException, context: str = "") -> None:
    """Registra exceção em log forense (atualmente no-op)."""
    pass
