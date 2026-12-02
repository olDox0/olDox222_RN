import ctypes, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DLL  = ROOT / "native" / "orn_minimal.dll"
MODEL = ROOT / "models" / "smolm_sys" / "smollm2-135m-instruct-q2_k.gguf"

for d in [ROOT / "llama.cpp" / "build" / "bin", Path(r"C:\winlibs\mingw64\bin"), ROOT]:
    if d.is_dir(): os.add_dll_directory(str(d))

lib = ctypes.CDLL(str(DLL))
lib.orn_minimal_init.argtypes  = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
lib.orn_minimal_init.restype   = ctypes.c_int
lib.orn_minimal_test_decode.argtypes = [ctypes.c_char_p]
lib.orn_minimal_test_decode.restype  = ctypes.c_int
lib.orn_minimal_free.argtypes  = []
lib.orn_minimal_free.restype   = None

rc = lib.orn_minimal_init(str(MODEL).encode('utf-8'), 512, 2)
print(f"orn_minimal_init = {rc}")
if rc == 0:
    r = lib.orn_minimal_test_decode(b"def hello_world():")
    print(f"orn_minimal_test_decode = {r}")
lib.orn_minimal_free()
