#!/usr/bin/env python3
"""
Debug script para investigar por que o treino abortou.
Verifica: dataset, modelo, memória, watchdog, logs.
"""
import sys
import os
import json
import traceback
from pathlib import Path

def check_dataset():
    """Verifica se o dataset está íntegro."""
    print("\n=== CHECKING DATASET ===")
    train_path = Path("data/processed/python_format_v1/train.jsonl")
    val_path = Path("data/processed/python_format_v1/val.jsonl")
    
    if not train_path.exists():
        print(f"❌ train.jsonl não encontrado: {train_path}")
        return False
    
    if not val_path.exists():
        print(f"❌ val.jsonl não encontrado: {val_path}")
        return False
    
    # Verifica integridade de cada linha
    errors = []
    for i, line in enumerate(train_path.read_text(encoding="utf-8").splitlines()):
        try:
            obj = json.loads(line)
            if "messages" not in obj:
                errors.append(f"Linha {i+1}: falta 'messages'")
            elif not isinstance(obj["messages"], list):
                errors.append(f"Linha {i+1}: 'messages' não é lista")
            elif len(obj["messages"]) < 2:
                errors.append(f"Linha {i+1}: menos de 2 mensagens")
        except json.JSONDecodeError as e:
            errors.append(f"Linha {i+1}: JSON inválido: {e}")
    
    if errors:
        print(f"❌ {len(errors)} erro(s) no dataset:")
        for err in errors[:10]:
            print(f"   {err}")
        return False
    
    print(f"✅ Dataset OK: {train_path.stat().st_size} bytes")
    return True

def check_model():
    """Verifica se o modelo base está acessível."""
    print("\n=== CHECKING MODEL ===")
    try:
        from transformers import AutoModelForCausalLM, AutoTokenizer
        print("✅ transformers importado")
    except ImportError as e:
        print(f"❌ transformers não instalado: {e}")
        return False
    
    model_name = "HuggingFaceTB/SmolLM2-135M-Instruct"
    print(f"Carregando tokenizer de {model_name}...")
    try:
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        print(f"✅ Tokenizer OK: vocab_size={tokenizer.vocab_size}")
    except Exception as e:
        print(f"❌ Falha ao carregar tokenizer: {e}")
        return False
    
    # Testa tokenização de uma amostra
    test_text = "def fatorial(n: int) -> int:\n    if n <= 1:\n        return 1\n    return n * fatorial(n - 1)"
    try:
        tokens = tokenizer(test_text, truncation=True, max_length=384)
        print(f"✅ Tokenização OK: {len(tokens['input_ids'])} tokens")
    except Exception as e:
        print(f"❌ Falha na tokenização: {e}")
        return False
    
    return True

def check_memory():
    """Verifica memória disponível."""
    print("\n=== CHECKING MEMORY ===")
    try:
        import psutil
        mem = psutil.virtual_memory()
        print(f"RAM total: {mem.total / (1024**3):.1f} GB")
        print(f"RAM disponível: {mem.available / (1024**3):.1f} GB")
        print(f"RAM usada: {mem.percent}%")
        
        if mem.available < 2 * (1024**3):  # Menos de 2GB livre
            print("⚠️  Memória baixa! Pode causar OOM.")
            return False
        return True
    except ImportError:
        print("⚠️  psutil não instalado, não posso verificar memória")
        return True

def check_watchdog():
    """Verifica configuração do watchdog."""
    print("\n=== CHECKING WATCHDOG ===")
    train_py = Path("engine/training/train.py")
    if not train_py.exists():
        print(f"❌ {train_py} não encontrado")
        return False
    
    content = train_py.read_text(encoding="utf-8")
    if "watchdog_timeout" in content:
        # Extrai o valor
        import re
        match = re.search(r"watchdog_timeout\s*=\s*(\d+)", content)
        if match:
            timeout = int(match.group(1))
            print(f"✅ Watchdog configurado: {timeout}s")
            if timeout < 300:
                print(f"⚠️  Timeout muito baixo ({timeout}s), pode abortar treinos longos")
        else:
            print("⚠️  watchdog_timeout encontrado mas não consegui extrair valor")
    else:
        print("⚠️  watchdog_timeout não encontrado no código")
    
    return True

def check_logs():
    """Verifica logs recentes."""
    print("\n=== CHECKING LOGS ===")
    log_files = [
        Path("telemetry/direct_runtime.jsonl"),
        Path("server.log"),
        Path("web_server.log"),
    ]
    
    for log_file in log_files:
        if log_file.exists():
            size = log_file.stat().st_size
            print(f"✅ {log_file}: {size} bytes")
            if size > 10 * 1024 * 1024:  # > 10MB
                print(f"⚠️  Log muito grande, considere rotacionar")
        else:
            print(f"ℹ️  {log_file}: não existe")
    
    return True

def check_training_dir():
    """Verifica diretório de training."""
    print("\n=== CHECKING TRAINING DIR ===")
    training_dir = Path("data/training/python_format_v1")
    
    if training_dir.exists():
        print(f"✅ Diretório existe: {training_dir}")
        # Lista arquivos
        for f in training_dir.iterdir():
            print(f"   {f.name}: {f.stat().st_size} bytes")
        
        # Verifica se há adapter_config.json
        config_file = training_dir / "adapter_config.json"
        if config_file.exists():
            print(f"✅ adapter_config.json encontrado")
            config = json.loads(config_file.read_text(encoding="utf-8"))
            print(f"   rank: {config.get('r', '?')}")
            print(f"   alpha: {config.get('lora_alpha', '?')}")
        else:
            print(f"⚠️  adapter_config.json não encontrado (treino incompleto?)")
    else:
        print(f"ℹ️  Diretório não existe (treino não começou)")
    
    return True

def main():
    """Executa todos os checks."""
    print("=" * 60)
    print("DEBUG TRAINING ABORT")
    print("=" * 60)
    
    checks = [
        ("Dataset", check_dataset),
        ("Model", check_model),
        ("Memory", check_memory),
        ("Watchdog", check_watchdog),
        ("Logs", check_logs),
        ("Training Dir", check_training_dir),
    ]
    
    results = {}
    for name, check_fn in checks:
        try:
            results[name] = check_fn()
        except Exception as e:
            print(f"\n❌ Check '{name}' falhou com exceção:")
            traceback.print_exc()
            results[name] = False
    
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    for name, ok in results.items():
        status = "✅" if ok else "❌"
        print(f"{status} {name}")
    
    all_ok = all(results.values())
    if all_ok:
        print("\n✅ Todos os checks passaram. O problema pode ser:")
        print("   1. Watchdog timeout muito baixo")
        print("   2. Problema de hardware (superaquecimento)")
        print("   3. Bug no transformers/peft")
        print("\nPróximos passos:")
        print("   1. Aumentar watchdog_timeout para 3600s")
        print("   2. Rodar treino com --verbose para ver mais logs")
        print("   3. Monitorar temperatura da CPU")
    else:
        print("\n❌ Alguns checks falharam. Corrija os problemas acima.")
    
    return 0 if all_ok else 1

if __name__ == "__main__":
    sys.exit(main())
