# -*- coding: utf-8 -*-
"""V3: (1) extirpa self. residual do painel ORN; (2) UX Guard no 19b (CRLF-safe)."""
import re, shutil, subprocess, sys, time
from pathlib import Path

DOX = Path(r"C:\Users\Victor Alexandre\Documents\doxoade_proj")
TPL_DIR = DOX / "doxoade" / "doxoade" / "commands" / "lite_xl_systems" / "template"
ORN = TPL_DIR / "14_orn_ai_panel.lua"
PTY = TPL_DIR / "19b_terminal_console.lua"
H   = TPL_DIR.parent / "tests" / "orn_panel" / "test_orn_panel_logic.lua"
LUA = DOX / "doxoade" / "venv" / "Scripts" / "lua_runtime"

# ── [1] ORN: self. -> OrnTransport. (mesma cirurgia já validada antes) ────
src = ORN.read_text(encoding="utf-8")
n = len(re.findall(r"\bself\.", src))
if n:
    shutil.copy2(ORN, ORN.with_suffix(f".lua.bak_{time.strftime('%H%M%S')}"))
    src = re.sub(r"\bself\.", "OrnTransport.", src)
    ORN.write_text(src, encoding="utf-8")
    print(f"[1] ORN: {n} ocorrências de 'self.' → 'OrnTransport.'")
else:
    print("[1] ORN: já limpo")

# ── [2] 19b: UX Guard no tick (regex CRLF-safe, guarda one-shot) ──────────
p = PTY.read_text(encoding="utf-8")
if "_external_fallback_spawned" not in p:
    pat = re.compile(
        r"if self\._handshake_done and not self\._client\.connected then.*?"
        r"pcall\(system\.exec, cmd\)[ \t]*\r?\n"
        r"[ \t]*self\._handshake_done = true[ \t]*\r?\n",
        re.DOTALL)
    NEW = (
        "if self._handshake_done and not self._client.is_connected then\r\n"
        "      local status_file = (self._client.ipc_dir or \"\") .. PATHSEP .. \"pty_status.json\"\r\n"
        "      local f = io.open(status_file, \"r\")\r\n"
        "      if f then\r\n"
        "        local content = f:read(\"*a\")\r\n"
        "        f:close()\r\n"
        "        if content:find('\"fallback_suggested\"%s*:%s*\"terminal_external\"')\r\n"
        "           and not self._external_fallback_spawned then\r\n"
        "          self._external_fallback_spawned = true  -- UX Guard V3: 1x, sem auto-spawn\r\n"
        "          if core.log then\r\n"
        "            core.log(\"🖥️  [PTY] Fallback sugerido — use [> Externo] no shelf (sem auto-spawn).\")\r\n"
        "          end\r\n"
        "          self._fallback_mode = true\r\n"
        "          self._fallback_reason = \"ConPTY indisponível — terminal externo somente sob demanda.\"\r\n"
        "          core.redraw = true\r\n"
        "        end\r\n"
        "      end\r\n"
        "    end\r\n"
    )
    p, k = pat.subn(NEW, p, count=1)
    if k != 1:
        print(f"[2] ❌ âncora tick: {k} — mostre-me as linhas ao redor de 'fallback_suggested' no 19b")
        sys.exit(1)
    shutil.copy2(PTY, PTY.with_suffix(f".lua.bak_{time.strftime('%H%M%S')}"))
    PTY.write_text(p, encoding="utf-8")
    print("[2] 19b: loop de auto-spawn extirpado (guard one-shot + is_connected)")
else:
    print("[2] 19b: guard já presente")

# ── [3] validação ─────────────────────────────────────────────────────────
ok = True
for f in (ORN, PTY):
    r = subprocess.run([str(LUA / "luac54.exe"), "-p", str(f)], capture_output=True, text=True)
    print(f"[3] sintaxe {f.name}: {'OK' if r.returncode == 0 else r.stderr}")
    ok = ok and r.returncode == 0
r2 = subprocess.run([str(LUA / "lua54.exe"), str(H), str(ORN)], capture_output=True, text=True)
tail = [l for l in r2.stdout.splitlines() if "checks" in l or "✅" in l or "❌" in l]
print("[3] harness ORN:", " | ".join(tail[-2:]) if tail else r2.stdout[-300:])
ok = ok and r2.returncode == 0
print("✅ PRONTO — deploy test + Alt+I" if ok else "❌ falhas")
sys.exit(0 if ok else 1)