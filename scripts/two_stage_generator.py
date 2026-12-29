#!/usr/bin/env python3
"""
Two-Stage Code Generator (MoE Architecture)
Stage 1: Qwen 0.5B → gera código Python funcional (via `orn think`)
Stage 2: SmolLM2 135M → formata com type hints, docstrings, asserts (via `orn diff`)
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def set_active_model(alias: str) -> None:
    """Define o modelo ativo via variável de ambiente."""
    os.environ["ORN_MODEL_ALIAS"] = alias
    print(f"  [MODEL] ativo: {alias}")


def stage1_generate(instruction: str, model_alias: str = "qwen2.5-coder-q2k") -> str | None:
    """Stage 1: Gera código Python funcional com Qwen 0.5B via `orn think`."""
    print(f"\n[STAGE 1] Gerando código com {model_alias}...")
    set_active_model(model_alias)

    prompt = (
        f"{instruction}\n\n"
        "Retorne APENAS o código Python dentro de ```python ... ```. "
        "Sem explicações antes ou depois."
    )

    try:
        result = subprocess.run(
            ["orn", "think", prompt, "--tokens", "512"],
            capture_output=True,
            text=True,
            timeout=120,
            env=os.environ.copy(),
        )
    except subprocess.TimeoutExpired:
        print("[STAGE 1] Timeout (120s)")
        return None
    except FileNotFoundError:
        print("[STAGE 1] orn não encontrado no PATH")
        return None

    if result.returncode != 0:
        print(f"[STAGE 1] Falha (exit={result.returncode}):")
        print(result.stderr[:500] if result.stderr else "(sem stderr)")
        return None

    output = result.stdout

    # Extrair bloco de código Python
    import re
    m = re.search(r"```(?:python)?\s*\n(.*?)```", output, re.DOTALL)
    if m:
        code = m.group(1).strip()
    else:
        # Fallback: se o output parece código puro
        lines = output.strip().splitlines()
        if any(l.startswith(("def ", "class ", "import ", "from ")) for l in lines):
            code = output.strip()
        else:
            print("[STAGE 1] Não consegui extrair bloco de código")
            print(f"  output ({len(output)} chars):")
            print(output[:400])
            return None

    print(f"[STAGE 1] Código gerado ({len(code)} chars)")
    return code


def stage2_format(code: str, instruction: str, model_alias: str = "smollm2-math-v2") -> str | None:
    """Stage 2: Formata código com SmolLM2 135M via `orn diff`."""
    print(f"\n[STAGE 2] Formatando com {model_alias}...")
    set_active_model(model_alias)

    # Criar arquivo temporário com o código gerado
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write(code)
        temp_path = f.name

    try:
        format_instruction = (
            f"Adicione type hints, docstring e bloco if __name__ == '__main__' "
            f"com asserts de self-test. Mantenha a lógica original.\n\n"
            f"Instrução original: {instruction}"
        )

        result = subprocess.run(
            [
                "orn", "diff", temp_path,
                "-i", format_instruction,
                "--apply",
                "--verify-ast",
                "--max-retries", "3",
                "-v",  # verbose para ver erros
            ],
            capture_output=True,
            text=True,
            timeout=120,
            env=os.environ.copy(),
        )

        if result.returncode != 0:
            print(f"[STAGE 2] Falha (exit={result.returncode}):")
            # Mostrar stderr e stdout para debug
            if result.stderr:
                print("  STDERR:")
                print(result.stderr[:800])
            if result.stdout:
                print("  STDOUT (últimas 400 chars):")
                print(result.stdout[-400:])
            # Retorna código original se formatação falhar
            return code

        # Ler código formatado
        formatted = Path(temp_path).read_text(encoding="utf-8")
        print(f"[STAGE 2] Código formatado ({len(formatted)} chars)")
        return formatted

    finally:
        Path(temp_path).unlink(missing_ok=True)
        Path(temp_path + ".bak").unlink(missing_ok=True)


def generate_two_stage(instruction: str, output_file: str | None = None) -> str | None:
    """Pipeline completo de 2 estágios."""
    print(f"\n{'='*60}")
    print(f"INSTRUÇÃO: {instruction}")
    print(f"{'='*60}")

    # Stage 1: Geração
    code = stage1_generate(instruction)
    if not code:
        print("\n[ERRO] Stage 1 falhou")
        return None

    print("\n--- Código Stage 1 (bruto) ---")
    print(code)
    print("--- Fim Stage 1 ---")

    # Stage 2: Formatação
    formatted = stage2_format(code, instruction)
    if not formatted:
        print("\n[WARN] Stage 2 falhou, retornando código do Stage 1")
        formatted = code

    print("\n--- Código Stage 2 (final) ---")
    print(formatted)
    print("--- Fim Stage 2 ---")

    # Salvar se output_file especificado
    if output_file:
        Path(output_file).write_text(formatted, encoding="utf-8")
        print(f"\n[OK] Salvo em: {output_file}")

    return formatted


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python scripts/two_stage_generator.py <instrução> [output_file]")
        print("\nExemplos:")
        print("  python scripts/two_stage_generator.py 'Crie uma função potência'")
        print("  python scripts/two_stage_generator.py 'Crie fatorial' teste.py")
        sys.exit(1)

    # Separar output_file (se termina com .py) dos args da instrução
    args = sys.argv[1:]
    if len(args) >= 2 and args[-1].endswith(".py"):
        output_file = args[-1]
        instruction = " ".join(args[:-1])
    else:
        output_file = None
        instruction = " ".join(args)

    result = generate_two_stage(instruction, output_file)
    if not result:
        sys.exit(1)
