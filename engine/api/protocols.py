# -*- coding: utf-8 -*-
"""Contratos estruturais públicos para clientes de inferência.

Os consumidores especializados dependem apenas da operação que utilizam.
O ciclo de vida, status e limpeza de sessão permanecem nos proprietários
da facade e não fazem parte deste contrato mínimo.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class InferenceClient(Protocol):
    """Cliente capaz de gerar texto sob demanda.

    prompt é posicional e max_tokens é enviado por palavra-chave.
    A interface não implica propriedade do backend nem expõe seu ciclo de vida.
    """

    def ask(self, prompt: str, /, *, max_tokens: int) -> str:
        """Executa uma inferência e retorna o texto gerado."""
        ...
