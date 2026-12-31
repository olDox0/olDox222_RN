#!/usr/bin/env python3
"""
Profiling rápido para identificar gargalos principais.
Usa cProfile + line_profiler (se disponível) + memory_profiler.
"""
import cProfile
import pstats
import io
import time
from pathlib import Path

def quick_profile():
    """Profiling rápido do pipeline de treino."""
    
    print("=" * 80)
    print("QUICK PROFILE - Pipeline de Treino ORN")
    print("=" * 80)
    
    # Profiler
    profiler = cProfile.Profile()
    
    # Fase 1: Import
    print("\n[1/5] Importando módulos...")
    start = time.time()
    profiler.enable()
    
    from engine.training.train import TrainConfig, train_lora
    from engine.training.dataset import DatasetBuilder
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import LoraConfig, get_peft_model
    
    profiler.disable()
    import_time = time.time() - start
    print(f"  Tempo: {import_time:.2f}s")
    
    # Fase 2: Dataset
    print("\n[2/5] Carregando dataset...")
    start = time.time()
    profiler.enable()
    
    builder = DatasetBuilder("python_format_v1")
    # DatasetBuilder não tem método load(), usa load_sources()
    # Mas precisamos carregar os arquivos JSONL diretamente
    from datasets import load_dataset
    train_path = Path("data/processed/python_format_v1/train.jsonl")
    val_path = Path("data/processed/python_format_v1/val.jsonl")
    
    if not train_path.exists():
        print(f"  ❌ Dataset não encontrado: {train_path}")
        print("  Execute: python scripts/create_python_format_dataset.py")
        return
    
    train_data = load_dataset("json", data_files=str(train_path), split="train")
    val_data = load_dataset("json", data_files=str(val_path), split="train") if val_path.exists() else None
    
    profiler.disable()
    dataset_time = time.time() - start
    print(f"  Tempo: {dataset_time:.2f}s")
    print(f"  Amostras: {len(train_data)} train, {len(val_data) if val_data else 0} val")
    
    # Fase 3: Tokenizer
    print("\n[3/5] Carregando tokenizer...")
    start = time.time()
    profiler.enable()
    
    tokenizer = AutoTokenizer.from_pretrained("HuggingFaceTB/SmolLM2-135M-Instruct")
    
    profiler.disable()
    tokenizer_time = time.time() - start
    print(f"  Tempo: {tokenizer_time:.2f}s")
    
    # Fase 4: Modelo
    print("\n[4/5] Carregando modelo...")
    start = time.time()
    profiler.enable()
    
    model = AutoModelForCausalLM.from_pretrained(
        "HuggingFaceTB/SmolLM2-135M-Instruct",
        torch_dtype="float32"
    )
    
    profiler.disable()
    model_time = time.time() - start
    print(f"  Tempo: {model_time:.2f}s")
    
    # Fase 5: LoRA
    print("\n[5/5] Configurando LoRA...")
    start = time.time()
    profiler.enable()
    
    lora_config = LoraConfig(
        r=16,
        lora_alpha=32,
        target_modules=["q_proj", "v_proj"],
        lora_dropout=0.1,
        bias="none",
        task_type="CAUSAL_LM"
    )
    
    model_with_lora = get_peft_model(model, lora_config)
    
    profiler.disable()
    lora_time = time.time() - start
    print(f"  Tempo: {lora_time:.2f}s")
    
    # Relatório
    print("\n" + "=" * 80)
    print("RESUMO")
    print("=" * 80)
    print(f"Import:        {import_time:8.2f}s")
    print(f"Dataset:       {dataset_time:8.2f}s")
    print(f"Tokenizer:     {tokenizer_time:8.2f}s")
    print(f"Modelo:        {model_time:8.2f}s")
    print(f"LoRA:          {lora_time:8.2f}s")
    print(f"{'─' * 40}")
    total = import_time + dataset_time + tokenizer_time + model_time + lora_time
    print(f"Total:         {total:8.2f}s")
    
    # Top funções
    print("\n" + "=" * 80)
    print("TOP 20 FUNÇÕES (por tempo cumulativo)")
    print("=" * 80)
    
    s = io.StringIO()
    ps = pstats.Stats(profiler, stream=s)
    ps.sort_stats('cumulative')
    ps.print_stats(20)
    print(s.getvalue())
    
    # Salva relatório completo
    output_dir = Path("telemetry/quick_profile")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    report_path = output_dir / f"quick_profile_{int(time.time())}.txt"
    with open(report_path, 'w') as f:
        f.write("QUICK PROFILE REPORT\n")
        f.write("=" * 80 + "\n\n")
        f.write(f"Import:        {import_time:.2f}s\n")
        f.write(f"Dataset:       {dataset_time:.2f}s\n")
        f.write(f"Tokenizer:     {tokenizer_time:.2f}s\n")
        f.write(f"Modelo:        {model_time:.2f}s\n")
        f.write(f"LoRA:          {lora_time:.2f}s\n")
        f.write(f"Total:         {total:.2f}s\n\n")
        f.write("TOP FUNÇÕES\n")
        f.write("=" * 80 + "\n")
        f.write(s.getvalue())
    
    print(f"\n[QUICK PROFILE] Relatório salvo em: {report_path}")


if __name__ == "__main__":
    quick_profile()
