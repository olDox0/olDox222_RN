# -*- coding: utf-8 -*-
import sqlite3
import sys
from pathlib import Path

import pytest

from engine.tools.consult_bridge import ConsultBridge
from engine.tools.thoth_bridge import KnowledgeBridge, ThothBridge, get_bridge

FALSO = str(Path(__file__).with_name("thoth_falso.py"))


def cmd(modo="ok"):
    return [sys.executable, FALSO, modo]


@pytest.fixture(autouse=True)
def sem_env(monkeypatch):
    for nome in ("ORN_THOTH_CMD", "ORN_THOTH_CWD", "ORN_THOTH_TIMEOUT"):
        monkeypatch.delenv(nome, raising=False)


def test_sem_configuracao_fica_indisponivel():
    tb = ThothBridge()
    assert not tb.is_available()
    assert tb.search("lista") == []


def test_resultados_ignoram_itens_invalidos_e_cortam_o_trecho():
    res = ThothBridge(cmd()).search("inverter lista", limit=5)
    assert [r.path for r in res] == ["stackoverflow/3940128", "docs/listas"]
    assert res[0].category == "stackoverflow"
    assert res[0].rank == 0.9 and res[1].rank == 0.0
    assert len(res[0].snippet) <= 503
    assert "reversed(lista)" in res[0].snippet


def test_acentos_vao_e_voltam():
    res = ThothBridge(cmd()).search("função de inversão", limit=1)
    assert len(res) == 1
    assert "função de inversão" in res[0].snippet


def test_limite_e_categoria():
    assert len(ThothBridge(cmd()).search("x", limit=1)) == 1
    assert [r.path for r in ThothBridge(cmd()).search("x", category="Python")] == ["docs/listas"]
    assert ThothBridge(cmd()).search("x", limit=0) == []


@pytest.mark.parametrize("modo,trecho", [("quebra", "banco corrompido"), ("lixo", "JSON"),
                                        ("lento", "tempo esgotado")])
def test_falhas_devolvem_lista_vazia_e_dizem_o_motivo(modo, trecho):
    tb = ThothBridge(cmd(modo), timeout=1.0 if modo == "lento" else 30.0)
    assert tb.search("lista") == []
    assert trecho in tb.last_error


def test_programa_inexistente():
    tb = ThothBridge(["programa_que_nao_existe_123"])
    assert tb.search("lista") == []
    assert tb.last_error


def test_configuracao_por_variavel_de_ambiente(monkeypatch):
    monkeypatch.setenv("ORN_THOTH_CMD", f'"{sys.executable}" "{FALSO}"')
    tb = ThothBridge()
    assert tb.is_available()
    assert len(tb.search("lista")) == 2


def _acervo(tmp_path):
    db = tmp_path / "consult.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE docs (path TEXT, category TEXT)")
    con.execute("CREATE VIRTUAL TABLE docs_fts USING fts5(path, title, summary, body)")
    con.execute("INSERT INTO docs_fts VALUES ('local/1','Lista','','como ordenar uma lista')")
    con.commit()
    con.close()
    return ConsultBridge(db)


def test_thoth_tem_prioridade_sobre_o_consult(tmp_path):
    kb = KnowledgeBridge(ThothBridge(cmd()), _acervo(tmp_path))
    assert kb.search("lista")[0].path == "stackoverflow/3940128"


@pytest.mark.parametrize("modo", ["vazio", "quebra"])
def test_consult_cobre_quando_o_thoth_nao_responde(tmp_path, modo):
    kb = KnowledgeBridge(ThothBridge(cmd(modo)), _acervo(tmp_path))
    assert kb.is_available()
    assert [r.path for r in kb.search("lista")] == ["local/1"]


def test_get_bridge_sem_thoth_e_o_consult_de_sempre():
    assert type(get_bridge()) is ConsultBridge


def test_get_bridge_com_thoth(monkeypatch):
    monkeypatch.setenv("ORN_THOTH_CMD", "python thoth.py")
    kb = get_bridge()
    assert isinstance(kb, KnowledgeBridge)
    assert "[CONSULT-BEGIN]" in kb.format_context(ThothBridge(cmd()).search("lista"))


def test_por_padrao_so_o_melhor_trecho_do_thoth_vai_para_o_modelo(tmp_path, monkeypatch):
    kb = KnowledgeBridge(ThothBridge(cmd()), _acervo(tmp_path))
    assert [r.path for r in kb.search("lista", limit=3)] == ["stackoverflow/3940128"]
    assert "[truncado]" not in kb.format_context(kb.search("lista", limit=3), max_chars=1200)
    monkeypatch.setenv("ORN_THOTH_RESULTS", "2")
    assert len(kb.search("lista", limit=3)) == 2
    assert len(kb.search("lista", limit=1)) == 1
    monkeypatch.setenv("ORN_THOTH_RESULTS", "muitos")
    assert len(kb.search("lista", limit=3)) == 1
