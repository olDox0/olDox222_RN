import json
from pathlib import Path

from engine.training.error_harvest import (
    FIX_SYSTEM_PROMPT,
    HarvestConfig,
    HarvestItem,
    harvest,
    items_from_jsonl,
)

_TRACEBACK = (
    "Traceback (most recent call last):\n"
    '  File "main.py", line 1, in <module>\n'
    "NameError: name 'x' is not defined"
)


def _runner_ok(code, args, timeout):
    return True, "ok\n", ""


def _runner_by_marker(code, args, timeout):
    if "BUG" in code:
        return False, "", _TRACEBACK
    return True, "ok\n", ""


def _bug_item(**kw) -> HarvestItem:
    base = dict(
        task="some dois números",
        code="def soma(a, b):\n    return a + BUG",
        tests="assert soma(2, 3) == 5",
        ground_truth="def soma(a, b):\n    return a + b",
    )
    base.update(kw)
    return HarvestItem(**base)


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


def test_fix_via_ground_truth_is_verified_and_formatted(tmp_path) -> None:
    cfg = HarvestConfig(name="t1", out_root=tmp_path)
    result = harvest([_bug_item()], cfg, runner=_runner_by_marker)
    assert result.success
    assert result.stats["fixed_verified"] == 1
    assert result.stats["failed"] == 1
    assert result.stats["by_error_type"] == {"NameError": 1}
    samples = _read_samples(result.output_dir)
    assert len(samples) == 1
    s = samples[0]
    assert s["kind"] == "fix"
    assert s["error_type"] == "NameError"
    msgs = s["messages"]
    assert msgs[0]["content"] == FIX_SYSTEM_PROMPT
    assert "Tarefa: some dois números" in msgs[1]["content"]
    assert "NameError" in msgs[1]["content"]
    assert "assert soma(2, 3) == 5" in msgs[1]["content"]
    assert msgs[2]["content"] == "def soma(a, b):\n    return a + b"


def test_passed_code_becomes_replay(tmp_path) -> None:
    item = HarvestItem(task="imprima oi", code="print('oi')")
    cfg = HarvestConfig(name="t2", out_root=tmp_path)
    result = harvest([item], cfg, runner=_runner_ok)
    assert result.success
    assert result.stats["passed"] == 1
    assert result.stats["replay_kept"] == 1
    s = _read_samples(result.output_dir)[0]
    assert s["kind"] == "replay"
    assert s["messages"][2]["content"] == "print('oi')"


def test_replay_ratio_limits_retention(tmp_path) -> None:
    items = [_bug_item()] + [
        HarvestItem(task=f"tarefa {i}", code=f"print({i})") for i in range(3)
    ]
    cfg = HarvestConfig(name="t3", out_root=tmp_path, replay_ratio=1.0)
    result = harvest(items, cfg, runner=_runner_by_marker)
    assert result.stats["fixed_verified"] == 1
    assert result.stats["replay_kept"] == 1
    assert result.stats["total"] == 2


def test_bad_correction_is_discarded(tmp_path) -> None:
    item = _bug_item(ground_truth="def soma(a, b):\n    return a + BUG")
    cfg = HarvestConfig(name="t4", out_root=tmp_path)
    result = harvest([item], cfg, runner=_runner_by_marker)
    assert not result.success
    assert result.stats["fix_discarded"] == 1
    assert result.stats["fixed_verified"] == 0
    assert result.errors


def test_syntax_error_skips_runner(tmp_path) -> None:
    calls = []

    def runner(code, args, timeout):
        calls.append(code)
        return True, "ok\n", ""

    item = _bug_item(code="def (:")
    cfg = HarvestConfig(name="t5", out_root=tmp_path)
    result = harvest([item], cfg, runner=runner)
    assert result.success
    assert result.stats["by_error_type"] == {"SyntaxError": 1}
    assert len(calls) == 1  # só a correção subiu à sandbox
    assert "def soma(a, b):" in calls[0]


def test_corrector_callback_receives_feedback(tmp_path) -> None:
    seen = []

    def corrector(task, code, feedback):
        seen.append((task, code, feedback))
        return "def soma(a, b):\n    return a + b"

    item = _bug_item(ground_truth="")
    cfg = HarvestConfig(name="t6", out_root=tmp_path)
    result = harvest([item], cfg, runner=_runner_by_marker, corrector=corrector)
    assert result.success
    assert len(seen) == 1
    assert "NameError" in seen[0][2]
    assert result.stats["fixed_verified"] == 1


def test_corrector_exception_is_graceful(tmp_path) -> None:
    def corrector(task, code, feedback):
        raise RuntimeError("kaboom")

    items = [_bug_item(ground_truth=""), HarvestItem(task="ok", code="print(1)")]
    cfg = HarvestConfig(name="t7", out_root=tmp_path)
    result = harvest(items, cfg, runner=_runner_by_marker, corrector=corrector)
    assert result.success
    assert result.stats["failed"] == 1
    assert result.stats["passed"] == 1


def test_dedup_identical_items(tmp_path) -> None:
    cfg = HarvestConfig(name="t8", out_root=tmp_path)
    result = harvest([_bug_item(), _bug_item()], cfg, runner=_runner_by_marker)
    assert result.stats["fixed_verified"] == 2
    assert result.stats["total"] == 1


def test_tests_appended_to_executed_code(tmp_path) -> None:
    calls = []

    def runner(code, args, timeout):
        calls.append(code)
        return True, "", ""

    item = HarvestItem(task="f", code="def f():\n    return 1",
                       tests="assert f() == 1")
    cfg = HarvestConfig(name="t9", out_root=tmp_path)
    harvest([item], cfg, runner=runner)
    assert calls[0].rstrip().endswith("assert f() == 1")


def test_manifest_written_with_stats(tmp_path) -> None:
    cfg = HarvestConfig(name="t10", out_root=tmp_path)
    result = harvest([_bug_item()], cfg, runner=_runner_by_marker)
    manifest = json.loads(
        (result.output_dir / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["mode"] == "error_harvest"
    assert manifest["stats"]["total"] == 1
    assert manifest["sufficient"] is False
    assert manifest["warning"]
    assert Path(manifest["files"]["train_jsonl"]).exists()


def test_empty_items_graceful(tmp_path) -> None:
    cfg = HarvestConfig(name="t11", out_root=tmp_path)
    result = harvest([], cfg, runner=_runner_ok)
    assert not result.success
    assert result.errors


def test_invalid_item_counted(tmp_path) -> None:
    cfg = HarvestConfig(name="t12", out_root=tmp_path)
    result = harvest([HarvestItem(task="", code="")], cfg, runner=_runner_ok)
    assert result.stats["invalid"] == 1
    assert not result.success


def test_items_from_jsonl_skips_malformed(tmp_path) -> None:
    p = tmp_path / "itens.jsonl"
    p.write_text(
        json.dumps({"task": "t", "code": "print(1)"}) + "\n"
        + "{bad json\n"
        + "[1, 2]\n"
        + "\n",
        encoding="utf-8",
    )
    items = items_from_jsonl(p)
    assert len(items) == 1
    assert items[0].task == "t"
    assert items[0].source == "itens.jsonl"
