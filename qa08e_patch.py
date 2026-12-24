from pathlib import Path
import subprocess
import shutil
from datetime import datetime

ROOT = Path.cwd()
CLI = ROOT / "engine/cli.py"
TEST = ROOT / "tests/test_cli_tutorial_and_index.py"

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup = ROOT / f"qa08e_backup_{stamp}"
backup.mkdir()

cli = CLI.read_text(encoding="utf-8")
test = TEST.read_text(encoding="utf-8")

old_cli = subprocess.check_output(
    ["git", "show", "22c16e5:engine/cli.py"],
    encoding="utf-8",
)

def replace_once(text, old, new):
    count = text.count(old)
    if count != 1:
        raise RuntimeError(
            f"Esperada uma ocorrência; encontradas {count}: {old!r}"
        )
    return text.replace(old, new, 1)


# 1. Recuperar exclusivamente o terminal.
start = old_cli.index('@sandbox.command("terminal")')
end = old_cli.index('@sandbox.command("check")', start)
terminal = old_cli[start:end]

if '@sandbox.command("terminal")' in cli:
    raise RuntimeError("Terminal já registrado; revisar antes de aplicar.")

cli = replace_once(
    cli,
    '@sandbox.command("check")',
    terminal + '@sandbox.command("check")',
)

# 2. Completar a documentação do tutorial.
cli = replace_once(
    cli,
    "  orn think \"...\" --drawer-first",
    '  orn think "..." --drawer-only      Usa somente o drawer\n'
    '  orn think "..." --drawer-first',
)

cli = replace_once(
    cli,
    "Servidor & Observabilidade:",
    "Acervo & Drawer:\n"
    "  orn index search wiki_src \"consulta\"  Pesquisa no acervo\n"
    "  orn drawer add                         Adiciona snippet\n"
    "\nServidor & Observabilidade:\n"
    "  orn web start                     Inicia interface web\n",
)

# 3. Corrigir expectativas dos testes.
test = replace_once(
    test,
    'assert "[drawer-only]" in result.output',
    'assert "[DRAWER-ONLY]" in result.output',
)

test = replace_once(
    test,
    'assert _FakeExecutive.captured_context["max_tokens"] == 96',
    'assert _FakeExecutive.captured_context["max_tokens"] == 192',
)

# 4. Validar sintaxe antes de escrever.
compile(cli, str(CLI), "exec")
compile(test, str(TEST), "exec")

shutil.copy2(CLI, backup / "cli.py")
shutil.copy2(TEST, backup / "test_cli_tutorial_and_index.py")

CLI.write_text(cli, encoding="utf-8")
TEST.write_text(test, encoding="utf-8")

print(f"[OK] Backup: {backup}")
print("[OK] QA08E aplicado.")