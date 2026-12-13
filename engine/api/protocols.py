# -*- coding: utf-8 -*-
"""Contratos estruturais públicos para clientes de inferência.

Consumidores especializados dependem apenas da operação que utilizam.
Ownership, status e ciclo de vida permanecem sob responsabilidade da facade.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class InferenceClient(Protocol):
    """Cliente capaz de gerar texto sem expor o backend proprietário."""

    def ask(self, prompt: str, /, *, max_tokens: int) -> str:
        """Executa uma inferência e retorna o texto gerado."""
        ...
