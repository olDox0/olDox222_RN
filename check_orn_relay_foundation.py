# -*- coding: utf-8 -*-
"""F0 ground truth orn_relay — somente leitura (cwd temp, zero poluição)."""
import asyncio, os, subprocess, sys, tempfile
from pathlib import Path

os.chdir(tempfile.mkdtemp())  # isola STORAGE_DIR cwd-based do doxcom

SYSU = Path(r"C:\Users\Victor Alexandre\Documents\Sysutils_proj")
HOME = Path.home()

print("=" * 64)
print(f"F0 GROUND TRUTH — ORN_RELAY | máquina: {os.getenv('COMPUTERNAME')}")
print("=" * 64)

# [1] config.py: storage cwd-dependent?
cfg = SYSU / "doxcom_sys" / "config.py"
src = cfg.read_text(encoding="utf-8")
print("\n[1] doxcom_sys/config.py (storage):")
for ln in src.splitlines():
    if any(k in ln for k in ("BASE_DIR", "STORAGE_DIR")):
        print("   ", ln.strip())

# [2] identity.json: onde existe hoje?
print("\n[2] identity.json:")
for p in (SYSU / "dox_storage" / "identity.json",
          HOME / ".doxoade" / "doxcom" / "identity.json"):
    if p.exists():
        print(f"    EXISTE {p} -> {p.read_text(encoding='utf-8').strip()}")
    else:
        print(f"    ausente {p}")

# [3] SHA do commit (Python puro, sem binário git)
def repo_head_sha(repo: Path) -> str:
    gitdir = repo / ".git"
    if gitdir.is_file():
        gitdir = Path(gitdir.read_text().split("gitdir:")[-1].strip())
        if not gitdir.is_absolute():
            gitdir = repo / gitdir
    head = (gitdir / "HEAD").read_text().strip()
    if head.startswith("ref:"):
        ref = head[4:].strip()
        refpath = gitdir / ref
        if refpath.exists():
            return refpath.read_text().strip()
        packed = gitdir / "packed-refs"
        if packed.exists():
            for line in packed.read_text().splitlines():
                if line.strip().endswith(ref):
                    return line.split()[0]
    return head
print("\n[3] Sysutils_proj HEAD sha:")
try:
    print("   ", repo_head_sha(SYSU))
except Exception as e:
    print("    ERRO:", e)

# [4] firewall Windows
print("\n[4] firewall:")
for rule in ("DoxneyNet_TCP_IN", "DoxneyNet_UDP_IN"):
    r = subprocess.run(["netsh", "advfirewall", "firewall", "show",
                        "rule", f"name={rule}"], capture_output=True, text=True)
    ok = r.returncode == 0 and rule in r.stdout
    print(f"    {rule}: {'PRESENTE' if ok else 'AUSENTE'}")

# [5] discovery UDP (4s de escuta)
print("\n[5] discovery beacon (4s):")
sys.path.insert(0, str(SYSU))
try:
    from doxcom_sys.discovery.beacon import DiscoveryBeacon
    async def _listen():
        b = DiscoveryBeacon()
        await b.start()
        await asyncio.sleep(4.0)
        peers = b.peers.get_active()
        await b.stop()
        return peers
    peers = asyncio.run(_listen())
    if peers:
        for p in peers:
            print(f"    PEER {p.codename} ({p.node_id}) @ {p.ip}:{p.tcp_port}")
    else:
        print("    nenhum peer ouvido (esperado se só esta máquina está ligada)")
except Exception as e:
    print("    ERRO:", type(e).__name__, e)

# [6] loopback TCP: framing + server in-process (porta efêmera 47891)
print("\n[6] loopback TCP (framing+server, porta 47891):")
try:
    from doxcom_sys.transport.server import NodeServer
    from doxcom_sys.transport.framing import FramingProtocol, MsgType
    async def _loopback():
        srv = NodeServer(host="127.0.0.1", port=47891)
        await srv.start()
        reader, writer = await asyncio.open_connection("127.0.0.1", 47891)
        writer.write(FramingProtocol.encode_frame(MsgType.PING, {"from": "f0"}))
        await writer.drain()
        mtype, meta, _ = await asyncio.wait_for(
            FramingProtocol.decode_frame(reader), 3)
        writer.close()
        await srv.stop()
        return mtype, meta
    mtype, meta = asyncio.run(_loopback())
    print(f"    OK: PING -> {mtype.name} meta={meta}")
except Exception as e:
    print("    ERRO:", type(e).__name__, e)

print("\n" + "=" * 64)
print("Fim. Mande este output para o veredito F0.")