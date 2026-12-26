"""Executa uma solução candidata contra os testes do QuixBugs.

ATENÇÃO: roda código gerado por um modelo. O processo separado com tempo limite
NÃO é isolamento de segurança. Use numa máquina virtual ou no Windows Sandbox.

Requer: pytest.
"""
import difflib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# só o necessário para o Python subir; não repassa tokens nem outras variáveis
_ENV_OK = ("SYSTEMROOT", "PATH", "TEMP", "TMP", "COMSPEC", "PATHEXT")


def programs(quix):
    """Nomes dos 40 programas que têm teste."""
    quix = Path(quix)
    return sorted(
        p.stem for p in (quix / "python_programs").glob("*.py")
        if (quix / "python_testcases" / f"test_{p.stem}.py").exists()
    )


def extract_code(reply):
    blocks = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", reply, re.S)
    if blocks:
        return max(blocks, key=len)
    return reply.replace("```python", "").replace("```", "")


def _body(code):
    """Linhas de código, sem docstrings, comentários e linhas vazias."""
    code = re.sub(r'("""|\'\'\').*?\1', "", code, flags=re.S)
    return [ln.rstrip() for ln in code.splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


def similarity(original, candidate):
    """1.0 = idêntico. Perto de 0 = reescreveu tudo."""
    return round(difflib.SequenceMatcher(None, _body(original), _body(candidate)).ratio(), 2)


def evaluate(quix, name, code, timeout=20):
    """Devolve (status, resumo do pytest)."""
    quix = Path(quix).resolve()
    try:
        compile(code, f"{name}.py", "exec")
    except (SyntaxError, ValueError) as err:
        return "erro_sintaxe", str(err)

    with tempfile.TemporaryDirectory(prefix="sbx_", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        shutil.copy(quix / "conftest.py", root)
        for folder in ("python_testcases", "json_testcases"):
            shutil.copytree(quix / folder, root / folder)
        (root / "python_programs").mkdir()
        shutil.copy(quix / "python_programs" / "node.py", root / "python_programs")
        (root / "python_programs" / f"{name}.py").write_text(code, encoding="utf-8")

        env = {k: v for k, v in os.environ.items() if k.upper() in _ENV_OK}
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        cmd = [sys.executable, "-I", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
               f"python_testcases/test_{name}.py"]
        try:
            run = subprocess.run(
                cmd, cwd=root, env=env, capture_output=True, text=True,
                errors="replace", timeout=timeout, stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired:
            return "tempo_esgotado", f"mais de {timeout}s"

    lines = [ln for ln in run.stdout.splitlines() if ln.strip()]
    summary = lines[-1] if lines else run.stderr.strip()[-200:]
    # exige testes aprovados no resumo: sair com código 0 não basta
    if run.returncode == 0 and re.search(r"\d+ passed", summary):
        return "passou", summary
    return "falhou", summary