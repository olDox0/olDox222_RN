"""Ciclo think: o modelo responde, o sandbox roda o self-test e o erro volta.

Uso (na pasta do ORN):
  python ciclo_think.py "Crie uma função fatorial recursiva"
  ... --teste "assert fatorial(5) == 120"    seu teste, além dos do modelo
  ... --sandbox windows                      sem QEMU (NÃO isola arquivos nem rede)

Só aprova código que tem 'assert' de verdade sobre uma função dele e que rodou
sem erro no sandbox. Cada rodada é gravada em data\\ciclo_think.jsonl.
"""
import argparse
import ast
import json
import re
import sys
import time
from pathlib import Path

SISTEMA = (  # o mesmo do dataset CoT: com outro prompt o modelo não usa [THINK]
    "Você é o ORN, um assistente de código Python.\n"
    "Sua resposta deve conter APENAS o bloco de código Python, com type hints, docstring "
    "e um bloco de self-test com 'assert' no final.\n"
    "Antes de gerar o código, raciocine passo a passo dentro de [THINK]...[/THINK]."
)


def extrair_codigo(resposta):
    """Último bloco de código; um bloco não fechado conta (resposta cortada)."""
    sem_think = re.sub(r"\[THINK\].*?\[/THINK\]", "", resposta, flags=re.S)
    blocos = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)(?:```|\Z)", sem_think, flags=re.S)
    return blocos[-1].strip() if blocos else ""


def asserts_reais(codigo):
    """Asserts que chamam uma função ou classe definida no próprio código."""
    arvore = ast.parse(codigo)
    definidos = {n.name for n in ast.walk(arvore)
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    achados = []
    for no in ast.walk(arvore):
        if isinstance(no, ast.Assert):
            chamadas = {c.func.id for c in ast.walk(no.test)
                        if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
            if chamadas & definidos:
                achados.append(ast.dump(no.test))
    return sorted(achados)


def revisar(codigo):
    """Motivo para recusar antes de gastar o sandbox, ou None."""
    if not codigo:
        return "A resposta não tem bloco ```python."
    try:
        if not asserts_reais(codigo):
            return "O self-test precisa de 'assert' chamando a função que você escreveu."
    except SyntaxError as err:
        return f"Erro de sintaxe na linha {err.lineno}: {err.msg}"
    return None


def ciclo(pergunta, gerar, executar, rodadas=3, teste="", registrar=lambda d: None):
    """gerar(mensagens, rodada) -> texto; executar(codigo) -> (ok, erro)."""
    base = [{"role": "system", "content": SISTEMA}, {"role": "user", "content": pergunta}]
    mensagens, anteriores, codigo, erro = base, None, "", ""
    for rodada in range(1, rodadas + 1):
        inicio = time.time()
        resposta = gerar(mensagens, rodada)
        codigo = extrair_codigo(resposta)
        erro = revisar(codigo)
        trocou = False
        if erro is None:
            atuais = asserts_reais(codigo)
            trocou = anteriores is not None and atuais != anteriores
            anteriores = atuais
            ok, saida = executar(f"{codigo}\n\n{teste}\n" if teste else codigo)
            erro = None if ok else "\n".join(saida.strip().splitlines()[-6:]) or "falhou sem mensagem"
        registrar({"pergunta": pergunta, "rodada": rodada, "resposta": resposta,
                   "codigo": codigo, "ok": erro is None, "erro": erro, "asserts_mudaram": trocou})
        print(f"rodada {rodada}: {'passou' if erro is None else 'falhou'} ({time.time() - inicio:.0f} s)")
        if erro is None:
            return {"ok": True, "codigo": codigo, "rodadas": rodada, "asserts_mudaram": trocou}
        print("  " + erro.replace("\n", "\n  "))
        # só a última tentativa volta: o histórico inteiro estoura o contexto
        mensagens = base + [
            {"role": "assistant", "content": f"```python\n{codigo[:2500]}\n```"},
            {"role": "user", "content": f"O self-test falhou:\n{erro}\n"
                                        "Corrija e devolva o código completo com os asserts."},
        ]
    return {"ok": False, "codigo": codigo, "erro": erro, "rodadas": rodadas}


def executor(tipo):
    sys.path.insert(0, str(Path.cwd()))
    if tipo == "windows":
        from engine.tools.sandbox import run_in_sandbox

        def rodar(codigo):
            r = run_in_sandbox(codigo, timeout_s=10)
            return r.success, r.stderr or r.stdout
    else:
        from engine.tools.sandbox_controller import SandboxController
        caixa = SandboxController()
        caixa.ensure_online()  # sem sandbox não há aprovação: falha aqui, antes do modelo

        def rodar(codigo):
            r = caixa.run(codigo, lang="python", timeout=30)
            return r.success, r.stderr or r.stdout
    # prova de que o sandbox reprova e aprova de verdade
    certo, errado = rodar("assert 1 + 1 == 2"), rodar("assert 1 + 1 == 3")
    if not certo[0] or errado[0]:
        raise SystemExit(f"o sandbox não está funcionando: {certo[1] or errado[1]}")
    return rodar


def gerador(modelo, threads):
    from llama_cpp import Llama
    llm = Llama(model_path=modelo, n_ctx=2048, n_threads=threads, verbose=False)

    def gerar(mensagens, rodada):
        prompt = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in mensagens)
        r = llm(prompt + "<|im_start|>assistant\n", max_tokens=600,
                temperature=(0.15, 0.4, 0.7)[min(rodada, 3) - 1],  # sobe para não repetir o mesmo erro
                top_p=0.85, top_k=20, repeat_penalty=1.1, stop=["<|im_end|>", "</s>"])
        return r["choices"][0]["text"]
    return gerar


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("pergunta")
    p.add_argument("--modelo", default="models/sicdox/marcador-v2.gguf")
    p.add_argument("--rodadas", type=int, default=3)
    p.add_argument("--teste", default="", help="asserts seus, rodados junto")
    p.add_argument("--sandbox", choices=("qemu", "windows"), default="qemu")
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--log", default="data/ciclo_think.jsonl")
    a = p.parse_args(argv)
    if not Path(a.modelo).is_file():
        raise SystemExit(f"modelo não encontrado: {a.modelo}")

    executar = executor(a.sandbox)
    log = Path(a.log)
    log.parent.mkdir(parents=True, exist_ok=True)

    def registrar(dados):
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(dados, ensure_ascii=False) + "\n")

    r = ciclo(a.pergunta, gerador(a.modelo, a.threads), executar, a.rodadas, a.teste, registrar)
    if r["ok"]:
        print(f"\nAPROVADO na rodada {r['rodadas']}:\n\n{r['codigo']}")
        if r["asserts_mudaram"]:
            print("\nAtenção: o modelo mudou os asserts entre rodadas; confira os valores esperados.")
        if not a.teste:
            print("\n(aprovado só pelo teste do próprio modelo)")
        return 0
    print(f"\nNÃO APROVADO em {r['rodadas']} rodadas. Último erro:\n{r['erro']}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
