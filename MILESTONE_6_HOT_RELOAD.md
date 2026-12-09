# Milestone 6 — Model Hot-Reload

**Status**: 🔴 Pendente  
**Data**: 2026-12-04  
**Objetivo**: Permitir troca de modelo via `/model <alias>` no REPL e `--model <alias>` no CLI

---

## 🎯 Objetivo

Permitir troca de modelo GGUF em runtime sem reiniciar o processo Python.

**Casos de uso**:
- A/B testing entre modelos (Qwen vs SmolLM2)
- Troca dinâmica entre modelo de código e modelo de texto
- Experimentação sem recarregar 400MB+ de pesos

---

## 📋 Entregas

| # | Arquivo | Mudança | Complexidade |
|---|---------|---------|--------------|
| 1 | `native/orn_llama_wrapper.c` | Adicionar `orn_reload_model()` | 🟢 Baixa |
| 2 | `native/orn_llama_wrapper.h` | Declarar função | 🟢 Baixa |
| 3 | Recompilar DLL | `doxoade metal build` | 🟢 Baixa |
| 4 | `engine/core/llm_bridge_native.py` | Adicionar `reload_model()` | 🟢 Baixa |
| 5 | `engine/cli.py` | Adicionar `/model <alias>` no REPL | 🟡 Média |
| 6 | `engine/cli.py` | Adicionar `--model` no `orn think` | 🟡 Média |
| 7 | `test_m6_reload.py` | Teste end-to-end | 🟢 Baixa |

---

## 🏗️ Arquitetura

```
REPL: /model qwen-7b
  → NativeLLMBridge.reload_model("models/sicdox/qwen-7b.gguf")
    → orn_reload_model(new_path, n_ctx, n_threads)  [C]
      → orn_free()  // libera recursos atuais
      → orn_init()  // carrega novo modelo
    → retorna 0 (sucesso) ou <0 (erro)
```

---

## 🔧 Implementação Detalhada

### Passo 1: Adicionar `orn_reload_model()` no C

**Arquivo**: `native/orn_llama_wrapper.c`

Adicione esta função **após `orn_free()`**:

```c
int orn_reload_model(const char* new_model_path, int n_ctx, int n_threads)
{
    if (!new_model_path || !new_model_path[0]) return -10;
    if (g_ready) orn_free();
    return orn_init(new_model_path, n_ctx, n_threads);
}
```

### Passo 2: Declarar no header

**Arquivo**: `native/orn_llama_wrapper.h`

Adicione **antes do `#ifdef __cplusplus` final**:

```c
/* Hot-reload: libera modelo atual e carrega novo.
 * Retorna 0 em sucesso, <0 em erro. */
ORN_API int orn_reload_model(const char* new_model_path, int n_ctx, int n_threads);
```

### Passo 3: Recompilar DLL

```cmd
doxoade metal build
```

### Passo 4: Adicionar `reload_model()` no bridge Python

**Arquivo**: `engine/core/llm_bridge_native.py`

Adicione este método **após `generate_stream()`**:

```python
def reload_model(self, new_model_path: str | Path, n_ctx: int = None, n_threads: int = None) -> int:
    """
    Troca modelo em runtime (hot-reload)
    
    Libera o modelo atual e carrega um novo. KV cache é perdido.
    
    Args:
        new_model_path: Caminho para o novo modelo GGUF
        n_ctx: Tamanho do contexto (default: mantém atual)
        n_threads: Número de threads (default: mantém atual)
    
    Returns:
        0 em sucesso, <0 em erro
    """
    if not self.lib:
        raise RuntimeError("DLL não carregada")
    
    # Usar parâmetros atuais se não fornecidos
    if n_ctx is None:
        n_ctx = self.n_ctx
    if n_threads is None:
        n_threads = self.n_threads
    
    print(f"[LLM_BRIDGE] Hot-reload: {Path(new_model_path).name}")
    rc = self.lib.orn_reload_model(str(new_model_path).encode('utf-8'), n_ctx, n_threads)
    
    if rc == 0:
        self.model_path = str(new_model_path)
        self.n_ctx = n_ctx
        self.n_threads = n_threads
        print(f"[LLM_BRIDGE] Modelo trocado (n_ctx={n_ctx}, n_threads={n_threads})")
    else:
        print(f"[LLM_BRIDGE] Hot-reload falhou: rc={rc}", file=sys.stderr)
    
    return rc
```

### Passo 5: Adicionar handler `/model` no REPL

**Arquivo**: `engine/cli.py`

Adicione este handler **dentro do `while True` do `session_cmd`**, junto com `/open`, `/clear`, etc:

```python
# ── /model <alias> ────────────────────────────
if cmd.startswith("/model "):
    alias = cmd[7:].strip()
    if not alias:
        Display.warn("Use: /model <alias>")
        continue
    
    from engine.training.registry import ModelRegistry
    reg = ModelRegistry()
    entry = reg.get(alias)
    
    if entry is None:
        Display.error(f"Alias não encontrado: {alias}")
        Display.info("Use 'orn models list' para ver disponíveis")
        continue
    
    if not entry.path.exists():
        Display.error(f"Arquivo ausente: {entry.path}")
        continue
    
    # Hot-reload no bridge se existir
    if hasattr(ex, '_bridge_native') and ex._bridge_native is not None:
        try:
            rc = ex._bridge_native.reload_model(str(entry.path))
            if rc == 0:
                reg.set_active(alias)
                Display.success(f"Modelo ativo: {alias} ({entry.path.name})")
            else:
                Display.error(f"Falha no reload: rc={rc}")
        except Exception as e:
            Display.error(f"Erro: {e}")
    else:
        # Bridge ainda não instanciado — só muda registro
        reg.set_active(alias)
        Display.success(f"Modelo ativo: {alias} (será carregado na próxima inferência)")
    
    continue
```

### Passo 6: Adicionar flag `--model` no `orn think`

**Arquivo**: `engine/cli.py`

Adicione esta flag **na função `think`**:

```python
@click.option("--model", "-m", default=None,
              help="Alias do modelo (ex: qwen-7b, smolm-135m). Usa catálogo se omitido.")
```

E no corpo da função, **antes da inferência**, adicione:

```python
# Resolução de alias de modelo
if model:
    from engine.training.registry import ModelRegistry
    reg = ModelRegistry()
    entry = reg.get(model)
    if entry is None:
        raise click.ClickException(f"Modelo não encontrado: {model}")
    if not entry.path.exists():
        raise click.ClickException(f"Arquivo ausente: {entry.path}")
    os.environ["ORN_MODEL_ALIAS"] = str(entry.path)
    Display.info(f"Usando modelo: {entry.alias} ({entry.path.name})")
```

### Passo 7: Teste end-to-end

**Arquivo**: `test_m6_reload.py`

```python
#!/usr/bin/env python3
"""Milestone 6 — Validação de Model Hot-Reload"""
import subprocess
import sys

def run_repl(inputs: str, timeout=60):
    """Executa REPL com inputs e captura output."""
    r = subprocess.run(
        [sys.executable, "-m", "engine.cli", "session"],
        input=inputs,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return r.stdout + "\n" + r.stderr

def test_reload():
    print("=" * 70)
    print("TESTE: Hot-Reload via /model")
    print("=" * 70)
    
    # 1. Listar modelos disponíveis
    print("\n[1] Listando modelos disponíveis...")
    out1 = run_repl("/model list\n/exit\n")
    print(out1[:800])
    
    # 2. Trocar de modelo
    print("\n[2] Trocando modelo (exemplo: smolm-135m)...")
    out2 = run_repl("/model smolm-135m\n/exit\n")
    print(out2[:500])
    
    # 3. Validar
    checks = [
        ("Model list funciona", "MODEL LIST" in out1 or "modelos" in out1.lower()),
        ("Model switch funciona", "Modelo ativo" in out2 or "Hot-reload" in out2),
    ]
    
    print("\n[3] Validação:")
    all_ok = True
    for name, ok in checks:
        print(f"  {'✓' if ok else '✗'} {name}")
        if not ok:
            all_ok = False
    
    return all_ok

def test_cli_model_flag():
    print("\n" + "=" * 70)
    print("TESTE: --model no CLI")
    print("=" * 70)
    
    r = subprocess.run(
        [sys.executable, "-m", "engine.cli", "think",
         "conte até 3", "--tokens", "10", "--model", "smolm-135m"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    
    combined = r.stdout + "\n" + r.stderr
    print(combined[:600])
    
    checks = [
        ("rc=0", r.returncode == 0),
        ("Mensagem de modelo", "Usando modelo" in combined or "smolm" in combined.lower()),
        ("Output gerado", len(r.stdout.strip()) > 0),
    ]
    
    print("\nValidação:")
    all_ok = True
    for name, ok in checks:
        print(f"  {'✓' if ok else '✗'} {name}")
        if not ok:
            all_ok = False
    
    return all_ok

if __name__ == "__main__":
    print("MILESTONE 6 — Model Hot-Reload\n")
    ok1 = test_reload()
    ok2 = test_cli_model_flag()
    
    print("\n" + "=" * 70)
    if ok1 and ok2:
        print("✅ MILESTONE 6 CONCLUÍDO")
        sys.exit(0)
    print("❌ Falhas detectadas")
    sys.exit(1)
```

---

## 🚀 Execução

```cmd
:: 1. Aplicar patches (manual ou editor)
:: 2. Recompilar DLL
doxoade metal build

:: 3. Verificar sintaxe Python
python -m py_compile engine\core\llm_bridge_native.py
python -m py_compile engine\cli.py

:: 4. Teste manual rápido
orn think "conte até 3" --tokens 10 --model smolm-135m

:: 5. Teste automatizado
python test_m6_reload.py
```

---

## ⚠️ Riscos e Mitigações

| Risco | Probabilidade | Impacto | Mitigação |
|-------|---------------|---------|-----------|
| **A**: Vazamento de memória | 🟡 Média | 🔴 Alto | `orn_free()` já libera tudo |
| **B**: Perda de KV cache | 🟢 Certo | 🟡 Médio | Aceitável (hot-reload é para novo contexto) |
| **C**: Modelo inexistente | 🟢 Baixa | 🟡 Médio | Validação de path antes de chamar C |
| **D**: ABI mismatch | 🟢 Baixa | 🔴 Alto | Mesmo llama.cpp, só muda o arquivo GGUF |

---

## 🎯 Critérios de Sucesso

- ✅ `/model <alias>` troca modelo sem crashar
- ✅ Próxima inferência usa o novo modelo
- ✅ Métricas de TTFT/throughput se ajustam ao novo modelo
- ✅ Zero regressões em comandos existentes
- ✅ `/help` lista `/model`

---

**Tempo estimado**: ~20 minutos  
**Próximo passo**: Aplicar patches e validar com `test_m6_reload.py`

---

*Documento gerado para Milestone 6 — Model Hot-Reload*
