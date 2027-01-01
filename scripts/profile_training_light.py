#!/usr/bin/env python3
"""
Profile leve do loop de treino (amostragem).
Profile apenas algumas iterações para identificar gargalos sem travar o sistema.

Uso:
    python scripts/profile_training_light.py --name python_format_v1 --samples 10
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

class TrainingLightProfiler:
    """Profile leve por amostragem."""
    
    def __init__(self):
        self.process = psutil.Process()
        self.samples_data = []
        self.monitoring = False
    
    def monitor_resources(self, duration_s=1.0):
        """Monitora recursos por um período."""
        samples = []
        start = time.time()
        
        while time.time() - start < duration_s:
            try:
                cpu = self.process.cpu_percent(interval=0.1)
                mem = self.process.memory_info().rss / 1024 / 1024
                io_counters = self.process.io_counters()
                
                samples.append({
                    'timestamp': time.time(),
                    'cpu_percent': cpu,
                    'memory_mb': mem,
                    'disk_read_mb': io_counters.read_bytes / 1024 / 1024,
                    'disk_write_mb': io_counters.write_bytes / 1024 / 1024,
                })
                time.sleep(0.1)
            except:
                break
        
        return samples
    
    def profile_training_loop(self, config, num_samples=10):
        """Profile o loop de treino por amostragem."""
        print("="*80)
        print("🔍 PROFILE LEVE DO TREINO (AMOSTRAGEM)")
        print("="*80)
        
        # Importa módulos
        from datasets import load_dataset, Dataset
        from transformers import AutoTokenizer, AutoModelForCausalLM, Trainer, TrainingArguments
        from peft import LoraConfig, get_peft_model, TaskType
        import torch
        
        # Setup
        print("\n[SETUP] Carregando dados e modelo...")
        
        train_path = Path(config['data_dir']) / "train.jsonl"
        train_data = load_dataset("json", data_files=str(train_path), split="train")
        
        tokenizer = AutoTokenizer.from_pretrained(config['base_model'])
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        
        model = AutoModelForCausalLM.from_pretrained(
            config['base_model'],
            torch_dtype=torch.float32
        )
        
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
        
        # CORREÇÃO: Usa .select() do HuggingFace Dataset
        num_to_process = min(num_samples * 2, len(train_data))
        train_subset = train_data.select(range(num_to_process))
        train_rows = [process_sample(s) for s in train_subset]
        train_tok = Dataset.from_list(train_rows)
        
        lora_cfg = LoraConfig(
            task_type=TaskType.CAUSAL_LM,
            r=config['rank'],
            lora_alpha=config['alpha'],
            lora_dropout=0.05,
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
            bias="none",
        )
        model = get_peft_model(model, lora_cfg)
        
        print(f"  Dataset: {len(train_tok)} amostras (amostragem)")
        print(f"  Modelo: {config['base_model']}")
        
        # Configura TrainingArguments
        out_dir = Path("data/training") / f"{config['name']}_profile_light"
        out_dir.mkdir(parents=True, exist_ok=True)
        
        training_args = TrainingArguments(
            output_dir=str(out_dir),
            num_train_epochs=1,
            per_device_train_batch_size=config['batch_size'],
            gradient_accumulation_steps=1,
            learning_rate=config['lr'],
            warmup_steps=2,
            logging_steps=1,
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
        
        trainer = Trainer(
            model=model,
            args=training_args,
            train_dataset=train_tok,
            data_collator=collator,
        )
        
        # Profile por amostragem
        print(f"\n[PROFILE] Iniciando profiling leve ({num_samples} iterações)...")
        
        step_times = []
        step_metrics = []
        
        # Profile cada step individualmente
        for step in range(num_samples):
            print(f"\n  Step {step+1}/{num_samples}...")
            
            # Monitora recursos durante o step
            step_start = time.time()
            
            # Profile com cProfile
            profiler = cProfile.Profile()
            profiler.enable()
            
            # Executa um step de treino
            trainer.train()
            
            profiler.disable()
            step_duration = time.time() - step_start
            
            # Monitora recursos após o step
            resources = self.monitor_resources(0.5)
            
            step_times.append(step_duration)
            
            if resources:
                cpu_avg = sum(r['cpu_percent'] for r in resources) / len(resources)
                mem_peak = max(r['memory_mb'] for r in resources)
                step_metrics.append({
                    'step': step + 1,
                    'duration_s': step_duration,
                    'cpu_avg': cpu_avg,
                    'memory_peak_mb': mem_peak,
                })
            
            print(f"    Duração: {step_duration:.2f}s | CPU: {cpu_avg:.1f}% | Mem: {mem_peak:.1f} MB")
            
            # Extrai top funções deste step
            s = io.StringIO()
            ps = pstats.Stats(profiler, stream=s)
            ps.sort_stats('cumulative')
            ps.print_stats(10)
            
            if step == 0:  # Salva apenas o primeiro step detalhado
                top_funcs = []
                for line in s.getvalue().split('\n')[7:17]:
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
                
                self.samples_data.append({
                    'step': step + 1,
                    'duration_s': step_duration,
                    'top_functions': top_funcs,
                })
        
        # Calcula estatísticas
        avg_step_time = sum(step_times) / len(step_times) if step_times else 0
        avg_cpu = sum(m['cpu_avg'] for m in step_metrics) / len(step_metrics) if step_metrics else 0
        avg_mem = sum(m['memory_peak_mb'] for m in step_metrics) / len(step_metrics) if step_metrics else 0
        
        print("\n" + "="*80)
        print("📊 ESTATÍSTICAS DO TREINO")
        print("="*80)
        print(f"\nTempo médio por step: {avg_step_time:.2f}s")
        print(f"CPU média: {avg_cpu:.1f}%")
        print(f"Memória média: {avg_mem:.1f} MB")
        
        # Identifica gargalos
        bottlenecks = []
        
        if avg_step_time > 5.0:
            bottlenecks.append({
                'type': 'slow_step',
                'severity': 'high',
                'description': f"Step lento ({avg_step_time:.2f}s)",
                'recommendation': "Reduza max_length ou use modelo menor",
            })
        
        if avg_cpu < 50:
            bottlenecks.append({
                'type': 'cpu_underutilized',
                'severity': 'medium',
                'description': f"CPU subutilizada ({avg_cpu:.1f}%)",
                'recommendation': "Aumente batch_size ou num_workers",
            })
        
        if avg_mem > 2000:
            bottlenecks.append({
                'type': 'high_memory',
                'severity': 'medium',
                'description': f"Memória alta ({avg_mem:.1f} MB)",
                'recommendation': "Reduza batch_size ou max_length",
            })
        
        # Salva relatório
        output_dir = Path("telemetry/training_light_profile")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = int(time.time())
        
        # JSON
        json_path = output_dir / f"light_{timestamp}.json"
        report = {
            'timestamp': datetime.now().isoformat(),
            'config': config,
            'num_samples': num_samples,
            'avg_step_time_s': avg_step_time,
            'avg_cpu_percent': avg_cpu,
            'avg_memory_mb': avg_mem,
            'step_times': step_times,
            'step_metrics': step_metrics,
            'detailed_samples': self.samples_data,
            'bottlenecks': bottlenecks,
        }
        
        with open(json_path, 'w') as f:
            json.dump(report, f, indent=2)
        
        # TXT
        txt_path = output_dir / f"light_{timestamp}.txt"
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("PROFILE LEVE DO TREINO (AMOSTRAGEM)\n")
            f.write("="*80 + "\n\n")
            
            f.write(f"Timestamp: {report['timestamp']}\n")
            f.write(f"Amostras: {num_samples}\n\n")
            
            f.write("ESTATÍSTICAS\n")
            f.write("-"*80 + "\n")
            f.write(f"Tempo médio por step: {avg_step_time:.2f}s\n")
            f.write(f"CPU média: {avg_cpu:.1f}%\n")
            f.write(f"Memória média: {avg_mem:.1f} MB\n\n")
            
            f.write("TEMPOS POR STEP\n")
            f.write("-"*80 + "\n")
            for i, t in enumerate(step_times, 1):
                f.write(f"  Step {i}: {t:.2f}s\n")
            
            if self.samples_data:
                f.write("\n" + "="*80 + "\n")
                f.write("TOP FUNÇÕES (Step 1)\n")
                f.write("="*80 + "\n")
                for func in self.samples_data[0]['top_functions']:
                    f.write(f"{func['cumtime']:8.3f}s  {func['ncalls']:>8}  {func['filename']}\n")
            
            f.write("\n" + "="*80 + "\n")
            f.write("GARGALOS IDENTIFICADOS\n")
            f.write("="*80 + "\n\n")
            
            if not bottlenecks:
                f.write("✅ Nenhum gargalo crítico identificado\n")
            else:
                for b in bottlenecks:
                    f.write(f"[{b['severity'].upper()}] {b['description']}\n")
                    f.write(f"  → {b['recommendation']}\n\n")
        
        print(f"\n[REPORT] JSON salvo: {json_path}")
        print(f"[REPORT] TXT salvo: {txt_path}")
        
        # Resumo
        print("\n" + "="*80)
        print("📊 RESUMO")
        print("="*80)
        print(f"\nTempo médio por step: {avg_step_time:.2f}s")
        print(f"CPU média: {avg_cpu:.1f}%")
        print(f"Memória média: {avg_mem:.1f} MB")
        
        if bottlenecks:
            print(f"\nGargalos: {len(bottlenecks)}")
            for b in bottlenecks:
                print(f"  - [{b['severity'].upper()}] {b['description']}")
        else:
            print("\n✅ Nenhum gargalo crítico identificado")

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="Profile leve do treino (amostragem)")
    parser.add_argument("--name", required=True, help="Nome do adapter")
    parser.add_argument("--data", default=None, help="Caminho do dataset")
    parser.add_argument("--base", default="HuggingFaceTB/SmolLM2-135M-Instruct")
    parser.add_argument("--samples", type=int, default=10, help="Número de amostras")
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--max-length", type=int, default=256)
    
    args = parser.parse_args()
    
    config = {
        'name': args.name,
        'data_dir': args.data or f"data/processed/{args.name}",
        'base_model': args.base,
        'batch_size': args.batch_size,
        'max_length': args.max_length,
        'rank': 8,
        'alpha': 16,
        'lr': 1e-5,
    }
    
    profiler = TrainingLightProfiler()
    profiler.profile_training_loop(config, num_samples=args.samples)

if __name__ == "__main__":
    main()
