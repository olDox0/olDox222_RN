#!/usr/bin/env python3
"""
Cria dataset de funções Python básicas para treino oneshot.
Foco: funções simples, completas, sem truncamento.
"""
import json
from pathlib import Path

functions = [
    ("soma", "def soma(a: int, b: int) -> int:\n    \"\"\"Soma dois números.\"\"\"\n    return a + b"),
    ("subtracao", "def subtracao(a: int, b: int) -> int:\n    \"\"\"Subtrai b de a.\"\"\"\n    return a - b"),
    ("multiplicacao", "def multiplicacao(a: int, b: int) -> int:\n    \"\"\"Multiplica dois números.\"\"\"\n    return a * b"),
    ("divisao", "def divisao(a: float, b: float) -> float:\n    \"\"\"Divide a por b.\"\"\"\n    if b == 0:\n        raise ValueError(\"Divisão por zero\")\n    return a / b"),
    ("fatorial", "def fatorial(n: int) -> int:\n    \"\"\"Calcula o fatorial de n.\"\"\"\n    if n < 0:\n        raise ValueError(\"n deve ser não negativo\")\n    if n <= 1:\n        return 1\n    return n * fatorial(n - 1)"),
    ("fibonacci", "def fibonacci(n: int) -> int:\n    \"\"\"Retorna o n-ésimo número de Fibonacci.\"\"\"\n    if n <= 0:\n        return 0\n    if n == 1:\n        return 1\n    a, b = 0, 1\n    for _ in range(2, n + 1):\n        a, b = b, a + b\n    return b"),
    ("eh_par", "def eh_par(n: int) -> bool:\n    \"\"\"Verifica se n é par.\"\"\"\n    return n % 2 == 0"),
    ("eh_primo", "def eh_primo(n: int) -> bool:\n    \"\"\"Verifica se n é primo.\"\"\"\n    if n < 2:\n        return False\n    for i in range(2, int(n ** 0.5) + 1):\n        if n % i == 0:\n            return False\n    return True"),
    ("maximo", "def maximo(a: int, b: int) -> int:\n    \"\"\"Retorna o maior entre a e b.\"\"\"\n    return a if a > b else b"),
    ("minimo", "def minimo(a: int, b: int) -> int:\n    \"\"\"Retorna o menor entre a e b.\"\"\"\n    return a if a < b else b"),
    ("absoluto", "def absoluto(n: int) -> int:\n    \"\"\"Retorna o valor absoluto de n.\"\"\"\n    return abs(n)"),
    ("potencia", "def potencia(base: float, expoente: int) -> float:\n    \"\"\"Calcula base elevado a expoente.\"\"\"\n    return base ** expoente"),
    ("raiz_quadrada", "def raiz_quadrada(n: float) -> float:\n    \"\"\"Calcula a raiz quadrada de n.\"\"\"\n    if n < 0:\n        raise ValueError(\"n deve ser não negativo\")\n    return n ** 0.5"),
    ("media", "def media(numeros: list[float]) -> float:\n    \"\"\"Calcula a média de uma lista de números.\"\"\"\n    if not numeros:\n        raise ValueError(\"Lista vazia\")\n    return sum(numeros) / len(numeros)"),
    ("soma_lista", "def soma_lista(numeros: list[int]) -> int:\n    \"\"\"Soma todos os números da lista.\"\"\"\n    return sum(numeros)"),
    ("produto_lista", "def produto_lista(numeros: list[int]) -> int:\n    \"\"\"Multiplica todos os números da lista.\"\"\"\n    resultado = 1\n    for n in numeros:\n        resultado *= n\n    return resultado"),
    ("inverter_string", "def inverter_string(texto: str) -> str:\n    \"\"\"Inverte uma string.\"\"\"\n    return texto[::-1]"),
    ("contar_vogais", "def contar_vogais(texto: str) -> int:\n    \"\"\"Conta o número de vogais em uma string.\"\"\"\n    return sum(1 for c in texto.lower() if c in 'aeiou')"),
    ("contar_palavras", "def contar_palavras(texto: str) -> int:\n    \"\"\"Conta o número de palavras em uma string.\"\"\"\n    return len(texto.split())"),
    ("maiusculas", "def maiusculas(texto: str) -> str:\n    \"\"\"Converte string para maiúsculas.\"\"\"\n    return texto.upper()"),
]

# Criar dataset com system prompt adequado
dataset = []
for name, code in functions:
    dataset.append({
        "messages": [
            {"role": "system", "content": "Você é um assistente de código Python. Responda APENAS com o bloco de código Python, sem explicações adicionais."},
            {"role": "user", "content": f"Escreva uma função python chamada {name} com type hints e docstring."},
            {"role": "assistant", "content": f"```python\n{code}\n```"}
        ]
    })

# Salvar dataset
out_path = Path("data/raw/python_basic.jsonl")
out_path.parent.mkdir(parents=True, exist_ok=True)
with open(out_path, "w", encoding="utf-8") as f:
    for item in dataset:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")

print(f"✅ Dataset criado: {len(dataset)} amostras em {out_path}")
print(f"   Tamanho: {out_path.stat().st_size / 1024:.1f} KB")
