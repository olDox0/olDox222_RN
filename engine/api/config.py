"""Public immutable configuration for ORN inference sessions."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


def _positive_int(name: str, value: int | None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} deve ser um inteiro positivo")


def _nonnegative_int(name: str, value: int | None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} deve ser um inteiro não negativo")


def _finite_number(name: str, value: float | None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} deve ser numérico")
    if not math.isfinite(float(value)):
        raise ValueError(f"{name} deve ser finito")


@dataclass(frozen=True)
class InferenceConfig:
    """Overrides parciais e validados para uma sessão direta de inferência.

    Campos None herdam o valor resolvido por defaults, ambiente e catálogo.
    A configuração não controla o processo remoto orn-server.
    """

    model_path: Path | str | None = None
    model_alias: str | None = None
    memory_profile: Literal["default", "low"] | None = None

    n_ctx: int | None = None
    active_window: int | None = None
    n_batch: int | None = None
    n_threads: int | None = None
    n_threads_batch: int | None = None
    n_gpu_layers: int | None = None
    ttl_seconds: int | None = None

    default_max_tokens: int | None = None
    temperature: float | None = None
    top_p: float | None = None
    top_k: int | None = None
    repeat_penalty: float | None = None
    min_p: float | None = None

    def __post_init__(self) -> None:
        if self.model_path is not None:
            if not isinstance(self.model_path, (str, Path)):
                raise TypeError("model_path deve ser str ou Path")
            raw_path = str(self.model_path).strip()
            if not raw_path:
                raise ValueError("model_path não pode ser vazio")
            object.__setattr__(
                self, "model_path", Path(raw_path).expanduser()
            )

        if self.model_alias is not None:
            if not isinstance(self.model_alias, str):
                raise TypeError("model_alias deve ser str")
            alias = self.model_alias.strip()
            if not alias:
                raise ValueError("model_alias não pode ser vazio")
            object.__setattr__(self, "model_alias", alias)

        if self.model_path is not None and self.model_alias is not None:
            raise ValueError("model_path e model_alias são mutuamente exclusivos")

        if self.memory_profile is not None:
            if not isinstance(self.memory_profile, str):
                raise TypeError("memory_profile deve ser str")
            profile = self.memory_profile.strip().lower()
            if profile not in {"default", "low"}:
                raise ValueError("memory_profile deve ser 'default' ou 'low'")
            object.__setattr__(self, "memory_profile", profile)

        for name in (
            "n_ctx",
            "active_window",
            "n_batch",
            "n_threads",
            "n_threads_batch",
            "ttl_seconds",
            "default_max_tokens",
        ):
            _positive_int(name, getattr(self, name))
        _nonnegative_int("top_k", self.top_k)

        if self.n_gpu_layers is not None:
            if (
                isinstance(self.n_gpu_layers, bool)
                or not isinstance(self.n_gpu_layers, int)
                or self.n_gpu_layers < -1
            ):
                raise ValueError("n_gpu_layers deve ser -1 ou maior")

        if (
            self.n_ctx is not None
            and self.active_window is not None
            and self.active_window > self.n_ctx
        ):
            raise ValueError("active_window não pode exceder n_ctx")

        for name in ("temperature", "top_p", "repeat_penalty", "min_p"):
            _finite_number(name, getattr(self, name))

        if self.temperature is not None and self.temperature < 0:
            raise ValueError("temperature não pode ser negativa")
        if self.top_p is not None and not 0 < self.top_p <= 1:
            raise ValueError("top_p deve estar no intervalo (0, 1]")
        if self.repeat_penalty is not None and self.repeat_penalty <= 0:
            raise ValueError("repeat_penalty deve ser positivo")
        if self.min_p is not None and not 0 <= self.min_p <= 1:
            raise ValueError("min_p deve estar no intervalo [0, 1]")
