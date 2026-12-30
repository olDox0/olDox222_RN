# engine/core/model_discovery.py
from __future__ import annotations
from pathlib import Path
import os

ENV_OVERRIDE = "ORN_MODEL_PATH"
SEARCH_ROOTS_DEFAULT = ("models/sicdox", "models")
PREFERENCE_ORDER = ("q4_k_m", "q4_0", "q5_k_m", "q5_0", "q8_0", "q3_k_m", "q2_k")


def _search_roots(extra: Path | None = None) -> list[Path]:
    roots: list[Path] = []
    if extra and extra.is_dir():
        roots.append(extra)
    env_dir = os.environ.get(ENV_OVERRIDE)
    if env_dir:
        p = Path(env_dir)
        if p.is_dir():
            roots.append(p)
    roots.extend(Path(r) for r in SEARCH_ROOTS_DEFAULT)
    return roots


def discover_model(preferred: str | Path | None = None) -> Path | None:
    """
    Retorna o melhor .gguf disponível. Prioridade:
      1. `preferred` (se for .gguf existente)
      2. ORN_MODEL_PATH
      3. Varredura em models/sicdox e models/
    Ordena por: quantização conhecida > menor tamanho > caminho.
    """
    if preferred:
        p = Path(preferred)
        if p.is_file() and p.suffix.lower() == ".gguf":
            return p.resolve()

    env_val = os.environ.get(ENV_OVERRIDE)
    if env_val:
        p = Path(env_val)
        if p.is_file() and p.suffix.lower() == ".gguf":
            return p.resolve()

    candidates: list[Path] = []
    for root in _search_roots():
        if root.is_dir():
            candidates.extend(root.rglob("*.gguf"))
    # Dedup preservando ordem
    seen: set[Path] = set()
    uniq: list[Path] = []
    for c in candidates:
        r = c.resolve()
        if r not in seen:
            seen.add(r)
            uniq.append(r)

    if not uniq:
        return None

    def rank(p: Path) -> tuple[int, int, str]:
        name = p.name.lower()
        pref = next(
            (i for i, tag in enumerate(PREFERENCE_ORDER) if tag in name),
            len(PREFERENCE_ORDER),
        )
        try:
            size = p.stat().st_size
        except OSError:
            size = 1 << 62
        return (pref, size, str(p))

    uniq.sort(key=rank)
    return uniq[0]


def list_candidates() -> list[dict]:
    """Diagnóstico: lista todos os .gguf encontrados com ranqueamento."""
    out: list[dict] = []
    for root in _search_roots():
        if not root.is_dir():
            continue
        for p in root.rglob("*.gguf"):
            r = p.resolve()
            try:
                size = r.stat().st_size
            except OSError:
                size = -1
            out.append({"path": str(r), "size": size, "root": str(root)})
    return out
