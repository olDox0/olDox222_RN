"""Mostra se o modelo GGUF para sozinho ou só quando bate o limite de tokens.

Uso (na pasta do ORN):
    python ver_parada.py                      lista os modelos .gguf
    python ver_parada.py caminho\\modelo.gguf  testa o modelo
    python ver_parada.py caminho\\modelo.gguf treino   usa o system prompt do dataset CoT
"""
import sys
import time
from pathlib import Path

SISTEMA = (
    "Você é o assistente de código ORN. Responda estritamente em português do Brasil (pt-BR), "
    "de forma concisa, técnica e direta. "
    "Sempre que terminar de gerar um bloco de código, adicione a string '| stopgen |' no final."
)
SISTEMA_TREINO = (
    "Você é o ORN, um assistente de código Python.\n"
    "Sua resposta deve conter APENAS o bloco de código Python, com type hints, docstring "
    "e um bloco de self-test com 'assert' no final.\n"
    "Antes de gerar o código, raciocine passo a passo dentro de [THINK]...[/THINK]."
)
PERGUNTAS = [
    "Quanto é 2 + 2? Responda só o número.",
    "Crie uma função fatorial recursiva",
    "explain python recursive import problem",
]


def montar(pergunta, sistema=SISTEMA):
    return (
        f"<|im_start|>system\n{sistema}<|im_end|>\n"
        f"<|im_start|>user\n{pergunta}<|im_end|>\n"
        "<|im_start|>assistant\n"
    )


def main():
    if len(sys.argv) < 2:
        for p in sorted(Path("models").rglob("*.gguf")):
            print(p)
        return
    from llama_cpp import Llama

    llm = Llama(model_path=sys.argv[1], n_ctx=1024, n_threads=2, verbose=False)
    fim = llm.detokenize([llm.token_eos()], special=True).decode("utf-8", "replace")
    print(f"token de fim do modelo: {fim!r}")

    treino = sys.argv[2:] == ["treino"]
    sistema = SISTEMA_TREINO if treino else SISTEMA
    print(f"system prompt: {'do treino' if treino else 'do ORN'}")

    for pergunta in PERGUNTAS:
        inicio = time.time()
        r = llm(
            montar(pergunta, sistema),
            max_tokens=300,
            temperature=0.15,
            top_p=0.85,
            top_k=20,
            repeat_penalty=1.35,
            stop=["<|im_end|>", "</s>"],
        )
        escolha = r["choices"][0]
        texto = escolha["text"]
        motivo = "parou sozinho" if escolha["finish_reason"] == "stop" else "NÃO parou (bateu o limite)"
        print(f"\n=== {pergunta}")
        print(f"{motivo} | {r['usage']['completion_tokens']} tokens | {time.time() - inicio:.0f} s")
        print(f"escreveu stopgen: {'stopgen' in texto} | usou [THINK]: {'[THINK]' in texto}")
        print(texto[:200].strip())


if __name__ == "__main__":
    main()
