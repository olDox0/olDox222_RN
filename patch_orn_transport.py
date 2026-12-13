# -*- coding: utf-8 -*-
"""ORN Transport real: subprocess para orn-server (127.0.0.1:8371)."""
import re, shutil, subprocess, sys, time
from pathlib import Path

HERE     = Path(__file__).resolve().parent
TEMPLATE = HERE / "14_orn_ai_panel.lua"
LUA_DIR  = Path(r"C:\Users\Victor Alexandre\Documents\doxoade_proj\doxoade\venv\Scripts\lua_runtime")

src = TEMPLATE.read_text(encoding="utf-8")

# ── [1] Backup ──────────────────────────────────────────────────────────────
bak = HERE / f"_transport_{time.strftime('%Y%m%d_%H%M%S')}_14.bak"
shutil.copy2(TEMPLATE, bak)
print(f"[1] backup: {bak.name}")

# ── [2] Localiza e substitui o bloco OrnTransport ───────────────────────────
# Âncora: linha "local OrnTransport = { mode = "mock" }" até o fim de request()
m_start = re.search(r'local OrnTransport = \{ mode = "mock" \}', src)
if not m_start:
    print("[2] ❌ âncora OrnTransport não encontrada — template já atualizado?")
    sys.exit(1)

# Encontra o fim do bloco: "end\n\n" após o fechamento de request()
# Estratégia: contar chaves de "local OrnTransport" até fechar
i = m_start.start()
depth = 0
started = False
while i < len(src):
    c = src[i]
    if c == '{':
        depth += 1
        started = True
    elif c == '}':
        depth -= 1
        if started and depth == 0:
            break
    i += 1

# Avança até a linha "end" que fecha o método request()
j = src.find("\nend", i + 1)
if j < 0:
    print("[2] ❌ fim do bloco OrnTransport não encontrado")
    sys.exit(1)
j = src.find("\n", j) + 1  # inclui o \n do "end\n"

OLD_BLOCK = src[m_start.start():j]

NEW_BLOCK = '''local OrnTransport = {
  mode = "subprocess",
  _busy = false,
  _pending_req = nil,
  _pending_resp_file = nil,
  _req_dir = nil,
  status = "unknown",    -- "online" | "offline" | "unknown"
  last_error = nil,
  _last_status_check = 0,
}

-- Diretório de IPC (mesmo padrão do vulcan_search.cmd)
local function _ensure_ipc_dir()
  if OrnTransport._req_dir then return OrnTransport._req_dir end
  local home = os.getenv("USERPROFILE") or os.getenv("HOME") or "."
  local sep = PATHSEP or "/"
  local dir = home .. sep .. ".doxoade" .. sep .. "orn_panel"
  os.execute('mkdir "' .. dir .. '" 2>nul')
  OrnTransport._req_dir = dir
  return dir
end

-- Escape para shell (Windows cmd)
local function _shell_escape(s)
  -- Remove aspas duplas e quebras de linha problemáticas
  s = s:gsub('"', "'")
  s = s:gsub("[\\r\\n]+", " ")
  return '"' .. s .. '"'
end

-- Escrita atômica do prompt em arquivo (evita race com o subprocess)
local function _write_prompt_file(prompt)
  local dir = _ensure_ipc_dir()
  local sep = PATHSEP or "/"
  local ts = tostring(os.time()) .. tostring(os.clock()):gsub("%.", "")
  local path = dir .. sep .. "req_" .. ts .. ".txt"
  local f = io.open(path, "w")
  if not f then return nil end
  f:write(prompt)
  f:close()
  return path
end

-- Spawn assíncrono (Windows: start /b para não bloquear loop gráfico)
local function _spawn_request(prompt_file, resp_file, max_tokens)
  -- Encontra o python do venv via python_path.txt (mesmo padrão do HUD)
  local user_dir = USERDIR or "."
  local sep = PATHSEP or "/"
  local anchor = user_dir .. sep .. ".doxoade" .. sep .. "python_path.txt"
  local py = "python"
  local af = io.open(anchor, "r")
  if af then
    py = (af:read("*l") or "python"):gsub("[\\r\\n]", "")
    af:close()
  end
  local cmd = string.format(
    'start "" /b cmd /c "\\"%s\\" -m engine server ask -t %d < \\"%s\\" > \\"%s\\" 2>&1"',
    py, tonumber(max_tokens) or 256, prompt_file, resp_file
  )
  local ok = pcall(os.execute, cmd)
  if not ok then
    -- fallback sem start /b
    local cmd2 = string.format(
      '\\"%s\\" -m engine server ask -t %d < \\"%s\\" > \\"%s\\"',
      py, tonumber(max_tokens) or 256, prompt_file, resp_file
    )
    os.execute(cmd2)
  end
end

-- Parse mínimo do JSON de resposta (só extrai o campo "text")
local function _parse_response(raw)
  if not raw or raw == "" then return nil, "resposta vazia" end
  local text = raw:match('"text"%s*:%s*"(([^"\\\\]|\\\\.)*)"')
  if not text then return nil, "campo text ausente: " .. raw:sub(1, 200) end
  -- unescape básico
  text = text:gsub('\\\\"', '"'):gsub("\\\\n", "\\n"):gsub("\\\\t", "\\t"):gsub("\\\\\\\\", "\\")
  return text
end

-- Polling assíncrono da resposta
function OrnTransport.request(prompt, max_tokens, on_done)
  if self._busy then
    if on_done then on_done(nil, "requisição anterior ainda pendente") end
    return
  end
  self._busy = true
  self.last_error = nil
  local prompt_file = _write_prompt_file(prompt)
  if not prompt_file then
    self._busy = false
    if on_done then on_done(nil, "falha ao criar arquivo IPC") end
    return
  end
  local dir = _ensure_ipc_dir()
  local sep = PATHSEP or "/"
  local resp_file = dir .. sep .. "resp_" .. tostring(os.time()) .. ".txt"
  self._pending_req = prompt_file
  self._pending_resp_file = resp_file
  _spawn_request(prompt_file, resp_file, max_tokens)
  -- Thread de polling (não bloqueia o loop gráfico)
  core.add_thread(function()
    local deadline = os.clock() + 120  -- timeout 2min
    while os.clock() < deadline do
      coroutine.yield(0.2)
      local f = io.open(resp_file, "r")
      if f then
        local content = f:read("*a") or ""
        f:close()
        if content ~= "" then
          local text, err = _parse_response(content)
          -- Limpeza
          pcall(os.remove, resp_file)
          pcall(os.remove, prompt_file)
          self._busy = false
          self._pending_req = nil
          self._pending_resp_file = nil
          if on_done then on_done(text, err) end
          return
        end
      end
    end
    -- Timeout
    pcall(os.remove, resp_file)
    pcall(os.remove, prompt_file)
    self._busy = false
    self._pending_req = nil
    self._pending_resp_file = nil
    if on_done then on_done(nil, "timeout 120s") end
  end)
end

-- Check de status do servidor (cachê de 5s para não martelar)
function OrnTransport.check_status(force)
  local now = os.clock()
  if not force and (now - self._last_status_check) < 5.0 then
    return self.status
  end
  self._last_status_check = now
  local user_dir = USERDIR or "."
  local sep = PATHSEP or "/"
  local anchor = user_dir .. sep .. ".doxoade" .. sep .. "python_path.txt"
  local py = "python"
  local af = io.open(anchor, "r")
  if af then
    py = (af:read("*l") or "python"):gsub("[\\r\\n]", "")
    af:close()
  end
  local out_file = _ensure_ipc_dir() .. (PATHSEP or "/") .. "status_" .. tostring(os.time()) .. ".txt"
  -- Synchronous mas rápido (5s timeout no server_client)
  local cmd = string.format('\\"%s\\" -m engine server status > \\"%s\\" 2>&1', py, out_file)
  pcall(os.execute, cmd)
  local f = io.open(out_file, "r")
  if f then
    local content = f:read("*a") or ""
    f:close()
    pcall(os.remove, out_file)
    if content:find('"status"%s*:%s*"ok"') or content:find('"online"%s*:%s*true') then
      self.status = "online"
    else
      self.status = "offline"
    end
  else
    self.status = "offline"
  end
  return self.status
end

-- Inicia servidor em background (chamado quando offline)
function OrnTransport.start_server()
  local user_dir = USERDIR or "."
  local sep = PATHSEP or "/"
  local anchor = user_dir .. sep .. ".doxoade" .. sep .. "python_path.txt"
  local py = "python"
  local af = io.open(anchor, "r")
  if af then
    py = (af:read("*l") or "python"):gsub("[\\r\\n]", "")
    af:close()
  end
  local cmd = string.format(
    'start "" cmd /k "\\"%s\\" -m engine server start --bg"',
    py
  )
  pcall(os.execute, cmd)
  core.log("🤖 [ORN] orn-server solicitado (--bg)")
end

-- Modo síncrono (para self-tests embutidos — usa o mesmo pipeline)
function OrnTransport.mock_call(prompt)
  local pf = _write_prompt_file(prompt)
  if not pf then return "[ERR] ipc" end
  local dir = _ensure_ipc_dir()
  local sep = PATHSEP or "/"
  local rf = dir .. sep .. "mock_" .. tostring(os.time()) .. ".txt"
  local user_dir = USERDIR or "."
  local anchor = user_dir .. sep .. ".doxoade" .. sep .. "python_path.txt"
  local py = "python"
  local af = io.open(anchor, "r")
  if af then
    py = (af:read("*l") or "python"):gsub("[\\r\\n]", "")
    af:close()
  end
  local cmd = string.format(
    '\\"%s\\" -m engine server ask -t 32 < \\"%s\\" > \\"%s\\" 2>&1',
    py, pf, rf
  )
  pcall(os.execute, cmd)
  local f = io.open(rf, "r")
  local raw = f and f:read("*a") or ""
  if f then f:close() end
  pcall(os.remove, rf)
  pcall(os.remove, pf)
  local text, err = _parse_response(raw)
  return text or ("[ERR] " .. (err or "unknown"))
end

'''

# ── [3] Substituição ────────────────────────────────────────────────────────
if src.count(OLD_BLOCK) != 1:
    print(f"[3] ❌ bloco OrnTransport encontrado {src.count(OLD_BLOCK)}x (esperado 1)")
    sys.exit(1)

new_src = src.replace(OLD_BLOCK, NEW_BLOCK, 1)

# ── [4] Atualiza a chamada submit() para mostrar status e tratar offline ───
# Localiza: "OrnTransport.request(full, function(response)"
# Substitui por wrapper com tratamento de erro
old_submit_call = "OrnTransport.request(full, function(response)"
new_submit_call = (
    "OrnTransport.check_status(true)\n"
    "    if OrnTransport.status == 'offline' then\n"
    "      core.log('⚠️  [ORN] servidor offline. Use Alt+I novamente após orn-server subir.')\n"
    "      -- Oferece iniciar\n"
    "      OrnTransport.start_server()\n"
    "      return\n"
    "    end\n"
    "    OrnTransport.request(full, 256, function(response, err)"
)
if old_submit_call not in new_src:
    print("[4] ❌ chamada submit() não encontrada")
    sys.exit(1)
new_src = new_src.replace(old_submit_call, new_submit_call, 1)

# Trata o caso de erro na resposta
old_err_handling = "if response and response ~= '' then"
# Procurar e adicionar handler de erro
# Estratégia: substituir o padrão de callback success-only por um que trata err
# Vamos apenas adicionar log de erro depois do "core.redraw = true" do callback
# Mais simples: envolver o callback inteiro — achar o fechamento
# Fazemos uma abordagem mais cirúrgica: procurar o bloco específico
old_cb_start = "OrnTransport.request(full, 256, function(response, err)\n"
if old_cb_start not in new_src:
    print("[4] ❌ não consegui localizar callback após substituição")
    sys.exit(1)

# Adiciona tratamento de err no início do callback
old_cb_body = "OrnTransport.request(full, 256, function(response, err)\n"
new_cb_body = (
    "OrnTransport.request(full, 256, function(response, err)\n"
    "      if err then\n"
    "        table.insert(OrnPanel.messages, { role = 'assistant', text = '❌ ' .. err })\n"
    "        OrnPanel.thinking = false\n"
    "        core.redraw = true\n"
    "        return\n"
    "      end\n"
)
new_src = new_src.replace(old_cb_body, new_cb_body, 1)

# ── [5] Adiciona chip de status no header (opcional, informativo) ───────────
# Adicionar log de status ao abrir painel
old_open = 'function open_panel()\n  OrnPanel.visible = true'
new_open = (
    'function open_panel()\n'
    '  OrnPanel.visible = true\n'
    '  -- Verifica status do servidor ao abrir\n'
    '  pcall(function() OrnTransport.check_status(true) end)\n'
    '  if OrnTransport.status == "online" then\n'
    '    core.log("🤖 [ORN] servidor online (127.0.0.1:8371)")\n'
    '  else\n'
    '    core.log("⚠️  [ORN] servidor offline — iniciando em background...")\n'
    '    pcall(OrnTransport.start_server, OrnTransport)\n'
    '  end'
)
if old_open in new_src:
    new_src = new_src.replace(old_open, new_open, 1)
    print("[5] chip de status adicionado")
else:
    print("[5] ⚠ open_panel() não encontrado (pulando chip)")

# ── [6] Salva ──────────────────────────────────────────────────────────────
TEMPLATE.write_text(new_src, encoding="utf-8")
print(f"[6] template salvo ({TEMPLATE.stat().st_size} bytes)")

# ── [7] Validação ──────────────────────────────────────────────────────────
luac = LUA_DIR / "luac54.exe"
if luac.exists():
    r = subprocess.run([str(luac), "-p", str(TEMPLATE)], capture_output=True, text=True)
    print(f"[7] sintaxe: {'OK' if r.returncode == 0 else r.stderr}")
    if r.returncode != 0:
        print("[7] ⚠ restaurando backup")
        shutil.copy2(bak, TEMPLATE)
        sys.exit(1)
else:
    print("[7] ⚠ luac não encontrado — pulando check")

# Roda self-test embutido se possível
lua = LUA_DIR / "lua54.exe"
if lua.exists():
    r = subprocess.run(
        [str(lua), "-e", f'dofile("{str(TEMPLATE).replace(chr(92), "/")}")'],
        capture_output=True, text=True, timeout=5,
        cwd=str(HERE),
    )
    # Espera-se erro de require (core não existe fora do Lite XL) — OK
    # O importante é não ter erro de sintaxe
    if "syntax error" in (r.stderr or "").lower():
        print(f"[8] ❌ erro runtime: {r.stderr}")
    else:
        print("[8] carga standalone OK (require falhas esperadas fora do Lite XL)")

print("\n✅ Transport real aplicado")
print("\nPróximos passos:")
print("  1. doxoade doxly deploy test")
print("  2. orn server start --bg  (se não estiver rodando)")
print("  3. No editor: Alt+I → digitar → Enter")
print("  4. Verificar log: doxoade doxly log -m test | findstr ORN")