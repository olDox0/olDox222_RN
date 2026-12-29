#!/usr/bin/env python3
"""
Dataset CoT (Chain-of-Thought) para Qwen 0.5B ou SmolLM2 135M
Ensina o modelo a raciocinar antes de responder usando [THINK]...[/THINK]

Objetivo: Melhorar qualidade de código gerado através de raciocínio explícito

Uso:
  python scripts/create_cot_dataset.py [qwen|smollm2]
"""
import sys
import json
from pathlib import Path

# Amostras CoT: raciocínio + código
SAMPLES = [
    {
        "instruction": "Crie uma função fatorial",
        "think": """Para calcular o fatorial de n:
1. Fatorial de n = n * (n-1) * ... * 1
2. Caso base: n <= 1 retorna 1
3. Recursão: n * fatorial(n-1)
4. Preciso evitar loop infinito: decrementar n
5. Type hints: (n: int) -> int""",
        "code": """def fatorial(n: int) -> int:
    \"\"\"Calcula o fatorial de um número inteiro n.\"\"\"
    if n <= 1:
        return 1
    return n * fatorial(n - 1)

if __name__ == "__main__":
    assert fatorial(0) == 1
    assert fatorial(5) == 120
    print("Testes OK")"""
    },
    {
        "instruction": "Crie uma função para verificar se um número é primo",
        "think": """Para verificar se n é primo:
1. Primo: divisível apenas por 1 e ele mesmo
2. Casos especiais: n <= 1 não é primo
3. Verificar divisores de 2 até sqrt(n)
4. Se encontrar divisor, não é primo
5. Otimização: só verificar até sqrt(n) pois se n = a*b, um deles <= sqrt(n)""",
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
    print("Testes OK")"""
    },
    {
        "instruction": "Crie uma função Fibonacci recursiva",
        "think": """Para calcular Fibonacci:
1. F(0) = 0, F(1) = 1
2. F(n) = F(n-1) + F(n-2) para n >= 2
3. Caso base: n == 0 retorna 0, n == 1 retorna 1
4. Recursão: fib(n-1) + fib(n-2)
5. Atenção: recursão pura é lenta (exponencial), mas ok para n pequeno""",
        "code": """def fibonacci(n: int) -> int:
    \"\"\"Retorna o n-ésimo número de Fibonacci (recursivo).\"\"\"
    if n == 0:
        return 0
    if n == 1:
        return 1
    return fibonacci(n - 1) + fibonacci(n - 2)

if __name__ == "__main__":
    assert fibonacci(0) == 0
    assert fibonacci(1) == 1
    assert fibonacci(10) == 55
    print("Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular o MDC de dois números",
        "think": """Para calcular MDC (Máximo Divisor Comum):
1. Usar algoritmo de Euclides
2. Enquanto b != 0: a, b = b, a % b
3. Retornar a quando b == 0
4. Exemplo: MDC(48, 18) -> 48,18 -> 18,12 -> 12,6 -> 6,0 -> retorna 6""",
        "code": """def mdc(a: int, b: int) -> int:
    \"\"\"Calcula o Máximo Divisor Comum usando o algoritmo de Euclides.\"\"\"
    while b:
        a, b = b, a % b
    return a

if __name__ == "__main__":
    assert mdc(48, 18) == 6
    assert mdc(101, 10) == 1
    print("Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular potência (base, exp)",
        "think": """Para calcular base^exp:
1. Caso simples: usar operador ** do Python
2. Type hints: (base: float, exp: int) -> float
3. Casos especiais: exp=0 retorna 1, exp=1 retorna base
4. Python já lida com negativos: 2^-1 = 0.5
5. Implementação direta: return base ** exp""",
        "code": """def potencia(base: float, exp: int) -> float:
    \"\"\"Calcula base elevado a exp.\"\"\"
    return base ** exp

if __name__ == "__main__":
    assert potencia(2, 3) == 8
    assert potencia(5, 0) == 1
    assert potencia(3, 2) == 9
    print("Testes OK")"""
    },
    {
        "instruction": "Crie uma função para calcular raiz quadrada",
        "think": """Para calcular raiz quadrada:
1. Usar operador ** 0.5 do Python
2. Validação: n deve ser não-negativo
3. Se n < 0, levantar ValueError
4. Type hints: (n: float) -> float
5. Implementação: return n ** 0.5""",
        "code": """def raiz_quadrada(n: float) -> float:
    \"\"\"Calcula a raiz quadrada de n.\"\"\"
    if n < 0:
        raise ValueError("n deve ser não-negativo")
    return n ** 0.5

if __name__ == "__main__":
    assert raiz_quadrada(9) == 3.0
    assert raiz_quadrada(16) == 4.0
    print("Testes OK")"""
    },
    {
        "instruction": "Crie uma função para soma de uma lista",
        "think": """Para somar elementos de uma lista:
1. Usar função built-in sum() do Python
2. Type hints: (numeros: list[float]) -> float
3. Caso especial: lista vazia retorna 0
4. Implementação direta: return sum(numeros)""",
        "code": """def soma_lista(numeros: list[float]) -> float:
    \"\"\"Calcula a soma de todos os elementos de uma lista.\"\"\"
    return sum(numeros)

if __name__ == "__main__":
    assert soma_lista([1, 2, 3]) == 6
    assert soma_lista([]) == 0
    assert soma_lista([10.5, 20.5]) == 31.0
    print("Testes OK")"""
    },
    {
        "instruction": "Crie uma função para encontrar o máximo de uma lista",
        "think": """Para encontrar o máximo:
1. Usar função built-in max() do Python
2. Validação: lista não pode estar vazia
3. Se vazia, levantar ValueError
4. Type hints: (numeros: list[int]) -> int
5. Implementação: return max(numeros)""",
        "code": """def maximo(numeros: list[int]) -> int:
    \"\"\"Retorna o maior número de uma lista.\"\"\"
    if not numeros:
        raise ValueError("lista vazia")
    return max(numeros)

if __name__ == "__main__":
    assert maximo([1, 5, 3, 9, 2]) == 9
    assert maximo([-1, -5, -3]) == -1
    print("Testes OK")"""
    },
    {
        "instruction": "Crie uma função para contar vogais em uma string",
        "think": """Para contar vogais:
1. Definir conjunto de vogais: aeiouAEIOU
2. Iterar sobre cada caractere da string
3. Se caractere está no conjunto, incrementa contador
4. Ou usar list comprehension: sum(1 for c in texto if c in vogais)
5. Type hints: (texto: str) -> int""",
        "code": """def contar_vogais(texto: str) -> int:
    \"\"\"Conta o número de vogais em uma string.\"\"\"
    vogais = set("aeiouAEIOU")
    return sum(1 for c in texto if c in vogais)

if __name__ == "__main__":
    assert contar_vogais("hello") == 2
    assert contar_vogais("xyz") == 0
    assert contar_vogais("AEIOU") == 5
    print("Testes OK")"""
    },
    {
        "instruction": "Crie uma função para inverter uma string",
        "think": """Para inverter string:
1. Usar slicing do Python: texto[::-1]
2. Type hints: (texto: str) -> str
3. Implementação direta: return texto[::-1]
4. Exemplo: "hello"[::-1] = "olleh\"""",
        "code": """def inverter_string(texto: str) -> str:
    \"\"\"Retorna a string invertida.\"\"\"
    return texto[::-1]

if __name__ == "__main__":
    assert inverter_string("hello") == "olleh"
    assert inverter_string("") == ""
    assert inverter_string("a") == "a"
    print("Testes OK")"""
    }
]

def build_dataset(model_base: str):
    """Constrói dataset no formato ChatML específico para o modelo base"""
    dataset = []
    
    # System prompt adaptado para cada modelo
    if model_base == "smollm2":
        system_prompt = """Você é um assistente de programação Python.
Antes de responder, raciocine passo a passo dentro de [THINK]...[/THINK].
Depois, forneça o código Python dentro de ```python ... ```.
O código deve ter type hints, docstring e bloco if __name__ == "__main__" com asserts."""
    else:  # qwen
        system_prompt = """Você é um assistente de programação Python.
Antes de responder, raciocine passo a passo dentro de [THINK]...[/THINK].
Depois, forneça o código Python dentro de ```python ... ```.
O código deve ter type hints, docstring e bloco if __name__ == "__main__" com asserts."""
    
    for sample in SAMPLES:
        # Formato: system + user (instruction) + assistant (think + code)
        assistant_content = f"[THINK]\n{sample['think']}\n[/THINK]\n\n```python\n{sample['code']}\n```"
        
        dataset.append({
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": sample["instruction"]},
                {"role": "assistant", "content": assistant_content}
            ]
        })
    
    return dataset

def main():
    """Gera e salva o dataset"""
    # Aceitar argumento de modelo base
    model_base = "qwen"
    if len(sys.argv) > 1:
        arg = sys.argv[1].lower()
        if arg in ["smollm2", "smol"]:
            model_base = "smollm2"
        elif arg in ["qwen", "q"]:
            model_base = "qwen"
    
    dataset = build_dataset(model_base)
    
    # Salvar em data/processed/<model>_cot_v1/
    dataset_name = f"{model_base}_cot_v1"
    out_dir = Path("data/processed") / dataset_name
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
    
    print(f"Dataset CoT gerado com sucesso em {out_dir}")
    print(f"  Modelo base: {model_base}")
    print(f"  Total: {len(dataset)} amostras")
    print(f"  Train: {len(train_data)}")
    print(f"  Val:   {len(val_data)}")
    print(f"\nPróximos passos:")
    
    if model_base == "smollm2":
        print(f"  orn train lora {dataset_name} \\")
        print(f"    --data {out_dir} \\")
        print(f"    --base HuggingFaceTB/SmolLM2-135M-Instruct \\")
        print(f"    --rank 8 --alpha 16 --epochs 2 --max-length 512")
    else:
        print(f"  orn train lora {dataset_name} \\")
        print(f"    --data {out_dir} \\")
        print(f"    --base Qwen/Qwen2.5-Coder-0.5B-Instruct \\")
        print(f"    --rank 8 --alpha 16 --epochs 2 --max-length 512")

if __name__ == "__main__":
    main()
