import json
import ast
from pathlib import Path
from collections import Counter

path = Path("data/training/python_code.jsonl")

records = []
invalid = 0
syntax_errors = 0
functions = Counter()

with path.open(encoding="utf-8") as f:
    for line in f:
        try:
            item = json.loads(line)
            code = item["text"]
            records.append(code)

            try:
                tree = ast.parse(code)
                for node in ast.walk(tree):
                    if isinstance(node, ast.FunctionDef):
                        functions[node.name] += 1
            except SyntaxError:
                syntax_errors += 1

        except (json.JSONDecodeError, KeyError):
            invalid += 1

counts = Counter(records)

print("=== AUDITORIA PYTHON ===")
print("Registros:", len(records))
print("Únicos:", len(counts))
print("Duplicados:", len(records) - len(counts))
print("JSON inválido:", invalid)
print("Erros sintáticos:", syntax_errors)
print("Funções distintas:", len(functions))

print("\n=== FUNÇÕES ===")
for name, count in functions.most_common(30):
    print(f"{name}: {count}")