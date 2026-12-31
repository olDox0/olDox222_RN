#!/usr/bin/env python3
"""
Otimização automática baseada em resultados de profiling.
Aplica configurações recomendadas automaticamente.
"""
import json
import sys
from pathlib import Path
from typing import Dict, List

class TrainingOptimizer:
    """Otimiza configurações de treino baseado em profiling."""
    
    def __init__(self, profile_dir: str = "telemetry"):
        self.profile_dir = Path(profile_dir)
        self.config_updates = {}
        self.warnings = []
        
    def analyze_and_optimize(self):
        """Analisa perfis e gera otimizações."""
        
        print("=" * 80)
        print("OTIMIZAÇÃO AUTOMÁTICA DE TREINO")
        print("=" * 80)
        
        # Analisa quick profile
        quick_files = list(self.profile_dir.glob("quick_profile/quick_profile_*.txt"))
        if not quick_files:
            print("❌ Nenhum quick profile encontrado")
            print("   Execute: python scripts/quick_profile.py")
            return False
        
        latest_quick = max(quick_files, key=lambda p: p.stat().st_mtime)
        print(f"\n📊 Analisando: {latest_quick}")
        
        # Extrai tempos
        content = latest_quick.read_text()
        times = self._extract_times(content)
        
        # Analisa system profile
        system_files = list(self.profile_dir.glob("system_profile/system_profile_*.json"))
        system_metrics = {}
        
        if system_files:
            latest_system = max(system_files, key=lambda p: p.stat().st_mtime)
            print(f"💻 Analisando: {latest_system}")
            
            with open(latest_system) as f:
                data = json.load(f)
            system_metrics = self._extract_system_metrics(data)
        
        # Gera otimizações
        print("\n🔧 Gerando otimizações...")
        self._optimize_dataset(times)
        self._optimize_model(times)
        self._optimize_memory(system_metrics)
        self._optimize_cpu(system_metrics)
        self._optimize_io(system_metrics)
        
        # Aplica otimizações
        if self.config_updates:
            self._apply_optimizations()
        else:
            print("\n✅ Nenhuma otimização necessária")
        
        return True
    
    def _extract_times(self, content: str) -> Dict[str, float]:
        """Extrai tempos do quick profile."""
        times = {}
        for line in content.split('\n'):
            if ':' in line and 's' in line:
                parts = line.split(':')
                if len(parts) == 2:
                    phase = parts[0].strip()
                    try:
                        time_str = parts[1].strip().split('s')[0]
                        times[phase] = float(time_str)
                    except (ValueError, IndexError):
                        pass
        return times
    
    def _extract_system_metrics(self, data: Dict) -> Dict:
        """Extrai métricas do system profile."""
        metrics = {}
        
        if data.get("memory_detail"):
            metrics["peak_memory_gb"] = max(m["used_gb"] for m in data["memory_detail"])
            metrics["max_swap_percent"] = max(m["swap_percent"] for m in data["memory_detail"])
        
        if data.get("cpu_per_core"):
            metrics["avg_cpu_percent"] = sum(c["total"] for c in data["cpu_per_core"]) / len(data["cpu_per_core"])
        
        if data.get("disk_io") and len(data["disk_io"]) >= 2:
            first = data["disk_io"][0]
            last = data["disk_io"][-1]
            duration = last["timestamp"] - first["timestamp"]
            if duration > 0:
                metrics["read_rate_mb_s"] = (last["read_mb"] - first["read_mb"]) / duration
                metrics["write_rate_mb_s"] = (last["write_mb"] - first["write_mb"]) / duration
        
        return metrics
    
    def _optimize_dataset(self, times: Dict):
        """Otimiza carregamento de dataset."""
        if times.get("dataset", 0) > 30:
            print("\n📊 Dataset lento detectado")
            self.config_updates["dataset_optimization"] = {
                "action": "pre_tokenize",
                "reason": f"Tempo de carregamento: {times['dataset']:.2f}s (> 30s)",
                "steps": [
                    "1. Tokenize dataset e salve em disco",
                    "2. Use load_from_disk() nas próximas execuções",
                    "3. Considere streaming para datasets muito grandes"
                ]
            }
            self.warnings.append("Dataset lento: pré-processe e salve tokenizado")
    
    def _optimize_model(self, times: Dict):
        """Otimiza carregamento de modelo."""
        if times.get("model", 0) > 60:
            print("\n🤖 Modelo lento detectado")
            self.config_updates["model_optimization"] = {
                "action": "use_quantized",
                "reason": f"Tempo de carregamento: {times['model']:.2f}s (> 60s)",
                "steps": [
                    "1. Use modelo quantizado (Q4_K_M)",
                    "2. Habilite device_map='auto' para distribuir CPU/GPU",
                    "3. Considere modelo menor (SmolLM2-135M)"
                ]
            }
            self.warnings.append("Modelo lento: use versão quantizada")
    
    def _optimize_memory(self, metrics: Dict):
        """Otimiza uso de memória."""
        if metrics.get("peak_memory_gb", 0) > 8:
            print("\n💾 Uso de memória alto detectado")
            self.config_updates["memory_optimization"] = {
                "action": "reduce_batch",
                "reason": f"Pico de memória: {metrics['peak_memory_gb']:.1f}GB (> 8GB)",
                "steps": [
                    "1. Reduza batch_size para 1",
                    "2. Aumente gradient_accumulation_steps para 4",
                    "3. Habilite gradient_checkpointing=True",
                    "4. Reduza max_length (384 → 256)"
                ]
            }
            self.warnings.append("Memória alta: reduza batch_size")
        
        if metrics.get("max_swap_percent", 0) > 20:
            print("\n🔄 Swap alto detectado")
            self.config_updates["swap_optimization"] = {
                "action": "free_memory",
                "reason": f"Swap máximo: {metrics['max_swap_percent']:.1f}% (> 20%)",
                "steps": [
                    "1. Feche outros programas",
                    "2. Reduza batch_size",
                    "3. Use modelo menor",
                    "4. Considere aumentar RAM"
                ]
            }
            self.warnings.append("Swap alto: libere memória")
    
    def _optimize_cpu(self, metrics: Dict):
        """Otimiza uso de CPU."""
        if metrics.get("avg_cpu_percent", 0) > 80:
            print("\n🔥 CPU saturada detectada")
            self.config_updates["cpu_optimization"] = {
                "action": "parallelize",
                "reason": f"CPU média: {metrics['avg_cpu_percent']:.1f}% (> 80%)",
                "steps": [
                    "1. Aumente num_workers no DataLoader",
                    "2. Use torch.compile() (PyTorch 2.0+)",
                    "3. Considere treinar em máquina com GPU",
                    "4. Otimize código com vectorization"
                ]
            }
            self.warnings.append("CPU saturada: paralelize ou use GPU")
    
    def _optimize_io(self, metrics: Dict):
        """Otimiza I/O do disco."""
        read_rate = metrics.get("read_rate_mb_s", 0)
        write_rate = metrics.get("write_rate_mb_s", 0)
        
        if read_rate > 100 or write_rate > 100:
            print("\n💿 I/O alto detectado")
            self.config_updates["io_optimization"] = {
                "action": "reduce_io",
                "reason": f"I/O: leitura={read_rate:.1f}MB/s, escrita={write_rate:.1f}MB/s",
                "steps": [
                    "1. Use SSD/NVMe em vez de HDD",
                    "2. Mova dataset para RAM",
                    "3. Reduza save_steps (500 → 1000)",
                    "4. Desabilite logging frequente",
                    "5. Use fewer checkpoints"
                ]
            }
            self.warnings.append("I/O alto: use SSD ou reduza escritas")
    
    def _apply_optimizations(self):
        """Aplica otimizações sugeridas."""
        
        print("\n" + "=" * 80)
        print("OTIMIZAÇÕES SUGERIDAS")
        print("=" * 80)
        
        for opt_name, opt_data in self.config_updates.items():
            print(f"\n🔧 {opt_name.replace('_', ' ').title()}")
            print(f"   Ação: {opt_data['action']}")
            print(f"   Razão: {opt_data['reason']}")
            print("   Passos:")
            for step in opt_data['steps']:
                print(f"     {step}")
        
        if self.warnings:
            print("\n⚠️  AVISOS:")
            for warning in self.warnings:
                print(f"   - {warning}")
        
        # Gera configuração otimizada
        print("\n" + "=" * 80)
        print("CONFIGURAÇÃO OTIMIZADA")
        print("=" * 80)
        
        optimized_config = self._generate_optimized_config()
        
        config_path = Path("configs/optimized_train_config.json")
        config_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(config_path, 'w') as f:
            json.dump(optimized_config, f, indent=2)
        
        print(f"\n✅ Configuração salva em: {config_path}")
        print("\nPara usar:")
        print(f"  orn train lora optimized_run --config {config_path}")
    
    def _generate_optimized_config(self) -> Dict:
        """Gera configuração otimizada."""
        
        config = {
            "name": "optimized_training",
            "base_model": "HuggingFaceTB/SmolLM2-135M-Instruct",
            "data_dir": "data/processed/python_format_v1",
            "rank": 16,
            "alpha": 32,
            "dropout": 0.1,
            "epochs": 3,
            "lr": 1e-5,
            "patience": 2
        }
        
        # Aplica otimizações
        if "memory_optimization" in self.config_updates:
            config["batch_size"] = 1
            config["gradient_accumulation_steps"] = 4
            config["max_length"] = 256
            config["gradient_checkpointing"] = True
        
        if "dataset_optimization" in self.config_updates:
            config["pre_tokenized"] = True
            config["tokenized_data_path"] = "data/tokenized_v1"
        
        if "model_optimization" in self.config_updates:
            config["quantized"] = True
            config["model_path"] = "models/smolm_sys/smollm2-135m-instruct-q4_k_m.gguf"
        
        if "cpu_optimization" in self.config_updates:
            config["num_workers"] = 4
            config["prefetch_factor"] = 2
        
        if "io_optimization" in self.config_updates:
            config["save_steps"] = 1000
            config["logging_steps"] = 100
        
        return config

def main():
    """Entry point."""
    optimizer = TrainingOptimizer()
    
    if not optimizer.analyze_and_optimize():
        sys.exit(1)
    
    print("\n" + "=" * 80)
    print("PRÓXIMOS PASSOS")
    print("=" * 80)
    print("1. Revise as otimizações sugeridas")
    print("2. Ajuste configs/optimized_train_config.json se necessário")
    print("3. Execute treino otimizado:")
    print("   orn train lora optimized_run --config configs/optimized_train_config.json")
    print("4. Re-execute profiling para validar melhorias")
    print("5. Compare com: python scripts/compare_profiles.py telemetry_before telemetry")
    print("=" * 80)

if __name__ == "__main__":
    main()
