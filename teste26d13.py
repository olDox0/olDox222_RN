# -*- coding: utf-8 -*-
"""UX Guard V3 (line-based): 19b nunca auto-spawna terminal externo."""
import shutil, subprocess, sys, time
from pathlib import Path

PTY = Path(r"C:\Users\Victor Alexandre\Documents\doxoade_proj\doxoade\doxoade\commands\lite_xl_systems\template\19b_terminal_console.lua")
LUAC = Path(r"C:\Users\Victor Alexandre\Documents\doxoade_proj\doxoade\venv\Scripts\lua_runtime\luac54.exe")

lines = PTY.read_text(encoding="utf-8").splitlines(keepends=True)
if any("_external_fallback_spawned" in l for l in lines):
    print("[i] guard já presente"); sys.exit(0)

i0 = next((i for i, l in enumerate(lines)
           if "if self._handshake_done and not self._client.connected then" in l), None)
if i0 is None:
    print("❌ linha inicial não encontrada"); sys.exit(1)
i1 = next((i for i in range(i0, min(i0 + 25, len(lines)))
           if "self._handshake_done = true" in lines[i]), None)
if i1 is None:
    print("❌ linha final não encontrada"); sys.exit(1)
assert all(lines[i1 + k].strip() == "end" for k in (1, 2, 3)), "estrutura de ends inesperada"

ind = lines[i0][: len(lines[i0]) - len(lines[i0].lstrip())]
eol = "\r\n" if lines[i0].endswith("\r\n") else "\n"
NEW = [
    f'{ind}if self._handshake_done and not self._client.is_connected then{eol}',
    f'{ind}    local status_file = (self._client.ipc_dir or "") .. PATHSEP .. "pty_status.json"{eol}',
    f'{ind}    local f = io.open(status_file, "r"){eol}',
    f'{ind}    if f then{eol}',
    f'{ind}        local content = f:read("*a"){eol}',
    f'{ind}        f:close(){eol}',
    f'{ind}        if content:find(\'"fallback_suggested"%s*:%s*"terminal_external"\') and not self._external_fallback_spawned then{eol}',
    f'{ind}            self._external_fallback_spawned = true  -- UX Guard V3: 1x, sem auto-spawn{eol}',
    f'{ind}            if core.log then{eol}',
    f'{ind}                core.log("🖥️  [PTY] Fallback sugerido — use [> Externo] no shelf (sem auto-spawn)."){eol}',
    f'{ind}            end{eol}',
    f'{ind}            self._fallback_mode = true{eol}',
    f'{ind}            self._fallback_reason = "ConPTY indisponível — terminal externo somente sob demanda."{eol}',
    f'{ind}            core.redraw = true{eol}',
    f'{ind}        end{eol}',
    f'{ind}    end{eol}',
    f'{ind}end{eol}',
]
shutil.copy2(PTY, PTY.with_suffix(f".lua.bak_{time.strftime('%H%M%S')}"))
lines[i0 : i1 + 4] = NEW
PTY.write_text("".join(lines), encoding="utf-8")
r = subprocess.run([str(LUAC), "-p", str(PTY)], capture_output=True, text=True)
print(f"✅ guard aplicado | sintaxe: {'OK' if r.returncode == 0 else r.stderr}")
sys.exit(r.returncode)