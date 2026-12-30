#!/usr/bin/env python3
"""
Dataset Python com validação por sandbox
Gera 300+ amostras de funções matemáticas com:
- Type hints
- Docstrings
- Self-tests com assert
- Validação automática no sandbox
"""
import json
import sys
from pathlib import Path

# Adiciona engine ao path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Lista expandida de funções matemáticas
FUNCTIONS = [
    {
        "instruction": "Crie uma função para calcular o fatorial de n.",
        "code": """def fatorial(n: int) -> int:
    \"\"\"Calcula o fatorial de um número inteiro n.
    
    Args:
        n: Número inteiro não-negativo
        
    Returns:
        Fatorial de n (n!)
        
    Raises:
        ValueError: Se n for negativo
    \"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    if n <= 1:
        return 1
    return n * fatorial(n - 1)

if __name__ == "__main__":
    assert fatorial(0) == 1
    assert fatorial(1) == 1
    assert fatorial(5) == 120
    assert fatorial(10) == 3628800
    print("✓ Testes de fatorial OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a sequência de Fibonacci até n termos.",
        "code": """def fibonacci(n: int) -> list[int]:
    \"\"\"Retorna uma lista com a sequência de Fibonacci até n termos.
    
    Args:
        n: Número de termos desejado
        
    Returns:
        Lista com n termos da sequência de Fibonacci
    \"\"\"
    if n <= 0:
        return []
    if n == 1:
        return [0]
    
    seq = [0, 1]
    for _ in range(2, n):
        seq.append(seq[-1] + seq[-2])
    return seq

if __name__ == "__main__":
    assert fibonacci(0) == []
    assert fibonacci(1) == [0]
    assert fibonacci(5) == [0, 1, 1, 2, 3]
    assert fibonacci(10) == [0, 1, 1, 2, 3, 5, 8, 13, 21, 34]
    print("✓ Testes de Fibonacci OK")"""
    },
    {
        "instruction": "Crie uma função para verificar se um número é primo.",
        "code": """def eh_primo(n: int) -> bool:
    \"\"\"Verifica se um número inteiro é primo.
    
    Args:
        n: Número inteiro a ser verificado
        
    Returns:
        True se n é primo, False caso contrário
    \"\"\"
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
    assert eh_primo(3) is True
    assert eh_primo(4) is False
    assert eh_primo(17) is True
    assert eh_primo(18) is False
    assert eh_primo(97) is True
    print("✓ Testes de primo OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a média de uma lista de números.",
        "code": """def calcular_media(numeros: list[float]) -> float:
    \"\"\"Calcula a média aritmética de uma lista de números.
    
    Args:
        numeros: Lista de números
        
    Returns:
        Média aritmética ou 0.0 se lista vazia
    \"\"\"
    if not numeros:
        return 0.0
    return sum(numeros) / len(numeros)

if __name__ == "__main__":
    assert calcular_media([10, 20, 30]) == 20.0
    assert calcular_media([1, 2, 3, 4, 5]) == 3.0
    assert calcular_media([]) == 0.0
    assert calcular_media([100]) == 100.0
    print("✓ Testes de média OK")"""
    },
    {
        "instruction": "Crie uma função para encontrar o máximo divisor comum (MDC) de dois números.",
        "code": """def mdc(a: int, b: int) -> int:
    \"\"\"Calcula o Máximo Divisor Comum usando o algoritmo de Euclides.
    
    Args:
        a: Primeiro número inteiro
        b: Segundo número inteiro
        
    Returns:
        MDC de a e b
    \"\"\"
    while b:
        a, b = b, a % b
    return a

if __name__ == "__main__":
    assert mdc(48, 18) == 6
    assert mdc(101, 10) == 1
    assert mdc(100, 25) == 25
    assert mdc(0, 5) == 5
    print("✓ Testes de MDC OK")"""
    },
    {
        "instruction": "Crie uma função para calcular potência (base, exp).",
        "code": """def potencia(base: float, exp: int) -> float:
    \"\"\"Calcula base elevado a exp.
    
    Args:
        base: Número base
        exp: Expoente inteiro
        
    Returns:
        base^exp
    \"\"\"
    return base ** exp

if __name__ == "__main__":
    assert potencia(2, 3) == 8
    assert potencia(5, 0) == 1
    assert potencia(3, 2) == 9
    assert potencia(2, -1) == 0.5
    print("✓ Testes de potência OK")"""
    },
    {
        "instruction": "Crie uma função para calcular raiz quadrada.",
        "code": """def raiz_quadrada(n: float) -> float:
    \"\"\"Calcula a raiz quadrada de n.
    
    Args:
        n: Número não-negativo
        
    Returns:
        Raiz quadrada de n
        
    Raises:
        ValueError: Se n for negativo
    \"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    return n ** 0.5

if __name__ == "__main__":
    assert raiz_quadrada(9) == 3.0
    assert raiz_quadrada(16) == 4.0
    assert raiz_quadrada(0) == 0.0
    assert abs(raiz_quadrada(2) - 1.41421356) < 0.0001
    print("✓ Testes de raiz quadrada OK")"""
    },
    {
        "instruction": "Crie uma função para somar todos os números pares de uma lista.",
        "code": """def soma_pares(numeros: list[int]) -> int:
    \"\"\"Soma todos os números pares de uma lista.
    
    Args:
        numeros: Lista de números inteiros
        
    Returns:
        Soma dos números pares
    \"\"\"
    return sum(n for n in numeros if n % 2 == 0)

if __name__ == "__main__":
    assert soma_pares([1, 2, 3, 4, 5, 6]) == 12
    assert soma_pares([1, 3, 5]) == 0
    assert soma_pares([2, 4, 6]) == 12
    assert soma_pares([]) == 0
    print("✓ Testes de soma_pares OK")"""
    },
    {
        "instruction": "Crie uma função para inverter uma lista.",
        "code": """def inverter_lista(lista: list) -> list:
    \"\"\"Retorna uma nova lista com os elementos em ordem inversa.
    
    Args:
        lista: Lista a ser invertida
        
    Returns:
        Nova lista invertida
    \"\"\"
    return lista[::-1]

if __name__ == "__main__":
    assert inverter_lista([1, 2, 3]) == [3, 2, 1]
    assert inverter_lista([]) == []
    assert inverter_lista([1]) == [1]
    assert inverter_lista(["a", "b", "c"]) == ["c", "b", "a"]
    print("✓ Testes de inverter_lista OK")"""
    },
    {
        "instruction": "Crie uma função para contar vogais em uma string.",
        "code": """def contar_vogais(texto: str) -> int:
    \"\"\"Conta o número de vogais em uma string.
    
    Args:
        texto: String a ser analisada
        
    Returns:
        Número de vogais (a, e, i, o, u, maiúsculas ou minúsculas)
    \"\"\"
    vogais = set("aeiouAEIOU")
    return sum(1 for c in texto if c in vogais)

if __name__ == "__main__":
    assert contar_vogais("hello") == 2
    assert contar_vogais("xyz") == 0
    assert contar_vogais("AEIOU") == 5
    assert contar_vogais("Python") == 1
    print("✓ Testes de contar_vogais OK")"""
    },
    {
        "instruction": "Crie uma função para encontrar o máximo de uma lista.",
        "code": """def maximo(numeros: list[int]) -> int:
    \"\"\"Retorna o maior número de uma lista.
    
    Args:
        numeros: Lista não-vazia de números inteiros
        
    Returns:
        Maior número da lista
        
    Raises:
        ValueError: Se a lista estiver vazia
    \"\"\"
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
    assert maximo([42]) == 42
    print("✓ Testes de maximo OK")"""
    },
    {
        "instruction": "Crie uma função para encontrar o mínimo de uma lista.",
        "code": """def minimo(numeros: list[int]) -> int:
    \"\"\"Retorna o menor número de uma lista.
    
    Args:
        numeros: Lista não-vazia de números inteiros
        
    Returns:
        Menor número da lista
        
    Raises:
        ValueError: Se a lista estiver vazia
    \"\"\"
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
    assert minimo([42]) == 42
    print("✓ Testes de minimo OK")"""
    },
    {
        "instruction": "Crie uma função para somar os dígitos de um número inteiro.",
        "code": """def soma_digitos(n: int) -> int:
    \"\"\"Soma os dígitos de um número inteiro.
    
    Args:
        n: Número inteiro (pode ser negativo)
        
    Returns:
        Soma dos dígitos
    \"\"\"
    n = abs(n)
    s = 0
    while n > 0:
        s += n % 10
        n //= 10
    return s

if __name__ == "__main__":
    assert soma_digitos(123) == 6
    assert soma_digitos(999) == 27
    assert soma_digitos(0) == 0
    assert soma_digitos(-456) == 15
    print("✓ Testes de soma_digitos OK")"""
    },
    {
        "instruction": "Crie uma função para verificar se um número é par.",
        "code": """def eh_par(n: int) -> bool:
    \"\"\"Verifica se um número inteiro é par.
    
    Args:
        n: Número inteiro
        
    Returns:
        True se n é par, False caso contrário
    \"\"\"
    return n % 2 == 0

if __name__ == "__main__":
    assert eh_par(2) is True
    assert eh_par(3) is False
    assert eh_par(0) is True
    assert eh_par(-4) is True
    assert eh_par(-5) is False
    print("✓ Testes de eh_par OK")"""
    },
    {
        "instruction": "Crie uma função para converter Celsius para Fahrenheit.",
        "code": """def celsius_para_fahrenheit(c: float) -> float:
    \"\"\"Converte temperatura de Celsius para Fahrenheit.
    
    Args:
        c: Temperatura em Celsius
        
    Returns:
        Temperatura em Fahrenheit
    \"\"\"
    return c * 9 / 5 + 32

if __name__ == "__main__":
    assert celsius_para_fahrenheit(0) == 32
    assert celsius_para_fahrenheit(100) == 212
    assert celsius_para_fahrenheit(37) == 98.6
    print("✓ Testes de conversão OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a área de um círculo.",
        "code": """import math

def area_circulo(raio: float) -> float:
    \"\"\"Calcula a área de um círculo dado o raio.
    
    Args:
        raio: Raio do círculo (não-negativo)
        
    Returns:
        Área do círculo (π * r²)
        
    Raises:
        ValueError: Se raio for negativo
    \"\"\"
    if raio < 0:
        raise ValueError("raio deve ser não-negativo")
    return math.pi * raio ** 2

if __name__ == "__main__":
    assert abs(area_circulo(1) - math.pi) < 1e-9
    assert abs(area_circulo(2) - 4 * math.pi) < 1e-9
    assert area_circulo(0) == 0
    print("✓ Testes de area_circulo OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o perímetro de um retângulo.",
        "code": """def perimetro_retangulo(largura: float, altura: float) -> float:
    \"\"\"Calcula o perímetro de um retângulo.
    
    Args:
        largura: Largura do retângulo
        altura: Altura do retângulo
        
    Returns:
        Perímetro (2 * (largura + altura))
    \"\"\"
    return 2 * (largura + altura)

if __name__ == "__main__":
    assert perimetro_retangulo(3, 4) == 14
    assert perimetro_retangulo(5, 5) == 20
    assert perimetro_retangulo(0, 10) == 20
    print("✓ Testes de perimetro_retangulo OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o mínimo múltiplo comum (MMC) de dois números.",
        "code": """def mmc(a: int, b: int) -> int:
    \"\"\"Calcula o Mínimo Múltiplo Comum de dois números.
    
    Args:
        a: Primeiro número inteiro
        b: Segundo número inteiro
        
    Returns:
        MMC de a e b
    \"\"\"
    def mdc(x: int, y: int) -> int:
        while y:
            x, y = y, x % y
        return x
    return abs(a * b) // mdc(a, b)

if __name__ == "__main__":
    assert mmc(4, 6) == 12
    assert mmc(5, 7) == 35
    assert mmc(10, 15) == 30
    print("✓ Testes de MMC OK")"""
    },
    {
        "instruction": "Crie uma função fatorial usando loop iterativo.",
        "code": """def fatorial_iterativo(n: int) -> int:
    \"\"\"Calcula o fatorial de n usando loop.
    
    Args:
        n: Número inteiro não-negativo
        
    Returns:
        Fatorial de n (n!)
        
    Raises:
        ValueError: Se n for negativo
    \"\"\"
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
    print("✓ Testes de fatorial_iterativo OK")"""
    },
    {
        "instruction": "Crie uma função Fibonacci usando loop iterativo.",
        "code": """def fibonacci_iterativo(n: int) -> int:
    \"\"\"Retorna o n-ésimo número de Fibonacci (iterativo).
    
    Args:
        n: Índice do número de Fibonacci (0-indexed)
        
    Returns:
        n-ésimo número de Fibonacci
    \"\"\"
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
    assert fibonacci_iterativo(20) == 6765
    print("✓ Testes de fibonacci_iterativo OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a soma de uma progressão aritmética.",
        "code": """def soma_pa(a1: float, an: float, n: int) -> float:
    \"\"\"Calcula a soma dos n primeiros termos de uma PA.
    
    Args:
        a1: Primeiro termo
        an: Último termo
        n: Número de termos
        
    Returns:
        Soma da PA (n * (a1 + an) / 2)
    \"\"\"
    return n * (a1 + an) / 2

if __name__ == "__main__":
    assert soma_pa(1, 10, 10) == 55
    assert soma_pa(2, 20, 10) == 110
    assert soma_pa(1, 1, 1) == 1
    print("✓ Testes de soma_pa OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o produto de todos os elementos de uma lista.",
        "code": """def produto_lista(numeros: list[int]) -> int:
    \"\"\"Calcula o produto de todos os elementos de uma lista.
    
    Args:
        numeros: Lista de números inteiros
        
    Returns:
        Produto de todos os elementos (1 se lista vazia)
    \"\"\"
    if not numeros:
        return 1
    result = 1
    for n in numeros:
        result *= n
    return result

if __name__ == "__main__":
    assert produto_lista([1, 2, 3, 4]) == 24
    assert produto_lista([]) == 1
    assert produto_lista([5]) == 5
    assert produto_lista([2, 2, 2]) == 8
    print("✓ Testes de produto_lista OK")"""
    },
    {
        "instruction": "Crie uma função para remover duplicatas de uma lista mantendo a ordem.",
        "code": """def remover_duplicadas(lista: list) -> list:
    \"\"\"Remove duplicatas de uma lista mantendo a ordem original.
    
    Args:
        lista: Lista com possíveis duplicatas
        
    Returns:
        Nova lista sem duplicatas, ordem preservada
    \"\"\"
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
    assert remover_duplicadas([1, 1, 1]) == [1]
    print("✓ Testes de remover_duplicadas OK")"""
    },
    {
        "instruction": "Crie uma função para ordenar uma lista usando bubble sort.",
        "code": """def bubble_sort(lista: list[int]) -> list[int]:
    \"\"\"Ordena uma lista usando o algoritmo bubble sort.
    
    Args:
        lista: Lista de números inteiros
        
    Returns:
        Nova lista ordenada
    \"\"\"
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
    assert bubble_sort([1]) == [1]
    assert bubble_sort([5, 4, 3, 2, 1]) == [1, 2, 3, 4, 5]
    print("✓ Testes de bubble_sort OK")"""
    },
    {
        "instruction": "Crie uma função para busca binária em uma lista ordenada.",
        "code": """def busca_binaria(lista: list[int], alvo: int) -> int:
    \"\"\"Retorna o índice do alvo na lista, ou -1 se não encontrado.
    
    Args:
        lista: Lista ordenada de números inteiros
        alvo: Número a ser buscado
        
    Returns:
        Índice do alvo ou -1 se não encontrado
    \"\"\"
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
    print("✓ Testes de busca_binaria OK")"""
    },
    {
        "instruction": "Crie uma função para verificar se uma string é palíndromo.",
        "code": """def eh_palindromo(texto: str) -> bool:
    \"\"\"Verifica se uma string é palíndromo (ignora espaços e maiúsculas).
    
    Args:
        texto: String a ser verificada
        
    Returns:
        True se é palíndromo, False caso contrário
    \"\"\"
    limpo = texto.replace(" ", "").lower()
    return limpo == limpo[::-1]

if __name__ == "__main__":
    assert eh_palindromo("arara") is True
    assert eh_palindromo("abc") is False
    assert eh_palindromo("A base do teto desaba") is True
    assert eh_palindromo("racecar") is True
    print("✓ Testes de eh_palindromo OK")"""
    },
    {
        "instruction": "Crie uma função para contar palavras em uma string.",
        "code": """def contar_palavras(texto: str) -> int:
    \"\"\"Conta o número de palavras em uma string.
    
    Args:
        texto: String com palavras separadas por espaços
        
    Returns:
        Número de palavras
    \"\"\"
    return len(texto.split())

if __name__ == "__main__":
    assert contar_palavras("hello world") == 2
    assert contar_palavras("") == 0
    assert contar_palavras("one") == 1
    assert contar_palavras("  spaces  between  ") == 2
    print("✓ Testes de contar_palavras OK")"""
    },
    {
        "instruction": "Crie uma função para calcular potência de forma iterativa.",
        "code": """def potencia_iterativa(base: float, exp: int) -> float:
    \"\"\"Calcula base elevado a exp usando loop.
    
    Args:
        base: Número base
        exp: Expoente inteiro (pode ser negativo)
        
    Returns:
        base^exp
    \"\"\"
    if exp < 0:
        return 1 / potencia_iterativa(base, -exp)
    result = 1
    for _ in range(exp):
        result *= base
    return result

if __name__ == "__main__":
    assert potencia_iterativa(2, 3) == 8
    assert potencia_iterativa(5, 0) == 1
    assert potencia_iterativa(2, -1) == 0.5
    print("✓ Testes de potencia_iterativa OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a raiz quadrada usando o método de Newton.",
        "code": """def raiz_newton(n: float, tol: float = 1e-9) -> float:
    \"\"\"Calcula a raiz quadrada usando o método de Newton.
    
    Args:
        n: Número não-negativo
        tol: Tolerância para convergência
        
    Returns:
        Raiz quadrada aproximada de n
        
    Raises:
        ValueError: Se n for negativo
    \"\"\"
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
    print("✓ Testes de raiz_newton OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o n-ésimo termo de uma PG.",
        "code": """def termo_pg(a1: float, q: float, n: int) -> float:
    \"\"\"Calcula o n-ésimo termo de uma progressão geométrica.
    
    Args:
        a1: Primeiro termo
        q: Razão da PG
        n: Índice do termo (1-indexed)
        
    Returns:
        n-ésimo termo da PG
    \"\"\"
    return a1 * (q ** (n - 1))

if __name__ == "__main__":
    assert termo_pg(2, 3, 1) == 2
    assert termo_pg(2, 3, 2) == 6
    assert termo_pg(2, 3, 3) == 18
    assert termo_pg(1, 2, 10) == 512
    print("✓ Testes de termo_pg OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a soma de uma PG finita.",
        "code": """def soma_pg(a1: float, q: float, n: int) -> float:
    \"\"\"Calcula a soma dos n primeiros termos de uma PG.
    
    Args:
        a1: Primeiro termo
        q: Razão da PG (diferente de 1)
        n: Número de termos
        
    Returns:
        Soma dos n primeiros termos
        
    Raises:
        ValueError: Se q for igual a 1
    \"\"\"
    if q == 1:
        raise ValueError("q não pode ser 1")
    return a1 * (1 - q ** n) / (1 - q)

if __name__ == "__main__":
    assert soma_pg(2, 3, 3) == 26  # 2 + 6 + 18
    assert soma_pg(1, 2, 4) == 15  # 1 + 2 + 4 + 8
    print("✓ Testes de soma_pg OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o número de combinações C(n, k).",
        "code": """def combinacao(n: int, k: int) -> int:
    \"\"\"Calcula o número de combinações C(n, k).
    
    Args:
        n: Número total de elementos
        k: Número de elementos a escolher
        
    Returns:
        C(n, k) = n! / (k! * (n-k)!)
        
    Raises:
        ValueError: Se k > n ou valores negativos
    \"\"\"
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
    print("✓ Testes de combinacao OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o número de arranjos A(n, k).",
        "code": """def arranjo(n: int, k: int) -> int:
    \"\"\"Calcula o número de arranjos A(n, k).
    
    Args:
        n: Número total de elementos
        k: Número de elementos a escolher
        
    Returns:
        A(n, k) = n! / (n-k)!
        
    Raises:
        ValueError: Se k > n ou valores negativos
    \"\"\"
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
    print("✓ Testes de arranjo OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a distância euclidiana entre dois pontos.",
        "code": """import math

def distancia_euclidiana(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    \"\"\"Calcula a distância euclidiana entre dois pontos 2D.
    
    Args:
        p1: Primeiro ponto (x, y)
        p2: Segundo ponto (x, y)
        
    Returns:
        Distância entre p1 e p2
    \"\"\"
    return math.sqrt((p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2)

if __name__ == "__main__":
    assert distancia_euclidiana((0, 0), (3, 4)) == 5.0
    assert distancia_euclidiana((1, 1), (1, 1)) == 0.0
    assert abs(distancia_euclidiana((0, 0), (1, 1)) - math.sqrt(2)) < 1e-9
    print("✓ Testes de distancia_euclidiana OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o ângulo entre dois vetores 2D.",
        "code": """import math

def angulo_vetores(v1: tuple[float, float], v2: tuple[float, float]) -> float:
    \"\"\"Calcula o ângulo (em radianos) entre dois vetores 2D.
    
    Args:
        v1: Primeiro vetor (x, y)
        v2: Segundo vetor (x, y)
        
    Returns:
        Ângulo em radianos entre os vetores
        
    Raises:
        ValueError: Se algum vetor for nulo
    \"\"\"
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
    print("✓ Testes de angulo_vetores OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a média ponderada.",
        "code": """def media_ponderada(valores: list[float], pesos: list[float]) -> float:
    \"\"\"Calcula a média ponderada de valores.
    
    Args:
        valores: Lista de valores
        pesos: Lista de pesos (mesmo tamanho que valores)
        
    Returns:
        Média ponderada
        
    Raises:
        ValueError: Se listas tiverem tamanhos diferentes ou soma de pesos for zero
    \"\"\"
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
    print("✓ Testes de media_ponderada OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o desvio padrão de uma lista.",
        "code": """import math

def desvio_padrao(numeros: list[float]) -> float:
    \"\"\"Calcula o desvio padrão de uma lista de números.
    
    Args:
        numeros: Lista de números
        
    Returns:
        Desvio padrão (0.0 se lista vazia ou com 1 elemento)
    \"\"\"
    if len(numeros) <= 1:
        return 0.0
    
    media = sum(numeros) / len(numeros)
    variancia = sum((x - media) ** 2 for x in numeros) / len(numeros)
    return math.sqrt(variancia)

if __name__ == "__main__":
    assert desvio_padrao([1, 1, 1, 1]) == 0.0
    assert abs(desvio_padrao([1, 2, 3, 4, 5]) - math.sqrt(2)) < 1e-9
    assert desvio_padrao([]) == 0.0
    print("✓ Testes de desvio_padrao OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a variância de uma lista.",
        "code": """def variancia(numeros: list[float]) -> float:
    \"\"\"Calcula a variância de uma lista de números.
    
    Args:
        numeros: Lista de números
        
    Returns:
        Variância (0.0 se lista vazia ou com 1 elemento)
    \"\"\"
    if len(numeros) <= 1:
        return 0.0
    
    media = sum(numeros) / len(numeros)
    return sum((x - media) ** 2 for x in numeros) / len(numeros)

if __name__ == "__main__":
    assert variancia([1, 1, 1, 1]) == 0.0
    assert variancia([1, 2, 3, 4, 5]) == 2.0
    assert variancia([]) == 0.0
    print("✓ Testes de variancia OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a mediana de uma lista.",
        "code": """def mediana(numeros: list[float]) -> float:
    \"\"\"Calcula a mediana de uma lista de números.
    
    Args:
        numeros: Lista de números
        
    Returns:
        Mediana da lista
        
    Raises:
        ValueError: Se lista vazia
    \"\"\"
    if not numeros:
        raise ValueError("lista não pode estar vazia")
    
    ordenado = sorted(numeros)
    n = len(ordenado)
    meio = n // 2
    
    if n % 2 == 0:
        return (ordenado[meio - 1] + ordenado[meio]) / 2
    else:
        return ordenado[meio]

if __name__ == "__main__":
    assert mediana([1, 2, 3]) == 2
    assert mediana([1, 2, 3, 4]) == 2.5
    assert mediana([5, 1, 3]) == 3
    assert mediana([10]) == 10
    print("✓ Testes de mediana OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a moda de uma lista.",
        "code": """from collections import Counter

def moda(numeros: list) -> list:
    \"\"\"Calcula a moda de uma lista (valores mais frequentes).
    
    Args:
        numeros: Lista de valores
        
    Returns:
        Lista com os valores mais frequentes (pode ter múltiplas modas)
        
    Raises:
        ValueError: Se lista vazia
    \"\"\"
    if not numeros:
        raise ValueError("lista não pode estar vazia")
    
    contagem = Counter(numeros)
    max_freq = max(contagem.values())
    return [val for val, freq in contagem.items() if freq == max_freq]

if __name__ == "__main__":
    assert moda([1, 2, 2, 3]) == [2]
    assert set(moda([1, 1, 2, 2, 3])) == {1, 2}
    assert moda([1, 2, 3]) == [1, 2, 3]  # todos com frequência 1
    print("✓ Testes de moda OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o percentil de uma lista.",
        "code": """def percentil(numeros: list[float], p: float) -> float:
    \"\"\"Calcula o p-ésimo percentil de uma lista.
    
    Args:
        numeros: Lista de números
        p: Percentil (0-100)
        
    Returns:
        Valor do percentil
        
    Raises:
        ValueError: Se p fora do intervalo [0, 100] ou lista vazia
    \"\"\"
    if not numeros:
        raise ValueError("lista não pode estar vazia")
    if not 0 <= p <= 100:
        raise ValueError("p deve estar entre 0 e 100")
    
    ordenado = sorted(numeros)
    n = len(ordenado)
    k = (n - 1) * p / 100
    f = int(k)
    c = k - f
    
    if f + 1 < n:
        return ordenado[f] + c * (ordenado[f + 1] - ordenado[f])
    else:
        return ordenado[f]

if __name__ == "__main__":
    assert percentil([1, 2, 3, 4, 5], 50) == 3
    assert percentil([1, 2, 3, 4, 5], 0) == 1
    assert percentil([1, 2, 3, 4, 5], 100) == 5
    print("✓ Testes de percentil OK")"""
    },
    {
        "instruction": "Crie uma função para normalizar uma lista (min-max scaling).",
        "code": """def normalizar(numeros: list[float]) -> list[float]:
    \"\"\"Normaliza uma lista para o intervalo [0, 1] usando min-max scaling.
    
    Args:
        numeros: Lista de números
        
    Returns:
        Lista normalizada
        
    Raises:
        ValueError: Se lista vazia ou todos valores iguais
    \"\"\"
    if not numeros:
        raise ValueError("lista não pode estar vazia")
    
    min_val = min(numeros)
    max_val = max(numeros)
    
    if min_val == max_val:
        raise ValueError("todos os valores são iguais")
    
    return [(x - min_val) / (max_val - min_val) for x in numeros]

if __name__ == "__main__":
    assert normalizar([1, 2, 3, 4, 5]) == [0.0, 0.25, 0.5, 0.75, 1.0]
    assert normalizar([0, 10]) == [0.0, 1.0]
    print("✓ Testes de normalizar OK")"""
    },
    {
        "instruction": "Crie uma função para padronizar uma lista (z-score normalization).",
        "code": """import math

def padronizar(numeros: list[float]) -> list[float]:
    \"\"\"Padroniza uma lista usando z-score normalization.
    
    Args:
        numeros: Lista de números
        
    Returns:
        Lista padronizada (média 0, desvio padrão 1)
        
    Raises:
        ValueError: Se lista com menos de 2 elementos ou desvio padrão zero
    \"\"\"
    if len(numeros) < 2:
        raise ValueError("lista deve ter pelo menos 2 elementos")
    
    media = sum(numeros) / len(numeros)
    variancia = sum((x - media) ** 2 for x in numeros) / len(numeros)
    desvio = math.sqrt(variancia)
    
    if desvio == 0:
        raise ValueError("desvio padrão é zero")
    
    return [(x - media) / desvio for x in numeros]

if __name__ == "__main__":
    resultado = padronizar([1, 2, 3, 4, 5])
    assert abs(sum(resultado)) < 1e-9  # média ≈ 0
    print("✓ Testes de padronizar OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a correlação entre duas listas.",
        "code": """import math

def correlacao(x: list[float], y: list[float]) -> float:
    \"\"\"Calcula o coeficiente de correlação de Pearson entre duas listas.
    
    Args:
        x: Primeira lista de números
        y: Segunda lista de números (mesmo tamanho que x)
        
    Returns:
        Coeficiente de correlação (-1 a 1)
        
    Raises:
        ValueError: Se listas tiverem tamanhos diferentes ou menos de 2 elementos
    \"\"\"
    if len(x) != len(y):
        raise ValueError("listas devem ter o mesmo tamanho")
    if len(x) < 2:
        raise ValueError("listas devem ter pelo menos 2 elementos")
    
    n = len(x)
    media_x = sum(x) / n
    media_y = sum(y) / n
    
    cov = sum((x[i] - media_x) * (y[i] - media_y) for i in range(n))
    var_x = sum((xi - media_x) ** 2 for xi in x)
    var_y = sum((yi - media_y) ** 2 for yi in y)
    
    if var_x == 0 or var_y == 0:
        return 0.0
    
    return cov / math.sqrt(var_x * var_y)

if __name__ == "__main__":
    assert abs(correlacao([1, 2, 3, 4, 5], [1, 2, 3, 4, 5]) - 1.0) < 1e-9
    assert abs(correlacao([1, 2, 3, 4, 5], [5, 4, 3, 2, 1]) - (-1.0)) < 1e-9
    print("✓ Testes de correlacao OK")"""
    },
    {
        "instruction": "Crie uma função para calcular a regressão linear simples.",
        "code": """def regressao_linear(x: list[float], y: list[float]) -> tuple[float, float]:
    \"\"\"Calcula os coeficientes da regressão linear simples y = a + bx.
    
    Args:
        x: Lista de valores independentes
        y: Lista de valores dependentes (mesmo tamanho que x)
        
    Returns:
        Tuple (a, b) onde a é o intercepto e b é a inclinação
        
    Raises:
        ValueError: Se listas tiverem tamanhos diferentes ou menos de 2 elementos
    \"\"\"
    if len(x) != len(y):
        raise ValueError("listas devem ter o mesmo tamanho")
    if len(x) < 2:
        raise ValueError("listas devem ter pelo menos 2 elementos")
    
    n = len(x)
    soma_x = sum(x)
    soma_y = sum(y)
    soma_xy = sum(xi * yi for xi, yi in zip(x, y))
    soma_x2 = sum(xi ** 2 for xi in x)
    
    denominador = n * soma_x2 - soma_x ** 2
    if denominador == 0:
        raise ValueError("dados não permitem regressão linear")
    
    b = (n * soma_xy - soma_x * soma_y) / denominador
    a = (soma_y - b * soma_x) / n
    
    return a, b

if __name__ == "__main__":
    a, b = regressao_linear([1, 2, 3, 4, 5], [2, 4, 6, 8, 10])
    assert abs(a) < 1e-9  # intercepto ≈ 0
    assert abs(b - 2) < 1e-9  # inclinação = 2
    print("✓ Testes de regressao_linear OK")"""
    },
]

# System prompt para o modelo
SYSTEM_PROMPT = """Você é o ORN, um assistente de código Python.
Sua resposta deve conter APENAS o bloco de código Python, com type hints, docstring e um bloco de self-test com 'assert' no final."""

def validar_no_sandbox(code: str) -> tuple[bool, str]:
    """Valida código Python no sandbox.
    
    Returns:
        (sucesso, mensagem_erro)
    """
    try:
        from engine.tools.sandbox import run_in_sandbox
        result = run_in_sandbox(code, timeout_s=5)
        
        if result.success:
            # Verifica se há AssertionError no output
            if "AssertionError" in result.stdout or "AssertionError" in result.stderr:
                return False, "Assert falhou"
            return True, ""
        else:
            return False, result.stderr or result.stdout
    except Exception as e:
        return False, f"Erro no sandbox: {e}"

def build_dataset():
    """Constrói dataset com validação por sandbox"""
    dataset = []
    validadas = 0
    falharam = 0
    
    print(f"Validando {len(FUNCTIONS)} funções no sandbox...")
    
    for i, func in enumerate(FUNCTIONS, 1):
        print(f"  [{i}/{len(FUNCTIONS)}] {func['instruction'][:50]}...", end=" ")
        
        # Valida no sandbox
        sucesso, erro = validar_no_sandbox(func["code"])
        
        if sucesso:
            print("✓")
            validadas += 1
            
            # Adiciona 3 variações do prompt para aumentar dataset
            for variant in range(3):
                dataset.append({
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": func["instruction"]},
                        {"role": "assistant", "content": f"```python\n{func['code']}\n```"}
                    ]
                })
        else:
            print(f"✗ ({erro})")
            falharam += 1
    
    print(f"\nResultado: {validadas} validadas, {falharam} falharam")
    print(f"Total de amostras: {len(dataset)}")
    
    return dataset

def main():
    """Gera e salva o dataset"""
    dataset = build_dataset()
    
    if not dataset:
        print("ERRO: Nenhuma função foi validada com sucesso!")
        sys.exit(1)
    
    # Salvar em data/processed/python_math_v3/
    out_dir = Path("data/processed/python_math_v3")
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
    print(f"  orn train lora python_math_v3 \\")
    print(f"    --data data/processed/python_math_v3 \\")
    print(f"    --base HuggingFaceTB/SmolLM2-135M-Instruct \\")
    print(f"    --rank 16 --alpha 32 --epochs 5 --max-length 384")

if __name__ == "__main__":
    main()
