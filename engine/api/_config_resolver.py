"""Internal adapter from public InferenceConfig to BridgeConfig."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from engine.api.config import InferenceConfig
from engine.core.llm_bridge import BridgeConfig
from engine.tools import model_catalog



class ModelSelectionError(ValueError):
    """Invalid explicit model selection with diagnostic provenance."""

    def __init__(
        self,
        message: str,
        *,
        alias: str | None,
        source: str,
        path: Path | None,
        file_status: str,
    ) -> None:
        super().__init__(message)
        self.alias = alias
        self.source = source
        self.path = path
        self.file_status = file_status


def _resolve_model_alias(alias: str, source: str) -> Path:
    """Resolve an alias to a GGUF file, preserving the failure reason."""
    entry = model_catalog.get_entry(alias)
    raw_path = entry.get("path") if entry is not None else None
    candidate = Path(raw_path).expanduser() if raw_path else None
    resolved = model_catalog.resolve_alias(alias)

    if resolved is None:
        if candidate is not None and candidate.exists():
            file_status = "not-a-file"
            reason = f"caminho não é um arquivo: {candidate}"
        elif candidate is not None:
            file_status = "missing"
            reason = f"arquivo ausente: {candidate}"
        else:
            file_status = "unresolved-alias"
            reason = "alias não catalogado ou sem caminho"
        raise ModelSelectionError(
            f"{source} {alias!r} inválido: {reason}",
            alias=alias,
            source=source,
            path=candidate,
            file_status=file_status,
        )

    model_path = Path(resolved).expanduser()
    if not model_path.exists():
        raise ModelSelectionError(
            f"{source} {alias!r} inválido: arquivo ausente: {model_path}",
            alias=alias,
            source=source,
            path=model_path,
            file_status="missing",
        )
    if not model_path.is_file():
        raise ModelSelectionError(
            f"{source} {alias!r} inválido: caminho não é um arquivo: {model_path}",
            alias=alias,
            source=source,
            path=model_path,
            file_status="not-a-file",
        )
    return model_path


def _resolve_model_selection(
    config: InferenceConfig | None,
) -> tuple[Path | None, str, str | None]:
    """Resolve the model selector using explicit, environment, catalog order."""
    if config is not None and config.model_path is not None:
        model_path = Path(config.model_path).expanduser()
        if not model_path.is_file():
            file_status = "missing" if not model_path.exists() else "not-a-file"
            raise ModelSelectionError(
                f"direct_config.model_path não aponta para um arquivo: {model_path}",
                alias=None,
                source="direct_config.model_path",
                path=model_path,
                file_status=file_status,
            )
        return model_path, "direct_config.model_path", None

    if config is not None and config.model_alias is not None:
        source = "direct_config.model_alias"
        return (
            _resolve_model_alias(config.model_alias, source),
            source,
            config.model_alias,
        )

    env_path = os.environ.get("ORN_MODEL_PATH", "").strip()
    if env_path:
        # Preserva o caminho explícito mesmo se ausente: o status/load reporta
        # esse caminho, sem trocar silenciosamente por outro modelo.
        return Path(env_path).expanduser(), "environment:ORN_MODEL_PATH", None

    env_alias = os.environ.get("ORN_MODEL_ALIAS", "").strip()
    if env_alias:
        source = "environment:ORN_MODEL_ALIAS"
        return _resolve_model_alias(env_alias, source), source, env_alias

    active_alias = model_catalog.get_active_alias()
    if active_alias:
        source = "catalog:active_alias"
        return (
            _resolve_model_alias(active_alias, source),
            source,
            active_alias,
        )

    return None, "bridge-default", None


def _source_for_public_field(
    name: str,
    config: InferenceConfig | None,
    bridge_config: BridgeConfig,
    profile_source: str,
) -> str:
    if config is not None and getattr(config, name, None) is not None:
        return f"direct_config.{name}"

    if name == "memory_profile":
        return profile_source

    if name == "active_window":
        raw = os.environ.get("ORN_ACTIVE_WINDOW", "").strip()
        if raw:
            try:
                int(raw)
                return "environment:ORN_ACTIVE_WINDOW"
            except ValueError:
                pass

    if name == "min_p":
        raw = os.environ.get("ORN_MIN_P", "").strip()
        if raw:
            try:
                float(raw)
                return "environment:ORN_MIN_P"
            except ValueError:
                # BridgeConfig intentionally substitutes 0.01 for invalid values.
                return "environment:ORN_MIN_P (invalid; fallback=0.01)"

    if bridge_config.memory_profile == "low" and name in {
        "n_batch",
        "active_window",
        "ttl_seconds",
    }:
        default_value = BridgeConfig.__dataclass_fields__[name].default
        if getattr(bridge_config, name) != default_value:
            return f"memory_profile:low via {profile_source}"

    if name == "default_max_tokens":
        return "facade-default"

    return "bridge-default"


def resolve_bridge_config_with_sources(
    config: InferenceConfig | None,
) -> tuple[BridgeConfig, dict[str, str], str | None]:
    """Resolve effective configuration and record the origin of public values.

    Model selection order is explicit InferenceConfig, ORN_MODEL_PATH,
    ORN_MODEL_ALIAS, catalogue active_alias, then the Bridge default. Other
    fields retain environment/profile defaults with explicit InferenceConfig
    overrides applied last. Returned sources describe the value that won.
    Model checksums are deliberately not computed here.
    """
    model_path, model_source, model_alias = _resolve_model_selection(config)
    profile_override = config.memory_profile if config is not None else None
    bridge_kwargs: dict[str, Any] = {
        "_memory_profile_override": profile_override,
        # A seleção já foi validada acima. Evita uma segunda resolução por
        # ambiente/catálogo e preserva precedência de direct_config explícito.
        "_skip_model_resolution": True,
    }
    if model_path is not None:
        bridge_kwargs["model_path"] = model_path
    bridge_config = BridgeConfig(**bridge_kwargs)

    if config is not None:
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

    profile_source = (
        "direct_config.memory_profile"
        if config is not None and config.memory_profile is not None
        else (
            "environment:ORN_MEMORY_PROFILE"
            if os.environ.get("ORN_MEMORY_PROFILE") is not None
            else "bridge-default"
        )
    )
    public_fields = (
        "n_ctx",
        "active_window",
        "n_batch",
        "n_threads",
        "n_threads_batch",
        "n_gpu_layers",
        "ttl_seconds",
        "default_max_tokens",
        "temperature",
        "top_p",
        "top_k",
        "repeat_penalty",
        "min_p",
        "memory_profile",
    )
    sources = {
        "model_path": model_source,
        "model_alias": model_source if model_alias is not None else "not-selected",
    }
    sources.update({
        name: _source_for_public_field(
            name, config, bridge_config, profile_source
        )
        for name in public_fields
    })
    return bridge_config, sources, model_alias


def resolve_bridge_config(
    config: InferenceConfig | None,
) -> BridgeConfig:
    """Resolve configuration while preserving the legacy return contract."""
    bridge_config, _sources, _model_alias = (
        resolve_bridge_config_with_sources(config)
    )
    return bridge_config


def describe_model(
    bridge_config: BridgeConfig,
    model_alias: str | None,
) -> dict[str, Any]:
    """Describe the selected model without hashing or loading it."""
    path = Path(bridge_config.model_path).expanduser()
    try:
        stat = path.stat()
        is_file = path.is_file()
        size_bytes = stat.st_size if is_file else None
        file_status = "present" if is_file else "not-a-file"
    except OSError:
        size_bytes = None
        file_status = "missing"

    metadata: dict[str, Any] = {
        "alias": model_alias,
        "path": str(path),
        "path_is_absolute": path.is_absolute(),
        "relative_path_base": None if path.is_absolute() else "process-working-directory",
        "file_status": file_status,
        "size_bytes": size_bytes,
        "size_mb": (
            round(size_bytes / (1024 * 1024), 2)
            if size_bytes is not None else None
        ),
    }

    if model_alias is not None:
        entry = model_catalog.get_entry(model_alias) or {}
        metadata["catalog"] = {
            key: entry[key]
            for key in ("base", "quant", "source")
            if key in entry
        }
        cache = model_catalog.load_local_cache()
        local_models = cache.get("models", {}) if isinstance(cache, dict) else {}
        local_entry = local_models.get(model_alias, {})
        if isinstance(local_entry, dict) and local_entry.get("sha256"):
            metadata["checksum"] = {
                "sha256": str(local_entry["sha256"]),
                "state": "recorded-not-verified",
            }
        else:
            metadata["checksum"] = {
                "sha256": None,
                "state": "not-recorded",
            }
    else:
        metadata["checksum"] = {
            "sha256": None,
            "state": "not-recorded",
        }

    return metadata
