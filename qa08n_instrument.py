from pathlib import Path

path = Path("tests/test_probe_cli.py")
source = path.read_text(encoding="utf-8")

# Remove a instrumentação anterior, inserida incorretamente.
bad = (
    '    json.loads(result.output)\n'
    '    print("\\n=== PROBE OUTPUT DEBUG ===")\n'
    '    print(repr(result.output))\n'
    '    print("=== END PROBE OUTPUT ===")\n'
)

if bad in source:
    source = source.replace(bad, "", 1)
    print("Instrumentacao anterior removida.")

# Instrumenta exclusivamente os dois testes JSON.
for variable in ("out", "payload"):
    old = f"    {variable} = json.loads(result.output)"
    new = (
        '    print("\\n=== PROBE OUTPUT DEBUG ===")\n'
        '    print(repr(result.output))\n'
        '    print("=== END PROBE OUTPUT ===")\n'
        + old
    )

    if source.count(old) != 1:
        raise RuntimeError(f"Ocorrencia inesperada: {old!r}")

    source = source.replace(old, new, 1)

path.write_text(source, encoding="utf-8")
print("QA08N: instrumentacao aplicada.")