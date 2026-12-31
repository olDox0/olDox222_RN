#!/usr/bin/env python3
"""
Script de teste rápido para validar que o profiling funciona.
Não faz treino completo, apenas testa as fases individuais.
"""
import time
from pathlib import Path

def test_imports():
    """Testa importação de módulos."""
    print("\n[TESTE 1/4] Importando módulos...")
    start = time.time()
    
    from engine.training.train import TrainConfig, train_lora
    from engine.training.dataset import DatasetBuilder
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import LoraConfig, get_peft_model
    from datasets import load_dataset
    
    elapsed = time.time() - start
    print(f"  ✅ Imports OK ({elapsed:.2f}s)")
    return True

def test_dataset():
    """Testa carregamento do dataset."""
    print("\n[TESTE 2/4] Carregando dataset...")
    start = time.time()
    
    train_path = Path("data/processed/python_format_v1/train.jsonl")
    if not train_path.exists():
        print(f"  ❌ Dataset não encontrado: {train_path}")
        return False
    
    from datasets import load_dataset
    train_data = load_dataset("json", data_files=str(train_path), split="train")
    
    elapsed = time.time() - start
    print(f"  ✅ Dataset OK: {len(train_data)} amostras ({elapsed:.2f}s)")
    return True

def test_tokenizer():
    """Testa carregamento do tokenizer."""
    print("\n[TESTE 3/4] Carregando tokenizer...")
    start = time.time()
    
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained("HuggingFaceTB/SmolLM2-135M-Instruct")
    
    elapsed = time.time() - start
    print(f"  ✅ Tokenizer OK ({elapsed:.2f}s)")
    return True

def test_model():
    """Testa carregamento do modelo."""
    print("\n[TESTE 4/4] Carregando modelo...")
    start = time.time()
    
    from transformers import AutoModelForCausalLM
    model = AutoModelForCausalLM.from_pretrained(
        "HuggingFaceTB/SmolLM2-135M-Instruct",
        torch_dtype="float32"
    )
    
    elapsed = time.time() - start
    print(f"  ✅ Modelo OK ({elapsed:.2f}s)")
    return True

def main():
    """Executa todos os testes."""
    print("=" * 80)
    print("TESTE RÁPIDO DE PROFILING")
    print("=" * 80)
    
    tests = [
        test_imports,
        test_dataset,
        test_tokenizer,
        test_model,
    ]
    
    results = []
    for test in tests:
        try:
            result = test()
            results.append(result)
        except Exception as e:
            print(f"  ❌ Erro: {e}")
            results.append(False)
    
    print("\n" + "=" * 80)
    print("RESULTADO")
    print("=" * 80)
    
    passed = sum(results)
    total = len(results)
    
    if passed == total:
        print(f"✅ Todos os {total} testes passaram!")
        print("\nAgora você pode rodar os scripts de profiling:")
        print("  python scripts/quick_profile.py")
        print("  python scripts/profile_training.py")
        print("  python scripts/profile_system.py")
    else:
        print(f"❌ {passed}/{total} testes passaram")
        print("\nCorrija os erros acima antes de continuar.")

if __name__ == "__main__":
    main()
