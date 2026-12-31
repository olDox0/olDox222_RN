#!/usr/bin/env python3
"""
Gera relatório final de profiling em formato Markdown.
Compila todos os resultados em um documento único.
"""
import json
import time
from pathlib import Path
from datetime import datetime

def generate_report():
    """Gera relatório completo de profiling."""
    
    print("=" * 80)
    print("GERANDO RELATÓRIO DE PROFILING")
    print("=" * 80)
    
    report_dir = Path("docs/reports")
    report_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = int(time.time())
    report_path = report_dir / f"profiling_report_{timestamp}.md"
    
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write("# Relatório de Profiling - Pipeline de Treino ORN\n\n")
        f.write(f"**Data:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f**Hardware:** Intel Celeron N2808, 16GB RAM\n")
        f.write(f"**SO:** Windows 11\n\n")
        
        f.write("## Sumário Executivo\n\n")
        
        # Quick Profile
        f.write("## 1. Quick Profile\n\n")
        quick_files = list(Path("telemetry/quick_profile").glob("quick_profile_*.txt"))
        if quick_files:
            latest = max(quick_files, key=lambda p: p.stat().st_mtime)
            f.write(f"**Arquivo:** `{latest}`\n\n")
            
            content = latest.read_text()
            f.write("```\n")
            f.write(content[:2000])  # Primeiros 2000 chars
            f.write("\n```\n\n")
            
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
            
            if times:
                f.write("### Tempos por Fase\n\n")
                f.write("| Fase | Tempo (s) | Status |\n")
                f.write("|------|-----------|--------|\n")
                
                thresholds = {
                    "Import": 10.0,
                    "Dataset": 30.0,
                    "Tokenizer": 5.0,
                    "Modelo": 60.0,
                    "LoRA": 10.0
                }
                
                for phase, time_val in times.items():
                    threshold = thresholds.get(phase, float('inf'))
                    status = "✅" if time_val < threshold else "⚠️"
                    f.write(f"| {phase} | {time_val:.2f} | {status} |\n")
                
                f.write("\n")
        else:
            f.write("❌ Nenhum quick profile encontrado\n\n")
        
        # System Profile
        f.write("## 2. System Profile\n\n")
        system_files = list(Path("telemetry/system_profile").glob("system_profile_*.json"))
        if system_files:
            latest = max(system_files, key=lambda p: p.stat().st_mtime)
            f.write(f"**Arquivo:** `{latest}`\n\n")
            
            with open(latest) as sf:
                data = json.load(sf)
            
            f.write("### Métricas do Sistema\n\n")
            
            # Memória
            if data.get("memory_detail"):
                max_mem = max(m["used_gb"] for m in data["memory_detail"])
                avg_mem = sum(m["used_gb"] for m in data["memory_detail"]) / len(data["memory_detail"])
                max_swap = max(m["swap_percent"] for m in data["memory_detail"])
                
                f.write("#### Memória\n\n")
                f.write(f"- **Pico:** {max_mem:.1f} GB\n")
                f.write(f"- **Média:** {avg_mem:.1f} GB\n")
                f.write(f"- **Swap máximo:** {max_swap:.1f}%\n")
                
                status = "✅" if max_mem < 8 else "⚠️"
                f.write(f"- **Status:** {status} (threshold: 8GB)\n\n")
            
            # CPU
            if data.get("cpu_per_core"):
                avg_cpu = sum(c["total"] for c in data["cpu_per_core"]) / len(data["cpu_per_core"])
                max_cpu = max(c["total"] for c in data["cpu_per_core"])
                
                f.write("#### CPU\n\n")
                f.write(f"- **Média:** {avg_cpu:.1f}%\n")
                f.write(f"- **Máxima:** {max_cpu:.1f}%\n")
                
                status = "✅" if avg_cpu < 80 else "⚠️"
                f.write(f"- **Status:** {status} (threshold: 80%)\n\n")
            
            # I/O
            if data.get("disk_io") and len(data["disk_io"]) >= 2:
                first = data["disk_io"][0]
                last = data["disk_io"][-1]
                duration = last["timestamp"] - first["timestamp"]
                
                if duration > 0:
                    read_rate = (last["read_mb"] - first["read_mb"]) / duration
                    write_rate = (last["write_mb"] - first["write_mb"]) / duration
                    
                    f.write("#### I/O do Disco\n\n")
                    f.write(f"- **Taxa de leitura:** {read_rate:.1f} MB/s\n")
                    f.write(f"- **Taxa de escrita:** {write_rate:.1f} MB/s\n")
                    
                    status = "✅" if read_rate < 100 and write_rate < 100 else "⚠️"
                    f.write(f"- **Status:** {status} (threshold: 100 MB/s)\n\n")
        else:
            f.write("❌ Nenhum system profile encontrado\n\n")
        
        # Análise de Gargalos
        f.write("## 3. Análise de Gargalos\n\n")
        f.write("### Gargalos Identificados\n\n")
        
        # Lê análise de bottlenecks
        bottleneck_files = list(Path("telemetry").glob("bottleneck_analysis_*.json"))
        if bottleneck_files:
            latest = max(bottleneck_files, key=lambda p: p.stat().st_mtime)
            with open(latest) as bf:
                analysis = json.load(bf)
            
            if analysis.get("bottlenecks"):
                for bottleneck in analysis["bottlenecks"]:
                    f.write(f"#### {bottleneck['type']}\n\n")
                    f.write(f"- **Fase:** {bottleneck['phase']}\n")
                    f.write(f"- **Tempo:** {bottleneck['time']:.2f}s\n")
                    f.write(f"- **Threshold:** {bottleneck['threshold']:.2f}s\n")
                    f.write(f"- **Severity:** {bottleneck['severity']}\n")
                    f.write(f"- **Recomendação:** {bottleneck['recommendation']}\n\n")
            else:
                f.write("✅ Nenhum gargalo crítico identificado\n\n")
        else:
            f.write("❌ Nenhuma análise de bottlenecks encontrada\n\n")
        
        # Otimizações
        f.write("## 4. Otimizações Aplicadas\n\n")
        
        config_files = list(Path("configs").glob("optimized_train_config_*.json"))
        if config_files:
            latest = max(config_files, key=lambda p: p.stat().st_mtime)
            f.write(f"**Configuração:** `{latest}`\n\n")
            
            with open(latest) as cf:
                config = json.load(cf)
            
            f.write("```json\n")
            f.write(json.dumps(config, indent=2))
            f.write("\n```\n\n")
        else:
            f.write("❌ Nenhuma configuração otimizada encontrada\n\n")
        
        # Recomendações
        f.write("## 5. Recomendações\n\n")
        f.write("### Curtas\n\n")
        f.write("1. ✅ Execute profiling completo antes de cada treino\n")
        f.write("2. ✅ Use configurações otimizadas geradas automaticamente\n")
        f.write("3. ✅ Documente findings em `docs/troubleshooting/training_bottlenecks.md`\n\n")
        
        f.write("### Médias\n\n")
        f.write("1. ⚠️ Considere pré-tokenizar dataset para acelerar carregamento\n")
        f.write("2. ⚠️ Use modelo quantizado (Q4_K_M) para reduzir tempo de load\n")
        f.write("3. ⚠️ Habilite gradient_checkpointing para reduzir uso de memória\n\n")
        
        f.write("### Longas\n\n")
        f.write("1. 🔮 Migre para máquina com GPU para treino mais rápido\n")
        f.write("2. 🔮 Implemente distributed training para datasets maiores\n")
        f.write("3. 🔮 Considere fine-tuning em cloud (AWS/GCP/Azure)\n\n")
        
        # Próximos Passos
        f.write("## 6. Próximos Passos\n\n")
        f.write("1. Revise este relatório\n")
        f.write("2. Implemente as otimizações recomendadas\n")
        f.write("3. Re-execute profiling para validar melhorias\n")
        f.write("4. Compare resultados com `scripts/compare_profiles.py`\n")
        f.write("5. Documente melhorias obtidas\n\n")
        
        # Anexos
        f.write("## Anexos\n\n")
        f.write("### Arquivos de Profiling\n\n")
        f.write("- Quick profiles: `telemetry/quick_profile/`\n")
        f.write("- System profiles: `telemetry/system_profile/`\n")
        f.write("- Training profiles: `telemetry/training_profile/`\n")
        f.write("- Configurações otimizadas: `configs/`\n\n")
        
        f.write("### Scripts Utilizados\n\n")
        f.write("- `scripts/quick_profile.py`\n")
        f.write("- `scripts/profile_training.py`\n")
        f.write("- `scripts/profile_system.py`\n")
        f.write("- `scripts/analyze_bottlenecks.py`\n")
        f.write("- `scripts/optimize_training.py`\n")
        f.write("- `scripts/compare_profiles.py`\n\n")
        
        f.write("### Documentação\n\n")
        f.write("- `scripts/PROFILING_GUIDE.md`\n")
        f.write("- `scripts/README_PROFILING.md`\n")
        f.write("- `docs/troubleshooting/training_bottlenecks.md`\n\n")
        
        f.write("---\n\n")
        f.write(f"*Relatório gerado automaticamente em {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*\n")
    
    print(f"\n✅ Relatório gerado em: {report_path}")
    print(f"\nPara visualizar:")
    print(f"  cat {report_path}")
    print(f"  # ou abra em um editor Markdown")
    
    return report_path

if __name__ == "__main__":
    generate_report()
