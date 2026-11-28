"""Internal adapter from public InferenceConfig to BridgeConfig."""

from __future__ import annotations

from pathlib import Path

from engine.api.config import InferenceConfig
from engine.core.llm_bridge import BridgeConfig
from engine.tools import model_catalog


def resolve_bridge_config(
    config: InferenceConfig | None,
) -> BridgeConfig:
    """Resolve defaults/environment/catalogue, then apply public overrides.

    Passing None preserves the exact legacy BridgeConfig construction path.
    """
    profile_override = (
        config.memory_profile if config is not None else None
    )
    bridge_config = BridgeConfig(
        _memory_profile_override=profile_override
    )
    if config is None:
        return bridge_config

    if config.model_path is not None:
        model_path = Path(config.model_path).expanduser()
        if not model_path.is_file():
            raise ValueError(
                f"model_path explícito não aponta para um arquivo: {model_path}"
            )
        bridge_config.model_path = model_path
    elif config.model_alias is not None:
        resolved = model_catalog.resolve_alias(config.model_alias)
        if resolved is None or not Path(resolved).is_file():
            raise ValueError(
                f"model_alias explícito não resolve para um arquivo: "
                f"{config.model_alias!r}"
            )
        bridge_config.model_path = Path(resolved).expanduser()

    transfers = (
        ("n_ctx", "n_ctx"),
        ("active_window", "active_window"),
        ("n_batch", "n_batch"),
        ("n_threads", "n_threads"),
        ("n_threads_batch", "n_threads_batch"),
        ("n_gpu_layers", "n_gpu_layers"),
        ("ttl_seconds", "ttl_seconds"),
        ("default_max_tokens", "max_tokens"),
        ("temperature", "temperature"),
        ("top_p", "top_p"),
        ("top_k", "top_k"),
        ("repeat_penalty", "repeat_penalty"),
        ("min_p", "min_p"),
    )
    for public_name, internal_name in transfers:
        value = getattr(config, public_name)
        if value is not None:
            setattr(bridge_config, internal_name, value)

    if bridge_config.n_ctx <= 0:
        raise ValueError("n_ctx efetivo deve ser positivo")
    if bridge_config.active_window <= 0:
        raise ValueError("active_window efetivo deve ser positivo")
    if bridge_config.active_window > bridge_config.n_ctx:
        bridge_config.active_window = bridge_config.n_ctx

    return bridge_config
