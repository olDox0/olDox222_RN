from pathlib import Path

p = Path("install.py")
lines = p.read_text(encoding="utf-8").splitlines(keepends=True)

starts = [i for i, l in enumerate(lines) if l.startswith("LLAMA_CMAKE_ARGS = ")]
assert len(starts) == 2, f"esperava 2 definicoes, achei {starts}"

i = starts[1]
j = next(k for k in range(i, len(lines)) if lines[k].startswith("])"))

Path("install.py.bak").write_text("".join(lines), encoding="utf-8")
del lines[i:j + 1]
p.write_text("".join(lines), encoding="utf-8")
print(f"removido: linhas {i + 1} a {j + 1} (backup em install.py.bak)")