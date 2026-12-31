#!/usr/bin/env python3
"""
Valida se as otimizações foram aplicadas corretamente.
Compara performance antes/depois.
"""
import sys
import time
import json
from pathlib import Path

def check_torch_distributed_optimization():
    """Verifica se torch.distributed está sendo evitado."""
    print("\n[CHECK 1] Otimização de torch.distributed")
    print("-" * 80)
    
    # Verificar variável de ambiente
    import os
    if os.environ.get('TORCH_DISTRIBUTED_DEBUG') == 'OFF':
        print("  ✅ TORCH_DISTRIBUTED_DEBUG=OFF configurado")
    else:
        print("  ❌ TORCH_DISTRIBUTED_DEBUG não configurado")
        return False
    
    # Verificar imports no train.py
    train_py = Path("engine/training/train.py")
    if train_py.exists():
        content = train_py.read_text()
        if "torch.distributed" in content:
            print("  ❌ torch.distributed ainda está sendo importado em train.py")
            return False
        else:
            print("  ✅ torch.distributed não está sendo importado")
    else:
        print("  ⚠️  train.py não encontrado")
    
    return True


def check_huggingface_cache():
    """Verifica se cache do HuggingFace está configurado."""
    print("\n[CHECK 2] Cache do HuggingFace")
    print("-" * 80)
    
    import os
    
    hf_home = os.environ.get('HF_HOME')
    transformers_cache = os.environ.get('TRANSFORMERS_CACHE')
    
    if hf_home:
        print(f"  ✅ HF_HOME={hf_home}")
    else:
        print("  ❌ HF_HOME não configurado")
        return False
    
    if transformers_cache:
        print(f"  ✅ TRANSFORMERS_CACHE={transformers_cache}")
    else:
        print("  ❌ TRANSFORMERS_CACHE não configurado")
        return False
    
    # Verificar se diretório existe
    cache_dir = Path(hf_home)
    if cache_dir.exists():
        print(f"  ✅ Diretório de cache existe: {cache_dir}")
    else:
        print(f"  ⚠️  Diretório de cache não existe: {cache_dir}")
    
    return True


def check_preprocessed_dataset():
    """Verifica se dataset pré-processado existe."""
    print("\n[CHECK 3] Dataset pré-processado")
    print("-" * 80)
    
    tokenized_dir = Path("data/tokenized/python_format_v1")
    
    if tokenized_dir.exists():
        print(f"  ✅ Dataset tokenizado existe: {tokenized_dir}")
        
        # Verificar arquivos
        train_file = tokenized_dir / "train"
        val_file = tokenized_dir / "val"
        
        if train_file.exists():
            print(f"  ✅ Train dataset encontrado")
        else:
            print(f"  ❌ Train dataset não encontrado")
            return False
        
        if val_file.exists():
            print(f"  ✅ Val dataset encontrado")
        else:
            print(f"  ⚠️  Val dataset não encontrado (opcional)")
        
        return True
    else:
        print(f"  ❌ Dataset tokenizado não existe: {tokenized_dir}")
        print(f"  💡 Execute: python scripts/preprocess_dataset.py")
        return False


def measure_performance():
    """Mede performance atual do pipeline."""
    print("\n[CHECK 4] Medição de performance")
    print("-" * 80)
    
    try:
        # Medir tempo de import
        start = time.time()
        
        import os
        os.environ['TORCH_DISTRIBUTED_DEBUG'] = 'OFF'
        
        import torch
        import torch.nn as nn
        import torch.optim as optim
        
        import_time = time.time() - start
        print(f"  Import time: {import_time:.2f}s")
        
        # Medir tempo de carregamento do modelo
        start = time.time()
        
        from transformers import AutoModelForCausalLM
        model = AutoModelForCausalLM.from_pretrained(
            "HuggingFaceTB/SmolLM2-135M-Instruct",
            torch_dtype="float32"
        )
        
        model_time = time.time() - start
        print(f"  Model load time: {model_time:.2f}s")
        
        # Comparar com baseline
        baseline_import = 17.44
        baseline_model = 2.32
        
        import_improvement = ((baseline_import - import_time) / baseline_import) * 100
        model_improvement = ((baseline_model - model_time) / baseline_model) * 100
        
        print(f"\n  Melhoria no import: {import_improvement:.1f}%")
        print(f"  Melhoria no model load: {model_improvement:.1f}%")
        
        if import_improvement > 30:
            print("  ✅ Import otimizado com sucesso!")
        else:
            print("  ⚠️  Import ainda pode ser otimizado")
        
        return True
        
    except Exception as e:
        print(f"  ❌ Erro ao medir performance: {e}")
        return False


def generate_report():
    """Gera relatório final de otimização."""
    print("\n" + "=" * 80)
    print("RELATÓRIO DE OTIMIZAÇÃO")
    print("=" * 80)
    
    checks = {
        "torch_distributed": check_torch_distributed_optimization(),
        "huggingface_cache": check_huggingface_cache(),
        "preprocessed_dataset": check_preprocessed_dataset(),
        "performance": measure_performance()
    }
    
    print("\n" + "=" * 80)
    print("RESUMO")
    print("=" * 80)
    
    for check, passed in checks.items():
        status = "✅" if passed else "❌"
        print(f"  {status} {check}")
    
    total_passed = sum(checks.values())
    total_checks = len(checks)
    
    print(f"\n  {total_passed}/{total_checks} checks passaram")
    
    if total_passed == total_checks:
        print("\n  🎉 Todas as otimizações foram aplicadas com sucesso!")
        print("\n  Próximo passo:")
        print("    python scripts/quick_profile.py")
        print("    # Deve mostrar tempo total < 14s (45%+ de melhoria)")
    else:
        print("\n  ⚠️  Algumas otimizações ainda não foram aplicadas")
        print("\n  Próximos passos:")
        if not checks["torch_distributed"]:
            print("    1. Adicionar os.environ['TORCH_DISTRIBUTED_DEBUG'] = 'OFF' em train.py")
        if not checks["huggingface_cache"]:
            print("    2. Configurar HF_HOME e TRANSFORMERS_CACHE em train.py")
        if not checks["preprocessed_dataset"]:
            print("    3. Executar: python scripts/preprocess_dataset.py")
    
    # Salvar relatório
    report_dir = Path("telemetry/optimization_reports")
    report_dir.mkdir(parents=True, exist_ok=True)
    
    report_path = report_dir / f"optimization_report_{int(time.time())}.json"
    with open(report_path, 'w') as f:
        json.dump({
            "timestamp": time.time(),
            "checks": checks,
            "total_passed": total_passed,
            "total_checks": total_checks
        }, f, indent=2)
    
    print(f"\n  Relatório salvo em: {report_path}")
    
    return total_passed == total_checks


if __name__ == "__main__":
    success = generate_report()
    sys.exit(0 if success else 1)
