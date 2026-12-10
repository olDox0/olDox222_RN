# engine/core/llm_bridge_native.py
"""
LLM Bridge Nativo - Wrapper ctypes para orn.dll
Substitui llama-cpp-python com zero dependências numpy
Milestone 4: Streaming nativo via ctypes
"""
import ctypes
import os
import sys
import hashlib
import json

from pathlib import Path
from typing import Optional, Callable

_KV_ERR = {
    -1: "ORN_ERR_NULL_ARG",     -2: "ORN_ERR_NOT_INIT",
    -3: "ORN_ERR_BAD_MAGIC",    -4: "ORN_ERR_NCTX_OVERFLOW",
    -5: "ORN_ERR_HASH_MISMATCH",-6: "ORN_ERR_CRC_MISMATCH",
    -7: "ORN_ERR_SIZE_MISMATCH",-8: "ORN_ERR_IO",
}


DEFAULT_SYSTEM_PROMPT = (
    "Você é o ORN, um assistente de código. Responda sempre em português do Brasil, "
    "de forma concisa, técnica e direta."
)

class NativeLLMBridge:
    """Interface nativa para inferência via orn.dll"""
    
    def __init__(self, model_path: str | Path, n_ctx: int = 2048, n_threads: int = 2):
        """
        Inicializa o bridge nativo
        
        Args:
            model_path: Caminho para arquivo GGUF
            n_ctx: Tamanho do contexto (default: 2048)
            n_threads: Número de threads (default: 2)
        """
        self.model_path = model_path
        self.n_ctx = n_ctx
        self.n_threads = n_threads
        self.lib = None
        self._initialized = False
        
        # Carregar DLL
        dll_path = Path("native/orn.dll").resolve()
        if not dll_path.exists():
            raise FileNotFoundError(f"orn.dll não encontrado em {dll_path}")
        
        # Registrar diretórios de DLL (necessário para dependências)
        for d in [
            Path("venv/Lib/site-packages/llama_cpp/lib").resolve(),
            Path(r"C:\winlibs\mingw64\bin"),
        ]:
            if d.exists():
                try:
                    os.add_dll_directory(str(d))
                except Exception:
                    pass
        
        # Carregar biblioteca
        try:
            self.lib = ctypes.CDLL(str(dll_path))
        except OSError as e:
            raise RuntimeError(f"Falha ao carregar orn.dll: {e}")
        
        # Definir assinaturas de funções
        
        # int orn_init(const char* model_path, int n_ctx, int n_threads)
        self.lib.orn_init.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        self.lib.orn_init.restype = ctypes.c_int
        
        # int orn_infer(const char* prompt, int max_tokens, char* output, int output_size)
        self.lib.orn_infer.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        self.lib.orn_infer.restype = ctypes.c_int
        
        # Callback type: int callback(const char*, int, void*)
        self.CALLBACK_FUNC = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
        
        # int orn_infer_stream(const char* prompt, int max_tokens, callback, void* user_data)
        self.lib.orn_infer_stream.argtypes = [ctypes.c_char_p, ctypes.c_int, self.CALLBACK_FUNC, ctypes.c_void_p]
        self.lib.orn_infer_stream.restype = ctypes.c_int
        
        # void orn_free()
        self.lib.orn_free.argtypes = []
        self.lib.orn_free.restype = None

        # M5 — KV Cache Persistence
        # void* orn_get_ctx(void)
        self.lib.orn_get_ctx.argtypes = []
        self.lib.orn_get_ctx.restype = ctypes.c_void_p
        # int orn_save_kv(const char*, const void*)
        self.lib.orn_save_kv.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
        self.lib.orn_save_kv.restype = ctypes.c_int
        # int orn_load_kv(const char*, const void*)
        self.lib.orn_load_kv.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
        self.lib.orn_load_kv.restype = ctypes.c_int
        # int orn_kv_info(int*, unsigned long long*, void*)
        self.lib.orn_kv_info.argtypes = [
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_ulonglong),
            ctypes.c_void_p,
        ]
        self.lib.orn_kv_info.restype = ctypes.c_int
        
        # int orn_reload_model(const char* new_model_path, int n_ctx, int n_threads)
        self.lib.orn_reload_model.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        self.lib.orn_reload_model.restype = ctypes.c_int
        
        # Inicializar modelo
        print(f"[LLM_BRIDGE] Carregando modelo: {Path(model_path).name}")
        rc = self.lib.orn_init(str(model_path).encode('utf-8'), n_ctx, n_threads)
        if rc != 0:
            raise RuntimeError(f"orn_init falhou com código {rc}")
        
        self._initialized = True
        self._model_hash_16 = None
        print(f"[LLM_BRIDGE] Modelo carregado (n_ctx={n_ctx}, n_threads={n_threads})")

    def _compute_model_hash_16(self) -> bytes:
        """SHA256(model.gguf)[:16], cacheado em .doxoade/cache/model_hashes.json."""
        if self._model_hash_16 is not None:
            return self._model_hash_16
        cache_file = Path.cwd() / ".doxoade" / "cache" / "model_hashes.json"
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache = {}
        if cache_file.exists():
            try:
                cache = json.loads(cache_file.read_text(encoding="utf-8"))
            except Exception:
                cache = {}
        key = str(Path(self.model_path).resolve())
        try:
            stat = Path(self.model_path).stat()
        except OSError:
            # fallback: hash vazio se arquivo sumiu
            self._model_hash_16 = b'\x00' * 16
            return self._model_hash_16
        entry = cache.get(key)
        if entry and entry.get("mtime") == stat.st_mtime and entry.get("size") == stat.st_size:
            self._model_hash_16 = bytes.fromhex(entry["hash16"])
            return self._model_hash_16
        h = hashlib.sha256()
        with open(self.model_path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        h16 = h.digest()[:16]
        cache[key] = {"mtime": stat.st_mtime, "size": stat.st_size, "hash16": h16.hex()}
        try:
            cache_file.write_text(json.dumps(cache, indent=2), encoding="utf-8")
        except OSError:
            pass
        self._model_hash_16 = h16
        return h16

    def get_ctx(self):
        """Retorna o llama_context* ativo (para uso externo)."""
        return self.lib.orn_get_ctx()

    def save_cache(self, path: str) -> int:
        """Serializa KV cache + histórico em arquivo binário."""
        h = self._compute_model_hash_16()
        buf = (ctypes.c_ubyte * 16)(*h)
        rc = self.lib.orn_save_kv(str(path).encode("utf-8"), buf)
        if rc != 0:
            raise RuntimeError(f"orn_save_kv falhou: rc={rc} ({_KV_ERR.get(rc,'?')})")
        return rc

    def load_cache(self, path: str) -> int:
        """Carrega KV cache de arquivo. Tolerante a erros (segue com cache frio)."""
        if not Path(path).exists():
            print(f"[ORN] cache não encontrado: {path}", file=sys.stderr)
            return -8
        h = self._compute_model_hash_16()
        buf = (ctypes.c_ubyte * 16)(*h)
        rc = self.lib.orn_load_kv(str(path).encode("utf-8"), buf)
        if rc != 0:
            print(f"[ORN] load_cache falhou: rc={rc} ({_KV_ERR.get(rc,'?')})"
                  " — seguindo com cache frio", file=sys.stderr)
        return rc

    def kv_info(self) -> dict | None:
        """Retorna metadados do KV cache ativo (n_ctx, state_size, model_hash_16)."""
        n_ctx  = ctypes.c_int(0)
        size   = ctypes.c_ulonglong(0)
        h_buf  = ctypes.create_string_buffer(16)
        rc = self.lib.orn_kv_info(
            ctypes.byref(n_ctx),
            ctypes.byref(size),
            ctypes.cast(h_buf, ctypes.c_void_p),
        )
        if rc != 0:
            return None
        return {
            "n_ctx": n_ctx.value,
            "state_size": size.value,
            "model_hash_16": h_buf.raw.hex(),
        }
    
    def _wrap_chatml(self, prompt: str, system: str | None = None) -> str:
        """Envolve o prompt no template ChatML que o Qwen-Instruct espera.
        Opt-out: ORN_NATIVE_CHATML=0 (mantém prompt cru, p/ testes/compat)."""
        if os.environ.get("ORN_NATIVE_CHATML", "1").strip().lower() in ("0", "false", "off"):
            return prompt
        sys_text = system if system is not None else DEFAULT_SYSTEM_PROMPT
        parts = []
        if sys_text:
            parts.append(f"<|im_start|>system\n{sys_text}<|im_end|>\n")
        parts.append(f"<|im_start|>user\n{prompt}<|im_end|>\n")
        parts.append("<|im_start|>assistant\n")
        return "".join(parts)

    def generate(self, prompt: str, max_tokens: int = 128) -> str:
        """
        Geração síncrona (não-streaming)
        
        Args:
            prompt: Texto do prompt
            max_tokens: Máximo de tokens a gerar
        
        Returns:
            Texto gerado
        """
        if not self._initialized:
            raise RuntimeError("Bridge não inicializado")
        
        wrapped = self._wrap_chatml(prompt)
        output_buf = ctypes.create_string_buffer(8192)
        n = self.lib.orn_infer(
            wrapped.encode('utf-8'),
            max_tokens,
            output_buf,
            len(output_buf)
        )
        
        if n < 0:
            raise RuntimeError(f"orn_infer falhou com código {n}")
        
        text = output_buf.value.decode('utf-8', errors='replace')
        idx = text.find("<|im_end|>")
        if idx >= 0:
            text = text[:idx]
        return text
    
    def generate_stream(
        self,
        prompt: str,
        max_tokens: int = 128,
        callback: Optional[Callable[[str], int]] = None
    ) -> int:
        """Geração com streaming via callback (template ChatML aplicado)."""
        if not self._initialized:
            raise RuntimeError("Bridge não inicializado")

        wrapped = self._wrap_chatml(prompt)

        if callback is None:
            def default_callback(piece: str) -> int:
                print(piece, end='', flush=True)
                return 0
            callback = default_callback

        im_end = "<|im_end|>"
        pending = ""  # buffer p/ marcador dividido entre peças

        def c_callback(piece_ptr, n_bytes, user_data):
            nonlocal pending
            if n_bytes > 0:
                try:
                    piece = piece_ptr[:n_bytes].decode('utf-8', errors='replace')
                except Exception as e:
                    print(f"\n[WARN] Erro no callback: {e}", file=sys.stderr)
                    return 1
                pending += piece
                idx = pending.find(im_end)
                if idx >= 0:
                    safe = pending[:idx]
                    pending = ""
                    if safe:
                        callback(safe)
                    return 1  # suprimir marcador e parar
                # flush seguro, retendo sufixo que pode ser início do marcador
                keep = 0
                for size in range(1, min(len(pending), len(im_end) - 1) + 1):
                    if im_end.startswith(pending[-size:]):
                        keep = size
                if keep:
                    safe = pending[:-keep]
                    pending = pending[-keep:]
                else:
                    safe = pending
                    pending = ""
                if safe:
                    try:
                        return callback(safe)
                    except Exception as e:
                        print(f"\n[WARN] Erro no callback: {e}", file=sys.stderr)
                        return 1
            return 0

        cb = self.CALLBACK_FUNC(c_callback)

        rc = self.lib.orn_infer_stream(
            wrapped.encode('utf-8'),
            max_tokens,
            cb,
            None  # user_data
        )

        return rc

    def reload_model(self, new_model_path: str | Path, n_ctx: int = None, n_threads: int = None) -> int:
        """
        Troca modelo em runtime (hot-reload)
        
        Libera o modelo atual e carrega um novo. KV cache é perdido.
        
        Args:
            new_model_path: Caminho para o novo modelo GGUF
            n_ctx: Tamanho do contexto (default: mantém atual)
            n_threads: Número de threads (default: mantém atual)
        
        Returns:
            0 em sucesso, <0 em erro
        """
        if not self.lib:
            raise RuntimeError("DLL não carregada")
        
        # Usar parâmetros atuais se não fornecidos
        if n_ctx is None:
            n_ctx = self.n_ctx
        if n_threads is None:
            n_threads = self.n_threads
        
        print(f"[LLM_BRIDGE] Hot-reload: {Path(new_model_path).name}")
        rc = self.lib.orn_reload_model(str(new_model_path).encode('utf-8'), n_ctx, n_threads)
        
        if rc == 0:
            self.model_path = str(new_model_path)
            self._model_hash_16 = None
            self.n_ctx = n_ctx
            self.n_threads = n_threads
            print(f"[LLM_BRIDGE] Modelo trocado (n_ctx={n_ctx}, n_threads={n_threads})")
        else:
            print(f"[LLM_BRIDGE] Hot-reload falhou: rc={rc}", file=sys.stderr)
        
        return rc
    
    def __del__(self):
        """Libera recursos ao destruir o objeto"""
        if self._initialized and self.lib:
            try:
                self.lib.orn_free()
                self._initialized = False
            except Exception:
                pass
