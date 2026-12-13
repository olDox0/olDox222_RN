# -*- coding: utf-8 -*-
"""ORN: --direct (NativeLLMBridge in-process) + spawn via shim .cmd (sem aspas aninhadas)."""
import json, shutil, subprocess, sys, time
from pathlib import Path

ORN = Path(r"C:\Users\Victor Alexandre\Documents\ORN_proj")
DOX = Path(r"C:\Users\Victor Alexandre\Documents\doxoade_proj")
TPL = DOX / "doxoade" / "doxoade" / "commands" / "lite_xl_systems" / "template" / "14_orn_ai_panel.lua"
H   = TPL.parent.parent / "tests" / "orn_panel" / "test_orn_panel_logic.lua"
LUA = DOX / "doxoade" / "venv" / "Scripts" / "lua_runtime"
B   = ORN / "scripts" / "orn_panel_bridge.py"
CFG = Path.home() / ".doxoade" / "orn_panel.json"

# ── [1] bridge v4: --direct ───────────────────────────────────────────────
CONTENT = '''#!/usr/bin/env python3
"""Ponte Lua -> ORN. v4: --direct (NativeLLMBridge in-process) | server (8371)."""
import argparse, inspect, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _status_payload() -> dict:
    try:
        from engine.tools.server_client import is_server_online
        return {"online": bool(is_server_online())}
    except Exception as e:
        return {"online": False, "reason": f"{type(e).__name__}: {e}"[:200]}


def _direct_model_path() -> str:
    try:
        from engine.training.registry import ModelRegistry
        reg = ModelRegistry()
        entry = reg.get(reg.active_alias() or "qwen2.5-coder-q2k")
        if entry is not None and Path(entry.path).exists():
            return str(entry.path)
    except Exception:
        pass
    return "models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--req"); ap.add_argument("--resp")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--direct", action="store_true")
    ap.add_argument("--tokens", type=int, default=256)
    a = ap.parse_args()

    if a.status:
        Path(a.resp).write_text(json.dumps(_status_payload()), encoding="utf-8")
        return 0

    try:
        prompt = Path(a.req).read_text(encoding="utf-8", errors="replace")
        if a.direct:
            from engine.core.llm_bridge_native import NativeLLMBridge
            br = NativeLLMBridge(_direct_model_path(), n_ctx=4096)
            text = br.generate(prompt, max_tokens=a.tokens)
            if not text:
                text = "ERROR: resposta vazia (direct)"
            Path(a.resp).write_text(text, encoding="utf-8")
            return 0
        from engine.tools import server_client
        kw = {}
        sig = inspect.signature(server_client.query)
        if "max_tokens" in sig.parameters:
            kw["max_tokens"] = a.tokens
        elif "tokens" in sig.parameters:
            kw["tokens"] = a.tokens
        res = server_client.query(prompt, **kw)
        if res is None:
            text = "ERROR: query=None (servidor offline ou timeout)"
        elif isinstance(res, dict):
            err = res.get("error")
            if err:
                tb = res.get("traceback") or ""
                last_tb = str(tb).strip().splitlines()[-1][:200] if tb else ""
                text = "ERROR: servidor: " + str(err)[:200]
                if last_tb:
                    text += " | tb: " + last_tb
            else:
                text = res.get("output")
                if text is None:
                    text = res.get("text")
                if text is None:
                    text = ("ERROR: chaves inesperadas: "
                            + ",".join(sorted(res.keys()))[:200])
        else:
            text = str(res)
        if not text:
            text = "ERROR: resposta vazia do servidor"
        Path(a.resp).write_text(text, encoding="utf-8")
    except Exception as e:
        Path(a.resp).write_text("ERROR: " + str(e)[:300], encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''
B.write_text(CONTENT, encoding="utf-8")
print(f"[1] bridge v4: {B.stat().st_size} bytes")

# ── [2] contrato: direct=true ─────────────────────────────────────────────
cfg = json.loads(CFG.read_text(encoding="utf-8"))
cfg["direct"] = True
CFG.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
print("[2] contrato: direct=true")

# ── [3] Lua: shim .cmd + direct ───────────────────────────────────────────
t = TPL.read_text(encoding="utf-8")
bak = TPL.with_suffix(f".lua.bak_{time.strftime('%Y%m%d_%H%M%S')}")
shutil.copy2(TPL, bak)

# 3a. _spawn via shim (mata aspas aninhadas / janelas visíveis)
old_spawn = '''  local function _spawn(cmd_line)
    if rawget(_G, "_ORN_TEST_MODE") then return false end
    if system and system.exec then
      return pcall(system.exec, 'start "" /b cmd /c "' .. cmd_line .. '"')
    end
    return false
  end'''
new_spawn = '''  local function _spawn(cmd_line)
    if rawget(_G, "_ORN_TEST_MODE") then return false end
    -- Shim .cmd: zero aspas aninhadas (elimina janelas visíveis com erro de path)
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
if "orn_spawn_" not in t:
    assert t.count(old_spawn) == 1, f"âncora _spawn: {t.count(old_spawn)}"
    t = t.replace(old_spawn, new_spawn, 1)
    print("[3a] _spawn → shim .cmd")

# 3b. cfg lê direct
a1 = 'OrnTransport._cfg = { python = python, bridge = bridge, workdir = workdir, orn = orn }'
if "direct = raw:find" not in t:
    assert t.count(a1) == 1, f"âncora cfg: {t.count(a1)}"
    t = t.replace(a1,
        'local direct  = raw:find(\'"direct"%s*:%s*true\') ~= nil\n    '
        'OrnTransport._cfg = { python = python, bridge = bridge, workdir = workdir, orn = orn, direct = direct }', 1)
    print("[3b] cfg.direct")

# 3c. check_status: direct ⇒ online sem spawn
a2 = "function OrnTransport.check_status(force)\n    local now = os.clock()"
if "_c.direct" not in t:
    assert t.count(a2) == 1, f"âncora check_status: {t.count(a2)}"
    t = t.replace(a2, a2 + '\n    local _c = _cfg()\n    if _c and _c.direct then self.status = "online"; return self.status end', 1)
    print("[3c] check_status direct")

# 3d. request passa --direct
a3 = "cfg.python, cfg.bridge, req, resp, tonumber(max_tokens) or 256)"
if "--direct" not in t:
    assert t.count(a3) == 1, f"âncora cmd: {t.count(a3)}"
    t = t.replace(a3, a3 + ' .. (cfg.direct and " --direct" or "")', 1)
    print("[3d] request --direct")

TPL.write_text(t, encoding="utf-8")

# ── [4] validação ─────────────────────────────────────────────────────────
r1 = subprocess.run([str(LUA / "luac54.exe"), "-p", str(TPL)], capture_output=True, text=True)
print(f"[4] sintaxe template: {'OK' if r1.returncode == 0 else r1.stderr}")
r2 = subprocess.run([str(LUA / "lua54.exe"), str(H), str(TPL)], capture_output=True, text=True)
tail = [l for l in r2.stdout.splitlines() if "checks" in l or "✅" in l or "❌" in l]
print("[4] harness:", " | ".join(tail[-2:]) if tail else r2.stdout[-400:])
r3 = subprocess.run([sys.executable, "-m", "py_compile", str(B)])
print(f"[4] py_compile bridge: {'OK' if r3.returncode == 0 else 'FAIL'}")
ok = r1.returncode == 0 and r2.returncode == 0 and r3.returncode == 0
print("✅ PRONTO" if ok else "❌ falhas")
sys.exit(0 if ok else 1)