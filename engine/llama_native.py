# engine/llama_native.py
import ctypes
import os
from pathlib import Path

class LlamaNative:
    def __init__(self, lib_path: str, model_path: str):
        """Inicializa wrapper para llama.cpp"""
        self.lib = ctypes.CDLL(lib_path)
        self.model_path = model_path
        
        # Definir assinaturas C
        self._setup_signatures()
        
        # Carregar modelo
        self.model = self._load_model()
        self.ctx = self._create_context()
    
    def _setup_signatures(self):
        """Define assinaturas das funções C"""
        # Estrutura simplificada para N2808
        self.lib.llama_model_default_params.restype = ctypes.c_void_p
        self.lib.llama_context_default_params.restype = ctypes.c_void_p
        self.lib.llama_load_model_from_file.restype = ctypes.c_void_p
        self.lib.llama_new_context_with_model.restype = ctypes.c_void_p
        
    def _load_model(self) -> ctypes.c_void_p:
        """Carrega modelo GGUF"""
        params = self.lib.llama_model_default_params()
        model = self.lib.llama_load_model_from_file(
            self.model_path.encode('utf-8'), 
            params
        )
        if not model:
            raise RuntimeError("Falha ao carregar modelo")
        return model
    
    def _create_context(self) -> ctypes.c_void_p:
        """Cria contexto com parâmetros otimizados para N2808"""
        params = self.lib.llama_context_default_params()
        ctx = self.lib.llama_new_context_with_model(self.model, params)
        if not ctx:
            raise RuntimeError("Falha ao criar contexto")
        return ctx
    
    def tokenize(self, text: str, add_bos: bool = True) -> list[int]:
        """Tokeniza texto usando API C"""
        max_tokens = 64
        tokens = (ctypes.c_int * max_tokens)()
        
        n_tokens = self.lib.llama_tokenize(
            self.model,
            text.encode('utf-8'),
            len(text),
            tokens,
            max_tokens,
            add_bos,
            True  # add_special
        )
        
        if n_tokens < 0:
            raise ValueError("Falha na tokenização")
        
        return list(tokens[:n_tokens])
    
    def generate(self, prompt: str, max_tokens: int = 50) -> str:
        """Gera texto a partir de prompt"""
        tokens = self.tokenize(prompt)
        
        # Avaliação do prompt
        batch = self._create_batch(tokens)
        result = self.lib.llama_decode(self.ctx, batch)
        if result != 0:
            raise RuntimeError(f"Falha na decodificação: {result}")
        
        # Geração de tokens
        generated = []
        for _ in range(max_tokens):
            # Obter logits do último token
            logits = self.lib.llama_get_logits(self.ctx)
            
            # Sample simplificado (greedy - escolher maior probabilidade)
            token = self._sample_greedy(logits)
            generated.append(token)
            
            # Verificar EOS
            if token == self.lib.llama_token_eos(self.model):
                break
            
            # Adicionar token ao contexto
            self._add_token_to_context(token)
        
        # Converter tokens para texto
        return self._tokens_to_text(generated)
    
    def _create_batch(self, tokens: list[int]):
        """Cria batch para avaliação"""
        # Implementação simplificada - requer llama_batch
        pass
    
    def _sample_greedy(self, logits) -> int:
        """Amostragem greedy sem numpy"""
        # Encontrar índice do maior logit
        max_idx = 0
        max_val = -float('inf')
        for i, val in enumerate(logits[:1000]):  # Limitar vocab
            if val > max_val:
                max_val = val
                max_idx = i
        return max_idx
    
    def _add_token_to_context(self, token: int):
        """Adiciona token ao contexto"""
        pass
    
    def _tokens_to_text(self, tokens: list[int]) -> str:
        """Converte tokens para texto"""
        result = []
        for token in tokens:
            text = self.lib.llama_token_to_piece(self.model, token)
            result.append(text)
        return ''.join(result)
    
    def __del__(self):
        """Libera recursos"""
        if hasattr(self, 'ctx') and self.ctx:
            self.lib.llama_free(self.ctx)
        if hasattr(self, 'model') and self.model:
            self.lib.llama_free_model(self.model)
