#!/usr/bin/env python3
"""
Profile do LOOP DE TREINO real (não só setup).
Mede forward/backward pass, data loading, gradient updates.

Uso:
    python scripts/profile_training_loop.py --name python_format_v1
"""
import cProfile
import pstats
import io
import time
import json
import psutil
from pathlib import Path
from datetime import datetime
import threading

class TrainingLoopProfiler:
    """Profile específico do loop de treino."""
    
    def __init__(self):
        self.process = psutil.Process()
        self.metrics = {
            'setup': {},
            'training_loop': {},
            'per_epoch': [],
            'per_step': [],
        }
        self.monitoring = False
        self.samples = []
    
    def start_monitoring(self):
        """Inicia monitoramento contínuo."""
        self.monitoring = True
        self.samples = []
        
        def monitor():
            while self.monitoring:
                try:
                    cpu = self.process.cpu_percent(interval=0.1)
                    mem = self.process.memory_info().rss / 1024 / 1024
                    io_counters = self.process.io_counters()
                    
                    self.samples.append({
                        'timestamp': time.time(),
                        'cpu_percent': cpu,
                        'memory_mb': mem,
                        'disk_read_mb': io_counters.read_bytes / 1024 / 1024,
                        'disk_write_mb': io_counters.write_bytes / 1024 / 1024,
                    })
                    time.sleep(0.5)
                except:
                    break
        
        self.thread = threading.Thread(target=monitor, daemon=True)
        self.thread.start()
    
    def stop_monitoring(self):
        """Para monitoramento."""
        self.monitoring = False
        if hasattr(self, 'thread'):
            self.thread.join(timeout=2)
        
        if not self.samples:
            return {}
        
        cpu_values = [s['cpu_percent'] for s in self.samples]
        mem_values = [s['memory_mb'] for s in self.samples]
        
        return {
            'duration_s': self.samples[-1]['timestamp'] - self.samples[0]['timestamp'],
            'cpu_avg': sum(cpu_values) / len(cpu_values),
            'cpu_max': max(cpu_values),
            'memory_avg': sum(mem_values) / len(mem_values),
            'memory_peak': max(mem_values),
            'disk_read_total': self.samples[-1]['disk_read_mb'] - self.samples[0]['disk_read_mb'],
            'disk_write_total': self.samples[-1]['disk_write_mb'] - self.samples[0]['disk_write_mb'],
        }
    
    def profile_training_loop(self, config):
        """Profile o loop de treino completo."""
        print("="*80)
        print("🔍 PROFILE DO LOOP DE TREINO")
        print("="*80)
        
        # Importa módulos
        from engine.training.train import TrainConfig, train_lora
        from datasets import load_dataset
        from transformers import AutoTokenizer, AutoModelForCausalLM, Trainer, TrainingArguments
        from peft import LoraConfig, get_peft_model, TaskType
        import torch
        
        # Fase 1: Setup
        print("\n[FASE 1] Setup (carregamento)...")
        self.start_monitoring()
        setup_start = time.time()
        
        # Carrega dataset
        train_path = Path(config['data_dir']) / "train.jsonl"
        val_path = Path(config['data_dir']) / "val.jsonl"
        train_data = load_dataset("json", data_files=str(train_path), split="train")
        val_data = load_dataset("json", data_files=str(val_path), split="train") if val_path.exists() else None
        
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
        
        from datasets import Dataset
        train_rows = [process_sample(s) for s in train_data]
        train_tok = Dataset.from_list(train_rows)
        
        val_tok = None
        if val_data:
            val_rows = [process_sample(s) for s in val_data]
            val_tok = Dataset.from_list(val_rows)
        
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
        
        setup_duration = time.time() - setup_start
        setup_metrics = self.stop_monitoring()
        
        print(f"  Setup completo em {setup_duration:.2f}s")
        print(f"  CPU: {setup_metrics['cpu_avg']:.1f}% avg")
        print(f"  Memória: {setup_metrics['memory_peak']:.1f} MB peak")
        
        self.metrics['setup'] = {
            'duration_s': setup_duration,
            **setup_metrics
        }
        
        # Fase 2: Loop de treino
        print("\n[FASE 2] Loop de treino...")
        self.start_monitoring()
        
        # Configura TrainingArguments
        out_dir = Path("data/training") / f"{config['name']}_profile"
        out_dir.mkdir(parents=True, exist_ok=True)
        
        total_steps = (len(train_tok) // config['batch_size']) * config['epochs']
        warmup_steps = int(total_steps * 0.03)
        
        training_args = TrainingArguments(
            output_dir=str(out_dir),
            num_train_epochs=config['epochs'],
            per_device_train_batch_size=config['batch_size'],
            gradient_accumulation_steps=2,
            learning_rate=config['lr'],
            warmup_steps=warmup_steps,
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
            logging_first_step=False,
            logging_strategy="steps",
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
        
        # Profile cProfile do treino
        profiler = cProfile.Profile()
        profiler.enable()
        
        train_start = time.time()
        train_output = trainer.train()
        train_duration = time.time() - train_start
        
        profiler.disable()
        train_metrics = self.stop_monitoring()
        
        print(f"  Treino completo em {train_duration:.2f}s ({train_duration/60:.1f} min)")
        print(f"  CPU: {train_metrics['cpu_avg']:.1f}% avg, {train_metrics['cpu_max']:.1f}% max")
        print(f"  Memória: {train_metrics['memory_peak']:.1f} MB peak")
        print(f"  Disco: {train_metrics['disk_read_total']:.1f} MB read, {train_metrics['disk_write_total']:.1f} MB write")
        
        self.metrics['training_loop'] = {
            'duration_s': train_duration,
            **train_metrics
        }
        
        # Extrai top funções do cProfile
        s = io.StringIO()
        ps = pstats.Stats(profiler, stream=s)
        ps.sort_stats('cumulative')
        ps.print_stats(30)
        
        top_funcs = []
        for line in s.getvalue().split('\n')[7:37]:
            if not line.strip():
                continue
            parts = line.split()
            if len(parts) >= 6:
                try:
                    top_funcs.append({
                        'ncalls': parts[0],
                        'tottime': float(parts[1]),
                        'percall': float(parts[2]),
                        'cumtime': float(parts[3]),
                        'percall_cum': float(parts[4]),
                        'filename': ' '.join(parts[5:]),
                    })
                except (ValueError, IndexError):
                    continue
        
        self.metrics['top_functions'] = top_funcs
        
        # Identifica gargalos
        bottlenecks = []
        
        # Gargalo 1: CPU subutilizada no treino
        if train_metrics['cpu_avg'] < 70:
            bottlenecks.append({
                'type': 'cpu_underutilized',
                'severity': 'high',
                'description': f"CPU subutilizada ({train_metrics['cpu_avg']:.1f}% avg) durante o treino",
                'recommendation': "Aumente num_workers no DataLoader ou use batch_size maior",
            })
        
        # Gargalo 2: Memória alta
        if train_metrics['memory_peak'] > 4000:
            bottlenecks.append({
                'type': 'high_memory',
                'severity': 'medium',
                'description': f"Memória alta ({train_metrics['memory_peak']:.1f} MB peak)",
                'recommendation': "Reduza batch_size ou habilite gradient_checkpointing",
            })
        
        # Gargalo 3: I/O intenso
        if train_metrics['disk_write_total'] > 500:
            bottlenecks.append({
                'type': 'high_io',
                'severity': 'medium',
                'description': f"I/O de escrita intenso ({train_metrics['disk_write_total']:.1f} MB)",
                'recommendation': "Aumente save_steps ou desabilite logging frequente",
            })
        
        # Gargalo 4: Treino lento
        if train_duration > 600:  # 10 min
            bottlenecks.append({
                'type': 'slow_training',
                'severity': 'high',
                'description': f"Treino lento ({train_duration:.1f}s = {train_duration/60:.1f} min)",
                'recommendation': "Use fp16, gradient_checkpointing, ou hardware com GPU",
            })
        
        self.metrics['bottlenecks'] = bottlenecks
        
        # Gera recomendações
        recommendations = []
        for b in bottlenecks:
            recommendations.append(f"⚡ {b['recommendation']}")
        
        recommendations.extend([
            "📊 Use tensorboard para visualizar training curves",
            "🔧 Execute com ORN_DEBUG=1 para logs detalhados",
            "⚡ Considere usar modelo quantizado (Q4_K_M)",
        ])
        
        self.metrics['recommendations'] = recommendations
        
        # Salva relatório
        output_dir = Path("telemetry/training_loop_profile")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = int(time.time())
        
        # JSON
        json_path = output_dir / f"profile_{timestamp}.json"
        with open(json_path, 'w') as f:
            json.dump(self.metrics, f, indent=2)
        
        # TXT
        txt_path = output_dir / f"profile_{timestamp}.txt"
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("PROFILE DO LOOP DE TREINO\n")
            f.write("="*80 + "\n\n")
            
            f.write(f"Timestamp: {datetime.now().isoformat()}\n")
            f.write(f"Setup: {self.metrics['setup']['duration_s']:.2f}s\n")
            f.write(f"Treino: {self.metrics['training_loop']['duration_s']:.2f}s ({self.metrics['training_loop']['duration_s']/60:.1f} min)\n")
            f.write(f"Total: {self.metrics['setup']['duration_s'] + self.metrics['training_loop']['duration_s']:.2f}s\n\n")
            
            f.write("MÉTRICAS DO TREINO\n")
            f.write("-"*80 + "\n")
            f.write(f"CPU: {self.metrics['training_loop']['cpu_avg']:.1f}% avg, {self.metrics['training_loop']['cpu_max']:.1f}% max\n")
            f.write(f"Memória: {self.metrics['training_loop']['memory_peak']:.1f} MB peak\n")
            f.write(f"Disco: {self.metrics['training_loop']['disk_read_total']:.1f} MB read, {self.metrics['training_loop']['disk_write_total']:.1f} MB write\n\n")
            
            f.write("TOP 20 FUNÇÕES (por tempo cumulativo)\n")
            f.write("-"*80 + "\n")
            for func in self.metrics['top_functions'][:20]:
                f.write(f"{func['cumtime']:8.3f}s  {func['ncalls']:>8}  {func['filename']}\n")
            
            f.write("\n" + "="*80 + "\n")
            f.write("GARGALOS IDENTIFICADOS\n")
            f.write("="*80 + "\n\n")
            
            for b in bottlenecks:
                f.write(f"[{b['severity'].upper()}] {b['description']}\n")
                f.write(f"  → {b['recommendation']}\n\n")
            
            f.write("="*80 + "\n")
            f.write("RECOMENDAÇÕES\n")
            f.write("="*80 + "\n\n")
            
            for i, rec in enumerate(recommendations, 1):
                f.write(f"{i}. {rec}\n")
        
        print(f"\n[REPORT] JSON salvo: {json_path}")
        print(f"[REPORT] TXT salvo: {txt_path}")
        
        # Resumo
        print("\n" + "="*80)
        print("📊 RESUMO")
        print("="*80)
        print(f"\nSetup: {self.metrics['setup']['duration_s']:.2f}s")
        print(f"Treino: {self.metrics['training_loop']['duration_s']:.2f}s ({self.metrics['training_loop']['duration_s']/60:.1f} min)")
        print(f"Total: {self.metrics['setup']['duration_s'] + self.metrics['training_loop']['duration_s']:.2f}s")
        
        print(f"\nGargalos: {len(bottlenecks)}")
        for b in bottlenecks:
            print(f"  - [{b['severity'].upper()}] {b['description']}")
        
        print(f"\nRecomendações: {len(recommendations)}")
        for rec in recommendations[:5]:
            print(f"  {rec}")

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="Profile do loop de treino")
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
    
    profiler = TrainingLoopProfiler()
    profiler.profile_training_loop(config)

if __name__ == "__main__":
    main()
