# scripts/create_python_math_extended.py
"""
Dataset expandido de operações matemáticas com validação por assert.
Cada amostra tem: type hints + docstring + bloco if __name__ == "__main__" com asserts.
Objetivo: ensinar o modelo que código Python válido DEVE ter self-test.
"""
import json
from pathlib import Path

SAMPLES = [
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
        "instruction": "Crie uma função para calcular a sequência de Fibonacci até n termos.",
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
    assert fibonacci(1) == [0]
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
    },
    {
        "instruction": "Crie uma função para calcular a potência de um número (base, exp).",
        "code": """def potencia(base: float, exp: int) -> float:
    \"\"\"Calcula base elevado a exp.\"\"\"
    return base ** exp

if __name__ == "__main__":
    assert potencia(2, 3) == 8
    assert potencia(5, 0) == 1
    assert potencia(3, 2) == 9
    print("Testes de potência OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a raiz quadrada de um número.",
        "code": """def raiz_quadrada(n: float) -> float:
    \"\"\"Calcula a raiz quadrada de n.\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    return n ** 0.5

if __name__ == "__main__":
    assert raiz_quadrada(9) == 3.0
    assert raiz_quadrada(16) == 4.0
    print("Testes de raiz quadrada OK")"""
    },
    {
        "instruction": "Crie uma função para somar todos os números pares de uma lista.",
        "code": """def soma_pares(numeros: list[int]) -> int:
    \"\"\"Soma todos os números pares de uma lista.\"\"\"
    return sum(n for n in numeros if n % 2 == 0)

if __name__ == "__main__":
    assert soma_pares([1, 2, 3, 4, 5, 6]) == 12
    assert soma_pares([1, 3, 5]) == 0
    print("Testes de soma_pares OK")"""
    },
    {
        "instruction": "Crie uma função para inverter uma lista.",
        "code": """def inverter_lista(lista: list) -> list:
    \"\"\"Retorna uma nova lista com os elementos em ordem inversa.\"\"\"
    return lista[::-1]

if __name__ == "__main__":
    assert inverter_lista([1, 2, 3]) == [3, 2, 1]
    assert inverter_lista([]) == []
    print("Testes de inverter_lista OK")"""
    },
    {
        "instruction": "Crie uma função para contar vogais em uma string.",
        "code": """def contar_vogais(texto: str) -> int:
    \"\"\"Conta o número de vogais em uma string.\"\"\"
    vogais = set("aeiouAEIOU")
    return sum(1 for c in texto if c in vogais)

if __name__ == "__main__":
    assert contar_vogais("hello") == 2
    assert contar_vogais("xyz") == 0
    print("Testes de contar_vogais OK")"""
    },
    {
        "instruction": "Crie uma função para encontrar o máximo de uma lista.",
        "code": """def maximo(numeros: list[int]) -> int:
    \"\"\"Retorna o maior número de uma lista.\"\"\"
    if not numeros:
        raise ValueError("lista vazia")
    m = numeros[0]
    for n in numeros[1:]:
        if n > m:
            m = n
    return m

if __name__ == "__main__":
    assert maximo([1, 5, 3, 9, 2]) == 9
    assert maximo([-1, -5, -3]) == -1
    print("Testes de maximo OK")"""
    },
    {
        "instruction": "Crie uma função para encontrar o mínimo de uma lista.",
        "code": """def minimo(numeros: list[int]) -> int:
    \"\"\"Retorna o menor número de uma lista.\"\"\"
    if not numeros:
        raise ValueError("lista vazia")
    m = numeros[0]
    for n in numeros[1:]:
        if n < m:
            m = n
    return m

if __name__ == "__main__":
    assert minimo([1, 5, 3, 9, 2]) == 1
    assert minimo([-1, -5, -3]) == -5
    print("Testes de minimo OK")"""
    },
    {
        "instruction": "Crie uma função para somar os dígitos de um número inteiro.",
        "code": """def soma_digitos(n: int) -> int:
    \"\"\"Soma os dígitos de um número inteiro.\"\"\"
    n = abs(n)
    s = 0
    while n > 0:
        s += n % 10
        n //= 10
    return s

if __name__ == "__main__":
    assert soma_digitos(123) == 6
    assert soma_digitos(999) == 27
    print("Testes de soma_digitos OK")"""
    },
    {
        "instruction": "Crie uma função para verificar se um número é par.",
        "code": """def eh_par(n: int) -> bool:
    \"\"\"Verifica se um número inteiro é par.\"\"\"
    return n % 2 == 0

if __name__ == "__main__":
    assert eh_par(2) is True
    assert eh_par(3) is False
    assert eh_par(0) is True
    print("Testes de eh_par OK")"""
    },
    {
        "instruction": "Crie uma função para converter Celsius para Fahrenheit.",
        "code": """def celsius_para_fahrenheit(c: float) -> float:
    \"\"\"Converte temperatura de Celsius para Fahrenheit.\"\"\"
    return c * 9 / 5 + 32

if __name__ == "__main__":
    assert celsius_para_fahrenheit(0) == 32
    assert celsius_para_fahrenheit(100) == 212
    print("Testes de conversão OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a área de um círculo.",
        "code": """import math

def area_circulo(raio: float) -> float:
    \"\"\"Calcula a área de um círculo dado o raio.\"\"\"
    if raio < 0:
        raise ValueError("raio deve ser não-negativo")
    return math.pi * raio ** 2

if __name__ == "__main__":
    assert abs(area_circulo(1) - math.pi) < 1e-9
    assert abs(area_circulo(2) - 4 * math.pi) < 1e-9
    print("Testes de area_circulo OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o perímetro de um retângulo.",
        "code": """def perimetro_retangulo(largura: float, altura: float) -> float:
    \"\"\"Calcula o perímetro de um retângulo.\"\"\"
    return 2 * (largura + altura)

if __name__ == "__main__":
    assert perimetro_retangulo(3, 4) == 14
    assert perimetro_retangulo(5, 5) == 20
    print("Testes de perimetro_retangulo OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o mínimo múltiplo comum (MMC) de dois números.",
        "code": """def mmc(a: int, b: int) -> int:
    \"\"\"Calcula o Mínimo Múltiplo Comum de dois números.\"\"\"
    def mdc(x: int, y: int) -> int:
        while y:
            x, y = y, x % y
        return x
    return abs(a * b) // mdc(a, b)

if __name__ == "__main__":
    assert mmc(4, 6) == 12
    assert mmc(5, 7) == 35
    print("Testes de MMC OK")"""
    },
    {
        "instruction": "Crie uma função fatorial usando loop iterativo.",
        "code": """def fatorial_iterativo(n: int) -> int:
    \"\"\"Calcula o fatorial de n usando loop.\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    result = 1
    for i in range(2, n + 1):
        result *= i
    return result

if __name__ == "__main__":
    assert fatorial_iterativo(0) == 1
    assert fatorial_iterativo(5) == 120
    print("Testes de fatorial_iterativo OK")"""
    },
    {
        "instruction": "Crie uma função Fibonacci usando loop iterativo.",
        "code": """def fibonacci_iterativo(n: int) -> int:
    \"\"\"Retorna o n-ésimo número de Fibonacci (iterativo).\"\"\"
    if n <= 0:
        return 0
    if n == 1:
        return 1
    a, b = 0, 1
    for _ in range(2, n + 1):
        a, b = b, a + b
    return b

if __name__ == "__main__":
    assert fibonacci_iterativo(0) == 0
    assert fibonacci_iterativo(1) == 1
    assert fibonacci_iterativo(10) == 55
    print("Testes de fibonacci_iterativo OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a soma de uma progressão aritmética.",
        "code": """def soma_pa(a1: float, an: float, n: int) -> float:
    \"\"\"Calcula a soma dos n primeiros termos de uma PA.\"\"\"
    return n * (a1 + an) / 2

if __name__ == "__main__":
    assert soma_pa(1, 10, 10) == 55
    assert soma_pa(2, 20, 10) == 110
    print("Testes de soma_pa OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o produto de todos os elementos de uma lista.",
        "code": """def produto_lista(numeros: list[int]) -> int:
    \"\"\"Calcula o produto de todos os elementos de uma lista.\"\"\"
    if not numeros:
        return 1
    result = 1
    for n in numeros:
        result *= n
    return result

if __name__ == "__main__":
    assert produto_lista([1, 2, 3, 4]) == 24
    assert produto_lista([]) == 1
    print("Testes de produto_lista OK")"""
    },
    {
        "instruction": "Crie uma função para remover duplicatas de uma lista mantendo a ordem.",
        "code": """def remover_duplicadas(lista: list) -> list:
    \"\"\"Remove duplicatas de uma lista mantendo a ordem original.\"\"\"
    vistos = set()
    result = []
    for item in lista:
        if item not in vistos:
            vistos.add(item)
            result.append(item)
    return result

if __name__ == "__main__":
    assert remover_duplicadas([1, 2, 2, 3, 1]) == [1, 2, 3]
    assert remover_duplicadas([]) == []
    print("Testes de remover_duplicadas OK")"""
    },
    {
        "instruction": "Crie uma função para ordenar uma lista usando bubble sort.",
        "code": """def bubble_sort(lista: list[int]) -> list[int]:
    \"\"\"Ordena uma lista usando o algoritmo bubble sort.\"\"\"
    arr = lista.copy()
    n = len(arr)
    for i in range(n):
        for j in range(0, n - i - 1):
            if arr[j] > arr[j + 1]:
                arr[j], arr[j + 1] = arr[j + 1], arr[j]
    return arr

if __name__ == "__main__":
    assert bubble_sort([3, 1, 4, 1, 5]) == [1, 1, 3, 4, 5]
    assert bubble_sort([]) == []
    print("Testes de bubble_sort OK")"""
    },
    {
        "instruction": "Crie uma função para busca binária em uma lista ordenada.",
        "code": """def busca_binaria(lista: list[int], alvo: int) -> int:
    \"\"\"Retorna o índice do alvo na lista, ou -1 se não encontrado.\"\"\"
    esq, dir = 0, len(lista) - 1
    while esq <= dir:
        meio = (esq + dir) // 2
        if lista[meio] == alvo:
            return meio
        elif lista[meio] < alvo:
            esq = meio + 1
        else:
            dir = meio - 1
    return -1

if __name__ == "__main__":
    assert busca_binaria([1, 2, 3, 4, 5], 3) == 2
    assert busca_binaria([1, 2, 3, 4, 5], 6) == -1
    print("Testes de busca_binaria OK")"""
    },
    {
        "instruction": "Crie uma função para verificar se uma string é palíndromo.",
        "code": """def eh_palindromo(texto: str) -> bool:
    \"\"\"Verifica se uma string é palíndromo (ignora espaços e maiúsculas).\"\"\"
    limpo = texto.replace(" ", "").lower()
    return limpo == limpo[::-1]

if __name__ == "__main__":
    assert eh_palindromo("arara") is True
    assert eh_palindromo("abc") is False
    assert eh_palindromo("A base do teto desaba") is True
    print("Testes de eh_palindromo OK")"""
    },
    {
        "instruction": "Crie uma função para contar palavras em uma string.",
        "code": """def contar_palavras(texto: str) -> int:
    \"\"\"Conta o número de palavras em uma string.\"\"\"
    return len(texto.split())

if __name__ == "__main__":
    assert contar_palavras("hello world") == 2
    assert contar_palavras("") == 0
    assert contar_palavras("one") == 1
    print("Testes de contar_palavras OK")"""
    },
    {
        "instruction": "Crie uma função para calcular potência de forma iterativa.",
        "code": """def potencia_iterativa(base: float, exp: int) -> float:
    \"\"\"Calcula base elevado a exp usando loop.\"\"\"
    if exp < 0:
        return 1 / potencia_iterativa(base, -exp)
    result = 1
    for _ in range(exp):
        result *= base
    return result

if __name__ == "__main__":
    assert potencia_iterativa(2, 3) == 8
    assert potencia_iterativa(5, 0) == 1
    print("Testes de potencia_iterativa OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a raiz quadrada usando o método de Newton.",
        "code": """def raiz_newton(n: float, tol: float = 1e-9) -> float:
    \"\"\"Calcula a raiz quadrada usando o método de Newton.\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    if n == 0:
        return 0.0
    x = n
    while True:
        novo_x = (x + n / x) / 2
        if abs(x - novo_x) < tol:
            return novo_x
        x = novo_x

if __name__ == "__main__":
    assert abs(raiz_newton(9) - 3.0) < 1e-6
    assert abs(raiz_newton(16) - 4.0) < 1e-6
    print("Testes de raiz_newton OK")"""
    },
]

# Multiplicar as amostras com variações leves de prompt
DATASET = []
system_prompt = (
    "Você é o ORN, um assistente de código Python. "
    "Sua resposta deve conter APENAS o bloco de código Python, "
    "com type hints, docstring e um bloco de self-test com 'assert' no final."
)

# 30 funções × 3 variações = 90 amostras
for _ in range(3):
    for item in SAMPLES:
        DATASET.append({
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": item["instruction"]},
                {"role": "assistant", "content": f"```python\n{item['code']}\n```"}
            ]
        })

# Salvar no formato esperado pelo ORN
out_dir = Path("data/processed/python_math_v2")
out_dir.mkdir(parents=True, exist_ok=True)

# 90% train, 10% val
split_idx = int(len(DATASET) * 0.9)
train_data = DATASET[:split_idx]
val_data = DATASET[split_idx:]

with open(out_dir / "train.jsonl", "w", encoding="utf-8") as f:
    for sample in train_data:
        f.write(json.dumps({"messages": sample["messages"]}, ensure_ascii=False) + "\n")

with open(out_dir / "val.jsonl", "w", encoding="utf-8") as f:
    for sample in val_data:
        f.write(json.dumps({"messages": sample["messages"]}, ensure_ascii=False) + "\n")

print(f"Dataset gerado com sucesso em {out_dir}")
print(f"  Total: {len(DATASET)} amostras")
print(f"  Train: {len(train_data)}")
print(f"  Val:   {len(val_data)}")
