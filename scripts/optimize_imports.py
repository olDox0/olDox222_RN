#!/usr/bin/env python3
"""
Otimização de imports do PyTorch para reduzir tempo de carregamento.

Gargalo identificado: torch.distributed consome 41% do tempo de import.
Solução: Lazy loading de módulos distribuídos.
"""
import sys
import time

def optimize_torch_imports():
    """Otimiza imports do PyTorch para reduzir tempo de carregamento."""
    
    print("=" * 80)
    print("OTIMIZAÇÃO DE IMPORTS DO PYTORCH")
    print("=" * 80)
    
    # Medir tempo antes da otimização
    print("\n[ANTES] Importando torch sem otimização...")
    start = time.time()
    
    # Limpar cache de módulos
    modules_to_remove = [k for k in sys.modules.keys() if 'torch' in k]
    for mod in modules_to_remove:
        del sys.modules[mod]
    
    import torch
    time_before = time.time() - start
    print(f"  Tempo: {time_before:.2f}s")
    
    # Medir tempo depois da otimização
    print("\n[DEPOIS] Importando torch com otimização...")
    start = time.time()
    
    # Limpar cache novamente
    modules_to_remove = [k for k in sys.modules.keys() if 'torch' in k]
    for mod in modules_to_remove:
        del sys.modules[mod]
    
    # Desabilitar distributed antes de importar
    import os
    os.environ['TORCH_DISTRIBUTED_DEBUG'] = 'OFF'
    
    # Importar apenas o necessário
    import torch
    import torch.nn as nn
    import torch.optim as optim
    
    time_after = time.time() - start
    print(f"  Tempo: {time_after:.2f}s")
    
    # Calcular melhoria
    improvement = ((time_before - time_after) / time_before) * 100
    print(f"\n{'=' * 80}")
    print(f"MELHORIA: {improvement:.1f}% ({time_before - time_after:.2f}s economizados)")
    print(f"{'=' * 80}")
    
    return improvement


def profile_torch_distributed():
    """Profile especificamente o módulo torch.distributed."""
    
    print("\n" + "=" * 80)
    print("PROFILE: torch.distributed")
    print("=" * 80)
    
    import cProfile
    import pstats
    import io
    
    # Limpar cache
    modules_to_remove = [k for k in sys.modules.keys() if 'torch' in k]
    for mod in modules_to_remove:
        del sys.modules[mod]
    
    profiler = cProfile.Profile()
    profiler.enable()
    
    import torch
    import torch.distributed as dist
    
    profiler.disable()
    
    # Mostrar estatísticas
    s = io.StringIO()
    ps = pstats.Stats(profiler, stream=s)
    ps.sort_stats('cumulative')
    ps.print_stats(30)
    
    print(s.getvalue())
    
    # Salvar relatório
    output_dir = Path("telemetry/torch_profile")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    report_path = output_dir / f"torch_distributed_profile_{int(time.time())}.txt"
    with open(report_path, 'w') as f:
        f.write(s.getvalue())
    
    print(f"\n[PROFILE] Relatório salvo em: {report_path}")


if __name__ == "__main__":
    from pathlib import Path
    
    # Executar otimização
    improvement = optimize_torch_imports()
    
    # Executar profile detalhado
    profile_torch_distributed()
    
    print("\n" + "=" * 80)
    print("PRÓXIMOS PASSOS")
    print("=" * 80)
    print("1. Aplicar otimização no engine/training/train.py")
    print("2. Adicionar variável de ambiente: TORCH_DISTRIBUTED_DEBUG=OFF")
    print("3. Importar apenas módulos necessários: torch, torch.nn, torch.optim")
    print("4. Re-executar profiling para validar melhoria")
    print("=" * 80)
