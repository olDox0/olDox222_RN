#!/usr/bin/env python3
"""
Teste direto do streaming nativo - Milestone 4
Valida que o streaming funciona corretamente com o modelo nativo.
"""
import sys
import time
from pathlib import Path

# Adicionar o projeto ao path
sys.path.insert(0, str(Path(__file__).parent))

from engine.core.llm_bridge_native import NativeLLMBridge

def test_stream_native():
    """Testa o streaming nativo com callback Python."""
    print("=" * 70)
    print("TESTE DIRETO: Streaming Nativo (NativeLLMBridge)")
    print("=" * 70)
    
    # Inicializar bridge
    model_path = Path("models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf")
    if not model_path.exists():
        print(f"❌ Modelo não encontrado: {model_path}")
        return False
    
    print(f"\n[1] Carregando modelo nativo: {model_path.name}")
    bridge = NativeLLMBridge(model_path)
    print("✓ Bridge inicializado")
    
    # Teste de streaming
    prompt = "def fibonacci(n):\n    if n <= 1:\n        return n\n    return"
    print(f"\n[2] Prompt: {prompt}")
    print("\n[3] Gerando com streaming:")
    print("-" * 70)
    
    tokens = []
    start_time = time.time()
    first_token_time = None
    
    def on_token(token: str) -> int:
        """Callback chamado a cada token gerado."""
        nonlocal first_token_time
        if first_token_time is None:
            first_token_time = time.time()
        
        print(token, end='', flush=True)
        tokens.append(token)
        return 0  # Continuar
    
    # Executar streaming
    result = bridge.generate_stream(
        prompt=prompt,
        max_tokens=32,
        callback=on_token
    )
    
    end_time = time.time()
    print("\n" + "-" * 70)
    
    # Calcular métricas
    total_time = end_time - start_time
    ttft = first_token_time - start_time if first_token_time else 0
    
    print(f"\n[4] Métricas:")
    print(f"  • Tokens gerados: {len(tokens)}")
    print(f"  • Tempo total: {total_time:.3f}s")
    print(f"  • First token: {ttft:.3f}s")
    print(f"  • Throughput: {len(tokens) / total_time:.1f} tok/s")
    print(f"  • Return code: {result}")
    
    # Validar critérios de sucesso
    print(f"\n[5] Validação:")
    checks = [
        ("Tokens > 0", len(tokens) > 0),
        ("First token < 2s", ttft < 2.0),
        ("Return code == 0", result == 0),
        ("Throughput > 20 tok/s", len(tokens) / total_time > 20),
    ]
    
    all_passed = True
    for check_name, check_result in checks:
        status = "✓" if check_result else "✗"
        print(f"  {status} {check_name}")
        if not check_result:
            all_passed = False
    
    bridge.shutdown()
    
    print("\n" + "=" * 70)
    if all_passed:
        print("✓ TODOS OS TESTES PASSARAM - Milestone 4 concluído!")
    else:
        print("✗ Alguns testes falharam")
    print("=" * 70)
    
    return all_passed

if __name__ == "__main__":
    success = test_stream_native()
    sys.exit(0 if success else 1)
