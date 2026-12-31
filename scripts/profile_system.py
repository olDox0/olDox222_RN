#!/usr/bin/env python3
"""
Profiling completo do pipeline de treino ORN.
Identifica gargalos em:
- Funções Python (cProfile)
- Uso de memória (memory_profiler)
- Chamadas de sistema (strace-like)
- I/O do disco
- CPU usage
"""
import cProfile
import pstats
import io
import time
import json
import os
import sys
from pathlib import Path
from typing import Dict, Any, List
import psutil
import threading

class TrainingProfiler:
    """Profiler completo para o pipeline de treino."""
    
    def __init__(self, output_dir: str = "telemetry/training_profile"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.metrics: Dict[str, Any] = {
            "phases": {},
            "memory": [],
            "cpu": [],
            "io": [],
            "timeline": []
        }
        self.start_time = None
        self.monitoring = False
        self.monitor_thread = None
        
    def start_monitoring(self):
        """Inicia monitoramento contínuo de recursos do sistema."""
        self.start_time = time.time()
        self.monitoring = True
        
        def monitor():
            process = psutil.Process()
            while self.monitoring:
                try:
                    # Memória
                    mem_info = process.memory_info()
                    self.metrics["memory"].append({
                        "timestamp": time.time() - self.start_time,
                        "rss_mb": mem_info.rss / 1024 / 1024,
                        "vms_mb": mem_info.vms / 1024 / 1024,
                        "percent": process.memory_percent()
                    })
                    
                    # CPU
                    cpu_percent = process.cpu_percent(interval=0.1)
                    self.metrics["cpu"].append({
                        "timestamp": time.time() - self.start_time,
                        "percent": cpu_percent,
                        "threads": process.num_threads()
                    })
                    
                    # I/O
                    try:
                        io_counters = process.io_counters()
                        self.metrics["io"].append({
                            "timestamp": time.time() - self.start_time,
                            "read_mb": io_counters.read_bytes / 1024 / 1024,
                            "write_mb": io_counters.write_bytes / 1024 / 1024
                        })
                    except (psutil.AccessDenied, AttributeError):
                        pass
                    
                    time.sleep(0.5)
                except Exception as e:
                    print(f"[PROFILER] Erro no monitoramento: {e}")
                    break
        
        self.monitor_thread = threading.Thread(target=monitor, daemon=True)
        self.monitor_thread.start()
    
    def stop_monitoring(self):
        """Para o monitoramento."""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=2)
    
    def profile_phase(self, phase_name: str, func, *args, **kwargs):
        """Profile uma fase específica do treino."""
        print(f"\n{'='*60}")
        print(f"[PROFILER] Fase: {phase_name}")
        print(f"{'='*60}")
        
        # cProfile
        profiler = cProfile.Profile()
        profiler.enable()
        
        start_time = time.time()
        result = func(*args, **kwargs)
        elapsed = time.time() - start_time
        
        profiler.disable()
        
        # Captura estatísticas
        s = io.StringIO()
        ps = pstats.Stats(profiler, stream=s)
        ps.sort_stats('cumulative')
        ps.print_stats(30)  # Top 30 funções
        
        # Salva métricas
        self.metrics["phases"][phase_name] = {
            "elapsed_s": elapsed,
            "profile": s.getvalue(),
            "top_functions": self._extract_top_functions(profiler)
        }
        
        # Timeline
        self.metrics["timeline"].append({
            "phase": phase_name,
            "start": start_time - self.start_time if self.start_time else 0,
            "end": time.time() - self.start_time if self.start_time else 0,
            "duration": elapsed
        })
        
        print(f"[PROFILER] {phase_name}: {elapsed:.2f}s")
        
        return result
    
    def _extract_top_functions(self, profiler: cProfile.Profile) -> List[Dict]:
        """Extrai top funções do profiler."""
        s = io.StringIO()
        ps = pstats.Stats(profiler, stream=s)
        ps.sort_stats('cumulative')
        
        # CORREÇÃO: converter dict_items para lista antes de fatiar
        top_funcs = []
        stats_items = list(ps.sort_stats('cumulative').stats.items())[:20]
        
        for func in stats_items:
            (filename, line, name), (cc, nc, tt, ct, callers) = func
            top_funcs.append({
                "function": name,
                "file": filename,
                "line": line,
                "calls": nc,
                "total_time": tt,
                "cumulative_time": ct
            })
        
        return top_funcs
    
    def save_report(self):
        """Salva relatório completo."""
        self.stop_monitoring()
        
        # Relatório JSON
        report_path = self.output_dir / f"profile_{int(time.time())}.json"
        with open(report_path, 'w') as f:
            json.dump(self.metrics, f, indent=2)
        
        # Relatório legível
        readable_path = self.output_dir / f"profile_{int(time.time())}.txt"
        with open(readable_path, 'w') as f:
            f.write("=" * 80 + "\n")
            f.write("RELATÓRIO DE PROFILING - TREINO ORN\n")
            f.write("=" * 80 + "\n\n")
            
            # Fases
            f.write("FASES DO TREINO\n")
            f.write("-" * 80 + "\n")
            for phase, data in self.metrics["phases"].items():
                f.write(f"\n{phase}: {data['elapsed_s']:.2f}s\n")
                f.write("\nTop 10 funções:\n")
                for func in data["top_functions"][:10]:
                    f.write(f"  {func['function']:40s} {func['cumulative_time']:8.3f}s ({func['calls']} calls)\n")
                f.write("\nProfile completo:\n")
                f.write(data["profile"])
                f.write("\n")
            
            # Memória
            f.write("\n" + "=" * 80 + "\n")
            f.write("USO DE MEMÓRIA\n")
            f.write("-" * 80 + "\n")
            if self.metrics["memory"]:
                max_mem = max(m["rss_mb"] for m in self.metrics["memory"])
                avg_mem = sum(m["rss_mb"] for m in self.metrics["memory"]) / len(self.metrics["memory"])
                f.write(f"Pico de memória: {max_mem:.1f} MB\n")
                f.write(f"Média de memória: {avg_mem:.1f} MB\n")
            
            # CPU
            f.write("\n" + "=" * 80 + "\n")
            f.write("USO DE CPU\n")
            f.write("-" * 80 + "\n")
            if self.metrics["cpu"]:
                max_cpu = max(c["percent"] for c in self.metrics["cpu"])
                avg_cpu = sum(c["percent"] for c in self.metrics["cpu"]) / len(self.metrics["cpu"])
                f.write(f"Pico de CPU: {max_cpu:.1f}%\n")
                f.write(f"Média de CPU: {avg_cpu:.1f}%\n")
            
            # Timeline
            f.write("\n" + "=" * 80 + "\n")
            f.write("TIMELINE\n")
            f.write("-" * 80 + "\n")
            for event in self.metrics["timeline"]:
                f.write(f"{event['phase']:30s} {event['duration']:8.2f}s\n")
        
        print(f"\n[PROFILER] Relatório salvo em:")
        print(f"  JSON: {report_path}")
        print(f"  TXT:  {readable_path}")
        
        return report_path, readable_path


def profile_training_pipeline():
    """Profile o pipeline completo de treino."""
    profiler = TrainingProfiler()
    profiler.start_monitoring()
    
    try:
        # Importa módulos do treino
        from engine.training.train import TrainConfig, train_lora
        from engine.training.dataset import DatasetBuilder
        from datasets import load_dataset
        
        # Fase 1: Carregamento do dataset
        def load_dataset_phase():
            print("\n[FASE 1] Carregando dataset...")
            train_path = Path("data/processed/python_format_v1/train.jsonl")
            val_path = Path("data/processed/python_format_v1/val.jsonl")
            
            if not train_path.exists():
                raise FileNotFoundError(f"Dataset não encontrado: {train_path}")
            
            train_data = load_dataset("json", data_files=str(train_path), split="train")
            val_data = load_dataset("json", data_files=str(val_path), split="train") if val_path.exists() else None
            return train_data, val_data
        
        train_data, val_data = profiler.profile_phase(
            "load_dataset",
            load_dataset_phase
        )
        
        # Fase 2: Tokenização
        def tokenize_phase():
            print("\n[FASE 2] Tokenizando...")
            from transformers import AutoTokenizer
            tokenizer = AutoTokenizer.from_pretrained("HuggingFaceTB/SmolLM2-135M-Instruct")
            
            tokenized = []
            for sample in train_data[:100]:  # Amostra para profiling
                text = sample["messages"][0]["content"]
                tokens = tokenizer(text, truncation=True, max_length=384)
                tokenized.append(tokens)
            
            return tokenized
        
        tokenized_data = profiler.profile_phase(
            "tokenization",
            tokenize_phase
        )
        
        # Fase 3: Carregamento do modelo
        def load_model_phase():
            print("\n[FASE 3] Carregando modelo...")
            from transformers import AutoModelForCausalLM
            model = AutoModelForCausalLM.from_pretrained(
                "HuggingFaceTB/SmolLM2-135M-Instruct",
                torch_dtype="float32"
            )
            return model
        
        model = profiler.profile_phase(
            "load_model",
            load_model_phase
        )
        
        # Fase 4: Configuração LoRA
        def setup_lora_phase():
            print("\n[FASE 4] Configurando LoRA...")
            from peft import LoraConfig, get_peft_model
            
            lora_config = LoraConfig(
                r=16,
                lora_alpha=32,
                target_modules=["q_proj", "v_proj"],
                lora_dropout=0.1,
                bias="none",
                task_type="CAUSAL_LM"
            )
            
            model_with_lora = get_peft_model(model, lora_config)
            return model_with_lora
        
        model_with_lora = profiler.profile_phase(
            "setup_lora",
            setup_lora_phase
        )
        
        # Fase 5: Treino (1 epoch, batch pequeno para profiling)
        def training_phase():
            print("\n[FASE 5] Treinando (1 epoch)...")
            config = TrainConfig(
                name="profile_test",
                data_dir=Path("data/processed/python_format_v1"),
                base_model="HuggingFaceTB/SmolLM2-135M-Instruct",
                rank=16,
                alpha=32,
                epochs=1,
                batch_size=1,
                max_length=256,
                lr=1e-5,
                patience=1
            )
            
            result = train_lora(config)
            return result
        
        train_result = profiler.profile_phase(
            "training_1epoch",
            training_phase
        )
        
    except Exception as e:
        print(f"\n[PROFILER] Erro durante profiling: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        # Salva relatório
        profiler.save_report()


if __name__ == "__main__":
    profile_training_pipeline()
