#!/usr/bin/env python3
"""
Compara dois perfis de treino (antes e depois de otimizações).
Gera relatório de melhorias.
"""
import json
import sys
from pathlib import Path
from typing import Dict, List
import re

def extract_times_from_quick_profile(file_path: Path) -> Dict[str, float]:
    """Extrai tempos de um arquivo quick_profile."""
    content = file_path.read_text()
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

def extract_metrics_from_system_profile(file_path: Path) -> Dict:
    """Extrai métricas de um arquivo system_profile."""
    with open(file_path) as f:
        data = json.load(f)
    
    metrics = {}
    
    # Memória
    if data.get("memory_detail"):
        metrics["peak_memory_gb"] = max(m["used_gb"] for m in data["memory_detail"])
        metrics["avg_memory_gb"] = sum(m["used_gb"] for m in data["memory_detail"]) / len(data["memory_detail"])
        metrics["max_swap_percent"] = max(m["swap_percent"] for m in data["memory_detail"])
    
    # CPU
    if data.get("cpu_per_core"):
        metrics["avg_cpu_percent"] = sum(c["total"] for c in data["cpu_per_core"]) / len(data["cpu_per_core"])
        metrics["max_cpu_percent"] = max(c["total"] for c in data["cpu_per_core"])
    
    # I/O
    if data.get("disk_io") and len(data["disk_io"]) >= 2:
        first = data["disk_io"][0]
        last = data["disk_io"][-1]
        duration = last["timestamp"] - first["timestamp"]
        if duration > 0:
            metrics["read_rate_mb_s"] = (last["read_mb"] - first["read_mb"]) / duration
            metrics["write_rate_mb_s"] = (last["write_mb"] - first["write_mb"]) / duration
    
    return metrics

def compare_profiles(before_dir: str, after_dir: str):
    """Compara perfis antes e depois."""
    
    print("=" * 80)
    print("COMPARAÇÃO DE PROFILES")
    print("=" * 80)
    print(f"Antes: {before_dir}")
    print(f"Depois: {after_dir}")
    print()
    
    # Quick profiles
    before_quick = list(Path(before_dir).glob("quick_profile/quick_profile_*.txt"))
    after_quick = list(Path(after_dir).glob("quick_profile/quick_profile_*.txt"))
    
    if not before_quick or not after_quick:
        print("❌ Perfis quick_profile não encontrados")
        print("   Execute: python scripts/quick_profile.py")
        return
    
    before_times = extract_times_from_quick_profile(max(before_quick, key=lambda p: p.stat().st_mtime))
    after_times = extract_times_from_quick_profile(max(after_quick, key=lambda p: p.stat().st_mtime))
    
    print("📊 TEMPOS POR FASE")
    print("-" * 80)
    print(f"{'Fase':<20} {'Antes':>10} {'Depois':>10} {'Melhoria':>10} {'%':>8}")
    print("-" * 80)
    
    improvements = []
    for phase in set(before_times.keys()) | set(after_times.keys()):
        before = before_times.get(phase, 0)
        after = after_times.get(phase, 0)
        
        if before > 0:
            improvement = before - after
            percent = (improvement / before) * 100
        else:
            improvement = 0
            percent = 0
        
        improvements.append({
            "phase": phase,
            "before": before,
            "after": after,
            "improvement": improvement,
            "percent": percent
        })
        
        status = "✅" if improvement > 0 else "⚠️" if improvement < 0 else "➖"
        print(f"{status} {phase:<18} {before:>8.2f}s {after:>8.2f}s {improvement:>+8.2f}s {percent:>+7.1f}%")
    
    # System profiles
    before_system = list(Path(before_dir).glob("system_profile/system_profile_*.json"))
    after_system = list(Path(after_dir).glob("system_profile/system_profile_*.json"))
    
    if before_system and after_system:
        before_metrics = extract_metrics_from_system_profile(max(before_system, key=lambda p: p.stat().st_mtime))
        after_metrics = extract_metrics_from_system_profile(max(after_system, key=lambda p: p.stat().st_mtime))
        
        print("\n💻 MÉTRICAS DO SISTEMA")
        print("-" * 80)
        print(f"{'Métrica':<30} {'Antes':>15} {'Depois':>15} {'Melhoria':>15}")
        print("-" * 80)
        
        metric_comparisons = [
            ("peak_memory_gb", "Pico de Memória (GB)", "lower"),
            ("avg_memory_gb", "Média de Memória (GB)", "lower"),
            ("max_swap_percent", "Swap Máximo (%)", "lower"),
            ("avg_cpu_percent", "CPU Média (%)", "lower"),
            ("max_cpu_percent", "CPU Máxima (%)", "lower"),
            ("read_rate_mb_s", "Taxa de Leitura (MB/s)", "neutral"),
            ("write_rate_mb_s", "Taxa de Escrita (MB/s)", "neutral"),
        ]
        
        for key, label, direction in metric_comparisons:
            if key in before_metrics and key in after_metrics:
                before_val = before_metrics[key]
                after_val = after_metrics[key]
                diff = after_val - before_val
                
                if direction == "lower":
                    status = "✅" if diff < 0 else "⚠️" if diff > 0 else "➖"
                elif direction == "higher":
                    status = "✅" if diff > 0 else "⚠️" if diff < 0 else "➖"
                else:
                    status = "➖"
                
                print(f"{status} {label:<28} {before_val:>13.2f} {after_val:>13.2f} {diff:>+13.2f}")
    
    # Resumo
    print("\n" + "=" * 80)
    print("RESUMO")
    print("=" * 80)
    
    total_before = sum(before_times.values())
    total_after = sum(after_times.values())
    total_improvement = total_before - total_after
    total_percent = (total_improvement / total_before * 100) if total_before > 0 else 0
    
    print(f"Tempo total antes: {total_before:.2f}s")
    print(f"Tempo total depois: {total_after:.2f}s")
    print(f"Melhoria total: {total_improvement:+.2f}s ({total_percent:+.1f}%)")
    
    if total_percent > 20:
        print("\n🎉 Excelente! Melhoria significativa detectada.")
    elif total_percent > 5:
        print("\n✅ Boa! Melhoria moderada detectada.")
    elif total_percent > 0:
        print("\n👍 Pequena melhoria detectada.")
    else:
        print("\n⚠️ Nenhuma melhoria ou performance piorou.")
    
    # Recomendações
    print("\n💡 RECOMENDAÇÕES")
    print("-" * 80)
    
    if total_percent < 5:
        print("1. Considere otimizações mais agressivas:")
        print("   - Reduza max_length (512 → 384 → 256)")
        print("   - Use modelo quantizado (Q4_K_M)")
        print("   - Habilite gradient_checkpointing")
        print("   - Use mixed precision (fp16)")
    
    # Identifica fase mais lenta
    if after_times:
        slowest_phase = max(after_times.items(), key=lambda x: x[1])
        print(f"\n2. Fase mais lenta: {slowest_phase[0]} ({slowest_phase[1]:.2f}s)")
        print("   Foque otimizações nesta fase.")
    
    print("\n3. Documente resultados em:")
    print("   docs/troubleshooting/training_bottlenecks.md")
    
    print("=" * 80)

def main():
    """Entry point."""
    if len(sys.argv) != 3:
        print("Uso: python scripts/compare_profiles.py <antes_dir> <depois_dir>")
        print()
        print("Exemplo:")
        print("  python scripts/compare_profiles.py telemetry_before telemetry_after")
        sys.exit(1)
    
    before_dir = sys.argv[1]
    after_dir = sys.argv[2]
    
    if not Path(before_dir).exists():
        print(f"❌ Diretório não encontrado: {before_dir}")
        sys.exit(1)
    
    if not Path(after_dir).exists():
        print(f"❌ Diretório não encontrado: {after_dir}")
        sys.exit(1)
    
    compare_profiles(before_dir, after_dir)

if __name__ == "__main__":
    main()
