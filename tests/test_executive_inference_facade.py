from __future__ import annotations

import sys
import types
from pathlib import Path


sys.modules.setdefault(
    "engine.telemetry.forensic",
    types.SimpleNamespace(emit_forensic_log=lambda *args, **kwargs: None),
)

import engine.core.executive as executive_module
from engine.core.executive import SiCDoxExecutive


class FakeFacade:
    def __init__(self, output: str = "resposta", status: dict | None = None) -> None:
        self.output = output
        self.status_payload = status or {
            "facade_mode": "direct",
            "bridge_stats": {"model_loaded": True, "context": {"turns": 2}},
        }
        self.ask_calls: list[tuple[str, dict]] = []
        self.clear_calls = 0
        self.shutdown_calls = 0

    def ask(self, prompt: str, **kwargs) -> str:
        self.ask_calls.append((prompt, kwargs))
        return self.output

    def clear_context(self) -> None:
        self.clear_calls += 1

    def status(self) -> dict:
        return self.status_payload

    def shutdown(self) -> None:
        self.shutdown_calls += 1


class FakeBoard:
    def __init__(self) -> None:
        self.open = False
        self.drafts = []

    def open_session(self, _prompt: str) -> None:
        self.open = True

    def post_draft(self, **draft) -> None:
        self.drafts.append(draft)

    def build_synthesis_block(self, compact: bool = True) -> str:
        assert compact is True
        return "Síntese da lousa. " * 30

    def get_code_snippet(self) -> tuple[str, str]:
        return "", ""

    def session_info(self) -> dict:
        return {"open": self.open, "draft_count": len(self.drafts)}

    def close_session(self) -> None:
        self.open = False


class FakeValidator:
    def validar_output(self, _output: str) -> tuple[bool, str]:
        return True, ""


def test_executive_think_uses_facade_and_preserves_hints(monkeypatch) -> None:
    facade = FakeFacade()
    board = FakeBoard()
    validator = FakeValidator()
    hook_calls = {}

    executive = SiCDoxExecutive(persistent=False, facade=facade)
    monkeypatch.setattr(executive, "_get_board", lambda: board)
    monkeypatch.setattr(executive, "_get_validator", lambda: validator)
    monkeypatch.setattr(executive, "_get_drawer_router", lambda: None)

    def fake_code_hook(output: str, **kwargs) -> str:
        hook_calls.update(kwargs)
        return output

    monkeypatch.setattr(executive_module, "apply_code_hook", fake_code_hook)

    result = executive._run_think(
        "responda de forma objetiva",
        {"drawer_first": False, "max_tokens": 37},
    )

    assert result.success is True
    assert result.output == "resposta"
    assert len(facade.ask_calls) == 1
    prompt, request = facade.ask_calls[0]
    assert prompt == "responda de forma objetiva"
    assert request["max_tokens"] == 37
    assert request["token_hint"] == 64
    assert "Síntese da lousa" in request["system_hint"]
    assert hook_calls["bridge"] is facade
    assert facade.clear_calls == 1
    assert board.open is False
    assert not hasattr(executive, "_infer_queue")


def test_executive_creates_one_facade_lazily_and_closes_owned_facade(
    monkeypatch,
) -> None:
    import engine.api.facade as facade_module

    created = []
    marker = FakeFacade()

    def make_facade(*, prefer: str):
        assert prefer == "auto"
        created.append(marker)
        return marker

    monkeypatch.setattr(facade_module, "InferenceFacade", make_facade)
    executive = SiCDoxExecutive(persistent=False)

    assert executive._facade is None
    assert executive._get_facade() is marker
    assert executive._get_facade() is marker
    assert len(created) == 1

    executive.shutdown(force=True)

    assert marker.shutdown_calls == 1
    assert executive._facade is None


def test_executive_does_not_close_injected_facade_even_when_forced() -> None:
    facade = FakeFacade()
    executive = SiCDoxExecutive(persistent=False, facade=facade)

    executive.shutdown(force=True)

    assert facade.shutdown_calls == 0
    assert executive._facade is facade


def test_persistent_executive_requires_force_to_close_owned_facade(monkeypatch) -> None:
    import engine.api.facade as facade_module

    facade = FakeFacade()
    monkeypatch.setattr(
        facade_module,
        "InferenceFacade",
        lambda **_kwargs: facade,
    )
    executive = SiCDoxExecutive(persistent=True)
    executive._get_facade()

    executive.shutdown()
    assert facade.shutdown_calls == 0

    executive.shutdown(force=True)
    assert facade.shutdown_calls == 1


def test_bridge_stats_preserves_direct_bridge_stats_shape() -> None:
    expected = {"model_loaded": True, "context": {"turns": 2}}
    facade = FakeFacade(
        status={"facade_mode": "direct", "bridge_stats": expected}
    )
    executive = SiCDoxExecutive(facade=facade)

    assert executive.bridge_stats() == expected


def test_bridge_stats_reports_remote_server_ownership() -> None:
    facade = FakeFacade(
        status={
            "facade_mode": "server",
            "server_status": "online",
            "server_requests": 4,
            "server_uptime_s": 10,
            "ai_perf": {"infer_calls": 3},
        }
    )
    executive = SiCDoxExecutive(facade=facade)

    status = executive.bridge_stats()

    assert status["model_loaded"] is True
    assert status["backend"] == "server"
    assert status["configuration_owner"] == "server"
    assert status["server_requests"] == 4


def test_audit_uses_facade_instead_of_server_client_or_bridge(
    monkeypatch, tmp_path: Path
) -> None:
    source = tmp_path / "sample.py"
    source.write_text("value = 1\n", encoding="utf-8")
    facade = FakeFacade(output="auditoria")
    executive = SiCDoxExecutive(facade=facade)

    import engine.tools.code_sandbox as code_sandbox

    monkeypatch.setattr(code_sandbox, "diagnose_python_file", lambda _path: [])
    monkeypatch.setattr(
        executive_module,
        "_read_file_safe",
        lambda _path: "value = 1",
    )

    result = executive._run_audit(str(source), {"max_tokens": 91})

    assert result.success is True
    assert result.output == "auditoria"
    assert len(facade.ask_calls) == 1
    prompt, request = facade.ask_calls[0]
    assert "value = 1" in prompt
    assert request == {"max_tokens": 91}


def test_code_assembler_receives_facade_as_inference_client(monkeypatch) -> None:
    import engine.thinking.assembler as assembler_module

    facade = FakeFacade()
    captured = {}

    class FakeAssembler:
        def __init__(self, inference, validator) -> None:
            captured["inference"] = inference
            captured["validator"] = validator

    validator = FakeValidator()
    executive = SiCDoxExecutive(facade=facade)
    monkeypatch.setattr(assembler_module, "CodeAssembler", FakeAssembler)
    monkeypatch.setattr(executive, "_get_validator", lambda: validator)

    assembler = executive._get_assembler()

    assert isinstance(assembler, FakeAssembler)
    assert captured["inference"] is facade
    assert captured["validator"] is validator
