#!/usr/bin/env python3
"""
Adiciona handler /think nativo no REPL que usa NativeLLMBridge
e faz hot-reload real via bridge.reload_model()
"""
import re
from pathlib import Path

CLI = Path("engine/cli.py")
src = CLI.read_text(encoding="utf-8")

# Verificar se já existe handler nativo
if "_native_bridge" in src and "reload_model" in src:
    print("[i] Handler nativo já presente — nada a fazer")
    raise SystemExit(0)

# Localizar o início do loop do REPL (session_cmd)
# Procurar por "while True:" dentro de session_cmd
m = re.search(r'def session_cmd\([^)]+\)[^:]*:.*?while True:', src, re.DOTALL)
if not m:
    print("❌ Não encontrei 'while True:' em session_cmd")
    raise SystemExit(1)

loop_start = m.end()
print(f"✓ Loop do REPL encontrado na posição {loop_start}")

# Handler /think nativo
NATIVE_HANDLER = '''
        # ── /think <prompt> [--stream] (nativo via orn.dll) ──────────
        if cmd.startswith("/think "):
            rest = cmd[6:].strip()
            use_stream = "--stream" in rest
            prompt = rest.replace("--stream", "").strip()
            
            if not prompt:
                Display.warn("Use: /think <prompt> [--stream]")
                continue
            
            from engine.core.llm_bridge_native import NativeLLMBridge
            from engine.training.registry import ModelRegistry
            import time
            
            # Resolver modelo ativo
            reg = ModelRegistry()
            active_alias = reg.active_alias() or "qwen2.5-coder-q2k"
            entry = reg.get(active_alias)
            
            if entry is None or not entry.path.exists():
                Display.error(f"Modelo não encontrado: {entry.path if entry else active_alias}")
                continue
            
            model_path = str(entry.path)
            
            # Criar ou reutilizar bridge
            if not hasattr(session_cmd, '_native_bridge') or session_cmd._native_bridge is None:
                try:
                    session_cmd._native_bridge = NativeLLMBridge(model_path)
                    session_cmd._current_model = model_path
                except Exception as e:
                    Display.error(f"Falha ao carregar bridge: {e}")
                    continue
            
            bridge = session_cmd._native_bridge
            
            # Hot-reload se o modelo mudou
            if bridge.model_path != model_path:
                Display.info(f"Hot-reload: {entry.alias}")
                try:
                    rc = bridge.reload_model(model_path)
                    if rc != 0:
                        Display.error(f"Hot-reload falhou: rc={rc}")
                        continue
                    session_cmd._current_model = model_path
                except Exception as e:
                    Display.error(f"Hot-reload exceção: {e}")
                    continue
            
            # Executar inferência
            if use_stream:
                Display.info(f"[STREAM] {prompt}")
                Display.separator()
                t_start = time.perf_counter()
                state = {"first_t": None, "tokens": 0, "chars": 0}
                
                def on_piece(piece):
                    if state["first_t"] is None:
                        state["first_t"] = time.perf_counter()
                        print(f"\\n[TTFT: {state['first_t'] - t_start:.3f}s] ", end="", flush=True)
                    print(piece, end="", flush=True)
                    state["tokens"] += 1
                    state["chars"] += len(piece)
                    return 0
                
                try:
                    bridge.generate_stream(prompt, max_tokens=128, callback=on_piece)
                except KeyboardInterrupt:
                    print()
                    Display.warn("Interrompido.")
                print()
                Display.separator()
                total = time.perf_counter() - t_start
                if state["tokens"] > 0:
                    ttft = (state["first_t"] or t_start) - t_start
                    tps = state["tokens"] / total if total > 0 else 0
                    Display.info(f"{state['tokens']} tokens | TTFT {ttft:.3f}s | {total:.3f}s | {tps:.1f} tok/s")
            else:
                Display.info(f"[SYNC] {prompt}")
                Display.separator()
                try:
                    result = bridge.generate(prompt, max_tokens=128)
                    Display.code_block(result)
                except Exception as e:
                    Display.error(f"Falha: {e}")
            
            continue
'''

# Inserir o handler no início do loop
src = src[:loop_start] + NATIVE_HANDLER + src[loop_start:]

# Backup
import shutil
import time
bak = Path("engine") / f"_nativehandler_{time.strftime('%Y%m%d_%H%M%S')}"
bak.mkdir(exist_ok=True)
shutil.copy2(CLI, bak / CLI.name)
print(f"✓ Backup: {bak}")

# Salvar
CLI.write_text(src, encoding="utf-8")
print(f"✓ Handler nativo adicionado")

# Verificar sintaxe
import subprocess
r = subprocess.run(["python", "-m", "py_compile", "engine/cli.py"])
if r.returncode != 0:
    print("❌ Erro de sintaxe — restore do backup")
    shutil.copy2(bak / CLI.name, CLI)
    raise SystemExit(1)

print("✓ Sintaxe OK")
print("\nPróximo passo: testar no REPL")
print("  orn session")
print("  > /model smolm-135m")
print("  > /think conte até 3")
print("  > /model qwen2.5-coder")
print("  > /think conte até 3 --stream")