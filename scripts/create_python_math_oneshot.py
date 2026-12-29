# scripts/create_python_math_oneshot.py
import json
from pathlib import Path

SAMPLES = [
    {
        "instruction": "Crie uma função para calcular potência (base, exp).",
        "code": """def potencia(base: float, exp: int) -> float:
    \"\"\"Calcula base elevado a exp.\"\"\"
    return base ** exp

if __name__ == "__main__":
    assert potencia(2, 3) == 8
    assert potencia(5, 0) == 1
    print("Testes de potência OK")"""
    },
    {
        "instruction": "Crie uma função para calcular raiz quadrada.",
        "code": """def raiz_quadrada(n: float) -> float:
    \"\"\"Calcula a raiz quadrada de n.\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    return n ** 0.5

if __name__ == "__main__":
    assert raiz_quadrada(9) == 3.0
    assert raiz_quadrada(16) == 4.0
    print("Testes de raiz OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o fatorial de n.",
        "code": """def fatorial(n: int) -> int:
    \"\"\"Calcula o fatorial de um número inteiro n.\"\"\"
    if n <= 1:
        return 1
    return n * fatorial(n - 1)

if __name__ == "__main__":
    assert fatorial(0) == 1
    assert fatorial(5) == 120
    print("Testes de fatorial OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a sequência de Fibonacci até n.",
        "code": """def fibonacci(n: int) -> list[int]:
    \"\"\"Retorna uma lista com a sequência de Fibonacci até n termos.\"\"\"
    if n <= 0:
        return []
    if n == 1:
        return [0]
    
    seq = [0, 1]
    for _ in range(2, n):
        seq.append(seq[-1] + seq[-2])
    return seq

if __name__ == "__main__":
    assert fibonacci(5) == [0, 1, 1, 2, 3]
    print("Testes de Fibonacci OK")"""
    },
    {
        "instruction": "Crie uma função para verificar se um número é primo.",
        "code": """def eh_primo(n: int) -> bool:
    \"\"\"Verifica se um número inteiro é primo.\"\"\"
    if n <= 1:
        return False
    for i in range(2, int(n**0.5) + 1):
        if n % i == 0:
            return False
    return True

if __name__ == "__main__":
    assert eh_primo(2) is True
    assert eh_primo(4) is False
    assert eh_primo(17) is True
    print("Testes de primo OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a média de uma lista de números.",
        "code": """def calcular_media(numeros: list[float]) -> float:
    \"\"\"Calcula a média aritmética de uma lista de números.\"\"\"
    if not numeros:
        return 0.0
    return sum(numeros) / len(numeros)

if __name__ == "__main__":
    assert calcular_media([10, 20, 30]) == 20.0
    assert calcular_media([]) == 0.0
    print("Testes de média OK")"""
    },
    {
        "instruction": "Crie uma função para encontrar o máximo divisor comum (MDC) de dois números.",
        "code": """def mdc(a: int, b: int) -> int:
    \"\"\"Calcula o Máximo Divisor Comum usando o algoritmo de Euclides.\"\"\"
    while b:
        a, b = b, a % b
    return a

if __name__ == "__main__":
    assert mdc(48, 18) == 6
    assert mdc(101, 10) == 1
    print("Testes de MDC OK")"""
    }
]

# Multiplicar as amostras com variações leves de prompt para chegar a ~50
DATASET = []
system_prompt = "Você é o ORN, um assistente de código Python. Sua resposta deve conter APENAS o bloco de código Python, com type hints, docstring e um bloco de self-test com 'assert' no final."

for _ in range(10): # 5 * 10 = 50 amostras
    for item in SAMPLES:
        DATASET.append({
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": item["instruction"]},
                {"role": "assistant", "content": f"```python\n{item['code']}\n```"}
            ]
        })

# Salvar no formato esperado pelo ORN
out_dir = Path("data/processed/python_math_oneshot")
out_dir.mkdir(parents=True, exist_ok=True)

with open(out_dir / "train.jsonl", "w", encoding="utf-8") as f:
    for sample in DATASET[:45]: # 90% train
        f.write(json.dumps({"messages": sample["messages"]}, ensure_ascii=False) + "\n")

with open(out_dir / "val.jsonl", "w", encoding="utf-8") as f:
    for sample in DATASET[45:]: # 10% val
        f.write(json.dumps({"messages": sample["messages"]}, ensure_ascii=False) + "\n")

print(f"Dataset gerado com sucesso em {out_dir} ({len(DATASET)} amostras totais)")
