import json
import re
from pathlib import Path

from engine.training.diff_gen import (
    BUGFIX_SYSTEM_PROMPT,
    TRAINING_SYSTEM_PROMPT,
    build_bugfix_dataset,
    build_diff_dataset,
)

_SRC = "def f(x):\n    return x + 1\n"


def _write_src(tmp_path, content: str = _SRC) -> Path:
    src_dir = tmp_path / "src"
    src_dir.mkdir(exist_ok=True)
    (src_dir / "mod.py").write_text(content, encoding="utf-8")
    return src_dir


def _read_samples(out_dir: Path) -> list[dict]:
    rows = []
    for name in ("train.jsonl", "val.jsonl"):
        p = out_dir / name
        if p.exists():
            rows.extend(
                json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines()
                if ln.strip()
            )
    return rows


def test_bugfix_sample_reverts_mutation(tmp_path) -> None:
    src = _write_src(tmp_path)
    manifest = build_bugfix_dataset(
        "bf", sources=[str(src)], out_root=tmp_path / "out",
    )
    assert manifest["stats"]["total"] == 1
    assert manifest["stats"]["mode"] == "bugfix"
    assert manifest["stats"]["hint"] is True
    s = _read_samples(Path(manifest["files"]["train_jsonl"]).parent)[0]
    msgs = s["messages"]
    assert msgs[0]["content"] == BUGFIX_SYSTEM_PROMPT
    assert "return x - 1" in msgs[1]["content"]  # janela bugada
    assert "Diagnóstico" in msgs[1]["content"]
    assert "Troque - por +" in msgs[1]["content"]
    assert msgs[2]["content"] == "@2\n-     return x - 1\n+     return x + 1"


def test_bugfix_no_hint_hides_diagnosis(tmp_path) -> None:
    src = _write_src(tmp_path)
    manifest = build_bugfix_dataset(
        "bf2", sources=[str(src)], out_root=tmp_path / "out", hint=False,
    )
    s = _read_samples(Path(manifest["files"]["train_jsonl"]).parent)[0]
    user = s["messages"][1]["content"]
    assert "Diagnóstico" not in user
    assert "linha 2" not in user
    assert "Encontre e corrija" in user


def test_bugfix_diff_restores_original_window(tmp_path) -> None:
    lines = ["def g():"] + ["    x = 1"] * 13 + ["    y = a + b", "    return y"]
    src = _write_src(tmp_path, "\n".join(lines) + "\n")
    manifest = build_bugfix_dataset(
        "bf3", sources=[str(src)], out_root=tmp_path / "out",
    )
    s = _read_samples(Path(manifest["files"]["train_jsonl"]).parent)[0]
    user, assistant = s["messages"][1]["content"], s["messages"][2]["content"]
    window = re.search(r"```python\n(.*?)\n```", user, re.DOTALL).group(1)
    diff_lines = assistant.splitlines()
    n = int(diff_lines[0][1:])
    minus, plus = diff_lines[1][2:], diff_lines[2][2:]
    assert n == 9  # alvo na linha 15, janela começa na 7
    assert window.splitlines()[n - 1] == minus
    fixed = window.splitlines()
    fixed[n - 1] = plus
    assert "    y = a + b" in fixed


def test_apply_mode_unchanged(tmp_path) -> None:
    src = _write_src(tmp_path)
    manifest = build_diff_dataset(
        "apply", sources=[str(src)], out_root=tmp_path / "out",
    )
    assert manifest["stats"]["total"] == 1
    assert manifest["stats"]["mutations_generated"] == 15
    assert "mode" not in manifest["stats"]
    s = _read_samples(Path(manifest["files"]["train_jsonl"]).parent)[0]
    msgs = s["messages"]
    assert msgs[0]["content"] == TRAINING_SYSTEM_PROMPT
    assert "Tarefa: Troque + por - na linha 2." in msgs[1]["content"]
    assert msgs[2]["content"] == "@2\n-     return x + 1\n+     return x - 1"


def test_empty_sources_graceful(tmp_path) -> None:
    manifest = build_bugfix_dataset(
        "vazio", sources=[str(tmp_path / "nao_existe")],
        out_root=tmp_path / "out",
    )
    assert manifest["stats"]["total"] == 0
    assert manifest["sufficient"] is False
    assert manifest["warning"]
    assert Path(manifest["files"]["train_jsonl"]).exists()
