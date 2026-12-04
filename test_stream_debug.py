#!/usr/bin/env python3
"""
Debug do streaming no REPL - identifica onde o callback falha
"""
import ctypes
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from engine.core.llm_bridge_native import NativeLLMBridge

def debug_stream():
    print("=" * 70)
    print("DEBUG: Streaming Callback")
    print("=" * 70)
    
    # 1. Carregar bridge
    print("\n[1] Carregando modelo...")
    model_path = "models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf"
    bridge = NativeLLMBridge(model_path, n_ctx=2048, n_threads=2)
    print(f"    Modelo carregado: {bridge.n_ctx} ctx, {bridge.n_threads} threads")
    
    # 2. Verificar se a DLL tem a função
    print("\n[2] Verificando função orn_infer_stream...")
    if not hasattr(bridge.lib, 'orn_infer_stream'):
        print("    ❌ ERRO: orn_infer_stream não existe na DLL")
        return False
    print("    ✓ orn_infer_stream encontrada")
    
    # 3. Criar callback simples
    print("\n[3] Criando callback de debug...")
    call_count = [0]  # usar lista para mutabilidade em closure
    
    def debug_callback(piece_ptr, n_bytes, user_data):
        call_count[0] += 1
        print(f"    [CALLBACK #{call_count[0]}] n_bytes={n_bytes}", end="")
        
        if n_bytes > 0 and piece_ptr:
            try:
                piece = piece_ptr[:n_bytes].decode('utf-8', errors='replace')
                print(f" piece='{piece[:20]}{'...' if len(piece) > 20 else ''}'")
            except Exception as e:
                print(f" ERRO: {e}")
                return -1
        else:
            print(f" (vazio)")
        
        if call_count[0] >= 5:
            print("    [CALLBACK] Parando após 5 chamadas")
            return 1
        return 0
    
    # 4. Criar callback C
    print("\n[4] Criando wrapper ctypes...")
    CALLBACK_TYPE = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    c_callback = CALLBACK_TYPE(debug_callback)
    print(f"    Callback type: {c_callback}")
    
    # 5. Chamar a função diretamente
    print("\n[5] Chamando orn_infer_stream diretamente...")
    prompt = "Olá mundo"
    max_tokens = 20
    
    print(f"    Prompt: '{prompt}'")
    print(f"    Max tokens: {max_tokens}")
    print(f"    Iniciando chamada C...")
    
    try:
        rc = bridge.lib.orn_infer_stream(
            prompt.encode('utf-8'),
            ctypes.c_int(max_tokens),
            c_callback,
            None
        )
        print(f"\n    Retorno: rc={rc}")
        print(f"    Total de chamadas ao callback: {call_count[0]}")
        
        if call_count[0] == 0:
            print("\n    ❌ ERRO: Callback NUNCA foi chamado!")
            print("    Possíveis causas:")
            print("    - orn_infer_stream retornou erro antes de chamar callback")
            print("    - Problema de ABI na assinatura ctypes")
            print("    - Função C não implementada corretamente")
            return False
        else:
            print(f"\n    ✓ Callback funcionou ({call_count[0]} chamadas)")
            return True
            
    except Exception as e:
        print(f"\n    ❌ EXCEÇÃO: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        bridge.free()

if __name__ == "__main__":
    success = debug_stream()
    sys.exit(0 if success else 1)
