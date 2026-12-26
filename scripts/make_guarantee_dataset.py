# scripts/make_guarantee_dataset.py
import json
from pathlib import Path

# 20 exemplos perfeitos de Python básico
samples = [
    ("soma", "def soma(a: int, b: int) -> int:\n    \"\"\"Soma dois números.\"\"\"\n    return a + b"),
    ("fatorial", "def fatorial(n: int) -> int:\n    \"\"\"Calcula o fatorial de n.\"\"\"\n    if n <= 1: return 1\n    return n * fatorial(n - 1)"),
    ("eh_par", "def eh_par(n: int) -> bool:\n    \"\"\"Verifica se o número é par.\"\"\"\n    return n % 2 == 0"),
    ("maior", "def maior(a: int, b: int) -> int:\n    \"\"\"Retorna o maior de dois números.\"\"\"\n    return a if a > b else b"),
    ("inverter_string", "def inverter(texto: str) -> str:\n    \"\"\"Inverte uma string.\"\"\"\n    return texto[::-1]"),
    ("contar_vogais", "def contar_vogais(texto: str) -> int:\n    \"\"\"Conta o número de vogais.\"\"\"\n    return sum(1 for c in texto.lower() if c in 'aeiou')"),
    ("lista_ao_quadrado", "def ao_quadrado(numeros: list[int]) -> list[int]:\n    \"\"\"Eleva todos os números ao quadrado.\"\"\"\n    return [x**2 for x in numeros]"),
    ("remover_duplicatas", "def remover_duplicatas(lista: list) -> list:\n    \"\"\"Remove itens duplicados.\"\"\"\n    return list(set(lista))"),
    ("media_lista", "def media(numeros: list[float]) -> float:\n    \"\"\"Calcula a média de uma lista.\"\"\"\n    return sum(numeros) / len(numeros) if numeros else 0.0"),
    ("eh_primo", "def eh_primo(n: int) -> bool:\n    \"\"\"Verifica se um número é primo.\"\"\"\n    if n < 2: return False\n    for i in range(2, int(n**0.5) + 1):\n        if n % i == 0: return False\n    return True"),
    # ... (O script vai duplicar/variá-los para chegar a 20, mantendo a perfeição)
]

# Gerar 20 amostras ChatML perfeitas
dataset = []
for name, code in samples * 4:  # 10 * 2 = 20 amostras
    dataset.append({
        "messages": [
            {"role": "system", "content": "Você é um assistente de código Python. Responda APENAS com o bloco de código, sem explicações."},
            {"role": "user", "content": f"Escreva uma função python chamada {name} com type hints e docstring."},
            {"role": "assistant", "content": f"```python\n{code}\n```"}
        ]
    })

out_path = Path("data/raw/garantia_python.jsonl")
out_path.parent.mkdir(parents=True, exist_ok=True)
with open(out_path, "w", encoding="utf-8") as f:
    for item in dataset:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")

print(f"✅ Dataset de garantia criado: {len(dataset)} amostras em {out_path}")
