from pathlib import Path
import ast

ROOT = Path.cwd()


def show_matches(filename, patterns, radius=8):
    path = ROOT / filename
    print(f"\n{'=' * 65}\n{filename}\n{'=' * 65}")

    if not path.exists():
        print("ARQUIVO AUSENTE")
        return

    lines = path.read_text(encoding="utf-8").splitlines()
    selected = set()

    for i, line in enumerate(lines):
        if any(p in line for p in patterns):
            selected.update(
                range(max(0, i - radius), min(len(lines), i + radius + 1))
            )

    for i in sorted(selected):
        print(f"{i + 1:5}: {lines[i]}")


show_matches(
    "engine/core/llm_bridge.py",
    ["finish_reason", "response_hard_limit", "_call_engine("],
)

show_matches(
    "engine/core/blackboard.py",
    ["_last_code", "close_session", "post_code_snippet"],
    radius=3,
)

show_matches(
    "engine/tools/local_index/__init__.py",
    ["build_index", "__all__"],
)

show_matches(
    "engine/tools/local_index.py",
    ["def _resolve_zim_path", "Sugestões próximas"],
)

show_matches(
    "engine/cli.py",
    ["def cli(", "def probe_status(", "Display."],
    radius=2,
)

print("\n=== FIM QA08H ===")