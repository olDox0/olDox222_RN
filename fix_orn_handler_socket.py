# -*- coding: utf-8 -*-
"""Fix: _tcp_query usa 'socket' (nome real do import), não '_socket'."""
import subprocess, sys
from pathlib import Path

HANDLER = Path(r"C:\Users\Victor Alexandre\Documents\Sysutils_proj\doxcom_sys\transport\orn_server_handler.py")
src = HANDLER.read_text(encoding="utf-8")

# Substitui todas as ocorrências de _socket. por socket. dentro do _tcp_query
# (o import local é "import socket, json", então o nome correto é socket)
if "_socket." in src:
    src = src.replace("_socket.", "socket.")
    HANDLER.write_text(src, encoding="utf-8")
    print("[1] _socket. → socket. aplicado")
else:
    print("[1] já corrigido")

r = subprocess.run([sys.executable, "-m", "py_compile", str(HANDLER)], capture_output=True, text=True)
print(f"[2] py_compile: {'OK' if r.returncode == 0 else r.stderr}")
sys.exit(r.returncode)