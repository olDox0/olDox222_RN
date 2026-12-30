#!/usr/bin/env python3
"""
Dataset CoT v2 — Expandido para 60 amostras
Cobre: recursão, iteração, validação, edge cases, algoritmos clássicos
Padrão: [THINK] raciocínio passo a passo [/THINK] + código com type hints + asserts
"""
import json
from pathlib import Path

# 60 amostras: 6 categorias × 10 variações
SAMPLES = []

# ═══════════════════════════════════════════════════════════════
# CATEGORIA 1: Recursão com caso base (10 amostras)
# ═══════════════════════════════════════════════════════════════
SAMPLES.extend([
    {
        "instruction": "Crie uma função fatorial recursiva",
        "think": """Para calcular fatorial de n:
1. Caso base: n <= 1 retorna 1
2. Passo recursivo: n * fatorial(n-1)
3. Validação: n deve ser não-negativo
4. Type hints: (n: int) -> int""",
        "code": """def fatorial(n: int) -> int:
    \"\"\"Calcula o fatorial de n (n!).\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    if n <= 1:
        return 1
    return n * fatorial(n - 1)

if __name__ == "__main__":
    assert fatorial(0) == 1
    assert fatorial(5) == 120
    assert fatorial(10) == 3628800
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função Fibonacci recursiva",
        "think": """Para calcular Fibonacci:
1. Casos base: F(0)=0, F(1)=1
2. Passo recursivo: F(n) = F(n-1) + F(n-2)
3. Validação: n deve ser não-negativo
4. Atenção: recursão pura é exponencial, mas ok para n pequeno""",
        "code": """def fibonacci(n: int) -> int:
    \"\"\"Retorna o n-ésimo número de Fibonacci.\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    if n == 0:
        return 0
    if n == 1:
        return 1
    return fibonacci(n - 1) + fibonacci(n - 2)

if __name__ == "__main__":
    assert fibonacci(0) == 0
    assert fibonacci(1) == 1
    assert fibonacci(10) == 55
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para soma de dígitos recursiva",
        "think": """Para somar dígitos de n:
1. Caso base: n < 10 retorna n
2. Passo recursivo: (n % 10) + soma_digitos(n // 10)
3. Validação: n deve ser não-negativo
4. Exemplo: 123 → 1 + 2 + 3 = 6""",
        "code": """def soma_digitos(n: int) -> int:
    \"\"\"Soma os dígitos de um número inteiro.\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    if n < 10:
        return n
    return (n % 10) + soma_digitos(n // 10)

if __name__ == "__main__":
    assert soma_digitos(0) == 0
    assert soma_digitos(123) == 6
    assert soma_digitos(999) == 27
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para potência recursiva",
        "think": """Para calcular base^exp recursivamente:
1. Caso base: exp == 0 retorna 1
2. Passo recursivo: base * potencia(base, exp-1)
3. Validação: exp deve ser não-negativo
4. Exemplo: 2^3 = 2 * 2^2 = 2 * 2 * 2^1 = 8""",
        "code": """def potencia(base: float, exp: int) -> float:
    \"\"\"Calcula base elevado a exp recursivamente.\"\"\"
    if exp < 0:
        raise ValueError("exp deve ser não-negativo")
    if exp == 0:
        return 1.0
    return base * potencia(base, exp - 1)

if __name__ == "__main__":
    assert potencia(2, 0) == 1.0
    assert potencia(2, 3) == 8.0
    assert potencia(3, 2) == 9.0
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para contar elementos de uma lista recursivamente",
        "think": """Para contar elementos recursivamente:
1. Caso base: lista vazia retorna 0
2. Passo recursivo: 1 + contar(lista[1:])
3. Sem validação especial necessária
4. Exemplo: [1,2,3] → 1 + contar([2,3]) → 1 + 1 + contar([3]) → 3""",
        "code": """def contar(lista: list) -> int:
    \"\"\"Conta elementos de uma lista recursivamente.\"\"\"
    if not lista:
        return 0
    return 1 + contar(lista[1:])

if __name__ == "__main__":
    assert contar([]) == 0
    assert contar([1]) == 1
    assert contar([1, 2, 3]) == 3
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para inverter string recursivamente",
        "think": """Para inverter string recursivamente:
1. Caso base: string vazia ou com 1 char retorna ela mesma
2. Passo recursivo: inverter(s[1:]) + s[0]
3. Exemplo: "abc" → inverter("bc") + "a" → "cb" + "a" = "cba\"""",
        "code": """def inverter(s: str) -> str:
    \"\"\"Inverte uma string recursivamente.\"\"\"
    if len(s) <= 1:
        return s
    return inverter(s[1:]) + s[0]

if __name__ == "__main__":
    assert inverter("") == ""
    assert inverter("a") == "a"
    assert inverter("abc") == "cba"
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para soma de lista recursiva",
        "think": """Para somar lista recursivamente:
1. Caso base: lista vazia retorna 0
2. Passo recursivo: lista[0] + soma(lista[1:])
3. Exemplo: [1,2,3] → 1 + soma([2,3]) → 1 + 2 + soma([3]) → 6""",
        "code": """def soma_lista(lista: list[int]) -> int:
    \"\"\"Soma elementos de uma lista recursivamente.\"\"\"
    if not lista:
        return 0
    return lista[0] + soma_lista(lista[1:])

if __name__ == "__main__":
    assert soma_lista([]) == 0
    assert soma_lista([1]) == 1
    assert soma_lista([1, 2, 3]) == 6
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para verificar palíndromo recursivamente",
        "think": """Para verificar palíndromo recursivamente:
1. Caso base: string com 0 ou 1 char é palíndromo
2. Passo recursivo: s[0] == s[-1] and eh_palindromo(s[1:-1])
3. Exemplo: "arara" → 'a'=='a' and palíndromo("rar") → True""",
        "code": """def eh_palindromo(s: str) -> bool:
    \"\"\"Verifica se string é palíndromo recursivamente.\"\"\"
    if len(s) <= 1:
        return True
    if s[0] != s[-1]:
        return False
    return eh_palindromo(s[1:-1])

if __name__ == "__main__":
    assert eh_palindromo("") is True
    assert eh_palindromo("a") is True
    assert eh_palindromo("arara") is True
    assert eh_palindromo("python") is False
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para máximo de lista recursivo",
        "think": """Para encontrar máximo recursivamente:
1. Caso base: lista com 1 elemento retorna esse elemento
2. Passo recursivo: max(lista[0], maximo(lista[1:]))
3. Validação: lista não pode estar vazia
4. Exemplo: [3,1,4,1,5] → max(3, maximo([1,4,1,5])) → 5""",
        "code": """def maximo(lista: list[int]) -> int:
    \"\"\"Encontra o máximo de uma lista recursivamente.\"\"\"
    if not lista:
        raise ValueError("lista não pode estar vazia")
    if len(lista) == 1:
        return lista[0]
    return max(lista[0], maximo(lista[1:]))

if __name__ == "__main__":
    assert maximo([1]) == 1
    assert maximo([3, 1, 4, 1, 5]) == 5
    assert maximo([-1, -5, -3]) == -1
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para MDC recursivo (algoritmo de Euclides)",
        "think": """Para calcular MDC recursivamente:
1. Caso base: b == 0 retorna a
2. Passo recursivo: mdc(b, a % b)
3. Validação: a e b devem ser não-negativos
4. Exemplo: mdc(48, 18) → mdc(18, 12) → mdc(12, 6) → mdc(6, 0) → 6""",
        "code": """def mdc(a: int, b: int) -> int:
    \"\"\"Calcula MDC recursivamente (algoritmo de Euclides).\"\"\"
    if a < 0 or b < 0:
        raise ValueError("a e b devem ser não-negativos")
    if b == 0:
        return a
    return mdc(b, a % b)

if __name__ == "__main__":
    assert mdc(48, 18) == 6
    assert mdc(101, 10) == 1
    assert mdc(100, 25) == 25
    print("✓ Testes OK")"""
    },
])

# ═══════════════════════════════════════════════════════════════
# CATEGORIA 2: Iteração com loops (10 amostras)
# ═══════════════════════════════════════════════════════════════
SAMPLES.extend([
    {
        "instruction": "Crie uma função fatorial iterativa",
        "think": """Para calcular fatorial iterativamente:
1. Validar n >= 0
2. Inicializar result = 1
3. Loop de 2 até n+1, multiplicando result *= i
4. Retornar result
5. Exemplo: 5! = 1 * 2 * 3 * 4 * 5 = 120""",
        "code": """def fatorial_iterativo(n: int) -> int:
    \"\"\"Calcula fatorial iterativamente.\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    result = 1
    for i in range(2, n + 1):
        result *= i
    return result

if __name__ == "__main__":
    assert fatorial_iterativo(0) == 1
    assert fatorial_iterativo(5) == 120
    assert fatorial_iterativo(10) == 3628800
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função Fibonacci iterativa",
        "think": """Para calcular Fibonacci iterativamente:
1. Validar n >= 0
2. Casos base: n=0 retorna 0, n=1 retorna 1
3. Loop de 2 até n+1, atualizando a, b = b, a+b
4. Retornar b
5. Exemplo: F(10) = 55""",
        "code": """def fibonacci_iterativo(n: int) -> int:
    \"\"\"Retorna o n-ésimo Fibonacci iterativamente.\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    if n == 0:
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
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para verificar se número é primo",
        "think": """Para verificar se n é primo:
1. Casos especiais: n <= 1 não é primo, n == 2 é primo
2. Se n é par, não é primo
3. Loop de 3 até sqrt(n), passo 2
4. Se encontrar divisor, retorna False
5. Exemplo: 17 é primo (não divisível por 2,3)""",
        "code": """def eh_primo(n: int) -> bool:
    \"\"\"Verifica se n é primo.\"\"\"
    if n <= 1:
        return False
    if n == 2:
        return True
    if n % 2 == 0:
        return False
    for i in range(3, int(n**0.5) + 1, 2):
        if n % i == 0:
            return False
    return True

if __name__ == "__main__":
    assert eh_primo(2) is True
    assert eh_primo(4) is False
    assert eh_primo(17) is True
    assert eh_primo(18) is False
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular MDC iterativo",
        "think": """Para calcular MDC iterativamente:
1. Loop enquanto b != 0
2. Atualizar a, b = b, a % b
3. Retornar a quando b == 0
4. Exemplo: mdc(48, 18) → (18, 12) → (12, 6) → (6, 0) → 6""",
        "code": """def mdc_iterativo(a: int, b: int) -> int:
    \"\"\"Calcula MDC iterativamente.\"\"\"
    while b != 0:
        a, b = b, a % b
    return a

if __name__ == "__main__":
    assert mdc_iterativo(48, 18) == 6
    assert mdc_iterativo(101, 10) == 1
    assert mdc_iterativo(100, 25) == 25
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular raiz quadrada (método de Newton)",
        "think": """Para calcular raiz quadrada por Newton:
1. Validar n >= 0
2. Caso especial: n == 0 retorna 0
3. Inicializar x = n
4. Loop: novo_x = (x + n/x) / 2
5. Parar quando |x - novo_x| < tolerância
6. Exemplo: sqrt(9) → converge para 3.0""",
        "code": """def raiz_newton(n: float, tol: float = 1e-9) -> float:
    \"\"\"Calcula raiz quadrada pelo método de Newton.\"\"\"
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
    assert abs(raiz_newton(2) - 1.41421356) < 1e-6
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para busca binária iterativa",
        "think": """Para busca binária iterativa:
1. Inicializar esq=0, dir=len(lista)-1
2. Loop enquanto esq <= dir
3. Calcular meio = (esq + dir) // 2
4. Se lista[meio] == alvo, retornar meio
5. Se lista[meio] < alvo, esq = meio + 1
6. Senão, dir = meio - 1
7. Retornar -1 se não encontrado""",
        "code": """def busca_binaria(lista: list[int], alvo: int) -> int:
    \"\"\"Busca binária iterativa. Retorna índice ou -1.\"\"\"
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
    assert busca_binaria([], 1) == -1
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função bubble sort",
        "think": """Para bubble sort:
1. Copiar lista para não modificar original
2. Loop externo i de 0 até n
3. Loop interno j de 0 até n-i-1
4. Se arr[j] > arr[j+1], trocar
5. Retornar lista ordenada
6. Exemplo: [3,1,2] → [1,3,2] → [1,2,3]""",
        "code": """def bubble_sort(lista: list[int]) -> list[int]:
    \"\"\"Ordena lista usando bubble sort.\"\"\"
    arr = lista.copy()
    n = len(arr)
    for i in range(n):
        for j in range(0, n - i - 1):
            if arr[j] > arr[j + 1]:
                arr[j], arr[j + 1] = arr[j + 1], arr[j]
    return arr

if __name__ == "__main__":
    assert bubble_sort([3, 1, 2]) == [1, 2, 3]
    assert bubble_sort([5, 4, 3, 2, 1]) == [1, 2, 3, 4, 5]
    assert bubble_sort([]) == []
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular média de lista",
        "think": """Para calcular média:
1. Validar lista não vazia
2. Somar todos os elementos
3. Dividir pelo comprimento
4. Retornar resultado como float
5. Exemplo: [10, 20, 30] → 60 / 3 = 20.0""",
        "code": """def media(lista: list[float]) -> float:
    \"\"\"Calcula média aritmética de uma lista.\"\"\"
    if not lista:
        raise ValueError("lista não pode estar vazia")
    return sum(lista) / len(lista)

if __name__ == "__main__":
    assert media([10, 20, 30]) == 20.0
    assert media([1, 2, 3, 4, 5]) == 3.0
    assert media([100]) == 100.0
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para contar vogais em string",
        "think": """Para contar vogais:
1. Definir conjunto de vogais (maiúsculas e minúsculas)
2. Inicializar contador = 0
3. Loop por cada caractere da string
4. Se caractere está no conjunto, incrementa contador
5. Retornar contador
6. Exemplo: "hello" → 2 (e, o)""",
        "code": """def contar_vogais(texto: str) -> int:
    \"\"\"Conta vogais em uma string.\"\"\"
    vogais = set("aeiouAEIOU")
    contador = 0
    for c in texto:
        if c in vogais:
            contador += 1
    return contador

if __name__ == "__main__":
    assert contar_vogais("hello") == 2
    assert contar_vogais("xyz") == 0
    assert contar_vogais("AEIOU") == 5
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para inverter lista",
        "think": """Para inverter lista:
1. Criar nova lista vazia
2. Loop por lista original de trás para frente
3. Adicionar cada elemento à nova lista
4. Retornar nova lista
5. Alternativa: usar slicing lista[::-1]
6. Exemplo: [1,2,3] → [3,2,1]""",
        "code": """def inverter_lista(lista: list) -> list:
    \"\"\"Inverte uma lista.\"\"\"
    resultado = []
    for i in range(len(lista) - 1, -1, -1):
        resultado.append(lista[i])
    return resultado

if __name__ == "__main__":
    assert inverter_lista([1, 2, 3]) == [3, 2, 1]
    assert inverter_lista([]) == []
    assert inverter_lista([1]) == [1]
    print("✓ Testes OK")"""
    },
])

# ═══════════════════════════════════════════════════════════════
# CATEGORIA 3: Validação e edge cases (10 amostras)
# ═══════════════════════════════════════════════════════════════
SAMPLES.extend([
    {
        "instruction": "Crie uma função para dividir com validação de divisão por zero",
        "think": """Para divisão segura:
1. Validar divisor != 0
2. Se divisor == 0, levantar ValueError
3. Retornar dividendo / divisor
4. Type hints: (a: float, b: float) -> float
5. Exemplo: 10/2 = 5.0, 10/0 → ValueError""",
        "code": """def dividir(a: float, b: float) -> float:
    \"\"\"Divide a por b com validação.\"\"\"
    if b == 0:
        raise ValueError("divisor não pode ser zero")
    return a / b

if __name__ == "__main__":
    assert dividir(10, 2) == 5.0
    assert dividir(7, 2) == 3.5
    try:
        dividir(1, 0)
        assert False, "deveria levantar ValueError"
    except ValueError:
        pass
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular raiz quadrada com validação",
        "think": """Para raiz quadrada segura:
1. Validar n >= 0
2. Se n < 0, levantar ValueError
3. Retornar n ** 0.5
4. Type hints: (n: float) -> float
5. Exemplo: sqrt(9) = 3.0, sqrt(-1) → ValueError""",
        "code": """def raiz_quadrada(n: float) -> float:
    \"\"\"Calcula raiz quadrada com validação.\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    return n ** 0.5

if __name__ == "__main__":
    assert raiz_quadrada(9) == 3.0
    assert raiz_quadrada(16) == 4.0
    assert raiz_quadrada(0) == 0.0
    try:
        raiz_quadrada(-1)
        assert False, "deveria levantar ValueError"
    except ValueError:
        pass
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para acessar elemento de lista com validação de índice",
        "think": """Para acesso seguro a lista:
1. Validar índice está dentro dos limites
2. Se indice < 0 ou indice >= len(lista), levantar IndexError
3. Retornar lista[indice]
4. Type hints: (lista: list, indice: int) -> Any
5. Exemplo: acessar([1,2,3], 1) = 2, acessar([], 0) → IndexError""",
        "code": """def acessar(lista: list, indice: int):
    \"\"\"Acessa elemento com validação de índice.\"\"\"
    if indice < 0 or indice >= len(lista):
        raise IndexError(f"índice {indice} fora dos limites")
    return lista[indice]

if __name__ == "__main__":
    assert acessar([1, 2, 3], 0) == 1
    assert acessar([1, 2, 3], 2) == 3
    try:
        acessar([], 0)
        assert False, "deveria levantar IndexError"
    except IndexError:
        pass
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para converter temperatura Celsius para Fahrenheit",
        "think": """Para conversão C→F:
1. Fórmula: F = C * 9/5 + 32
2. Type hints: (c: float) -> float
3. Sem validação especial (qualquer temperatura é válida)
4. Exemplo: 0°C = 32°F, 100°C = 212°F""",
        "code": """def celsius_para_fahrenheit(c: float) -> float:
    \"\"\"Converte Celsius para Fahrenheit.\"\"\"
    return c * 9 / 5 + 32

if __name__ == "__main__":
    assert celsius_para_fahrenheit(0) == 32
    assert celsius_para_fahrenheit(100) == 212
    assert celsius_para_fahrenheit(37) == 98.6
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular área de círculo com validação",
        "think": """Para área de círculo:
1. Validar raio >= 0
2. Se raio < 0, levantar ValueError
3. Fórmula: π * raio²
4. Usar math.pi para precisão
5. Exemplo: raio=1 → π, raio=2 → 4π""",
        "code": """import math

def area_circulo(raio: float) -> float:
    \"\"\"Calcula área de círculo com validação.\"\"\"
    if raio < 0:
        raise ValueError("raio deve ser não-negativo")
    return math.pi * raio ** 2

if __name__ == "__main__":
    assert abs(area_circulo(1) - math.pi) < 1e-9
    assert abs(area_circulo(2) - 4 * math.pi) < 1e-9
    assert area_circulo(0) == 0.0
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular perímetro de retângulo com validação",
        "think": """Para perímetro de retângulo:
1. Validar largura >= 0 e altura >= 0
2. Se algum valor < 0, levantar ValueError
3. Fórmula: 2 * (largura + altura)
4. Exemplo: 3x4 → 14, 5x5 → 20""",
        "code": """def perimetro_retangulo(largura: float, altura: float) -> float:
    \"\"\"Calcula perímetro de retângulo com validação.\"\"\"
    if largura < 0 or altura < 0:
        raise ValueError("dimensões devem ser não-negativas")
    return 2 * (largura + altura)

if __name__ == "__main__":
    assert perimetro_retangulo(3, 4) == 14
    assert perimetro_retangulo(5, 5) == 20
    assert perimetro_retangulo(0, 10) == 20
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular MMC (mínimo múltiplo comum)",
        "think": """Para calcular MMC:
1. Usar relação: MMC(a,b) = |a*b| / MDC(a,b)
2. Implementar MDC auxiliar (algoritmo de Euclides)
3. Validar a e b não-negativos
4. Exemplo: MMC(4,6) = 12, MMC(5,7) = 35""",
        "code": """def mmc(a: int, b: int) -> int:
    \"\"\"Calcula MMC de dois números.\"\"\"
    def mdc(x: int, y: int) -> int:
        while y:
            x, y = y, x % y
        return x
    if a < 0 or b < 0:
        raise ValueError("a e b devem ser não-negativos")
    if a == 0 or b == 0:
        return 0
    return abs(a * b) // mdc(a, b)

if __name__ == "__main__":
    assert mmc(4, 6) == 12
    assert mmc(5, 7) == 35
    assert mmc(10, 15) == 30
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular potência com expoente negativo",
        "think": """Para potência com expoente negativo:
1. Se exp < 0, calcular 1 / potencia(base, -exp)
2. Se exp == 0, retornar 1
3. Caso contrário, loop multiplicando base exp vezes
4. Exemplo: 2^-1 = 0.5, 2^3 = 8""",
        "code": """def potencia_completa(base: float, exp: int) -> float:
    \"\"\"Calcula base^exp suportando expoentes negativos.\"\"\"
    if exp < 0:
        return 1 / potencia_completa(base, -exp)
    if exp == 0:
        return 1.0
    result = 1.0
    for _ in range(exp):
        result *= base
    return result

if __name__ == "__main__":
    assert potencia_completa(2, 3) == 8.0
    assert potencia_completa(2, 0) == 1.0
    assert potencia_completa(2, -1) == 0.5
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular fatorial com memoização",
        "think": """Para fatorial com memoização:
1. Criar cache (dict) fora da função
2. Verificar se n já está no cache
3. Se não estiver, calcular e armazenar
4. Retornar valor do cache
5. Exemplo: fatorial(5) calcula uma vez, próxima chamada é O(1)""",
        "code": """_cache = {}

def fatorial_memo(n: int) -> int:
    \"\"\"Calcula fatorial com memoização.\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    if n in _cache:
        return _cache[n]
    if n <= 1:
        result = 1
    else:
        result = n * fatorial_memo(n - 1)
    _cache[n] = result
    return result

if __name__ == "__main__":
    assert fatorial_memo(0) == 1
    assert fatorial_memo(5) == 120
    assert fatorial_memo(10) == 3628800
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular Fibonacci com memoização",
        "think": """Para Fibonacci com memoização:
1. Criar cache (dict) fora da função
2. Verificar se n já está no cache
3. Se não estiver, calcular recursivamente e armazenar
4. Retornar valor do cache
5. Exemplo: fibonacci(10) calcula uma vez, próxima é O(1)""",
        "code": """_cache_fib = {}

def fibonacci_memo(n: int) -> int:
    \"\"\"Calcula Fibonacci com memoização.\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    if n in _cache_fib:
        return _cache_fib[n]
    if n == 0:
        result = 0
    elif n == 1:
        result = 1
    else:
        result = fibonacci_memo(n - 1) + fibonacci_memo(n - 2)
    _cache_fib[n] = result
    return result

if __name__ == "__main__":
    assert fibonacci_memo(0) == 0
    assert fibonacci_memo(1) == 1
    assert fibonacci_memo(10) == 55
    print("✓ Testes OK")"""
    },
])

# ═══════════════════════════════════════════════════════════════
# CATEGORIA 4: Estruturas de dados (10 amostras)
# ═══════════════════════════════════════════════════════════════
SAMPLES.extend([
    {
        "instruction": "Crie uma função para remover duplicatas de lista mantendo ordem",
        "think": """Para remover duplicatas:
1. Criar set para rastrear vistos
2. Criar lista resultado vazia
3. Loop por lista original
4. Se item não está no set, adicionar ao set e à resultado
5. Retornar resultado
6. Exemplo: [1,2,2,3,1] → [1,2,3]""",
        "code": """def remover_duplicadas(lista: list) -> list:
    \"\"\"Remove duplicatas mantendo ordem original.\"\"\"
    vistos = set()
    resultado = []
    for item in lista:
        if item not in vistos:
            vistos.add(item)
            resultado.append(item)
    return resultado

if __name__ == "__main__":
    assert remover_duplicadas([1, 2, 2, 3, 1]) == [1, 2, 3]
    assert remover_duplicadas([]) == []
    assert remover_duplicadas([1, 1, 1]) == [1]
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para achatar lista de listas",
        "think": """Para achatar lista de listas:
1. Criar lista resultado vazia
2. Loop por cada sublista
3. Loop interno por cada elemento da sublista
4. Adicionar elemento ao resultado
5. Retornar resultado
6. Exemplo: [[1,2],[3,4]] → [1,2,3,4]""",
        "code": """def achatar(lista_de_listas: list[list]) -> list:
    \"\"\"Achata lista de listas em lista simples.\"\"\"
    resultado = []
    for sublista in lista_de_listas:
        for item in sublista:
            resultado.append(item)
    return resultado

if __name__ == "__main__":
    assert achatar([[1, 2], [3, 4]]) == [1, 2, 3, 4]
    assert achatar([]) == []
    assert achatar([[], [1], []]) == [1]
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para agrupar elementos por chave",
        "think": """Para agrupar por chave:
1. Criar dict vazio
2. Loop por lista de tuplas (chave, valor)
3. Se chave não está no dict, criar lista vazia
4. Adicionar valor à lista da chave
5. Retornar dict
6. Exemplo: [('a',1),('b',2),('a',3)] → {'a':[1,3],'b':[2]}""",
        "code": """def agrupar_por(pares: list[tuple]) -> dict:
    \"\"\"Agrupa valores por chave.\"\"\"
    resultado = {}
    for chave, valor in pares:
        if chave not in resultado:
            resultado[chave] = []
        resultado[chave].append(valor)
    return resultado

if __name__ == "__main__":
    assert agrupar_por([('a', 1), ('b', 2), ('a', 3)]) == {'a': [1, 3], 'b': [2]}
    assert agrupar_por([]) == {}
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para contar frequência de elementos",
        "think": """Para contar frequência:
1. Criar dict vazio
2. Loop por lista
3. Se elemento não está no dict, inicializar com 0
4. Incrementar contador do elemento
5. Retornar dict
6. Exemplo: [1,2,2,3] → {1:1, 2:2, 3:1}""",
        "code": """def contar_frequencia(lista: list) -> dict:
    \"\"\"Conta frequência de elementos.\"\"\"
    frequencia = {}
    for item in lista:
        if item not in frequencia:
            frequencia[item] = 0
        frequencia[item] += 1
    return frequencia

if __name__ == "__main__":
    assert contar_frequencia([1, 2, 2, 3]) == {1: 1, 2: 2, 3: 1}
    assert contar_frequencia([]) == {}
    assert contar_frequencia(['a', 'b', 'a']) == {'a': 2, 'b': 1}
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para encontrar elementos comuns entre duas listas",
        "think": """Para encontrar interseção:
1. Converter primeira lista para set
2. Criar lista resultado vazia
3. Loop por segunda lista
4. Se elemento está no set, adicionar ao resultado
5. Retornar resultado
6. Exemplo: [1,2,3] ∩ [2,3,4] → [2,3]""",
        "code": """def intersecao(lista1: list, lista2: list) -> list:
    \"\"\"Encontra elementos comuns entre duas listas.\"\"\"
    set1 = set(lista1)
    resultado = []
    for item in lista2:
        if item in set1:
            resultado.append(item)
    return resultado

if __name__ == "__main__":
    assert sorted(intersecao([1, 2, 3], [2, 3, 4])) == [2, 3]
    assert intersecao([1, 2], [3, 4]) == []
    assert intersecao([], [1, 2]) == []
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para rotacionar lista à direita",
        "think": """Para rotacionar lista:
1. Validar k >= 0
2. Se lista vazia ou k == 0, retornar cópia
3. Normalizar k = k % len(lista)
4. Retornar lista[-k:] + lista[:-k]
5. Exemplo: [1,2,3,4] rotacionar 1 → [4,1,2,3]""",
        "code": """def rotacionar(lista: list, k: int) -> list:
    \"\"\"Rotaciona lista k posições à direita.\"\"\"
    if k < 0:
        raise ValueError("k deve ser não-negativo")
    if not lista or k == 0:
        return lista.copy()
    k = k % len(lista)
    return lista[-k:] + lista[:-k]

if __name__ == "__main__":
    assert rotacionar([1, 2, 3, 4], 1) == [4, 1, 2, 3]
    assert rotacionar([1, 2, 3], 0) == [1, 2, 3]
    assert rotacionar([1, 2, 3], 3) == [1, 2, 3]
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para encontrar segundo maior elemento",
        "think": """Para encontrar segundo maior:
1. Validar lista tem pelo menos 2 elementos únicos
2. Inicializar maior e segundo_maior como -infinito
3. Loop por lista
4. Se elemento > maior, atualizar segundo_maior = maior, maior = elemento
5. Senão se elemento > segundo_maior e != maior, atualizar segundo_maior
6. Retornar segundo_maior""",
        "code": """def segundo_maior(lista: list[int]) -> int:
    \"\"\"Encontra o segundo maior elemento.\"\"\"
    if len(lista) < 2:
        raise ValueError("lista deve ter pelo menos 2 elementos")
    maior = segundo = float('-inf')
    for n in lista:
        if n > maior:
            segundo = maior
            maior = n
        elif n > segundo and n != maior:
            segundo = n
    if segundo == float('-inf'):
        raise ValueError("não há segundo maior distinto")
    return segundo

if __name__ == "__main__":
    assert segundo_maior([1, 2, 3, 4, 5]) == 4
    assert segundo_maior([5, 5, 4, 3]) == 4
    assert segundo_maior([10, 20]) == 10
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para verificar se lista está ordenada",
        "think": """Para verificar ordenação:
1. Loop de i=0 até len(lista)-1
2. Se lista[i] > lista[i+1], retornar False
3. Se loop completar, retornar True
4. Exemplo: [1,2,3] → True, [1,3,2] → False""",
        "code": """def esta_ordenada(lista: list) -> bool:
    \"\"\"Verifica se lista está ordenada crescentemente.\"\"\"
    for i in range(len(lista) - 1):
        if lista[i] > lista[i + 1]:
            return False
    return True

if __name__ == "__main__":
    assert esta_ordenada([1, 2, 3, 4]) is True
    assert esta_ordenada([1, 3, 2, 4]) is False
    assert esta_ordenada([]) is True
    assert esta_ordenada([1]) is True
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para mesclar duas listas ordenadas",
        "think": """Para mesclar listas ordenadas:
1. Criar ponteiros i=0, j=0 para cada lista
2. Criar lista resultado vazia
3. Enquanto i < len(lista1) e j < len(lista2):
4. Se lista1[i] <= lista2[j], adicionar lista1[i] e incrementar i
5. Senão, adicionar lista2[j] e incrementar j
6. Adicionar elementos restantes
7. Exemplo: [1,3,5] + [2,4,6] → [1,2,3,4,5,6]""",
        "code": """def mesclar(lista1: list[int], lista2: list[int]) -> list[int]:
    \"\"\"Mescla duas listas ordenadas.\"\"\"
    resultado = []
    i = j = 0
    while i < len(lista1) and j < len(lista2):
        if lista1[i] <= lista2[j]:
            resultado.append(lista1[i])
            i += 1
        else:
            resultado.append(lista2[j])
            j += 1
    resultado.extend(lista1[i:])
    resultado.extend(lista2[j:])
    return resultado

if __name__ == "__main__":
    assert mesclar([1, 3, 5], [2, 4, 6]) == [1, 2, 3, 4, 5, 6]
    assert mesclar([], [1, 2]) == [1, 2]
    assert mesclar([1, 2], []) == [1, 2]
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para transpor matriz",
        "think": """Para transpor matriz:
1. Validar matriz não vazia
2. Obter dimensões: linhas = len(matriz), colunas = len(matriz[0])
3. Criar matriz transposta vazia (colunas x linhas)
4. Loop i por linhas, j por colunas
5. transposta[j][i] = matriz[i][j]
6. Retornar transposta
7. Exemplo: [[1,2],[3,4]] → [[1,3],[2,4]]""",
        "code": """def transpor(matriz: list[list[int]]) -> list[list[int]]:
    \"\"\"Transpõe uma matriz.\"\"\"
    if not matriz or not matriz[0]:
        return []
    linhas = len(matriz)
    colunas = len(matriz[0])
    transposta = [[0] * linhas for _ in range(colunas)]
    for i in range(linhas):
        for j in range(colunas):
            transposta[j][i] = matriz[i][j]
    return transposta

if __name__ == "__main__":
    assert transpor([[1, 2], [3, 4]]) == [[1, 3], [2, 4]]
    assert transpor([[1, 2, 3]]) == [[1], [2], [3]]
    assert transpor([]) == []
    print("✓ Testes OK")"""
    },
])

# ═══════════════════════════════════════════════════════════════
# CATEGORIA 5: String manipulation (10 amostras)
# ═══════════════════════════════════════════════════════════════
SAMPLES.extend([
    {
        "instruction": "Crie uma função para contar palavras em string",
        "think": """Para contar palavras:
1. Usar split() para dividir por espaços
2. Filtrar strings vazias
3. Retornar len da lista filtrada
4. Exemplo: "hello world" → 2, "  spaces  " → 1""",
        "code": """def contar_palavras(texto: str) -> int:
    \"\"\"Conta palavras em uma string.\"\"\"
    palavras = texto.split()
    return len(palavras)

if __name__ == "__main__":
    assert contar_palavras("hello world") == 2
    assert contar_palavras("  spaces  between  ") == 2
    assert contar_palavras("") == 0
    assert contar_palavras("one") == 1
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para capitalizar primeira letra de cada palavra",
        "think": """Para capitalizar palavras:
1. Dividir string por espaços
2. Para cada palavra, converter primeira letra para maiúscula
3. Juntar palavras com espaço
4. Exemplo: "hello world" → "Hello World\"""",
        "code": """def capitalizar(texto: str) -> str:
    \"\"\"Capitaliza primeira letra de cada palavra.\"\"\"
    palavras = texto.split()
    capitalizadas = [p[0].upper() + p[1:] if p else p for p in palavras]
    return " ".join(capitalizadas)

if __name__ == "__main__":
    assert capitalizar("hello world") == "Hello World"
    assert capitalizar("python is fun") == "Python Is Fun"
    assert capitalizar("") == ""
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para verificar se string é anagrama de outra",
        "think": """Para verificar anagrama:
1. Remover espaços e converter para minúsculas
2. Ordenar caracteres de ambas strings
3. Comparar se são iguais
4. Exemplo: "listen" e "silent" → True""",
        "code": """def eh_anagrama(s1: str, s2: str) -> bool:
    \"\"\"Verifica se s1 é anagrama de s2.\"\"\"
    s1_limpo = s1.replace(" ", "").lower()
    s2_limpo = s2.replace(" ", "").lower()
    return sorted(s1_limpo) == sorted(s2_limpo)

if __name__ == "__main__":
    assert eh_anagrama("listen", "silent") is True
    assert eh_anagrama("hello", "world") is False
    assert eh_anagrama("Astronomer", "Moon starer") is True
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para comprimir string (run-length encoding)",
        "think": """Para compressão RLE:
1. Se string vazia, retornar ""
2. Inicializar resultado com primeiro caractere e contador=1
3. Loop do segundo caractere em diante
4. Se caractere atual == anterior, incrementar contador
5. Senão, adicionar contador + caractere anterior ao resultado, resetar contador
6. Adicionar último grupo
7. Exemplo: "aaabbc" → "a3b2c1\"""",
        "code": """def comprimir(texto: str) -> str:
    \"\"\"Comprime string usando run-length encoding.\"\"\"
    if not texto:
        return ""
    resultado = []
    contador = 1
    for i in range(1, len(texto)):
        if texto[i] == texto[i - 1]:
            contador += 1
        else:
            resultado.append(texto[i - 1] + str(contador))
            contador = 1
    resultado.append(texto[-1] + str(contador))
    return "".join(resultado)

if __name__ == "__main__":
    assert comprimir("aaabbc") == "a3b2c1"
    assert comprimir("a") == "a1"
    assert comprimir("") == ""
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para encontrar substring mais longa sem caracteres repetidos",
        "think": """Para substring sem repetição:
1. Usar sliding window com set
2. Inicializar inicio=0, max_len=0
3. Loop fim de 0 até len(s)
4. Enquanto s[fim] está no set, remover s[inicio] e incrementar inicio
5. Adicionar s[fim] ao set
6. Atualizar max_len = max(max_len, fim - inicio + 1)
7. Retornar max_len
8. Exemplo: "abcabcbb" → 3 ("abc")""",
        "code": """def substring_sem_repeticao(s: str) -> int:
    \"\"\"Encontra tamanho da substring mais longa sem repetição.\"\"\"
    if not s:
        return 0
    caracteres = set()
    inicio = 0
    max_len = 0
    for fim in range(len(s)):
        while s[fim] in caracteres:
            caracteres.remove(s[inicio])
            inicio += 1
        caracteres.add(s[fim])
        max_len = max(max_len, fim - inicio + 1)
    return max_len

if __name__ == "__main__":
    assert substring_sem_repeticao("abcabcbb") == 3
    assert substring_sem_repeticao("bbbbb") == 1
    assert substring_sem_repeticao("") == 0
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para verificar se string é pangrama (contém todas letras do alfabeto)",
        "think": """Para verificar pangrama:
1. Converter string para minúsculas
2. Criar set de letras do alfabeto (a-z)
3. Criar set de caracteres da string filtrando só letras
4. Verificar se set do alfabeto é subconjunto do set da string
5. Exemplo: "The quick brown fox jumps over the lazy dog" → True""",
        "code": """def eh_pangrama(texto: str) -> bool:
    \"\"\"Verifica se texto é pangrama.\"\"\"
    alfabeto = set("abcdefghijklmnopqrstuvwxyz")
    caracteres = set(c.lower() for c in texto if c.isalpha())
    return alfabeto.issubset(caracteres)

if __name__ == "__main__":
    assert eh_pangrama("The quick brown fox jumps over the lazy dog") is True
    assert eh_pangrama("Hello world") is False
    assert eh_pangrama("") is False
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para contar ocorrências de substring",
        "think": """Para contar substring:
1. Validar substring não vazia
2. Inicializar contador=0, posicao=0
3. Loop enquanto posicao <= len(texto) - len(substring)
4. Se texto[posicao:posicao+len(substring)] == substring, incrementar contador
5. Incrementar posicao
6. Retornar contador
7. Exemplo: "abcabc" contém "abc" 2 vezes""",
        "code": """def contar_substring(texto: str, substring: str) -> int:
    \"\"\"Conta ocorrências de substring.\"\"\"
    if not substring:
        raise ValueError("substring não pode ser vazia")
    contador = 0
    posicao = 0
    while posicao <= len(texto) - len(substring):
        if texto[posicao:posicao + len(substring)] == substring:
            contador += 1
        posicao += 1
    return contador

if __name__ == "__main__":
    assert contar_substring("abcabc", "abc") == 2
    assert contar_substring("hello", "x") == 0
    assert contar_substring("aaa", "a") == 3
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para inverter palavras de uma string",
        "think": """Para inverter palavras:
1. Dividir string por espaços
2. Inverter cada palavra individualmente
3. Juntar palavras com espaço
4. Exemplo: "hello world" → "olleh dlrow\"""",
        "code": """def inverter_palavras(texto: str) -> str:
    \"\"\"Inverte cada palavra da string.\"\"\"
    palavras = texto.split()
    invertidas = [p[::-1] for p in palavras]
    return " ".join(invertidas)

if __name__ == "__main__":
    assert inverter_palavras("hello world") == "olleh dlrow"
    assert inverter_palavras("python") == "nohtyp"
    assert inverter_palavras("") == ""
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para verificar se string tem todos caracteres únicos",
        "think": """Para verificar caracteres únicos:
1. Criar set vazio
2. Loop por cada caractere da string
3. Se caractere já está no set, retornar False
4. Adicionar caractere ao set
5. Se loop completar, retornar True
6. Exemplo: "abc" → True, "aab" → False""",
        "code": """def caracteres_unicos(texto: str) -> bool:
    \"\"\"Verifica se todos caracteres são únicos.\"\"\"
    vistos = set()
    for c in texto:
        if c in vistos:
            return False
        vistos.add(c)
    return True

if __name__ == "__main__":
    assert caracteres_unicos("abc") is True
    assert caracteres_unicos("aab") is False
    assert caracteres_unicos("") is True
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para converter string para título (capitalize palavras)",
        "think": """Para converter para título:
1. Dividir string por espaços
2. Para cada palavra:
   - Se vazia, manter vazia
   - Senão, primeira letra maiúscula + resto minúsculo
3. Juntar com espaço
4. Exemplo: "hello world" → "Hello World\"""",
        "code": """def para_titulo(texto: str) -> str:
    \"\"\"Converte string para formato título.\"\"\"
    palavras = texto.split()
    titulo = []
    for p in palavras:
        if p:
            titulo.append(p[0].upper() + p[1:].lower())
        else:
            titulo.append(p)
    return " ".join(titulo)

if __name__ == "__main__":
    assert para_titulo("hello world") == "Hello World"
    assert para_titulo("PYTHON IS FUN") == "Python Is Fun"
    assert para_titulo("") == ""
    print("✓ Testes OK")"""
    },
])

# ═══════════════════════════════════════════════════════════════
# CATEGORIA 6: Matemática e lógica (10 amostras)
# ═══════════════════════════════════════════════════════════════
SAMPLES.extend([
    {
        "instruction": "Crie uma função para calcular soma de P.A. (progressão aritmética)",
        "think": """Para soma de P.A.:
1. Fórmula: S = n * (a1 + an) / 2
2. Onde n = número de termos, a1 = primeiro termo, an = último termo
3. Type hints: (a1: float, an: float, n: int) -> float
4. Exemplo: PA(1, 10, 10) = 10 * (1 + 10) / 2 = 55""",
        "code": """def soma_pa(a1: float, an: float, n: int) -> float:
    \"\"\"Calcula soma de P.A.\"\"\"
    if n <= 0:
        raise ValueError("n deve ser positivo")
    return n * (a1 + an) / 2

if __name__ == "__main__":
    assert soma_pa(1, 10, 10) == 55
    assert soma_pa(2, 20, 10) == 110
    assert soma_pa(1, 1, 1) == 1
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular n-ésimo termo de P.G. (progressão geométrica)",
        "think": """Para n-ésimo termo de P.G.:
1. Fórmula: an = a1 * q^(n-1)
2. Onde a1 = primeiro termo, q = razão, n = posição
3. Type hints: (a1: float, q: float, n: int) -> float
4. Exemplo: PG(2, 3, 3) = 2 * 3^2 = 18""",
        "code": """def termo_pg(a1: float, q: float, n: int) -> float:
    \"\"\"Calcula n-ésimo termo de P.G.\"\"\"
    if n <= 0:
        raise ValueError("n deve ser positivo")
    return a1 * (q ** (n - 1))

if __name__ == "__main__":
    assert termo_pg(2, 3, 1) == 2
    assert termo_pg(2, 3, 2) == 6
    assert termo_pg(2, 3, 3) == 18
    assert termo_pg(1, 2, 10) == 512
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular soma de P.G. finita",
        "think": """Para soma de P.G. finita:
1. Fórmula: S = a1 * (1 - q^n) / (1 - q) se q != 1
2. Se q == 1, S = n * a1
3. Validação: q != 1 (ou tratar caso especial)
4. Exemplo: PG(2, 3, 3) = 2 * (1 - 3^3) / (1 - 3) = 26""",
        "code": """def soma_pg(a1: float, q: float, n: int) -> float:
    \"\"\"Calcula soma de P.G. finita.\"\"\"
    if n <= 0:
        raise ValueError("n deve ser positivo")
    if q == 1:
        return n * a1
    return a1 * (1 - q ** n) / (1 - q)

if __name__ == "__main__":
    assert soma_pg(2, 3, 3) == 26  # 2 + 6 + 18
    assert soma_pg(1, 2, 4) == 15  # 1 + 2 + 4 + 8
    assert soma_pg(5, 1, 10) == 50  # q=1 caso especial
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular número de combinações C(n, k)",
        "think": """Para calcular combinações:
1. Fórmula: C(n,k) = n! / (k! * (n-k)!)
2. Validação: 0 <= k <= n
3. Implementar fatorial auxiliar
4. Exemplo: C(5,2) = 5! / (2! * 3!) = 120 / (2 * 6) = 10""",
        "code": """def combinacao(n: int, k: int) -> int:
    \"\"\"Calcula número de combinações C(n, k).\"\"\"
    if k < 0 or k > n:
        raise ValueError("k deve estar entre 0 e n")
    
    def fatorial(x: int) -> int:
        result = 1
        for i in range(2, x + 1):
            result *= i
        return result
    
    return fatorial(n) // (fatorial(k) * fatorial(n - k))

if __name__ == "__main__":
    assert combinacao(5, 2) == 10
    assert combinacao(10, 3) == 120
    assert combinacao(6, 0) == 1
    assert combinacao(6, 6) == 1
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular número de arranjos A(n, k)",
        "think": """Para calcular arranjos:
1. Fórmula: A(n,k) = n! / (n-k)!
2. Validação: 0 <= k <= n
3. Implementar fatorial auxiliar
4. Exemplo: A(5,2) = 5! / 3! = 120 / 6 = 20""",
        "code": """def arranjo(n: int, k: int) -> int:
    \"\"\"Calcula número de arranjos A(n, k).\"\"\"
    if k < 0 or k > n:
        raise ValueError("k deve estar entre 0 e n")
    
    def fatorial(x: int) -> int:
        result = 1
        for i in range(2, x + 1):
            result *= i
        return result
    
    return fatorial(n) // fatorial(n - k)

if __name__ == "__main__":
    assert arranjo(5, 2) == 20
    assert arranjo(10, 3) == 720
    assert arranjo(6, 0) == 1
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular distância euclidiana entre dois pontos",
        "think": """Para distância euclidiana 2D:
1. Fórmula: d = sqrt((x2-x1)² + (y2-y1)²)
2. Usar math.sqrt para precisão
3. Type hints: (p1: tuple, p2: tuple) -> float
4. Exemplo: (0,0) a (3,4) = sqrt(9+16) = 5""",
        "code": """import math

def distancia_euclidiana(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    \"\"\"Calcula distância euclidiana entre dois pontos 2D.\"\"\"
    return math.sqrt((p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2)

if __name__ == "__main__":
    assert distancia_euclidiana((0, 0), (3, 4)) == 5.0
    assert distancia_euclidiana((1, 1), (1, 1)) == 0.0
    assert abs(distancia_euclidiana((0, 0), (1, 1)) - math.sqrt(2)) < 1e-9
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular ângulo entre dois vetores 2D",
        "think": """Para ângulo entre vetores:
1. Produto escalar: dot = v1[0]*v2[0] + v1[1]*v2[1]
2. Magnitudes: mag1 = sqrt(v1[0]² + v1[1]²), mag2 = sqrt(v2[0]² + v2[1]²)
3. Validar vetores não nulos
4. cos_theta = dot / (mag1 * mag2)
5. Retornar math.acos(cos_theta) em radianos
6. Exemplo: (1,0) e (0,1) → π/2 radianos""",
        "code": """import math

def angulo_vetores(v1: tuple[float, float], v2: tuple[float, float]) -> float:
    \"\"\"Calcula ângulo (em radianos) entre dois vetores 2D.\"\"\"
    dot = v1[0] * v2[0] + v1[1] * v2[1]
    mag1 = math.sqrt(v1[0] ** 2 + v1[1] ** 2)
    mag2 = math.sqrt(v2[0] ** 2 + v2[1] ** 2)
    
    if mag1 == 0 or mag2 == 0:
        raise ValueError("vetores não podem ser nulos")
    
    cos_theta = dot / (mag1 * mag2)
    # Clamp para evitar erros de precisão
    cos_theta = max(-1.0, min(1.0, cos_theta))
    return math.acos(cos_theta)

if __name__ == "__main__":
    assert abs(angulo_vetores((1, 0), (0, 1)) - math.pi / 2) < 1e-9
    assert abs(angulo_vetores((1, 0), (1, 0))) < 1e-9
    assert abs(angulo_vetores((1, 0), (-1, 0)) - math.pi) < 1e-9
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular média ponderada",
        "think": """Para média ponderada:
1. Validar listas têm mesmo tamanho
2. Calcular soma dos pesos (não pode ser zero)
3. Multiplicar cada valor pelo seu peso
4. Somar tudo e dividir pela soma dos pesos
5. Exemplo: [10,20,30] com pesos [1,1,1] = 20.0""",
        "code": """def media_ponderada(valores: list[float], pesos: list[float]) -> float:
    \"\"\"Calcula média ponderada de valores.\"\"\"
    if len(valores) != len(pesos):
        raise ValueError("valores e pesos devem ter o mesmo tamanho")
    
    soma_pesos = sum(pesos)
    if soma_pesos == 0:
        raise ValueError("soma dos pesos não pode ser zero")
    
    return sum(v * p for v, p in zip(valores, pesos)) / soma_pesos

if __name__ == "__main__":
    assert media_ponderada([10, 20, 30], [1, 1, 1]) == 20.0
    assert media_ponderada([10, 20], [1, 3]) == 17.5
    assert media_ponderada([100], [1]) == 100.0
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular desvio padrão de uma lista",
        "think": """Para desvio padrão:
1. Validar lista tem pelo menos 2 elementos
2. Calcular média
3. Para cada elemento, calcular (x - média)²
4. Somar tudo e dividir por n
5. Retornar raiz quadrada do resultado
6. Exemplo: [1,2,3,4,5] → desvio = sqrt(2) ≈ 1.414""",
        "code": """import math

def desvio_padrao(numeros: list[float]) -> float:
    \"\"\"Calcula desvio padrão de uma lista.\"\"\"
    if len(numeros) <= 1:
        return 0.0
    
    media = sum(numeros) / len(numeros)
    variancia = sum((x - media) ** 2 for x in numeros) / len(numeros)
    return math.sqrt(variancia)

if __name__ == "__main__":
    assert desvio_padrao([1, 1, 1, 1]) == 0.0
    assert abs(desvio_padrao([1, 2, 3, 4, 5]) - math.sqrt(2)) < 1e-9
    assert desvio_padrao([]) == 0.0
    print("✓ Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular variância de uma lista",
        "think": """Para variância:
1. Validar lista tem pelo menos 2 elementos
2. Calcular média
3. Para cada elemento, calcular (x - média)²
4. Somar tudo e dividir por n
5. Retornar resultado
6. Exemplo: [1,2,3,4,5] → variância = 2.0""",
        "code": """def variancia(numeros: list[float]) -> float:
    \"\"\"Calcula variância de uma lista.\"\"\"
    if len(numeros) <= 1:
        return 0.0
    
    media = sum(numeros) / len(numeros)
    return sum((x - media) ** 2 for x in numeros) / len(numeros)

if __name__ == "__main__":
    assert variancia([1, 1, 1, 1]) == 0.0
    assert variancia([1, 2, 3, 4, 5]) == 2.0
    assert variancia([]) == 0.0
    print("✓ Testes OK")"""
    },
])

# System prompt para o modelo
SYSTEM_PROMPT = """Você é o ORN, um assistente de código Python.
Sua resposta deve conter APENAS o bloco de código Python, com type hints, docstring e um bloco de self-test com 'assert' no final.
Antes de gerar o código, raciocine passo a passo dentro de [THINK]...[/THINK]."""

def build_dataset():
    """Constrói dataset com raciocínio CoT"""
    dataset = []
    
    print(f"Construindo dataset com {len(SAMPLES)} funções...")
    
    for i, func in enumerate(SAMPLES, 1):
        print(f"  [{i}/{len(SAMPLES)}] {func['instruction'][:50]}...")
        
        # Adiciona 2 variações do prompt para aumentar dataset
        for variant in range(2):
            # Formato: system + user (instruction) + assistant (think + code)
            assistant_content = f"[THINK]\n{func['think']}\n[/THINK]\n\n```python\n{func['code']}\n```"
            
            dataset.append({
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": func["instruction"]},
                    {"role": "assistant", "content": assistant_content}
                ]
            })
    
    print(f"\nTotal de amostras: {len(dataset)}")
    
    return dataset

def main():
    """Gera e salva o dataset"""
    dataset = build_dataset()
    
    if not dataset:
        print("ERRO: Nenhuma amostra foi gerada!")
        sys.exit(1)
    
    # Salvar em data/processed/qwen_cot_v2/
    out_dir = Path("data/processed/qwen_cot_v2")
    out_dir.mkdir(parents=True, exist_ok=True)
    
    # Split 90/10
    split_idx = int(len(dataset) * 0.9)
    train_data = dataset[:split_idx]
    val_data = dataset[split_idx:]
    
    with open(out_dir / "train.jsonl", "w", encoding="utf-8") as f:
        for sample in train_data:
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")
    
    with open(out_dir / "val.jsonl", "w", encoding="utf-8") as f:
        for sample in val_data:
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")
    
    print(f"\nDataset gerado com sucesso em {out_dir}")
    print(f"  Total: {len(dataset)} amostras")
    print(f"  Train: {len(train_data)}")
    print(f"  Val:   {len(val_data)}")
    print(f"\nPróximos passos:")
    print(f"  orn train lora qwen_cot_v2 \\")
    print(f"    --data data/processed/qwen_cot_v2 \\")
    print(f"    --base Qwen/Qwen2.5-Coder-0.5B-Instruct \\")
    print(f"    --rank 16 --alpha 32 --epochs 3 --max-length 512")

if __name__ == "__main__":
    main()
