from engine.training.dataset import Sample, _dedup


def make_sample():
    return Sample(
        messages=[
            {"role": "user", "content": "Some dois números."},
            {"role": "assistant", "content": "def soma(a, b):\n    return a + b"},
        ],
        source="teste.jsonl",
        lang="python",
    )


def test_chatml_preserves_roles():
    sample = make_sample()
    result = sample.to_chatml_text()

    assert "<|im_start|>user\n" in result
    assert "<|im_start|>assistant\n" in result
    assert "m['role']" not in result
    assert result.endswith("<|im_start|>assistant\n")


def test_dedup_removes_identical_samples():
    samples = [make_sample(), make_sample(), make_sample()]

    unique, removed = _dedup(samples)

    assert len(unique) == 1
    assert removed == 2


def test_dedup_preserves_different_samples():
    first = make_sample()
    second = make_sample()
    second.messages[0]["content"] = "Multiplique dois números."

    unique, removed = _dedup([first, second])

    assert len(unique) == 2
    assert removed == 0


def test_dedup_preserves_source():
    sample = make_sample()

    unique, _ = _dedup([sample, make_sample()])

    assert unique[0].source == "teste.jsonl"
    assert unique[0].lang == "python"

def test_build_deduplicates_before_sandbox(tmp_path, monkeypatch):
    from engine.training.dataset import DatasetBuilder

    sample = make_sample()
    builder = DatasetBuilder("test_order", out_dir=tmp_path)
    received = []

    monkeypatch.setattr(
        builder,
        "load_sources",
        lambda sources: [sample, make_sample(), make_sample()],
    )

    def fake_sandbox(samples, max_retries):
        received.extend(samples)
        return samples, {
            "total": len(samples),
            "passed": len(samples),
            "corrected": 0,
            "discarded": 0,
            "skipped": 0,
        }

    monkeypatch.setattr(
        builder,
        "_validate_with_sandbox",
        fake_sandbox,
    )

    builder.build(
        sources=["teste.jsonl"],
        enable_sandbox=True,
    )

    assert len(received) == 1
    assert received[0].messages == sample.messages

def test_manifest_separates_duplicates_from_rejections(
    tmp_path, monkeypatch
):
    from engine.training.dataset import DatasetBuilder

    first = make_sample()
    second = make_sample()
    second.messages[0]["content"] = "Multiplique dois números."

    builder = DatasetBuilder("test_manifest", out_dir=tmp_path)

    monkeypatch.setattr(
        builder,
        "load_sources",
        lambda sources: [first, make_sample(), second],
    )

    def fake_sandbox(samples, max_retries):
        assert len(samples) == 2
        return [samples[0]], {
            "total": 2,
            "passed": 1,
            "corrected": 0,
            "discarded": 1,
            "skipped": 0,
        }

    monkeypatch.setattr(
        builder, "_validate_with_sandbox", fake_sandbox
    )

    manifest = builder.build(
        sources=["teste.jsonl"],
        enable_sandbox=True,
    )

    source = manifest.sources[0]
    assert source["samples_in"] == 3
    assert source["samples_dup"] == 1
    assert source["samples_kept"] == 1
    assert manifest.stats["sandbox"]["discarded"] == 1
    assert manifest.stats["total"] == 1

def test_manifest_persisted_to_disk(tmp_path, monkeypatch):
    import json

    from engine.training.dataset import DatasetBuilder

    first = make_sample()
    second = make_sample()
    second.messages[0]["content"] = "Multiplique dois números."

    builder = DatasetBuilder("test_disk", out_dir=tmp_path)

    monkeypatch.setattr(
        builder,
        "load_sources",
        lambda sources: [first, make_sample(), second],
    )

    def fake_sandbox(samples, max_retries):
        return [samples[0]], {
            "total": 2,
            "passed": 1,
            "corrected": 0,
            "discarded": 1,
            "skipped": 0,
        }

    monkeypatch.setattr(
        builder, "_validate_with_sandbox", fake_sandbox
    )

    builder.build(
        sources=["teste.jsonl"],
        enable_sandbox=True,
    )

    path = tmp_path / "manifest.json"
    assert path.is_file()

    data = json.loads(path.read_text(encoding="utf-8"))

    source = data["sources"][0]
    assert source["samples_in"] == 3
    assert source["samples_dup"] == 1
    assert source["samples_kept"] == 1

    stats = data["stats"]
    assert stats["sandbox"]["total"] == 2
    assert stats["sandbox"]["discarded"] == 1
    assert stats["total"] == 1
    assert stats["train"] == 1
    assert stats["val"] == 0

    assert (tmp_path / "train.jsonl").is_file()
    assert (tmp_path / "val.jsonl").is_file()
    assert (tmp_path / "train.txt").is_file()
    assert (tmp_path / "val.txt").is_file()