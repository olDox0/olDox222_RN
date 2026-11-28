from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from engine.api.config import InferenceConfig
from engine.api.facade import InferenceFacade
import engine.core.llm_bridge as llm_bridge


class FakeBridge:
    def __init__(self, config=None) -> None:
        self.config = config
        self.calls = []
        self.loaded = False

    def ask(self, prompt: str, **kwargs) -> str:
        self.calls.append((prompt, kwargs))
        return "direct-response"

    def stats(self) -> dict:
        return {"model_loaded": self.loaded}

    def shutdown(self) -> None:
        self.loaded = False


def test_server_preference_rejects_direct_configuration() -> None:
    with pytest.raises(ValueError, match="direct_config"):
        InferenceFacade(
            prefer="server",
            direct_config=InferenceConfig(n_ctx=1024),
        )


def test_direct_mode_injects_resolved_bridge_config(
    monkeypatch, tmp_path: Path
) -> None:
    model = tmp_path / "model.gguf"
    model.touch()
    captured = {}

    def fake_bridge(config=None):
        bridge = FakeBridge(config)
        captured["bridge"] = bridge
        return bridge

    monkeypatch.setattr(llm_bridge, "SiCDoxBridge", fake_bridge)
    facade = InferenceFacade(
        prefer="direct",
        direct_config=InferenceConfig(model_path=model, n_ctx=1200),
    )

    assert facade.ask("test") == "direct-response"
    assert captured["bridge"].config.model_path == model
    assert captured["bridge"].config.n_ctx == 1200


def test_default_max_tokens_comes_from_direct_config(
    monkeypatch, tmp_path: Path
) -> None:
    model = tmp_path / "model.gguf"
    model.touch()
    captured = {}

    def fake_bridge(config=None):
        bridge = FakeBridge(config)
        captured["bridge"] = bridge
        return bridge

    monkeypatch.setattr(llm_bridge, "SiCDoxBridge", fake_bridge)
    facade = InferenceFacade(
        prefer="direct",
        direct_config=InferenceConfig(model_path=model, default_max_tokens=73),
    )

    facade.ask("default")
    facade.ask("override", max_tokens=19)

    assert captured["bridge"].calls[0][1]["max_tokens"] == 73
    assert captured["bridge"].calls[1][1]["max_tokens"] == 19


def test_legacy_facade_default_max_tokens_remains_128(
    monkeypatch,
) -> None:
    captured = {}

    class LegacyBridge(FakeBridge):
        def __init__(self, config=None):
            super().__init__(config)
            captured["config"] = config
            captured["instance"] = self

    monkeypatch.setattr(llm_bridge, "SiCDoxBridge", LegacyBridge)
    facade = InferenceFacade(prefer="direct")

    facade.ask("legacy")

    assert captured["config"] is None
    assert captured["instance"].calls[0][1]["max_tokens"] == 128


def test_auto_mode_online_server_does_not_construct_direct_bridge(
    monkeypatch,
) -> None:
    facade = InferenceFacade(
        prefer="auto",
        direct_config=InferenceConfig(n_ctx=1024),
    )
    monkeypatch.setattr(facade, "_server_online", lambda: True)
    monkeypatch.setattr(facade, "_server_ask", lambda *_args, **_kwargs: "remote")

    assert facade.ask("remote request") == "remote"
    assert facade._bridge is None


def test_auto_fallback_uses_direct_configuration(
    monkeypatch, tmp_path: Path
) -> None:
    model = tmp_path / "fallback.gguf"
    model.touch()
    captured = {}

    def fake_bridge(config=None):
        bridge = FakeBridge(config)
        captured["bridge"] = bridge
        return bridge

    monkeypatch.setattr(llm_bridge, "SiCDoxBridge", fake_bridge)
    facade = InferenceFacade(
        prefer="auto",
        direct_config=InferenceConfig(model_path=model, n_ctx=1400),
    )
    monkeypatch.setattr(facade, "_server_online", lambda: True)
    monkeypatch.setattr(facade, "_server_ask", lambda *_args, **_kwargs: None)

    assert facade.ask("fallback request") == "direct-response"
    assert captured["bridge"].config.n_ctx == 1400


def test_direct_status_does_not_construct_or_load_bridge(
    monkeypatch, tmp_path: Path
) -> None:
    model = tmp_path / "status.gguf"
    model.touch()

    def unexpected_bridge(*_args, **_kwargs):
        raise AssertionError("status não deve construir nem carregar Bridge")

    monkeypatch.setattr(llm_bridge, "SiCDoxBridge", unexpected_bridge)
    facade = InferenceFacade(
        prefer="direct",
        direct_config=InferenceConfig(model_path=model, n_ctx=900),
    )

    status = facade.status()

    assert status["facade_mode"] == "direct"
    assert status["configuration_owner"] == "client"
    assert status["model_loaded"] is False
    assert status["inference_config"]["n_ctx"] == 900
    assert status["inference_config"]["model_path"] == str(model)
    assert status["config_sources"]["n_ctx"] == "direct_config"
    assert facade._bridge is None


def test_server_status_reports_server_ownership_without_local_config(
    monkeypatch,
) -> None:
    monkeypatch.setitem(
        sys.modules,
        "engine.tools.server_client",
        SimpleNamespace(
            status=lambda: {
                "status": "online",
                "requests": 3,
                "uptime_s": 12,
                "port": 8371,
            }
        ),
    )
    facade = InferenceFacade(prefer="server")
    monkeypatch.setattr(facade, "_server_online", lambda: True)

    status = facade.status()

    assert status["facade_mode"] == "server"
    assert status["configuration_owner"] == "server"
    assert "inference_config" not in status
