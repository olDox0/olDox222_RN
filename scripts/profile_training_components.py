#!/usr/bin/env python3
"""
Profile granular dos COMPONENTES do loop de treino.
Usa PyTorch Profiler nativo para medir:
- Forward pass
- Backward pass
- Data loading
- Gradient updates
- Operações específicas (matmul, etc)

Uso:
    python scripts/profile_training_components.py --name python_format_v1
"""
import torch
from torch.profiler import profile, ProfilerActivity, record_function
import time
import json
from pathlib import Path
from datetime import datetime

class TrainingComponentProfiler:
    """Profile granular dos componentes do treino."""
    
    def __init__(self):
        self.metrics = {
            'data_loading': [],
            'forward_pass': [],
            'backward_pass': [],
            'optimizer_step': [],
            'total_step': [],
        }
        self.profiler = None
    
    def profile_training_loop(self, config):
        """Profile o loop de treino com granularidade de componentes."""
        print("="*80)
        print("🔍 PROFILE GRANULAR DOS COMPONENTES DO TREINO")
        print("="*80)
        
        # Importa módulos
        from datasets import load_dataset, Dataset
        from transformers import AutoTokenizer, AutoModelForCausalLM, Trainer, TrainingArguments
        from peft import LoraConfig, get_peft_model, TaskType
        
        # Setup
        print("\n[SETUP] Carregando dados e modelo...")
        
        # Carrega dataset
        train_path = Path(config['data_dir']) / "train.jsonl"
        train_data = load_dataset("json", data_files=str(train_path), split="train")
        
        # Carrega tokenizer
        tokenizer = AutoTokenizer.from_pretrained(config['base_model'])
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        
        # Carrega modelo
        model = AutoModelForCausalLM.from_pretrained(
            config['base_model'],
            torch_dtype=torch.float32
        )
        
        # Prepara dataset
        def process_sample(sample):
            messages = list(sample.get("messages", []))
            parts = [f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages]
            parts.append("<|im_start|>assistant\n")
            text = "".join(parts)
            enc = tokenizer(text, truncation=True, max_length=config['max_length'], padding=False)
            ids = enc["input_ids"]
            pad_id = tokenizer.pad_token_id or 0
            labels = [tok if tok != pad_id else -100 for tok in ids]
            return {
                "input_ids": list(ids),
                "attention_mask": [1] * len(ids),
                "labels": list(labels),
            }
        
        train_rows = [process_sample(s) for s in train_data]
        train_tok = Dataset.from_list(train_rows)
        
        # Configura LoRA
        lora_cfg = LoraConfig(
            task_type=TaskType.CAUSAL_LM,
            r=config['rank'],
            lora_alpha=config['alpha'],
            lora_dropout=0.05,
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
            bias="none",
        )
        model = get_peft_model(model, lora_cfg)
        
        print(f"  Dataset: {len(train_tok)} amostras")
        print(f"  Modelo: {config['base_model']}")
        print(f"  LoRA: rank={config['rank']}, alpha={config['alpha']}")
        
        # Configura TrainingArguments
        out_dir = Path("data/training") / f"{config['name']}_profile_components"
        out_dir.mkdir(parents=True, exist_ok=True)
        
        training_args = TrainingArguments(
            output_dir=str(out_dir),
            num_train_epochs=config['epochs'],
            per_device_train_batch_size=config['batch_size'],
            gradient_accumulation_steps=2,
            learning_rate=config['lr'],
            warmup_steps=10,
            logging_steps=10,
            save_strategy="no",
            report_to="none",
            use_cpu=True,
            seed=42,
            eval_strategy="no",
            dataloader_num_workers=0,
            remove_unused_columns=False,
            dataloader_pin_memory=False,
            gradient_checkpointing=False,
        )
        
        # Data collator
        def collator(features):
            max_len = max(len(f["input_ids"]) for f in features)
            max_len = ((max_len + 7) // 8) * 8
            pad_id = tokenizer.pad_token_id or 0
            
            batch = {
                "input_ids": [],
                "attention_mask": [],
                "labels": [],
            }
            
            for f in features:
                ids = list(f["input_ids"])
                mask = list(f["attention_mask"])
                lbl = list(f["labels"])
                
                pad_len = max_len - len(ids)
                batch["input_ids"].append(ids + [pad_id] * pad_len)
                batch["attention_mask"].append(mask + [0] * pad_len)
                batch["labels"].append(lbl + [-100] * pad_len)
            
            return {
                "input_ids": torch.tensor(batch["input_ids"], dtype=torch.long),
                "attention_mask": torch.tensor(batch["attention_mask"], dtype=torch.long),
                "labels": torch.tensor(batch["labels"], dtype=torch.long),
            }
        
        # Cria Trainer
        trainer = Trainer(
            model=model,
            args=training_args,
            train_dataset=train_tok,
            data_collator=collator,
        )
        
        # Profile com PyTorch Profiler
        print("\n[PROFILE] Iniciando profiling granular...")
        print(f"  Profiling {config['epochs']} epoch(s) com {len(train_tok)} amostras\n")
        
        # Usa PyTorch Profiler nativo
        with profile(
            activities=[ProfilerActivity.CPU],
            record_shapes=True,
            profile_memory=True,
            with_stack=True,
            with_flops=True,
        ) as prof:
            
            # Profile o treino completo
            with record_function("## training_loop ##"):
                train_start = time.time()
                trainer.train()
                train_duration = time.time() - train_start
        
        # Extrai métricas detalhadas
        print("\n" + "="*80)
        print("📊 MÉTRICAS DETALHADAS POR COMPONENTE")
        print("="*80)
        
        # Top operações por tempo
        print("\n🔝 TOP 20 OPERAÇÕES (por tempo cumulativo)")
        print("-"*80)
        print(prof.key_averages().table(sort_by="cpu_time_total", row_limit=20))
        
        # Top operações por memória
        print("\n💾 TOP 10 OPERAÇÕES (por uso de memória)")
        print("-"*80)
        print(prof.key_averages().table(sort_by="self_cpu_memory_usage", row_limit=10))
        
        # Análise por tipo de operação
        print("\n📈 ANÁLISE POR TIPO DE OPERAÇÃO")
        print("-"*80)
        
        # Agrupa por tipo
        operations = {}
        for evt in prof.key_averages():
            if evt.key and evt.cpu_time_total > 0:
                # Extrai tipo de operação
                op_type = evt.key.split('.')[-1] if '.' in evt.key else evt.key
                
                if op_type not in operations:
                    operations[op_type] = {
                        'count': 0,
                        'total_time': 0,
                        'memory': 0,
                    }
                
                operations[op_type]['count'] += evt.count
                operations[op_type]['total_time'] += evt.cpu_time_total
                operations[op_type]['memory'] += evt.self_cpu_memory_usage
        
        # Ordena por tempo total
        sorted_ops = sorted(operations.items(), key=lambda x: x[1]['total_time'], reverse=True)
        
        for op_name, metrics in sorted_ops[:15]:
            time_ms = metrics['total_time'] / 1000
            memory_mb = metrics['memory'] / 1024 / 1024
            print(f"{op_name:40s} | {time_ms:8.2f}s | {metrics['count']:6d}x | {memory_mb:8.2f} MB")
        
        # Salva relatório completo
        output_dir = Path("telemetry/training_components_profile")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = int(time.time())
        
        # JSON com métricas detalhadas
        json_path = output_dir / f"components_{timestamp}.json"
        
        # Extrai todas as operações para JSON
        all_operations = []
        for evt in prof.key_averages():
            if evt.key and evt.cpu_time_total > 0:
                all_operations.append({
                    'name': evt.key,
                    'count': evt.count,
                    'cpu_time_total': evt.cpu_time_total,
                    'cpu_time_avg': evt.cpu_time_total / evt.count if evt.count > 0 else 0,
                    'cpu_memory_usage': evt.self_cpu_memory_usage,
                    'flops': evt.flops if hasattr(evt, 'flops') else 0,
                })
        
        report = {
            'timestamp': datetime.now().isoformat(),
            'config': config,
            'total_duration_s': train_duration,
            'operations': all_operations,
            'top_operations_by_time': sorted(all_operations, key=lambda x: x['cpu_time_total'], reverse=True)[:30],
            'top_operations_by_memory': sorted(all_operations, key=lambda x: abs(x['cpu_memory_usage']), reverse=True)[:20],
        }
        
        with open(json_path, 'w') as f:
            json.dump(report, f, indent=2)
        
        # TXT legível
        txt_path = output_dir / f"components_{timestamp}.txt"
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("PROFILE GRANULAR DOS COMPONENTES DO TREINO\n")
            f.write("="*80 + "\n\n")
            
            f.write(f"Timestamp: {report['timestamp']}\n")
            f.write(f"Duração total: {train_duration:.2f}s ({train_duration/60:.1f} min)\n\n")
            
            f.write("CONFIGURAÇÃO\n")
            f.write("-"*80 + "\n")
            for k, v in config.items():
                f.write(f"  {k}: {v}\n")
            f.write("\n")
            
            f.write("TOP 30 OPERAÇÕES POR TEMPO\n")
            f.write("-"*80 + "\n")
            for op in report['top_operations_by_time']:
                time_ms = op['cpu_time_total'] / 1000
                f.write(f"{time_ms:8.3f}s  {op['count']:6d}x  {op['name']}\n")
            
            f.write("\n" + "="*80 + "\n")
            f.write("TOP 20 OPERAÇÕES POR MEMÓRIA\n")
            f.write("="*80 + "\n")
            for op in report['top_operations_by_memory']:
                memory_mb = op['cpu_memory_usage'] / 1024 / 1024
                f.write(f"{memory_mb:8.2f} MB  {op['count']:6d}x  {op['name']}\n")
        
        # Exporta Chrome Trace (visualização interativa)
        trace_path = output_dir / f"trace_{timestamp}.json"
        prof.export_chrome_trace(str(trace_path))
        
        print(f"\n[REPORT] JSON salvo: {json_path}")
        print(f"[REPORT] TXT salvo: {txt_path}")
        print(f"[REPORT] Chrome Trace salvo: {trace_path}")
        print(f"\n💡 Visualize o Chrome Trace em: chrome://tracing")
        
        # Identifica gargalos
        print("\n" + "="*80)
        print("🚨 GARGALOS IDENTIFICADOS")
        print("="*80)
        
        bottlenecks = []
        
        # Analisa operações mais lentas
        top_op = report['top_operations_by_time'][0] if report['top_operations_by_time'] else None
        if top_op:
            time_ms = top_op['cpu_time_total'] / 1000
            percent = (top_op['cpu_time_total'] / sum(op['cpu_time_total'] for op in all_operations)) * 100
            
            if percent > 30:
                bottlenecks.append({
                    'type': 'slow_operation',
                    'severity': 'high',
                    'operation': top_op['name'],
                    'time_s': time_ms,
                    'percent': percent,
                    'description': f"Operação '{top_op['name']}' consome {percent:.1f}% do tempo total ({time_ms:.2f}s)",
                    'recommendation': f"Otimize ou substitua a operação '{top_op['name']}'",
                })
        
        # Analisa uso de memória
        top_mem = report['top_operations_by_memory'][0] if report['top_operations_by_memory'] else None
        if top_mem:
            memory_mb = top_mem['cpu_memory_usage'] / 1024 / 1024
            if memory_mb > 500:
                bottlenecks.append({
                    'type': 'high_memory_op',
                    'severity': 'medium',
                    'operation': top_mem['name'],
                    'memory_mb': memory_mb,
                    'description': f"Operação '{top_mem['name']}' usa {memory_mb:.1f} MB de memória",
                    'recommendation': "Reduza batch_size ou use gradient_checkpointing",
                })
        
        if not bottlenecks:
            print("\n✅ Nenhum gargalo crítico identificado nas operações")
        else:
            for b in bottlenecks:
                print(f"\n[{b['severity'].upper()}] {b['description']}")
                print(f"  → {b['recommendation']}")
        
        # Recomendações
        print("\n" + "="*80)
        print("💡 RECOMENDAÇÕES")
        print("="*80)
        
        recommendations = [
            "📊 Visualize o Chrome Trace em chrome://tracing para análise detalhada",
            "🔍 Use PyTorch Profiler com with_flops=True para identificar operações computacionais",
            "⚡ Considere usar modelo quantizado (Q4_K_M) para reduzir tempo de forward pass",
            "🚀 Habilite gradient_checkpointing para reduzir uso de memória",
            "📈 Use tensorboard para visualizar training curves",
        ]
        
        for i, rec in enumerate(recommendations, 1):
            print(f"{i}. {rec}")
        
        print("\n" + "="*80)
        print("📁 ARQUIVOS GERADOS")
        print("="*80)
        print(f"  - {json_path} (métricas detalhadas)")
        print(f"  - {txt_path} (relatório legível)")
        print(f"  - {trace_path} (Chrome Trace - visualize em chrome://tracing)")

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="Profile granular dos componentes do treino")
    parser.add_argument("--name", required=True, help="Nome do adapter")
    parser.add_argument("--data", default=None, help="Caminho do dataset")
    parser.add_argument("--base", default="HuggingFaceTB/SmolLM2-135M-Instruct")
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--max-length", type=int, default=256)
    
    args = parser.parse_args()
    
    config = {
        'name': args.name,
        'data_dir': args.data or f"data/processed/{args.name}",
        'base_model': args.base,
        'epochs': args.epochs,
        'batch_size': args.batch_size,
        'max_length': args.max_length,
        'rank': 8,
        'alpha': 16,
        'lr': 1e-5,
    }
    
    profiler = TrainingComponentProfiler()
    profiler.profile_training_loop(config)

if __name__ == "__main__":
    main()
