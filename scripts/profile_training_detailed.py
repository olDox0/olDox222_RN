#!/usr/bin/env python3
"""
Profiling detalhado do pipeline de treino ORN.
Identifica gargalos usando cProfile, memory_profiler e análise de I/O.

Uso:
    python scripts/profile_training_detailed.py --name python_format_v1

Saída:
    - telemetry/training_profile_detailed/profile_*.json (dados brutos)
    - telemetry/training_profile_detailed/profile_*.txt (relatório legível)
    - telemetry/training_profile_detailed/profile_*.html (visualização)
"""
import cProfile
import pstats
import io
import time
import json
import psutil
import os
import sys
from pathlib import Path
from typing import Dict, Any, List
from dataclasses import dataclass, asdict
from datetime import datetime
import threading

@dataclass
class PhaseMetrics:
    """Métricas de uma fase do treino."""
    name: str
    duration_s: float
    cpu_percent_avg: float
    cpu_percent_max: float
    memory_mb_avg: float
    memory_mb_peak: float
    disk_read_mb: float
    disk_write_mb: float
    top_functions: List[Dict[str, Any]]

@dataclass
class TrainingProfile:
    """Perfil completo do treino."""
    timestamp: str
    config: Dict[str, Any]
    phases: List[PhaseMetrics]
    total_duration_s: float
    bottlenecks: List[Dict[str, Any]]
    recommendations: List[str]

class SystemMonitor:
    """Monitora recursos do sistema em tempo real."""

    def __init__(self):
        self.process = psutil.Process()
        self.samples = []
        self.monitoring = False
        self.thread = None

    def start(self):
        """Inicia monitoramento."""
        self.monitoring = True
        self.samples = []

        def _monitor():
            while self.monitoring:
                try:
                    cpu = self.process.cpu_percent(interval=0.1)
                    mem = self.process.memory_info().rss / 1024 / 1024  # MB
                    io = self.process.io_counters()

                    self.samples.append({
                        'timestamp': time.time(),
                        'cpu_percent': cpu,
                        'memory_mb': mem,
                        'disk_read_mb': io.read_bytes / 1024 / 1024,
                        'disk_write_mb': io.write_bytes / 1024 / 1024,
                    })

                    time.sleep(0.5)
                except Exception as e:
                    print(f"[MONITOR] Erro: {e}")
                    break

        self.thread = threading.Thread(target=_monitor, daemon=True)
        self.thread.start()

    def stop(self) -> Dict[str, float]:
        """Para monitoramento e retorna estatísticas."""
        self.monitoring = False
        if self.thread:
            self.thread.join(timeout=2)

        if not self.samples:
            return {}

        cpu_values = [s['cpu_percent'] for s in self.samples]
        mem_values = [s['memory_mb'] for s in self.samples]
        read_values = [s['disk_read_mb'] for s in self.samples]
        write_values = [s['disk_write_mb'] for s in self.samples]

        return {
            'cpu_avg': sum(cpu_values) / len(cpu_values),
            'cpu_max': max(cpu_values),
            'memory_avg': sum(mem_values) / len(mem_values),
            'memory_peak': max(mem_values),
            'disk_read_total': max(read_values) - min(read_values),
            'disk_write_total': max(write_values) - min(write_values),
        }

def profile_phase(phase_name: str, func, monitor: SystemMonitor, *args, **kwargs):
    """Profile uma fase específica com cProfile e monitor de sistema."""
    print(f"\n{'='*80}")
    print(f"[PROFILING] Fase: {phase_name}")
    print(f"{'='*80}")

    # Inicia monitor
    monitor.start()

    # Inicia cProfile
    profiler = cProfile.Profile()
    profiler.enable()

    # Executa função
    start_time = time.time()
    result = func(*args, **kwargs)
    duration = time.time() - start_time

    # Para cProfile
    profiler.disable()

    # Para monitor
    metrics = monitor.stop()

    # Extrai top funções
    s = io.StringIO()
    ps = pstats.Stats(profiler, stream=s)
    ps.sort_stats('cumulative')
    ps.print_stats(20)

    # Parse top functions
    top_funcs = []
    for line in s.getvalue().split('\n')[7:27]:  # Pula header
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
                    'filename': parts[5] if len(parts) > 5 else '',
                })
            except (ValueError, IndexError):
                continue

    # Cria métricas da fase
    phase_metrics = PhaseMetrics(
        name=phase_name,
        duration_s=duration,
        cpu_percent_avg=metrics.get('cpu_avg', 0),
        cpu_percent_max=metrics.get('cpu_max', 0),
        memory_mb_avg=metrics.get('memory_avg', 0),
        memory_mb_peak=metrics.get('memory_peak', 0),
        disk_read_mb=metrics.get('disk_read_total', 0),
        disk_write_mb=metrics.get('disk_write_total', 0),
        top_functions=top_funcs,
    )

    print(f"  Duração: {duration:.2f}s")
    print(f"  CPU: {phase_metrics.cpu_percent_avg:.1f}% avg, {phase_metrics.cpu_percent_max:.1f}% max")
    print(f"  Memória: {phase_metrics.memory_mb_avg:.1f} MB avg, {phase_metrics.memory_mb_peak:.1f} MB peak")
    print(f"  Disco: {phase_metrics.disk_read_mb:.1f} MB read, {phase_metrics.disk_write_mb:.1f} MB write")

    return result, phase_metrics

def identify_bottlenecks(phases: List[PhaseMetrics]) -> List[Dict[str, Any]]:
    """Identifica gargalos baseado nas métricas."""
    bottlenecks = []
    total_duration = sum(p.duration_s for p in phases)

    for phase in phases:
        # Gargalo 1: Fase muito lenta
        if phase.duration_s > total_duration * 0.5:
            bottlenecks.append({
                'type': 'slow_phase',
                'phase': phase.name,
                'duration_s': phase.duration_s,
                'percent_of_total': (phase.duration_s / total_duration) * 100,
                'severity': 'high',
                'description': f"Fase '{phase.name}' consome {phase.duration_s/total_duration*100:.1f}% do tempo total",
            })

        # Gargalo 2: CPU subutilizada
        if phase.cpu_percent_avg < 50 and phase.duration_s > 60:
            bottlenecks.append({
                'type': 'cpu_underutilized',
                'phase': phase.name,
                'cpu_avg': phase.cpu_percent_avg,
                'duration_s': phase.duration_s,
                'severity': 'medium',
                'description': f"CPU subutilizada ({phase.cpu_percent_avg:.1f}%) em fase longa ({phase.duration_s:.1f}s)",
            })

        # Gargalo 3: Pico de memória
        if phase.memory_mb_peak > 8000:  # 8GB
            bottlenecks.append({
                'type': 'high_memory',
                'phase': phase.name,
                'memory_peak_mb': phase.memory_mb_peak,
                'severity': 'high',
                'description': f"Pico de memória alto ({phase.memory_mb_peak:.1f} MB) pode causar swapping",
            })

        # Gargalo 4: I/O intenso
        if phase.disk_read_mb + phase.disk_write_mb > 1000:  # 1GB
            bottlenecks.append({
                'type': 'high_io',
                'phase': phase.name,
                'disk_total_mb': phase.disk_read_mb + phase.disk_write_mb,
                'severity': 'medium',
                'description': f"I/O intenso ({phase.disk_read_mb + phase.disk_write_mb:.1f} MB) pode indicar bottleneck de disco",
            })

    # Ordena por severidade
    severity_order = {'high': 0, 'medium': 1, 'low': 2}
    bottlenecks.sort(key=lambda b: severity_order.get(b['severity'], 3))

    return bottlenecks

def generate_recommendations(bottlenecks: List[Dict[str, Any]], phases: List[PhaseMetrics]) -> List[str]:
    """Gera recomendações de otimização baseadas nos gargalos."""
    recommendations = []

    for b in bottlenecks:
        if b['type'] == 'slow_phase':
            phase_name = b['phase']

            if 'load_model' in phase_name:
                recommendations.append(
                    "⚡ OTIMIZAÇÃO: Use modelo quantizado (Q4_K_M ou Q2_K) para reduzir tempo de carregamento"
                )
                recommendations.append(
                    "⚡ OTIMIZAÇÃO: Habilite mmap=True e use_mlock=False para carregamento mais rápido"
                )

            elif 'tokenization' in phase_name:
                recommendations.append(
                    "⚡ OTIMIZAÇÃO: Pré-tokenize o dataset e salve em disco (.arrow format)"
                )
                recommendations.append(
                    "⚡ OTIMIZAÇÃO: Use num_proc=4 para tokenização paralela"
                )

            elif 'training' in phase_name:
                recommendations.append(
                    "⚡ OTIMIZAÇÃO: Aumente batch_size para melhor utilização de CPU"
                )
                recommendations.append(
                    "⚡ OTIMIZAÇÃO: Habilite gradient_checkpointing=True para reduzir uso de memória"
                )
                recommendations.append(
                    "⚡ OTIMIZAÇÃO: Use fp16=True se hardware suportar (2x mais rápido)"
                )

        elif b['type'] == 'cpu_underutilized':
            recommendations.append(
                f"⚡ OTIMIZAÇÃO: Aumente num_workers no DataLoader para {b['phase']}"
            )
            recommendations.append(
                "⚡ OTIMIZAÇÃO: Use prefetch_factor=2 para overlapping de I/O e computação"
            )

        elif b['type'] == 'high_memory':
            recommendations.append(
                "⚡ OTIMIZAÇÃO: Reduza max_length para 256 ou 384"
            )
            recommendations.append(
                "⚡ OTIMIZAÇÃO: Use batch_size=1 com gradient_accumulation_steps=4"
            )
            recommendations.append(
                "⚡ OTIMIZAÇÃO: Habilite gradient_checkpointing=True"
            )

        elif b['type'] == 'high_io':
            recommendations.append(
                "⚡ OTIMIZAÇÃO: Use SSD NVMe em vez de HDD"
            )
            recommendations.append(
                "⚡ OTIMIZAÇÃO: Aumente save_steps para reduzir escritas de checkpoint"
            )
            recommendations.append(
                "⚡ OTIMIZAÇÃO: Desabilite logging se não necessário"
            )

    # Recomendações gerais
    recommendations.append(
        "📊 MONITORAMENTO: Use 'python -m torch.utils.tensorboard' para visualizar training curves"
    )
    recommendations.append(
        "🔧 DEBUG: Execute com ORN_DEBUG=1 para logs detalhados"
    )

    return recommendations

def generate_html_report(profile: TrainingProfile, output_path: Path):
    """Gera relatório HTML interativo."""
    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <title>Training Profile Report</title>
    <style>
        body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; margin: 20px; background: #1e1e1e; color: #d4d4d4; }}
        h1 {{ color: #569cd6; border-bottom: 2px solid #569cd6; padding-bottom: 10px; }}
        h2 {{ color: #4ec9b0; margin-top: 30px; }}
        .phase {{ background: #252526; border: 1px solid #3e3e42; border-radius: 5px; padding: 15px; margin: 10px 0; }}
        .phase h3 {{ color: #ce9178; margin-top: 0; }}
        .metric {{ display: inline-block; margin: 5px 15px 5px 0; }}
        .metric-label {{ color: #9cdcfe; font-weight: bold; }}
        .metric-value {{ color: #b5cea8; }}
        .bottleneck {{ background: #3c1f1f; border: 1px solid #f48771; border-radius: 5px; padding: 10px; margin: 10px 0; }}
        .bottleneck.high {{ border-color: #f48771; }}
        .bottleneck.medium {{ border-color: #dcdcaa; }}
        .recommendation {{ background: #1f3c1f; border: 1px solid #4ec9b0; border-radius: 5px; padding: 10px; margin: 10px 0; }}
        table {{ border-collapse: collapse; width: 100%; margin: 10px 0; }}
        th, td {{ border: 1px solid #3e3e42; padding: 8px; text-align: left; }}
        th {{ background: #252526; color: #569cd6; }}
        .severity-high {{ color: #f48771; font-weight: bold; }}
        .severity-medium {{ color: #dcdcaa; }}
        .severity-low {{ color: #9cdcfe; }}
    </style>
</head>
<body>
    <h1>🔍 Training Profile Report</h1>
    <p><strong>Timestamp:</strong> {profile.timestamp}</p>
    <p><strong>Duração Total:</strong> {profile.total_duration_s:.2f}s ({profile.total_duration_s/60:.1f} min)</p>

    <h2>📊 Fases do Treino</h2>
"""

    for phase in profile.phases:
        html += f"""
    <div class="phase">
        <h3>{phase.name}</h3>
        <div class="metric">
            <span class="metric-label">Duração:</span>
            <span class="metric-value">{phase.duration_s:.2f}s</span>
        </div>
        <div class="metric">
            <span class="metric-label">CPU:</span>
            <span class="metric-value">{phase.cpu_percent_avg:.1f}% avg / {phase.cpu_percent_max:.1f}% max</span>
        </div>
        <div class="metric">
            <span class="metric-label">Memória:</span>
            <span class="metric-value">{phase.memory_mb_avg:.1f} MB avg / {phase.memory_mb_peak:.1f} MB peak</span>
        </div>
        <div class="metric">
            <span class="metric-label">Disco:</span>
            <span class="metric-value">{phase.disk_read_mb:.1f} MB read / {phase.disk_write_mb:.1f} MB write</span>
        </div>

        <h4>Top 10 Funções (por tempo cumulativo)</h4>
        <table>
            <tr>
                <th>Chamadas</th>
                <th>Tempo Total (s)</th>
                <th>Tempo/Chamada (s)</th>
                <th>Tempo Cumulativo (s)</th>
                <th>Função</th>
            </tr>
"""
        for func in phase.top_functions[:10]:
            html += f"""
            <tr>
                <td>{func['ncalls']}</td>
                <td>{func['tottime']:.3f}</td>
                <td>{func['percall']:.6f}</td>
                <td>{func['cumtime']:.3f}</td>
                <td>{func['filename']}</td>
            </tr>
"""
        html += """
        </table>
    </div>
"""

    html += """
    <h2>🚨 Gargalos Identificados</h2>
"""

    if not profile.bottlenecks:
        html += "<p>✅ Nenhum gargalo crítico identificado!</p>"
    else:
        for b in profile.bottlenecks:
            severity_class = f"severity-{b['severity']}"
            html += f"""
    <div class="bottleneck {b['severity']}">
        <strong class="{severity_class}">[{b['severity'].upper()}]</strong>
        {b['description']}
    </div>
"""

    html += """
    <h2>💡 Recomendações de Otimização</h2>
"""

    for rec in profile.recommendations:
        html += f"""
    <div class="recommendation">
        {rec}
    </div>
"""

    html += """
</body>
</html>
"""

    output_path.write_text(html, encoding='utf-8')
    print(f"\n[REPORT] HTML gerado: {output_path}")

def generate_txt_report(profile: TrainingProfile, output_path: Path):
    """Gera relatório TXT legível."""
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("="*80 + "\n")
        f.write("RELATÓRIO DE PROFILING - TREINO ORN\n")
        f.write("="*80 + "\n\n")

        f.write(f"Timestamp: {profile.timestamp}\n")
        f.write(f"Duração Total: {profile.total_duration_s:.2f}s ({profile.total_duration_s/60:.1f} min)\n\n")

        f.write("CONFIGURAÇÃO\n")
        f.write("-"*80 + "\n")
        for k, v in profile.config.items():
            f.write(f"  {k}: {v}\n")
        f.write("\n")

        f.write("FASES DO TREINO\n")
        f.write("-"*80 + "\n")
        for phase in profile.phases:
            f.write(f"\n{phase.name}:\n")
            f.write(f"  Duração: {phase.duration_s:.2f}s\n")
            f.write(f"  CPU: {phase.cpu_percent_avg:.1f}% avg, {phase.cpu_percent_max:.1f}% max\n")
            f.write(f"  Memória: {phase.memory_mb_avg:.1f} MB avg, {phase.memory_mb_peak:.1f} MB peak\n")
            f.write(f"  Disco: {phase.disk_read_mb:.1f} MB read, {phase.disk_write_mb:.1f} MB write\n")

            f.write(f"\n  Top 10 Funções:\n")
            for func in phase.top_functions[:10]:
                f.write(f"    {func['cumtime']:8.3f}s  {func['ncalls']:>8}  {func['filename']}\n")

        f.write("\n" + "="*80 + "\n")
        f.write("GARGALOS IDENTIFICADOS\n")
        f.write("="*80 + "\n")

        if not profile.bottlenecks:
            f.write("✅ Nenhum gargalo crítico identificado!\n")
        else:
            for b in profile.bottlenecks:
                f.write(f"\n[{b['severity'].upper()}] {b['description']}\n")

        f.write("\n" + "="*80 + "\n")
        f.write("RECOMENDAÇÕES DE OTIMIZAÇÃO\n")
        f.write("="*80 + "\n\n")

        for i, rec in enumerate(profile.recommendations, 1):
            f.write(f"{i}. {rec}\n")

def main():
    """Executa profiling completo do treino."""
    import argparse

    parser = argparse.ArgumentParser(description="Profiling detalhado do treino ORN")
    parser.add_argument("--name", required=True, help="Nome do adapter (ex: python_format_v1)")
    parser.add_argument("--data", default=None, help="Caminho do dataset (default: data/processed/<name>)")
    parser.add_argument("--base", default="HuggingFaceTB/SmolLM2-135M-Instruct", help="Modelo base")
    parser.add_argument("--epochs", type=int, default=1, help="Número de epochs")
    parser.add_argument("--batch-size", type=int, default=1, help="Batch size")
    parser.add_argument("--max-length", type=int, default=256, help="Max length")

    args = parser.parse_args()

    # Configuração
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
        'patience': 2,
    }

    print("="*80)
    print("🔍 PROFILING DETALHADO DO TREINO ORN")
    print("="*80)
    print(f"\nConfiguração:")
    for k, v in config.items():
        print(f"  {k}: {v}")

    # Importa módulos
    from datasets import load_dataset
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import LoraConfig, get_peft_model

    # Cria monitor
    monitor = SystemMonitor()

    # Profiling de cada fase
    phases = []

    # Fase 1: Import
    def phase_import():
        from engine.training.train import TrainConfig, train_lora
        from datasets import load_dataset
        from transformers import AutoTokenizer, AutoModelForCausalLM
        from peft import LoraConfig, get_peft_model
        return True

    _, metrics = profile_phase("import_modules", phase_import, monitor)
    phases.append(metrics)

    # Fase 2: Load dataset
    def phase_load_dataset():
        print("\n[FASE 2] Carregando dataset...")
        train_path = Path(config['data_dir']) / "train.jsonl"
        val_path = Path(config['data_dir']) / "val.jsonl"

        if not train_path.exists():
            raise FileNotFoundError(f"Dataset não encontrado: {train_path}")

        train_data = load_dataset("json", data_files=str(train_path), split="train")
        val_data = load_dataset("json", data_files=str(val_path), split="train") if val_path.exists() else None
        return train_data, val_data

    train_data, val_data = profile_phase("load_dataset", phase_load_dataset, monitor)[0]
    _, metrics = profile_phase("load_dataset", phase_load_dataset, monitor)
    phases.append(metrics)

    # Fase 3: Load tokenizer
    def phase_load_tokenizer():
        tokenizer = AutoTokenizer.from_pretrained(config['base_model'])
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        return tokenizer

    tokenizer = profile_phase("load_tokenizer", phase_load_tokenizer, monitor)[0]
    _, metrics = profile_phase("load_tokenizer", phase_load_tokenizer, monitor)
    phases.append(metrics)

    # Fase 4: Load model
    def phase_load_model():
        model = AutoModelForCausalLM.from_pretrained(
            config['base_model'],
            torch_dtype="float32"
        )
        return model

    model = profile_phase("load_model", phase_load_model, monitor)[0]
    _, metrics = profile_phase("load_model", phase_load_model, monitor)
    phases.append(metrics)

    # Fase 5: Setup LoRA
    def phase_setup_lora():
        lora_config = LoraConfig(
            r=config['rank'],
            lora_alpha=config['alpha'],
            target_modules=["q_proj", "v_proj"],
            lora_dropout=0.1,
            bias="none",
            task_type="CAUSAL_LM"
        )
        model_with_lora = get_peft_model(model, lora_config)
        return model_with_lora

    _, metrics = profile_phase("setup_lora", phase_setup_lora, monitor)
    phases.append(metrics)

    # Identifica gargalos
    bottlenecks = identify_bottlenecks(phases)

    # Gera recomendações
    recommendations = generate_recommendations(bottlenecks, phases)

    # Cria perfil completo
    total_duration = sum(p.duration_s for p in phases)
    profile = TrainingProfile(
        timestamp=datetime.now().isoformat(),
        config=config,
        phases=phases,
        total_duration_s=total_duration,
        bottlenecks=bottlenecks,
        recommendations=recommendations,
    )

    # Salva relatório JSON
    output_dir = Path("telemetry/training_profile_detailed")
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = int(time.time())
    json_path = output_dir / f"profile_{timestamp}.json"
    with open(json_path, 'w') as f:
        json.dump(asdict(profile), f, indent=2)

    print(f"\n[REPORT] JSON salvo: {json_path}")

    # Salva relatório TXT
    txt_path = output_dir / f"profile_{timestamp}.txt"
    generate_txt_report(profile, txt_path)
    print(f"[REPORT] TXT salvo: {txt_path}")

    # Gera relatório HTML
    html_path = output_dir / f"profile_{timestamp}.html"
    generate_html_report(profile, html_path)

    # Imprime resumo
    print("\n" + "="*80)
    print("📊 RESUMO DO PROFILING")
    print("="*80)
    print(f"\nDuração total: {total_duration:.2f}s ({total_duration/60:.1f} min)")
    print(f"\nGargalos identificados: {len(bottlenecks)}")
    for b in bottlenecks:
        print(f"  - [{b['severity'].upper()}] {b['description']}")

    print(f"\nRecomendações: {len(recommendations)}")
    for rec in recommendations[:5]:  # Top 5
        print(f"  {rec}")

    print(f"\nRelatórios completos em:")
    print(f"  - {json_path}")
    print(f"  - {txt_path}")
    print(f"  - {html_path}")

if __name__ == "__main__":
    main()
