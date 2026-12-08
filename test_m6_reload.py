#!/usr/bin/env python3
"""
Teste de validação do Milestone 6 — Model Hot-Reload.

Testa:
1. Carregamento inicial do modelo
2. Inferência com o primeiro modelo
3. Hot-reload para segundo modelo
4. Inferência com o segundo modelo
5. Métricas de latência e throughput
"""
import ctypes
import time
from pathlib import Path

DLL_PATH = Path("native/orn.dll")
MODEL1 = Path("models/smolm_sys/smollm2-135m-instruct-q2_k.gguf")
MODEL2 = Path("models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf")

print("=" * 70)
print("MILESTONE 6 — Model Hot-Reload")
print("=" * 70)

# Verificar arquivos
if not DLL_PATH.exists():
    print(f"❌ DLL não encontrada: {DLL_PATH}")
    exit(1)
if not MODEL1.exists():
    print(f"❌ Modelo 1 não encontrado: {MODEL1}")
    exit(1)
if not MODEL2.exists():
    print(f"❌ Modelo 2 não encontrado: {MODEL2}")
    exit(1)

# Carregar DLL
print("\n[1/6] Carregando DLL...")
lib = ctypes.CDLL(str(DLL_PATH))

# Configurar assinaturas
lib.orn_init.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
lib.orn_init.restype = ctypes.c_int

lib.orn_reload_model.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
lib.orn_reload_model.restype = ctypes.c_int

lib.orn_infer.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
lib.orn_infer.restype = ctypes.c_int

lib.orn_free.argtypes = []
lib.orn_free.restype = None

print("✓ DLL carregada")

# Teste 1: Inicialização com modelo 1
print("\n[2/6] Inicializando modelo 1 (SmolLM2-135M)...")
t0 = time.perf_counter()
rc = lib.orn_init(str(MODEL1).encode('utf-8'), 2048, 2)
init_time = time.perf_counter() - t0

if rc != 0:
    print(f"❌ orn_init falhou: {rc}")
    exit(1)

print(f"✓ Modelo 1 carregado em {init_time:.3f}s")

# Teste 2: Inferência com modelo 1
print("\n[3/6] Inferência com modelo 1...")
prompt = b"Explique recursao em C em 3 linhas."
output_buf = ctypes.create_string_buffer(8192)

t0 = time.perf_counter()
n_bytes = lib.orn_infer(prompt, 64, output_buf, len(output_buf))
infer_time = time.perf_counter() - t0

if n_bytes < 0:
    print(f"❌ orn_infer falhou: {n_bytes}")
    exit(1)

output = output_buf.value.decode('utf-8', errors='replace')
print(f"✓ {n_bytes} bytes gerados em {infer_time:.3f}s")
print(f"  Output: {output[:100]}...")

# Teste 3: Hot-reload para modelo 2
print("\n[4/6] Hot-reload para modelo 2 (Qwen2.5-Coder)...")
t0 = time.perf_counter()
rc = lib.orn_reload_model(str(MODEL2).encode('utf-8'), 2048, 2)
reload_time = time.perf_counter() - t0

if rc != 0:
    print(f"❌ orn_reload_model falhou: {rc}")
    exit(1)

print(f"✓ Modelo 2 carregado em {reload_time:.3f}s")

# Teste 4: Inferência com modelo 2
print("\n[5/6] Inferência com modelo 2...")
prompt = b"Escreva uma funcao Python que calcula fibonacci"
output_buf = ctypes.create_string_buffer(8192)

t0 = time.perf_counter()
n_bytes = lib.orn_infer(prompt, 128, output_buf, len(output_buf))
infer_time = time.perf_counter() - t0

if n_bytes < 0:
    print(f"❌ orn_infer falhou: {n_bytes}")
    exit(1)

output = output_buf.value.decode('utf-8', errors='replace')
print(f"✓ {n_bytes} bytes gerados em {infer_time:.3f}s")
print(f"  Output: {output[:150]}...")

# Teste 5: Hot-reload de volta para modelo 1
print("\n[6/6] Hot-reload de volta para modelo 1...")
t0 = time.perf_counter()
rc = lib.orn_reload_model(str(MODEL1).encode('utf-8'), 2048, 2)
reload_time = time.perf_counter() - t0

if rc != 0:
    print(f"❌ orn_reload_model falhou: {rc}")
    exit(1)

print(f"✓ Modelo 1 recarregado em {reload_time:.3f}s")

# Limpar
lib.orn_free()

print("\n" + "=" * 70)
print("✅ MILESTONE 6 VALIDADO — Hot-Reload Funcional")
print("=" * 70)
print("\nResumo:")
print(f"  • Modelo 1 (SmolLM2):   {MODEL1.stat().st_size / 1e6:.1f} MB")
print(f"  • Modelo 2 (Qwen2.5):   {MODEL2.stat().st_size / 1e6:.1f} MB")
print(f"  • Tempo de reload:      ~{reload_time:.3f}s")
print(f"  • Zero crashes:         ✓")
print(f"  • Inferência funciona:  ✓")
print("\nPróximo passo: Integrar ao CLI via engine/cli.py")
