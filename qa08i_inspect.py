from pathlib import Path

ranges = {
    "engine/core/llm_bridge.py": [(1040, 1100)],
    "engine/core/blackboard.py": [(90, 140), (280, 295)],
    "engine/tools/local_index.py": [(1070, 1125)],
    "engine/cli.py": [(1815, 1865)],
    "tests/test_kv_cache_options.py": [(310, 375)],
    "tests/test_probe_cli.py": [(1, 180)],
}

for filename, sections in ranges.items():
    path = Path(filename)
    print(f"\n{'=' * 65}\n{filename}\n{'=' * 65}")

    if not path.exists():
        print("AUSENTE")
        continue

    lines = path.read_text(encoding="utf-8").splitlines()

    for start, end in sections:
        print(f"\n--- {start}-{end} ---")
        for n in range(start, min(end, len(lines)) + 1):
            print(f"{n:4}: {lines[n - 1]}")

print("\n=== FIM QA08I ===")