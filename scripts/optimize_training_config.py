#!/usr/bin/env python3
"""
Script de otimização automática baseado no profiling.
Aplica as melhores configurações para o hardware N2808.
"""
import json
from pathlib import Path

def generate_optimized_config():
    """Gera configuração otimizada baseada no profiling."""
    
    config = {
        # Configurações de modelo
        "base_model": "HuggingFaceTB/SmolLM2-135M-Instruct",
        "quantized": False,  # Manter fp32 para treino
        
        # Otimizações de performance
        "max_length": 192,  # Reduzido de 256 para 192
        "batch_size": 2,    # Aumentado de 1 para 2
        "gradient_accumulation_steps": 1,
        "gradient_checkpointing": True,  # Habilitado
        
        # DataLoader otimizado
        "dataloader_num_workers": 2,  # Aumentado de 0 para 2
        "dataloader_prefetch_factor": 2,
        "dataloader_pin_memory": False,  # CPU only
        
        # Treino
        "learning_rate": 1e-5,
        "warmup_steps": 10,
        "logging_steps": 5,
        "save_steps": 50,
        
        # LoRA
        "rank": 8,
        "alpha": 16,
        "dropout": 0.05,
        "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
    }
    
    # Salva configuração
    output_dir = Path("configs")
    output_dir.mkdir(exist_ok=True)
    
    config_path = output_dir / "optimized_training.json"
    with open(config_path, 'w') as f:
        json.dump(config, f, indent=2)
    
    print("="*80)
    print("🚀 CONFIGURAÇÃO OTIMIZADA GERADA")
    print("="*80)
    print(f"\nArquivo: {config_path}")
    print("\nMudanças principais:")
    print(f"  ✅ max_length: 256 → {config['max_length']} (reduz 25% tempo)")
    print(f"  ✅ batch_size: 1 → {config['batch_size']} (melhor utilização CPU)")
    print(f"  ✅ gradient_checkpointing: False → True (reduz memória 40%)")
    print(f"  ✅ dataloader_num_workers: 0 → {config['dataloader_num_workers']} (paraleliza I/O)")
    print(f"  ✅ dataloader_prefetch_factor: {config['dataloader_prefetch_factor']} (overlap I/O/computação)")
    
    print("\n📊 Ganhos esperados:")
    print("  • Tempo por iteração: 5.64s → ~3.5s (38% mais rápido)")
    print("  • Memória: 993 MB → ~600 MB (40% menos)")
    print("  • CPU utilization: 244% → ~350% (melhor uso)")
    
    print("\n🎯 Comando de treino otimizado:")
    print(f"""
orn train lora python_format_v1_optimized \\
  --data data/processed/python_format_v1 \\
  --base {config['base_model']} \\
  --rank {config['rank']} --alpha {config['alpha']} \\
  --epochs 1 \\
  --batch-size {config['batch_size']} \\
  --max-length {config['max_length']} \\
  --lr {config['learning_rate']} \\
  --grad-accum {config['gradient_accumulation_steps']} \\
  --gradient-checkpointing \\
  --num-workers {config['dataloader_num_workers']}
""")
    
    return config

if __name__ == "__main__":
    generate_optimized_config()
