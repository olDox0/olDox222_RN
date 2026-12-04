from __future__ import annotations

from dataclasses import FrozenInstanceError, fields
from pathlib import Path

import pytest

from engine.api.config import InferenceConfig
from engine.api._config_resolver import resolve_bridge_config
from engine.core.llm_bridge import BridgeConfig
from engine.tools import model_catalog


_ENV_KEYS = (
    "ORN_MODEL_PATH", "ORN_MODEL_ALIAS", "ORN_MEMORY_PROFILE",
    "ORN_ACTIVE_WINDOW", "ORN_CACHE_TYPE_K", "ORN_CACHE_TYPE_V",
    "ORN_ROPE_FREQ_BASE", "ORN_ROPE_FREQ_SCALE", "ORN_FLASH_ATTN",
    "ORN_USE_MMAP", "ORN_USE_MLOCK", "ORN_NO_ALLOC",
    "ORN_PIN_THREADS", "ORN_CONT_BATCHING", "ORN_CPU_MASK", "ORN_CPUSET",
    "ORN_MIN_P", "ORN_RESPONSE_HARD_LIMIT", "ORN_REPETITION_MEMO",
    "ORN_REPETITION_MEMO_SIZE", "ORN_CONTEXT_ROTATION",
    "ORN_CONTEXT_COMPACT_RATIO", "ORN_NATIVE_BACKEND",
)


def _clean_environment(monkeypatch) -> None:
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(model_catalog, "resolve_active_model", lambda: None)
    monkeypatch.setattr(model_catalog, "get_active_alias", lambda: None)
    monkeypatch.setattr(model_catalog, "resolve_alias", lambda _alias: None)


def test_inference_config_is_immutable() -> None:
    config = InferenceConfig(n_ctx=1024)

    with pytest.raises(FrozenInstanceError):
        config.n_ctx = 2048  # type: ignore[misc]


def test_inference_config_normalizes_model_path(tmp_path: Path) -> None:
    model = tmp_path / "model.gguf"

    config = InferenceConfig(model_path=str(model))

    assert config.model_path == model


@pytest.mark.parametrize(
    "kwargs",
    [
        {"model_path": Path("one.gguf"), "model_alias": "other"},
        {"memory_profile": "medium"},
        {"n_ctx": 0},
        {"active_window": 0},
        {"active_window": 1024, "n_ctx": 512},
        {"n_batch": 0},
        {"n_threads": 0},
        {"n_threads_batch": 0},
        {"n_gpu_layers": -2},
        {"ttl_seconds": 0},
        {"default_max_tokens": 0},
        {"temperature": -0.1},
        {"temperature": float("inf")},
        {"top_p": 0},
        {"top_p": 1.1},
        {"top_k": -1},
        {"repeat_penalty": 0},
        {"min_p": -0.1},
        {"min_p": 1.1},
    ],
)
def test_inference_config_rejects_invalid_values(kwargs) -> None:
    with pytest.raises((TypeError, ValueError)):
        InferenceConfig(**kwargs)


def test_no_public_overrides_preserves_legacy_bridge_config(monkeypatch) -> None:
    _clean_environment(monkeypatch)

    expected = BridgeConfig()
    actual = resolve_bridge_config(None)

    assert {
        field.name: getattr(actual, field.name)
        for field in fields(BridgeConfig)
    } == {
        field.name: getattr(expected, field.name)
        for field in fields(BridgeConfig)
    }


def test_empty_inference_config_preserves_environment_and_catalog(monkeypatch) -> None:
    _clean_environment(monkeypatch)
    monkeypatch.setenv("ORN_ACTIVE_WINDOW", "768")
    monkeypatch.setenv("ORN_CACHE_TYPE_K", "q8_0")

    actual = resolve_bridge_config(InferenceConfig())

    assert actual.active_window == 768
    assert actual.cache_type_k == "q8_0"


def test_all_public_fields_are_transferred_after_profile_defaults(
    monkeypatch, tmp_path: Path
) -> None:
    _clean_environment(monkeypatch)
    model = tmp_path / "chosen.gguf"
    model.touch()

    config = InferenceConfig(
        model_path=model,
        memory_profile="low",
        n_ctx=1024,
        active_window=768,
        n_batch=128,
        n_threads=3,
        n_threads_batch=4,
        n_gpu_layers=-1,
        ttl_seconds=900,
        default_max_tokens=77,
        temperature=0.25,
        top_p=0.91,
        top_k=45,
        repeat_penalty=1.2,
        min_p=0.03,
    )
    actual = resolve_bridge_config(config)

    assert actual.model_path == model
    assert actual.memory_profile == "low"
    assert actual.n_ctx == 1024
    assert actual.active_window == 768
    assert actual.n_batch == 128
    assert actual.n_threads == 3
    assert actual.n_threads_batch == 4
    assert actual.n_gpu_layers == -1
    assert actual.ttl_seconds == 900
    assert actual.max_tokens == 77
    assert actual.temperature == 0.25
    assert actual.top_p == 0.91
    assert actual.top_k == 45
    assert actual.repeat_penalty == 1.2
    assert actual.min_p == 0.03


def test_explicit_fields_precede_environment(monkeypatch, tmp_path: Path) -> None:
    _clean_environment(monkeypatch)
    model = tmp_path / "explicit.gguf"
    env_model = tmp_path / "environment.gguf"
    model.touch()
    env_model.touch()
    monkeypatch.setenv("ORN_MODEL_PATH", str(env_model))
    monkeypatch.setenv("ORN_MEMORY_PROFILE", "low")
    monkeypatch.setenv("ORN_ACTIVE_WINDOW", "256")
    monkeypatch.setenv("ORN_MIN_P", "0.01")

    actual = resolve_bridge_config(
        InferenceConfig(
            model_path=model,
            memory_profile="default",
            active_window=512,
            min_p=0.07,
        )
    )

    assert actual.model_path == model
    assert actual.memory_profile == "default"
    assert actual.active_window == 512
    assert actual.min_p == 0.07


def test_explicit_default_profile_reverses_environment_low_profile(
    monkeypatch
) -> None:
    _clean_environment(monkeypatch)
    monkeypatch.setenv("ORN_MEMORY_PROFILE", "low")

    actual = resolve_bridge_config(InferenceConfig(memory_profile="default"))

    assert actual.memory_profile == "default"
    assert actual.active_window == BridgeConfig.__dataclass_fields__["active_window"].default
    assert actual.ttl_seconds == BridgeConfig.__dataclass_fields__["ttl_seconds"].default


def test_environment_advanced_options_remain_available(monkeypatch) -> None:
    _clean_environment(monkeypatch)
    monkeypatch.setenv("ORN_CACHE_TYPE_K", "q8_0")
    monkeypatch.setenv("ORN_ROPE_FREQ_BASE", "10000")
    monkeypatch.setenv("ORN_FLASH_ATTN", "0")
    monkeypatch.setenv("ORN_NO_ALLOC", "0")
    monkeypatch.setenv("ORN_CONTEXT_COMPACT_RATIO", "0.7")

    actual = resolve_bridge_config(InferenceConfig())

    assert actual.cache_type_k == "q8_0"
    assert actual.rope_freq_base == 10000.0
    assert actual.flash_attn is False
    assert actual.no_alloc is False
    assert actual.context_compact_ratio == 0.7


def test_explicit_model_path_must_exist_and_must_not_fallback(
    monkeypatch, tmp_path: Path
) -> None:
    _clean_environment(monkeypatch)
    fallback = tmp_path / "fallback.gguf"
    fallback.touch()
    missing = tmp_path / "missing.gguf"
    monkeypatch.setenv("ORN_MODEL_PATH", str(fallback))

    with pytest.raises(ValueError, match="model_path"):
        resolve_bridge_config(InferenceConfig(model_path=missing))


def test_explicit_model_alias_is_resolved_and_precedes_environment(
    monkeypatch, tmp_path: Path
) -> None:
    _clean_environment(monkeypatch)
    selected = tmp_path / "selected.gguf"
    env_model = tmp_path / "environment.gguf"
    selected.touch()
    env_model.touch()
    monkeypatch.setenv("ORN_MODEL_PATH", str(env_model))
    monkeypatch.setattr(model_catalog, "resolve_alias", lambda alias: selected if alias == "chosen" else None)

    actual = resolve_bridge_config(InferenceConfig(model_alias="chosen"))

    assert actual.model_path == selected


def test_explicit_unknown_model_alias_fails_without_fallback(
    monkeypatch, tmp_path: Path
) -> None:
    _clean_environment(monkeypatch)
    fallback = tmp_path / "fallback.gguf"
    fallback.touch()
    monkeypatch.setenv("ORN_MODEL_PATH", str(fallback))
    monkeypatch.setattr(model_catalog, "resolve_alias", lambda _alias: None)

    with pytest.raises(ValueError, match="model_alias"):
        resolve_bridge_config(InferenceConfig(model_alias="unknown"))

def test_model_catalog_invalid_environment_alias_does_not_fallback(
    monkeypatch, tmp_path: Path
) -> None:
    model = tmp_path / "active.gguf"
    model.touch()
    monkeypatch.delenv("ORN_MODEL_PATH", raising=False)
    monkeypatch.setenv("ORN_MODEL_ALIAS", "missing-env-alias")
    monkeypatch.setattr(
        model_catalog,
        "get_active_alias",
        lambda: "valid-active-alias",
    )
    monkeypatch.setattr(
        model_catalog,
        "resolve_alias",
        lambda alias: model if alias == "valid-active-alias" else None,
    )

    with pytest.raises(ValueError, match="ORN_MODEL_ALIAS.*missing-env-alias"):
        model_catalog.resolve_active_model()


def test_model_catalog_invalid_active_alias_is_not_ignored(monkeypatch) -> None:
    monkeypatch.delenv("ORN_MODEL_PATH", raising=False)
    monkeypatch.delenv("ORN_MODEL_ALIAS", raising=False)
    monkeypatch.setattr(model_catalog, "get_active_alias", lambda: "stale-active")
    monkeypatch.setattr(model_catalog, "resolve_alias", lambda _alias: None)

    with pytest.raises(ValueError, match="active_alias.*stale-active"):
        model_catalog.resolve_active_model()


def test_model_catalog_preserves_explicit_missing_model_path(monkeypatch) -> None:
    missing = Path("models") / "not-installed.gguf"
    monkeypatch.setenv("ORN_MODEL_PATH", str(missing))
    monkeypatch.setenv("ORN_MODEL_ALIAS", "valid-alias")
    monkeypatch.setattr(model_catalog, "resolve_alias", lambda _alias: Path("valid.gguf"))

    assert model_catalog.resolve_active_model() == missing


def test_bridge_config_does_not_swallow_invalid_environment_alias(monkeypatch) -> None:
    original_resolver = model_catalog.resolve_active_model
    for key in ("ORN_MODEL_PATH", "ORN_MODEL_ALIAS"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ORN_MODEL_ALIAS", "missing-env-alias")
    monkeypatch.setattr(model_catalog, "resolve_active_model", original_resolver)
    monkeypatch.setattr(model_catalog, "get_active_alias", lambda: "valid-active")
    monkeypatch.setattr(model_catalog, "resolve_alias", lambda _alias: None)

    with pytest.raises(ValueError, match="ORN_MODEL_ALIAS.*missing-env-alias"):
        BridgeConfig()


def test_invalid_environment_alias_is_not_hidden_by_active_catalog_alias(
    monkeypatch, tmp_path: Path
) -> None:
    _clean_environment(monkeypatch)
    active_model = tmp_path / "active.gguf"
    active_model.touch()
    monkeypatch.setenv("ORN_MODEL_ALIAS", "missing-env-alias")
    monkeypatch.setattr(model_catalog, "get_active_alias", lambda: "valid-active")
    monkeypatch.setattr(
        model_catalog,
        "resolve_alias",
        lambda alias: active_model if alias == "valid-active" else None,
    )

    with pytest.raises(ValueError, match="ORN_MODEL_ALIAS.*missing-env-alias"):
        resolve_bridge_config(InferenceConfig())


def test_explicit_inference_model_path_overrides_invalid_environment_alias(
    monkeypatch, tmp_path: Path
) -> None:
    _clean_environment(monkeypatch)
    explicit_model = tmp_path / "explicit.gguf"
    explicit_model.touch()
    monkeypatch.setenv("ORN_MODEL_ALIAS", "missing-env-alias")
    monkeypatch.setattr(model_catalog, "resolve_alias", lambda _alias: None)

    resolved = resolve_bridge_config(InferenceConfig(model_path=explicit_model))

    assert resolved.model_path == explicit_model


def test_explicit_inference_model_alias_overrides_invalid_environment_alias(
    monkeypatch, tmp_path: Path
) -> None:
    _clean_environment(monkeypatch)
    selected_model = tmp_path / "selected.gguf"
    selected_model.touch()
    monkeypatch.setenv("ORN_MODEL_ALIAS", "missing-env-alias")
    monkeypatch.setattr(
        model_catalog,
        "resolve_alias",
        lambda alias: selected_model if alias == "selected" else None,
    )

    resolved = resolve_bridge_config(InferenceConfig(model_alias="selected"))

    assert resolved.model_path == selected_model

def test_valid_environment_model_alias_precedes_active_catalog_alias(
    monkeypatch, tmp_path: Path
) -> None:
    _clean_environment(monkeypatch)
    env_model = tmp_path / "environment.gguf"
    active_model = tmp_path / "active.gguf"
    env_model.touch()
    active_model.touch()
    monkeypatch.setenv("ORN_MODEL_ALIAS", "environment-model")
    monkeypatch.setattr(model_catalog, "get_active_alias", lambda: "active-model")
    monkeypatch.setattr(
        model_catalog,
        "resolve_alias",
        lambda alias: {
            "environment-model": env_model,
            "active-model": active_model,
        }.get(alias),
    )

    resolved = resolve_bridge_config(InferenceConfig())

    assert resolved.model_path == env_model

