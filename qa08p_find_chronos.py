from pathlib import Path
import sys

roots = [
    Path("engine"),
    Path("tests"),
    Path(sys.prefix) / "Lib" / "site-packages",
]

terms = (
    "profiler passivo",
    "flow ativo",
    "[chronos]",
)

for root in roots:
    if not root.exists():
        continue

    print(f"\n=== SEARCH: {root} ===")

    for path in root.rglob("*.py"):
        try:
            lines = path.read_text(
                encoding="utf-8", errors="replace"
            ).splitlines()
        except OSError:
            continue

        for number, line in enumerate(lines, 1):
            if any(term in line.lower() for term in terms):
                print(f"{path}:{number}: {line.strip()}")

print("\n=== SEARCH COMPLETE ===")