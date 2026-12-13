# -*- coding: utf-8 -*-
"""UX Guard V2: PTY fallback NUNCA auto-spawna janelas; quoting /D space-safe."""
import re, shutil, subprocess, sys, time
from pathlib import Path

TPL = Path(r"C:\Users\Victor Alexandre\Documents\doxoade_proj\doxoade\doxoade\commands\lite_xl_systems\template\19b_terminal_console.lua")
LUA = Path(r"C:\Users\Victor Alexandre\Documents\doxoade_proj\doxoade\venv\Scripts\lua_runtime")

src = TPL.read_text(encoding="utf-8")
bak = TPL.with_suffix(f".lua.bak_{time.strftime('%Y%m%d_%H%M%S')}")
shutil.copy2(TPL, bak)
n = 0

# ── [1] tick(): mata o loop (guarda real + campo certo + zero spawn) ──────
pat = re.compile(
    r"if self\._handshake_done and not self\._client\.connected then.*?"
    r"pcall\(system\.exec, cmd\)\s*\n\s*self\._handshake_done = true[ \t]*\n",
    re.DOTALL)
NEW_TICK = '''if self._handshake_done and not self._client.is_connected then
            local status_file = (self._client.ipc_dir or "") .. PATHSEP .. "pty_status.json"
            local f = io.open(status_file, "r")
            if f then
                local content = f:read("*a")
                f:close()
                if content:find('"fallback_suggested"%s*:%s*"terminal_external"') and not self._fallback_mode then
                    self._fallback_mode = true
                    self._fallback_reason = "ConPTY/pywinpty indisponivel (UX Guard V2: sem auto-spawn)."
                    if core.log then
                        core.log("🖥️  [PTY] Fallback detectado — terminal externo SOMENTE sob demanda (botões do shelf).")
                    end
                    core.redraw = true
                end
            end
'''
src, k = pat.subn(NEW_TICK, src, count=1)
assert k == 1, f"âncora tick: {k}"
n += k

# ── [2] launch_external_terminal: /D (cwd space-safe, sem cd aninhado) ────
old = re.escape("local standard_cmd = string.format('start \"Doxoade Terminal\" cmd.exe /k \"cd /d %s%s\"', proj, act_cmd)")
new = ("local k_arg = has_venv and string.format(' /k \"\"%s\"\"', venv_act) or ' /k'\n"
       "        local standard_cmd = string.format('start \"Doxoade Terminal\" /D \"%s\" cmd.exe%s', proj, k_arg)")
src, k = re.subn(old, new, src, count=1)
assert k == 1, f"âncora standard_cmd: {k}"
n += k

old = re.escape("local wt_cmd = string.format('wt.exe -d \"%s\" cmd.exe /k \"cd /d %s%s\"', proj, proj, act_cmd)")
new = ("local wt_cmd = has_venv and string.format('wt.exe -d \"%s\" cmd.exe /k \"\"%s\"\"', proj, venv_act)\n"
       "                         or string.format('wt.exe -d \"%s\"', proj)")
src, k = re.subn(old, new, src, count=1)
assert k == 1, f"âncora wt_cmd: {k}"
n += k

old = r"local ps_inner = string\.format\(\"cd /d '%s'%s\", proj, act_cmd\)"
new = "local ps_inner = has_venv and string.format('/k \"\"%s\"\"', venv_act) or '/k'"
src, k = re.subn(old, new, src, count=1)
assert k == 1, f"âncora ps_inner: {k}"
n += k

old = r"local cmd = string\.format\('powershell\.exe -NoProfile -Command \"Start-Process cmd\.exe -ArgumentList \\'/k %s\\' -Verb RunAs\"', ps_inner\)"
new = ("local cmd = string.format('powershell.exe -NoProfile -Command \"Start-Process cmd.exe "
       "-ArgumentList \\'%s\\' -Verb RunAs -WorkingDirectory \\'%s\\'\"', ps_inner, proj)")
src, k = re.subn(old, new, src, count=1)
assert k == 1, f"âncora admin cmd: {k}"
n += k

TPL.write_text(src, encoding="utf-8")
print(f"[OK] {n} sítios patcheados | backup: {bak.name}")

r1 = subprocess.run([str(LUA / "luac54.exe"), "-p", str(TPL)], capture_output=True, text=True)
print(f"sintaxe: {'OK' if r1.returncode == 0 else r1.stderr}")
sys.exit(r1.returncode)