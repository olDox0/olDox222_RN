"""Testes do contrato estrutural mínimo de inferência."""
from __future__ import annotations

from typing import get_type_hints

from engine.api import InferenceClient
from engine.thinking.assembler import CodeAssembler
from engine.thinking.code_hook import apply_code_hook


class AskOnlyClient:
    """Adaptador sem API de Bridge ou ciclo de vida."""

    def ask(self, prompt: str, *, max_tokens: int) -> str:
        return f"reply:{prompt}:{max_tokens}"


def test_inference_client_protocol_requires_only_ask() -> None:
    client = AskOnlyClient()

    assert isinstance(client, InferenceClient)
    assert client.ask("hello", max_tokens=32) == "reply:hello:32"
    assert not hasattr(client, "clear_context")
    assert not hasattr(client, "stats")
    assert not hasattr(client, "shutdown")


def test_code_hook_and_assembler_depend_on_inference_client() -> None:
    hook_hints = get_type_hints(apply_code_hook)
    assembler_hints = get_type_hints(CodeAssembler.__init__)

    assert hook_hints["bridge"] is InferenceClient
    assert assembler_hints["bridge"] is InferenceClient
