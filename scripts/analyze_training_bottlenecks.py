#!/usr/bin/env python3
"""
Análise de gargalos do treino ORN.
Compara métricas com benchmarks de referência e sugere otimizações específicas.

Baseado em experiência com Doxoade Vulcan e Hermes.
"""
import json
import sys
from pathlib import Path
from typing import Dict, List, Any
from dataclasses import dataclass

@dataclass
class Benchmark:
    """Benchmark de referência para comparação."""
    phase: str
    metric: str
    optimal_value: float
    acceptable_range: tuple[float, float]
    unit: str

# Benchmarks de referência (baseados em hardware N2808)
BENCHMARKS = [
    Benchmark("import_modules", "duration_s", 5.0, (3.0, 10.0), "s"),
    Benchmark("load_dataset", "duration_s", 2.0, (1.0, 5.0), "s"),
    Benchmark("load_tokenizer", "duration_s", 1.5, (1.0, 3.0), "s"),
    Benchmark("load_model", "duration_s", 10.0, (5.0, 20.0), "s"),
    Benchmark("setup_lora", "duration_s", 0.5, (0.2, 1.0), "s"),
    Benchmark("training", "duration_s", 600.0, (300.0, 1200.0), "s"),
    Benchmark("training", "cpu_percent_avg", 80.0, (60.0, 95.0), "%"),
    Benchmark("training", "memory_mb_peak", 4000.0, (2000.0, 8000.0), "MB"),
]

def load_latest_profile() -> Dict[str, Any]:
    """Carrega o perfil mais recente."""
    profile_dir = Path("telemetry/training_profile_detailed")
    if not profile_dir.exists():
        print("❌ Diretório de profiling não encontrado")
        print("   Execute: python scripts/profile_training_detailed.py --name <adapter>")
        sys.exit(1)
    
    profiles = list(profile_dir.glob("profile_*.json"))
    if not profiles:
        print("❌ Nenhum perfil encontrado")
        sys.exit(1)
    
    latest = max(profiles, key=lambda p: p.stat().st_mtime)
    print(f"📊 Carregando perfil: {latest.name}")
    
    with open(latest) as f:
        return json.load(f)

def analyze_phase(profile: Dict[str, Any], phase_name: str) -> Dict[str, Any]:
    """Analisa uma fase específica."""
    phase = next((p for p in profile['phases'] if p['name'] == phase_name), None)
    if not phase:
        return {'status': 'not_found', 'message': f"Fase '{phase_name}' não encontrada"}
    
    analysis = {
        'phase': phase_name,
        'duration_s': phase['duration_s'],
        'cpu_percent_avg': phase['cpu_percent_avg'],
        'cpu_percent_max': phase['cpu_percent_max'],
        'memory_mb_avg': phase['memory_mb_avg'],
        'memory_mb_peak': phase['memory_mb_peak'],
        'disk_read_mb': phase['disk_read_mb'],
        'disk_write_mb': phase['disk_write_mb'],
        'issues': [],
        'optimizations': [],
    }
    
    # Analisa duração
    for benchmark in BENCHMARKS:
        if benchmark.phase == phase_name and benchmark.metric == 'duration_s':
            if phase['duration_s'] > benchmark.acceptable_range[1]:
                analysis['issues'].append({
                    'type': 'slow',
                    'metric': 'duration',
                    'value': phase['duration_s'],
                    'optimal': benchmark.optimal_value,
                    'acceptable': benchmark.acceptable_range,
                    'unit': benchmark.unit,
                })
            break
    
    # Analisa CPU
    if phase['cpu_percent_avg'] < 50:
        analysis['issues'].append({
            'type': 'cpu_underutilized',
            'metric': 'cpu_percent_avg',
            'value': phase['cpu_percent_avg'],
            'optimal': 80.0,
            'acceptable': (60.0, 95.0),
            'unit': '%',
        })
    
    # Analisa memória
    if phase['memory_mb_peak'] > 8000:
        analysis['issues'].append({
            'type': 'high_memory',
            'metric': 'memory_mb_peak',
            'value': phase['memory_mb_peak'],
            'optimal': 4000.0,
            'acceptable': (2000.0, 8000.0),
            'unit': 'MB',
        })
    
    # Gera otimizações baseadas nos issues
    for issue in analysis['issues']:
        if issue['type'] == 'slow':
            if 'load_model' in phase_name:
                analysis['optimizations'].extend([
                    "🚀 Use modelo quantizado (Q4_K_M ou Q2_K)",
                    "🚀 Habilite mmap=True para carregamento sob demanda",
                    "🚀 Use use_mlock=False para não travar memória",
                    "🚀 Considere usar modelo menor (135M em vez de 0.5B)",
                ])
            elif 'tokenization' in phase_name:
                analysis['optimizations'].extend([
                    "🚀 Pré-tokenize dataset e salve em .arrow format",
                    "🚀 Use num_proc=4 para tokenização paralela",
                    "🚀 Reduza max_length para 256",
                ])
            elif 'training' in phase_name:
                analysis['optimizations'].extend([
                    "🚀 Aumente batch_size para 2 ou 4",
                    "🚀 Habilite gradient_checkpointing=True",
                    "🚀 Use fp16=True (se hardware suportar)",
                    "🚀 Reduza eval_steps para 50",
                ])
        
        elif issue['type'] == 'cpu_underutilized':
            analysis['optimizations'].extend([
                "🚀 Aumente num_workers no DataLoader (2-4)",
                "🚀 Use prefetch_factor=2",
                "🚀 Habilite pin_memory=True",
                "🚀 Considere usar multiprocessing",
            ])
        
        elif issue['type'] == 'high_memory':
            analysis['optimizations'].extend([
                "🚀 Reduza batch_size para 1",
                "🚀 Use gradient_accumulation_steps=4",
                "🚀 Reduza max_length para 256",
                "🚀 Habilite gradient_checkpointing=True",
                "🚀 Feche outros programas para liberar RAM",
            ])
    
    return analysis

def generate_optimization_plan(analyses: List[Dict[str, Any]]) -> List[str]:
    """Gera plano de otimização priorizado."""
    plan = []
    
    # Prioriza por severidade
    all_issues = []
    for analysis in analyses:
        for issue in analysis['issues']:
            issue['phase'] = analysis['phase']
            issue['optimizations'] = analysis['optimizations']
            all_issues.append(issue)
    
    # Ordena por impacto (duração > memória > CPU)
    def severity_score(issue):
        if issue['type'] == 'slow':
            return 3
        elif issue['type'] == 'high_memory':
            return 2
        elif issue['type'] == 'cpu_underutilized':
            return 1
        return 0
    
    all_issues.sort(key=severity_score, reverse=True)
    
    # Gera plano
    plan.append("="*80)
    plan.append("📋 PLANO DE OTIMIZAÇÃO PRIORIZADO")
    plan.append("="*80)
    plan.append("")
    
    for i, issue in enumerate(all_issues, 1):
        plan.append(f"{i}. [{issue['phase'].upper()}] {issue['type']}")
        plan.append(f"   Valor atual: {issue['value']:.1f} {issue['unit']}")
        plan.append(f"   Valor ótimo: {issue['optimal']:.1f} {issue['unit']}")
        plan.append(f"   Faixa aceitável: {issue['acceptable'][0]:.1f} - {issue['acceptable'][1]:.1f} {issue['unit']}")
        plan.append("")
        plan.append("   Otimizações sugeridas:")
        for opt in issue['optimizations'][:3]:  # Top 3
            plan.append(f"   {opt}")
        plan.append("")
    
    return plan

def main():
    """Executa análise completa."""
    print("="*80)
    print("🔍 ANÁLISE DE GARGALOS - TREINO ORN")
    print("="*80)
    print()
    
    # Carrega perfil
    profile = load_latest_profile()
    
    print(f"\n📊 Configuração do treino:")
    for k, v in profile['config'].items():
        print(f"   {k}: {v}")
    
    print(f"\n⏱️  Duração total: {profile['total_duration_s']:.2f}s ({profile['total_duration_s']/60:.1f} min)")
    
    # Analisa cada fase
    phases_to_analyze = ['import_modules', 'load_dataset', 'load_tokenizer', 'load_model', 'setup_lora']
    analyses = []
    
    print("\n" + "="*80)
    print("📈 ANÁLISE POR FASE")
    print("="*80)
    
    for phase_name in phases_to_analyze:
        analysis = analyze_phase(profile, phase_name)
        analyses.append(analysis)
        
        print(f"\n{phase_name}:")
        print(f"  Duração: {analysis['duration_s']:.2f}s")
        print(f"  CPU: {analysis['cpu_percent_avg']:.1f}% avg / {analysis['cpu_percent_max']:.1f}% max")
        print(f"  Memória: {analysis['memory_mb_avg']:.1f} MB avg / {analysis['memory_mb_peak']:.1f} MB peak")
        
        if analysis['issues']:
            print(f"  ⚠️  Issues: {len(analysis['issues'])}")
            for issue in analysis['issues']:
                print(f"     - {issue['type']}: {issue['value']:.1f} {issue['unit']}")
        else:
            print(f"  ✅ Sem issues críticos")
    
    # Gera plano de otimização
    plan = generate_optimization_plan(analyses)
    
    print("\n" + "\n".join(plan))
    
    # Salva plano
    output_dir = Path("telemetry/optimization_plans")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    plan_path = output_dir / f"optimization_plan_{int(time.time())}.txt"
    with open(plan_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(plan))
    
    print(f"\n💾 Plano salvo em: {plan_path}")
    
    # Resumo final
    print("\n" + "="*80)
    print("🎯 PRÓXIMOS PASSOS")
    print("="*80)
    print()
    print("1. Execute as otimizações prioritárias (listadas acima)")
    print("2. Re-execute o profiling para validar melhorias")
    print("3. Compare com: python scripts/compare_training_profiles.py")
    print()
    print("📚 Documentação:")
    print("   - docs/troubleshooting/training_bottlenecks.md")
    print("   - docs/planning/moe_caseiro_progresso.md")
    print()
    print("🔧 Comandos úteis:")
    print("   python scripts/profile_training_detailed.py --name <adapter>")
    print("   python scripts/compare_training_profiles.py <before> <after>")
    print("="*80)

if __name__ == "__main__":
    import time
    main()
