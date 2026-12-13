# -*- coding: utf-8 -*-
"""Mata o loop de terminais no boot (sessão zumbi) + garante direct/shim/bridge."""
import json, shutil, subprocess, sys, time
from pathlib import Path

ORN  = Path(r"C:\Users\Victor Alexandre\Documents\ORN_proj")
DOX  = Path(r"C:\Users\Victor Alexandre\Documents\doxoade_proj")
TPL  = DOX / "doxoade" / "doxoade" / "commands" / "lite_xl_systems" / "template" / "14_orn_ai_panel.lua"
H    = TPL.parent.parent / "tests" / "orn_panel" / "test_orn_panel_logic.lua"
LUA  = DOX / "doxoade" / "venv" / "Scripts" / "lua_runtime"
B    = ORN / "scripts" / "orn_panel_bridge.py"
CFG  = Path.home() / ".doxoade" / "orn_panel.json"
TEST = Path.home() / ".config" / "lite-xl" / ".doxoade" / "test_deploy"

# [1] kill do editor
subprocess.run(["taskkill", "/F", "/IM", "lite-xl.exe"], capture_output=True)
print("[1] lite-xl encerrado")

# [2] wipe da sessão do test_deploy (fonte dos terminais zumbis)
killed = []
for p in [TEST / ".doxoade" / "sovereign_session.lua",
          TEST / "session.lua", TEST / "session.json"]:
    if p.exists():
        p.unlink(); killed.append(p.name)
ws = TEST / "workspace"
if ws.exists():
    shutil.rmtree(ws, ignore_errors=True); killed.append("workspace/")
print(f"[2] sessão removida: {killed or 'nada encontrado'}")

# [3] bridge: --direct idempotente
b = B.read_text(encoding="utf-8")
if "--direct" not in b:
    a = 'ap.add_argument("--status", action="store_true")'
    assert b.count(a) == 1
    b = b.replace(a, a + '\n    ap.add_argument("--direct", action="store_true")', 1)
    a = "def _status_payload() -> dict:"
    assert b.count(a) == 1
    b = b.replace(a, '''def _direct_model_path() -> str:
    try:
        from engine.training.registry import ModelRegistry
        reg = ModelRegistry()
        entry = reg.get(reg.active_alias() or "qwen2.5-coder-q2k")
        if entry is not None and Path(entry.path).exists():
            return str(entry.path)
    except Exception:
        pass
    return "models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf"


''' + a, 1)
    a = "        res = server_client.query(prompt, **kw)"
    assert b.count(a) == 1
    b = b.replace(a, '''        if a.direct:
            from engine.core.llm_bridge_native import NativeLLMBridge
            br = NativeLLMBridge(_direct_model_path(), n_ctx=4096)
            text = br.generate(prompt, max_tokens=a.tokens)
            Path(a.resp).write_text(text or "ERROR: resposta vazia (direct)",
                                    encoding="utf-8")
            return 0
''' + a, 1)
    B.write_text(b, encoding="utf-8")
    print("[3] bridge: --direct inserido")
else:
    print("[3] bridge já tem --direct")

# [4] contrato: direct=true
cfg = json.loads(CFG.read_text(encoding="utf-8")) if CFG.exists() else {}
cfg.update({
    "direct":  True,
    "python":  (ORN / "venv" / "Scripts" / "python.exe").as_posix(),
    "bridge":  B.as_posix(),
    "workdir": ORN.as_posix(),
    "orn":     (ORN / "venv" / "Scripts" / "orn.exe").as_posix(),
})
CFG.parent.mkdir(parents=True, exist_ok=True)
CFG.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
print("[4] contrato: direct=true")

# [5] Lua: shim .cmd + direct (idempotente)
t = TPL.read_text(encoding="utf-8")
shutil.copy2(TPL, TPL.with_suffix(f".lua.bak_{time.strftime('%Y%m%d_%H%M%S')}"))
if "orn_spawn_" not in t:
    old = '''  local function _spawn(cmd_line)
    if rawget(_G, "_ORN_TEST_MODE") then return false end
    if system and system.exec then
      return pcall(system.exec, 'start "" /b cmd /c "' .. cmd_line .. '"')
    end
    return false
  end'''
    new = '''  local function _spawn(cmd_line)
    if rawget(_G, "_ORN_TEST_MODE") then return false end
    local dir = _ipc_dir()
    local sep = PATHSEP or "/"
    local tag = tostring(os.time()) .. "_" .. tostring(math.floor((os.clock() % 1) * 10000))
    local shim = dir .. sep .. "orn_spawn_" .. tag .. ".cmd"
    local f = io.open(shim, "w")
    if not f then return false end
    f:write("@echo off\\r\\n" .. cmd_line .. "\\r\\ndel \\"%~f0\\" >nul 2>&1\\r\\n")
    f:close()
    if system and system.exec then
      return pcall(system.exec, 'start "" /b cmd /c "' .. shim .. '"')
    end
    return false
  end'''
    assert t.count(old) == 1, f"âncora _spawn: {t.count(old)}"
    t = t.replace(old, new, 1)
a1 = 'OrnTransport._cfg = { python = python, bridge = bridge, workdir = workdir, orn = orn }'
if "direct = raw:find" not in t and t.count(a1) == 1:
    t = t.replace(a1, 'local direct  = raw:find(\'"direct"%s*:%s*true\') ~= nil\n    '
        'OrnTransport._cfg = { python = python, bridge = bridge, workdir = workdir, orn = orn, direct = direct }', 1)
a2 = "function OrnTransport.check_status(force)\n    local now = os.clock()"
if "_c.direct" not in t and t.count(a2) == 1:
    t = t.replace(a2, a2 + '\n    local _c = _cfg()\n    if _c and _c.direct then self.status = "online"; return self.status end', 1)
a3 = "cfg.python, cfg.bridge, req, resp, tonumber(max_tokens) or 256)"
if "--direct" not in t and t.count(a3) == 1:
    t = t.replace(a3, a3 + ' .. (cfg.direct and " --direct" or "")', 1)
TPL.write_text(t, encoding="utf-8")
print("[5] Lua: shim/direct garantidos")

# [6] validação
r1 = subprocess.run([str(LUA / "luac54.exe"), "-p", str(TPL)], capture_output=True, text=True)
print(f"[6] sintaxe: {'OK' if r1.returncode == 0 else r1.stderr}")
r2 = subprocess.run([str(LUA / "lua54.exe"), str(H), str(TPL)], capture_output=True, text=True)
tail = [l for l in r2.stdout.splitlines() if "checks" in l or "✅" in l or "❌" in l]
print("[6] harness:", " | ".join(tail[-2:]) if tail else r2.stdout[-300:])
r3 = subprocess.run([sys.executable, "-m", "py_compile", str(B)])
print(f"[6] bridge py_compile: {'OK' if r3.returncode == 0 else 'FAIL'}")
ok = r1.returncode == 0 and r2.returncode == 0 and r3.returncode == 0
print("✅ PRONTO — rode: doxoade doxly deploy test" if ok else "❌ falhas")
sys.exit(0 if ok else 1)