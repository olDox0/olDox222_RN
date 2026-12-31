#!/usr/bin/env python3
"""
Análise automatizada de gargalos no pipeline de treino.
Compara métricas com thresholds e sugere otimizações.
"""
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

class BottleneckAnalyzer:
    """Analisa resultados de profiling e identifica gargalos."""
    
    # Thresholds (ajustáveis conforme hardware)
    THRESHOLDS = {
        "import_time": 10.0,  # segundos
        "dataset_load": 30.0,
        "tokenizer_load": 5.0,
        "model_load": 60.0,
        "lora_setup": 10.0,
        "memory_peak_mb": 8000,  # MB
        "cpu_avg_percent": 80.0,
        "disk_utilization": 90.0,
        "swap_usage_percent": 20.0
    }
    
    def __init__(self, profile_dir: str = "telemetry"):
        self.profile_dir = Path(profile_dir)
        self.recommendations: List[str] = []
        self.warnings: List[str] = []
        
    def analyze_quick_profile(self) -> Dict:
        """Analisa resultado do quick_profile."""
        latest = self._find_latest("quick_profile/quick_profile_*.txt")
        if not latest:
            return {"error": "Nenhum quick profile encontrado"}
        
        content = latest.read_text()
        
        # Extrai tempos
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
        
        # Compara com thresholds
        issues = []
        for phase, threshold in self.THRESHOLDS.items():
            if phase in times and times[phase] > threshold:
                issues.append({
                    "phase": phase,
                    "actual": times[phase],
                    "threshold": threshold,
                    "severity": "high" if times[phase] > threshold * 2 else "medium"
                })
        
        return {
            "times": times,
            "issues": issues,
            "profile_file": str(latest)
        }
    
    def analyze_system_profile(self) -> Dict:
        """Analisa resultado do system_profile."""
        latest = self._find_latest("system_profile/system_profile_*.json")
        if not latest:
            return {"error": "Nenhum system profile encontrado"}
        
        with open(latest) as f:
            data = json.load(f)
        
        issues = []
        
        # Analisa memória
        if data.get("memory_detail"):
            max_memory = max(m["used_gb"] for m in data["memory_detail"])
            if max_memory > self.THRESHOLDS["memory_peak_mb"] / 1024:
                issues.append({
                    "type": "memory",
                    "metric": "peak_memory_gb",
                    "actual": max_memory,
                    "threshold": self.THRESHOLDS["memory_peak_mb"] / 1024,
                    "severity": "high"
                })
            
            max_swap = max(m["swap_percent"] for m in data["memory_detail"])
            if max_swap > self.THRESHOLDS["swap_usage_percent"]:
                issues.append({
                    "type": "swap",
                    "metric": "max_swap_percent",
                    "actual": max_swap,
                    "threshold": self.THRESHOLDS["swap_usage_percent"],
                    "severity": "high"
                })
        
        # Analisa CPU
        if data.get("cpu_per_core"):
            avg_cpu = sum(c["total"] for c in data["cpu_per_core"]) / len(data["cpu_per_core"])
            if avg_cpu > self.THRESHOLDS["cpu_avg_percent"]:
                issues.append({
                    "type": "cpu",
                    "metric": "avg_cpu_percent",
                    "actual": avg_cpu,
                    "threshold": self.THRESHOLDS["cpu_avg_percent"],
                    "severity": "medium"
                })
        
        # Analisa disco
        if data.get("disk_io"):
            # Calcula taxa de I/O
            if len(data["disk_io"]) >= 2:
                first = data["disk_io"][0]
                last = data["disk_io"][-1]
                duration = last["timestamp"] - first["timestamp"]
                if duration > 0:
                    read_rate = (last["read_mb"] - first["read_mb"]) / duration
                    write_rate = (last["write_mb"] - first["write_mb"]) / duration
                    
                    if read_rate > 100 or write_rate > 100:  # MB/s
                        issues.append({
                            "type": "disk_io",
                            "metric": "high_io_rate",
                            "actual": {"read_mb_s": read_rate, "write_mb_s": write_rate},
                            "threshold": 100,
                            "severity": "medium"
                        })
        
        return {
            "issues": issues,
            "profile_file": str(latest)
        }
    
    def generate_recommendations(self, quick_analysis: Dict, system_analysis: Dict):
        """Gera recomendações baseadas nas análises."""
        self.recommendations = []
        self.warnings = []
        
        # Quick profile recommendations
        if "issues" in quick_analysis:
            for issue in quick_analysis["issues"]:
                phase = issue["phase"]
                
                if phase == "import":
                    self.recommendations.append(
                        "⚡ Import lento: Considere usar lazy imports ou pré-carregar módulos"
                    )
                
                elif phase == "dataset":
                    self.recommendations.append(
                        "📊 Dataset lento: Pré-processe e salve dataset tokenizado"
                    )
                    self.recommendations.append(
                        "   - Use: dataset.save_to_disk('tokenized_data')"
                    )
                    self.recommendations.append(
                        "   - Carregue com: load_from_disk('tokenized_data')"
                    )
                
                elif phase == "tokenizer":
                    self.recommendations.append(
                        "🔤 Tokenizer lento: Cache o tokenizer entre execuções"
                    )
                
                elif phase == "model":
                    self.recommendations.append(
                        "🤖 Modelo lento: Considere usar modelo quantizado (Q4_K_M)"
                    )
                    self.recommendations.append(
                        "   - Ou use device_map='auto' para distribuir entre CPU/GPU"
                    )
                
                elif phase == "lora":
                    self.recommendations.append(
                        "🔧 LoRA lento: Reduza rank ou alpha se possível"
                    )
        
        # System profile recommendations
        if "issues" in system_analysis:
            for issue in system_analysis["issues"]:
                issue_type = issue["type"]
                
                if issue_type == "memory":
                    self.warnings.append(
                        "💾 Uso de memória alto: Reduza batch_size ou use gradient_checkpointing"
                    )
                    self.recommendations.append(
                        "   - batch_size = 1 (em vez de 4)"
                    )
                    self.recommendations.append(
                        "   - gradient_accumulation_steps = 4"
                    )
                    self.recommendations.append(
                        "   - gradient_checkpointing = True"
                    )
                
                elif issue_type == "swap":
                    self.warnings.append(
                        "🔄 Swap ativo: Sistema com memória insuficiente"
                    )
                    self.recommendations.append(
                        "   - Feche outros programas"
                    )
                    self.recommendations.append(
                        "   - Reduza max_length (384 → 256)"
                    )
                    self.recommendations.append(
                        "   - Use modelo menor (SmolLM2-135M em vez de Qwen-0.5B)"
                    )
                
                elif issue_type == "cpu":
                    self.warnings.append(
                        "🔥 CPU saturada: Considere otimizar código ou usar GPU"
                    )
                    self.recommendations.append(
                        "   - Aumente num_workers no DataLoader"
                    )
                    self.recommendations.append(
                        "   - Use torch.compile() (PyTorch 2.0+)"
                    )
                    self.recommendations.append(
                        "   - Considere treinar em máquina com GPU"
                    )
                
                elif issue_type == "disk_io":
                    self.warnings.append(
                        "💿 I/O de disco alto: Gargalo de armazenamento"
                    )
                    self.recommendations.append(
                        "   - Use SSD/NVMe em vez de HDD"
                    )
                    self.recommendations.append(
                        "   - Mova dataset para RAM (se possível)"
                    )
                    self.recommendations.append(
                        "   - Reduza save_steps (500 → 1000)"
                    )
                    self.recommendations.append(
                        "   - Desabilite logging frequente"
                    )
        
        # Recomendações gerais
        if not self.recommendations:
            self.recommendations.append(
                "✅ Sem gargalos críticos identificados"
            )
            self.recommendations.append(
                "   - Considere profiling mais detalhado com PyTorch Profiler"
            )
            self.recommendations.append(
                "   - Monitore durante treino completo (não apenas setup)"
            )
    
    def _find_latest(self, pattern: str) -> Path:
        """Encontra o arquivo mais recente que corresponde ao padrão."""
        files = list(self.profile_dir.glob(pattern))
        if not files:
            return None
        return max(files, key=lambda p: p.stat().st_mtime)
    
    def print_report(self):
        """Imprime relatório de análise."""
        print("=" * 80)
        print("ANÁLISE DE GARGALOS - Pipeline de Treino ORN")
        print("=" * 80)
        
        # Quick profile
        print("\n📊 QUICK PROFILE")
        print("-" * 80)
        quick = self.analyze_quick_profile()
        
        if "error" in quick:
            print(f"❌ {quick['error']}")
            print("   Execute: python scripts/quick_profile.py")
        else:
            print(f"Arquivo: {quick['profile_file']}")
            print("\nTempos por fase:")
            for phase, time in quick.get("times", {}).items():
                status = "✅" if time < self.THRESHOLDS.get(phase, float('inf')) else "⚠️"
                print(f"  {status} {phase:20s} {time:8.2f}s")
            
            if quick.get("issues"):
                print(f"\n⚠️  {len(quick['issues'])} problema(s) identificado(s)")
        
        # System profile
        print("\n💻 SYSTEM PROFILE")
        print("-" * 80)
        system = self.analyze_system_profile()
        
        if "error" in system:
            print(f"❌ {system['error']}")
            print("   Execute: python scripts/profile_system.py")
        else:
            print(f"Arquivo: {system['profile_file']}")
            
            if system.get("issues"):
                print(f"\n⚠️  {len(system['issues'])} problema(s) identificado(s):")
                for issue in system["issues"]:
                    severity = "🔴" if issue["severity"] == "high" else "🟡"
                    print(f"  {severity} {issue['type']}: {issue['metric']}")
            else:
                print("\n✅ Sem problemas críticos no sistema")
        
        # Recomendações
        self.generate_recommendations(quick, system)
        
        print("\n" + "=" * 80)
        print("RECOMENDAÇÕES")
        print("=" * 80)
        
        if self.warnings:
            print("\n⚠️  AVISOS:")
            for warning in self.warnings:
                print(f"  {warning}")
        
        print("\n💡 AÇÕES RECOMENDADAS:")
        for i, rec in enumerate(self.recommendations, 1):
            print(f"  {i}. {rec}")
        
        print("\n" + "=" * 80)
        print("PRÓXIMOS PASSOS")
        print("=" * 80)
        print("  1. Implemente as recomendações acima")
        print("  2. Re-execute o profiling")
        print("  3. Compare resultados")
        print("  4. Documente melhorias em docs/troubleshooting/training_bottlenecks.md")
        print("=" * 80)


def main():
    """Entry point."""
    analyzer = BottleneckAnalyzer()
    analyzer.print_report()


if __name__ == "__main__":
    main()
