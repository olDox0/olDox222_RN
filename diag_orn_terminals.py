# -*- coding: utf-8 -*-
"""Captura QUEM abre terminais no boot do Doxly (cmdline + processo pai)."""
import subprocess, time

PS_SNAP = (
    "$procs = @(Get-CimInstance Win32_Process | Where-Object {"
    "$_.Name -match '^(cmd\\.exe|conhost\\.exe|lite-xl\\.exe|orn\\.exe)$'});"
    "foreach ($p in $procs) { '{0}|{1}|{2}|{3}' -f $p.ProcessId,$p.ParentProcessId,$p.Name,$p.CommandLine }"
)

def snap():
    r = subprocess.run(["powershell", "-NoProfile", "-Command", PS_SNAP],
                       capture_output=True, text=True)
    out = {}
    for line in (r.stdout or "").splitlines():
        parts = line.split("|", 3)
        if len(parts) == 4:
            out[parts[0]] = {"pid": parts[0], "ppid": parts[1],
                             "name": parts[2], "cmd": parts[3]}
    return out

print("[1] snapshot baseline...")
before = snap()
print(f"    {len(before)} processos")

print("[2] lançando deploy test (boot + auto-terminal)... aguarde ~40s")
proc = subprocess.Popen(["doxoade", "doxly", "deploy", "test"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(40)

print("[3] snapshot pós-boot...")
after = snap()
new = {pid: p for pid, p in after.items() if pid not in before}
print(f"    {len(new)} processos NOVOS:")
for pid, p in sorted(new.items(), key=lambda kv: int(kv[0])):
    parent = after.get(p["ppid"], {})
    print(f"    PID {pid:>6} <- pai {p['ppid']:>6} ({parent.get('name', '?')})")
    print(f"        {p['name']}: {p['cmd']}")

print("[4] encerrando lite-xl e harvester...")
subprocess.run(["taskkill", "/F", "/IM", "lite-xl.exe"], capture_output=True)
proc.terminate()
try:
    proc.wait(timeout=10)
except Exception:
    proc.kill()
print("\n✅ Relatório acima.")