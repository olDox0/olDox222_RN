import ast
from pathlib import Path

ROOT = Path.cwd()

TARGETS = {
    "DoxoBoard": None,
    "test_bridge_config_disable_tokens": 35,
    "test_call_engine_extends_when_finish_reason_is_length": 60,
    "test_build_index_missing_file_includes_close_match_hint": 50,
    "test_orn_probe_status_json": 40,
    "test_orn_probe_status_offline_json_strict": 40,
}

for path in ROOT.rglob("*.py"):
    if any(part in {
        "venv", ".venv", ".git", "__pycache__",
        "build", "dist"
    } for part in path.parts):
        continue

    try:
        source = path.read_text(encoding="utf-8-sig")
        tree = ast.parse(source)
    except (OSError, UnicodeError, SyntaxError):
        continue

    lines = source.splitlines()

    for node in ast.walk(tree):
        if not isinstance(
            node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue

        if node.name not in TARGETS:
            continue

        start = node.lineno
        end = node.end_lineno

        if node.name == "DoxoBoard":
            end = min(end, start + 100)

        print(f"\n=== {path.relative_to(ROOT)}:{start}-{end} ===")

        for i in range(start - 1, end):
            print(f"{i + 1:4}: {lines[i]}")