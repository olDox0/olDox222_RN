# -*- coding: utf-8 -*-
"""UX Guard V2: mata o loop de fallback do PTY (âncoras CRLF-safe)."""
import re, shutil, subprocess, sys, time
from pathlib import Path

TPL = Path(r"C:\Users\Victor Alexandre\Documents\doxoade_proj\doxoade\doxoade\commands\lite_xl_systems\template\19b_terminal_console.lua")
LUA = Path(r"C:\Users\Victor Alexandre\Documents\doxoade_proj\doxoade\venv\Scripts\lua_runtime")

src = TPL.read_text(encoding="utf-8")
if "_external_fallback_spawned" in src:
    print("[i] guard já presente — nada a fazer")
    sys.exit(0)

bak = TPL.with_suffix(f".lua.bak_{time.strftime('%Y%m%d_%H%M%S')}")
shutil.copy2(TPL, bak)

# ── [1] tick(): guarda one-shot + campo certo (is_connected) ──────────────
pat = re.compile(
    r"if self\._handshake_done and not self\._client\.connected then\r?\n"
    r".*?"
    r"pcall\(system\.exec, cmd\)\r?\n"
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
    "          self._external_fallback_spawned = true  -- UX Guard V2: 1x por sessão\r\n"
    "          if core.log then\r\n"
    "            core.log(\"🖥️  [PTY] Fallback detectado — SEM auto-spawn (UX Guard V2). Use [> Externo] no shelf.\")\r\n"
    "          end\r\n"
    "          self._fallback_mode = true\r\n"
    "          self._fallback_reason = \"ConPTY indisponível — janela externa somente sob demanda.\"\r\n"
    "          core.redraw = true\r\n"
    "        end\r\n"
    "      end\r\n"
    "    end\r\n"
)
src, k = pat.subn(NEW, src, count=1)
if k != 1:
    print(f"❌ âncora tick: {k} — abortando sem escrever")
    sys.exit(1)
print("[1] tick(): loop extirpado (guard one-shot + is_connected)")

# ── [2] launch_external_terminal: /D (space-safe) ─────────────────────────
subs = [
    (r"local standard_cmd = string\.format\('start \"Doxoade Terminal\" cmd\.exe /k \"cd /d %s%s\"', proj, act_cmd\)",
     "local standard_cmd = string.format('start \"Doxoade Terminal\" /D \"%s\" cmd.exe%s', proj, act_cmd == \"\" and \" /k\" or (\" /k \" .. act_cmd:gsub(\"^ && \", \"\")))"),
    (r"local wt_cmd = string\.format\('wt\.exe -d \"%s\" cmd\.exe /k \"cd /d %s%s\"', proj, proj, act_cmd\)",
     "local wt_cmd = string.format('wt.exe -d \"%s\" cmd.exe%s', proj, act_cmd == \"\" and \"\" or (\" /k \" .. act_cmd:gsub(\"^ && \", \"\")))"),
    (r"local ps_inner = string\.format\(\"cd /d '%s'%s\", proj, act_cmd\)",
     "local ps_inner = act_cmd == \"\" and \"/k\" or (\"/k \" .. act_cmd:gsub(\"^ && \", \"\"))"),
    (r"local cmd = string\.format\('powershell\.exe -NoProfile -Command \"Start-Process cmd\.exe -ArgumentList \\'/k %s\\' -Verb RunAs\"', ps_inner\)",
     "local cmd = string.format('powershell.exe -NoProfile -Command \"Start-Process cmd.exe -ArgumentList \\'%s\\' -Verb RunAs -WorkingDirectory \\'%s\\'\"', ps_inner, proj)"),
]
for i, (p, r_) in enumerate(subs, 2):
    src, k = re.subn(p, r_, src, count=1)
    print(f"[{i}] {'OK' if k == 1 else '⚠ não encontrado (pulando)'}: quoting externo #{i-1}")

TPL.write_text(src, encoding="utf-8")

r1 = subprocess.run([str(LUA / "luac54.exe"), "-p", str(TPL)], capture_output=True, text=True)
print(f"[V] sintaxe: {'OK' if r1.returncode == 0 else r1.stderr}")
sys.exit(r1.returncode)