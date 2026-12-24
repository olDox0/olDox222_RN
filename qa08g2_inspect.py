from pathlib import Path

ROOT = Path.cwd()

TARGETS = {
    "engine/core/blackboard.py": [
        (1, 300),
    ],
    "engine/core/llm_bridge.py": [
        (1040, 1180),
    ],
    "engine/tools/local_index.py": [
        (1, 100),
        (1115, 1190),
    ],
    "engine/tools/local_index/_build.py": [
        (570, 700),
    ],
    "engine/cli.py": [
        (1800, 1885),
    ],
    "engine/telemetry/cli.py": [
        (1, 120),
    ],
    "tests/test_benchmark_blackboard_and_crawler_guard.py": [
        (1, 100),
    ],
    "tests/test_kv_cache_options.py": [
        (169, 200),
        (331, 370),
    ],
    "tests/test_local_index_build_errors.py": [
        (1, 100),
    ],
    "tests/test_probe_cli.py": [
        (1, 100),
    ],
}

for filename, ranges in TARGETS.items():
    path = ROOT / filename

    print(f"\n{'=' * 70}")
    print(f"ARQUIVO: {filename}")
    print(f"{'=' * 70}")

    if not path.exists():
        print("ARQUIVO NÃO ENCONTRADO")
        continue

    lines = path.read_text(
        encoding="utf-8-sig"
    ).splitlines()

    for start, end in ranges:
        print(f"\n--- LINHAS {start}-{end} ---")

        for i in range(start - 1, min(end, len(lines))):
            print(f"{i + 1:4}: {lines[i]}")