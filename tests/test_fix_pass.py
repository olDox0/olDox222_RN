# -*- coding: utf-8 -*-
"""ORN_FIX_PASS=0 pula a geração extra de correção (ela não respeita o -t)."""
from engine.thinking.code_hook import apply_code_hook

SAIDA = "Exemplo:\n```python\nimport os\nfor i in itens:\n    print(i)\n```"


class Modelo:
    def __init__(self):
        self.chamadas = 0

    def ask(self, prompt, max_tokens=256, **kw):
        self.chamadas += 1
        return "```python\ndef f() -> int:\n    return 1\n```"


def rodar():
    modelo = Modelo()
    saida = apply_code_hook(SAIDA, task="loop", bridge=modelo, validator=None,
                            max_retries=1, run_isolated=False)
    return saida, modelo.chamadas


def test_por_padrao_o_hook_chama_o_modelo_de_novo(monkeypatch):
    monkeypatch.delenv("ORN_FIX_PASS", raising=False)
    assert rodar()[1] > 0


def test_com_zero_so_avisa_e_nao_gera(monkeypatch):
    monkeypatch.setenv("ORN_FIX_PASS", "0")
    saida, chamadas = rodar()
    assert chamadas == 0
    assert saida.startswith(SAIDA) and "[DIAG]" in saida
