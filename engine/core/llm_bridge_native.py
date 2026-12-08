# engine/core/llm_bridge_native.py
"""
LLM Bridge Nativo - Wrapper ctypes para orn.dll
Substitui llama-cpp-python com zero dependências numpy
Milestone 4: Streaming nativo via ctypes
"""
import ctypes
import os
import sys
from pathlib import Path
from typing import Optional, Callable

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
        
        # int orn_reload_model(const char* new_model_path, int n_ctx, int n_threads)
        self.lib.orn_reload_model.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        self.lib.orn_reload_model.restype = ctypes.c_int
        
        # Inicializar modelo
        print(f"[LLM_BRIDGE] Carregando modelo: {Path(model_path).name}")
        rc = self.lib.orn_init(str(model_path).encode('utf-8'), n_ctx, n_threads)
        if rc != 0:
            raise RuntimeError(f"orn_init falhou com código {rc}")
        
        self._initialized = True
        print(f"[LLM_BRIDGE] Modelo carregado (n_ctx={n_ctx}, n_threads={n_threads})")
    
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
        
        output_buf = ctypes.create_string_buffer(8192)
        n = self.lib.orn_infer(
            prompt.encode('utf-8'),
            max_tokens,
            output_buf,
            len(output_buf)
        )
        
        if n < 0:
            raise RuntimeError(f"orn_infer falhou com código {n}")
        
        return output_buf.value.decode('utf-8', errors='replace')
    
    def generate_stream(
        self,
        prompt: str,
        max_tokens: int = 128,
        callback: Optional[Callable[[str], int]] = None
    ) -> int:
        """
        Geração com streaming via callback
        
        Args:
            prompt: Texto do prompt
            max_tokens: Máximo de tokens a gerar
            callback: Função chamada a cada token. Recebe (token: str) e retorna:
                     - 0 para continuar
                     - != 0 para interromper
        
        Returns:
            0 se completou, != 0 se interrompido
        """
        if not self._initialized:
            raise RuntimeError("Bridge não inicializado")
        
        if callback is None:
            # Callback padrão: imprimir tokens
            def default_callback(piece: str) -> int:
                print(piece, end='', flush=True)
                return 0
            callback = default_callback
        
        # Wrapper C para callback Python
        # A função C espera: int callback(const char*, int, void*)
        # Nós adaptamos para: int callback(const char* piece, int n_bytes, void* user_data)
        def c_callback(piece_ptr, n_bytes, user_data):
            if n_bytes > 0:
                try:
                    piece = piece_ptr[:n_bytes].decode('utf-8', errors='replace')
                    return callback(piece)
                except Exception as e:
                    print(f"\n[WARN] Erro no callback: {e}", file=sys.stderr)
                    return 1  # Interromper em caso de erro
            return 0
        
        # Criar callback C
        cb = self.CALLBACK_FUNC(c_callback)
        
        # Chamar função de streaming
        rc = self.lib.orn_infer_stream(
            prompt.encode('utf-8'),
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
