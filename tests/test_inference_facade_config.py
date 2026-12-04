from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from engine.api.config import InferenceConfig
from engine.api.facade import InferenceFacade
from engine.tools import model_catalog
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
    assert status["config_sources"]["n_ctx"] == "direct_config.n_ctx"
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


def test_direct_status_reports_config_origins_and_catalog_model_metadata(
    monkeypatch, tmp_path: Path
) -> None:
    model = tmp_path / "catalog-model.gguf"
    model.write_bytes(b"test-model")
    monkeypatch.delenv("ORN_MODEL_PATH", raising=False)
    monkeypatch.delenv("ORN_MODEL_ALIAS", raising=False)
    monkeypatch.setenv("ORN_MEMORY_PROFILE", "low")
    monkeypatch.setenv("ORN_ACTIVE_WINDOW", "160")
    monkeypatch.setenv("ORN_MIN_P", "0.03")

    monkeypatch.setattr(model_catalog, "get_active_alias", lambda: "chosen")
    monkeypatch.setattr(
        model_catalog,
        "resolve_alias",
        lambda alias: model if alias == "chosen" else None,
    )
    monkeypatch.setattr(
        model_catalog,
        "get_entry",
        lambda alias: {"base": "Qwen2.5-Coder", "quant": "Q4_K_M"}
        if alias == "chosen" else None,
    )
    monkeypatch.setattr(
        model_catalog,
        "load_local_cache",
        lambda: {"models": {"chosen": {"sha256": "abc123"}}},
    )

    facade = InferenceFacade(prefer="direct")
    status = facade.status()

    assert status["inference_config"]["model_path"] == str(model)
    assert status["inference_config"]["model_alias"] == "chosen"
    assert status["inference_config"]["memory_profile"] == "low"
    assert status["inference_config"]["active_window"] == 160
    assert status["inference_config"]["n_batch"] == 64
    assert status["inference_config"]["ttl_seconds"] == 120
    assert status["inference_config"]["min_p"] == 0.03

    sources = status["config_sources"]
    assert sources["model_path"] == "catalog:active_alias"
    assert sources["model_alias"] == "catalog:active_alias"
    assert sources["memory_profile"] == "environment:ORN_MEMORY_PROFILE"
    assert sources["active_window"] == "environment:ORN_ACTIVE_WINDOW"
    # n_batch já é 64 no default; low-memory não altera esse valor.
    assert sources["n_batch"] == "bridge-default"
    assert sources["ttl_seconds"] == (
        "memory_profile:low via environment:ORN_MEMORY_PROFILE"
    )
    assert sources["min_p"] == "environment:ORN_MIN_P"
    assert sources["n_ctx"] == "bridge-default"
    assert sources["default_max_tokens"] == "facade-default"

    metadata = status["model_metadata"]
    assert metadata["file_status"] == "present"
    assert metadata["size_bytes"] == len(b"test-model")
    assert metadata["catalog"] == {
        "base": "Qwen2.5-Coder",
        "quant": "Q4_K_M",
    }
    assert metadata["checksum"] == {
        "sha256": "abc123",
        "state": "recorded-not-verified",
    }
    # Status must not compute the checksum or instantiate a backend.
    assert facade._bridge is None


def test_direct_config_origins_override_environment_and_profile(
    monkeypatch, tmp_path: Path
) -> None:
    model = tmp_path / "explicit-model.gguf"
    model.touch()
    monkeypatch.setenv("ORN_MODEL_PATH", str(tmp_path / "environment-model.gguf"))
    monkeypatch.setenv("ORN_MEMORY_PROFILE", "low")
    monkeypatch.setenv("ORN_ACTIVE_WINDOW", "160")
    monkeypatch.setenv("ORN_MIN_P", "0.02")

    facade = InferenceFacade(
        prefer="direct",
        direct_config=InferenceConfig(
            model_path=model,
            memory_profile="default",
            n_ctx=1024,
            active_window=800,
            default_max_tokens=91,
        ),
    )
    status = facade.status()

    effective = status["inference_config"]
    sources = status["config_sources"]
    assert effective["model_path"] == str(model)
    assert effective["memory_profile"] == "default"
    assert effective["n_ctx"] == 1024
    assert effective["active_window"] == 800
    assert effective["default_max_tokens"] == 91
    assert effective["min_p"] == 0.02

    assert sources["model_path"] == "direct_config.model_path"
    assert sources["memory_profile"] == "direct_config.memory_profile"
    assert sources["n_ctx"] == "direct_config.n_ctx"
    assert sources["active_window"] == "direct_config.active_window"
    assert sources["default_max_tokens"] == "direct_config.default_max_tokens"
    assert sources["min_p"] == "environment:ORN_MIN_P"

def test_direct_status_reports_invalid_explicit_model_without_raising(
    monkeypatch, tmp_path: Path
) -> None:
    missing = tmp_path / "missing-model.gguf"
    facade = InferenceFacade(
        prefer="direct",
        direct_config=InferenceConfig(model_path=missing, n_ctx=1024),
    )

    status = facade.status()

    assert status["configuration_owner"] == "client"
    assert status["configuration_valid"] is False
    assert "model_path" in status["configuration_error"]
    assert status["model_metadata"]["file_status"] == "missing"
    assert status["model_metadata"]["path"] == str(missing)
    assert status["config_sources"]["model_path"] == "direct_config.model_path"
    assert status["requested_inference_config"]["n_ctx"] == 1024
    assert facade._bridge is None


def test_direct_status_reports_unresolved_explicit_model_alias(
    monkeypatch,
) -> None:
    monkeypatch.setattr(model_catalog, "resolve_alias", lambda _alias: None)
    facade = InferenceFacade(
        prefer="direct",
        direct_config=InferenceConfig(model_alias="missing-alias"),
    )

    status = facade.status()

    assert status["configuration_valid"] is False
    assert status["model_metadata"]["file_status"] == "unresolved-alias"
    assert status["model_metadata"]["alias"] == "missing-alias"
    assert "model_alias" in status["configuration_error"]
    assert status["config_sources"]["model_alias"] == (
        "direct_config.model_alias"
    )
    assert facade._bridge is None


def test_direct_status_exposes_invalid_environment_model_alias(
    monkeypatch, tmp_path: Path
) -> None:
    active_model = tmp_path / "active.gguf"
    active_model.touch()
    monkeypatch.delenv("ORN_MODEL_PATH", raising=False)
    monkeypatch.setenv("ORN_MODEL_ALIAS", "missing-env-alias")
    monkeypatch.setattr(model_catalog, "get_active_alias", lambda: "valid-active")
    monkeypatch.setattr(
        model_catalog,
        "resolve_alias",
        lambda alias: active_model if alias == "valid-active" else None,
    )

    facade = InferenceFacade(prefer="direct")
    status = facade.status()

    assert status["configuration_valid"] is False
    assert "ORN_MODEL_ALIAS" in status["configuration_error"]
    assert status["inference_config"]["model_alias"] == "missing-env-alias"
    assert status["config_sources"]["model_alias"] == "environment:ORN_MODEL_ALIAS"
    assert status["model_metadata"]["alias"] == "missing-env-alias"
    assert status["model_metadata"]["file_status"] == "unresolved-alias"
    assert facade._bridge is None


def test_direct_status_exposes_invalid_active_catalog_alias(
    monkeypatch,
) -> None:
    monkeypatch.delenv("ORN_MODEL_PATH", raising=False)
    monkeypatch.delenv("ORN_MODEL_ALIAS", raising=False)
    monkeypatch.setattr(model_catalog, "get_active_alias", lambda: "stale-active")
    monkeypatch.setattr(model_catalog, "resolve_alias", lambda _alias: None)

    facade = InferenceFacade(prefer="direct")
    status = facade.status()

    assert status["configuration_valid"] is False
    assert "active_alias" in status["configuration_error"]
    assert status["inference_config"]["model_alias"] == "stale-active"
    assert status["config_sources"]["model_alias"] == "catalog:active_alias"
    assert status["model_metadata"]["alias"] == "stale-active"
    assert status["model_metadata"]["file_status"] == "unresolved-alias"
    assert facade._bridge is None


def test_direct_config_model_path_overrides_invalid_environment_alias_in_status(
    monkeypatch, tmp_path: Path
) -> None:
    explicit_model = tmp_path / "explicit.gguf"
    explicit_model.touch()
    monkeypatch.setenv("ORN_MODEL_ALIAS", "missing-env-alias")
    monkeypatch.setattr(model_catalog, "resolve_alias", lambda _alias: None)

    facade = InferenceFacade(
        prefer="direct",
        direct_config=InferenceConfig(model_path=explicit_model),
    )
    status = facade.status()

    assert status["configuration_valid"] is True
    assert status["inference_config"]["model_path"] == str(explicit_model)
    assert status["config_sources"]["model_path"] == "direct_config.model_path"
    assert status["model_metadata"]["file_status"] == "present"
    assert facade._bridge is None

