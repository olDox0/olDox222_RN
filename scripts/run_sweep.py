#!/usr/bin/env python3
"""
Mega-Step: Sweep rápido de hiperparâmetros LoRA.
Executa N treinos curtos (~2-5 min cada), ranqueia por val_loss, e gera leaderboard.

Uso:
    python scripts/run_sweep.py scripts/sweep_config.json
"""
import json
import sys
import time
import random
from pathlib import Path
from dataclasses import dataclass

# Adiciona o projeto ao path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.training.train import TrainConfig, train_lora
from datasets import load_dataset


@dataclass
class SweepResult:
    name: str
    lr: float
    rank: int
    alpha: int
    train_loss: float | None
    val_loss: float | None
    elapsed_s: float
    success: bool
    error: str | None = None


def create_subset(dataset_path: Path, subset_size: int, seed: int = 42) -> Path:
    """Cria um subset do dataset para treino rápido."""
    subset_dir = dataset_path.parent / f"{dataset_path.name}_subset_{subset_size}"
    subset_dir.mkdir(parents=True, exist_ok=True)
    
    # Carrega dataset original
    train_path = dataset_path / "train.jsonl"
    val_path = dataset_path / "val.jsonl"
    
    train_ds = load_dataset("json", data_files=str(train_path), split="train")
    val_ds = load_dataset("json", data_files=str(val_path), split="train") if val_path.exists() else None
    
    # Subsample
    rng = random.Random(seed)
    train_indices = rng.sample(range(len(train_ds)), min(subset_size, len(train_ds)))
    train_subset = train_ds.select(train_indices)
    
    # Salva subset
    train_out = subset_dir / "train.jsonl"
    with open(train_out, "w", encoding="utf-8") as f:
        for item in train_subset:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    
    if val_ds and len(val_ds) > 0:
        val_out = subset_dir / "val.jsonl"
        with open(val_out, "w", encoding="utf-8") as f:
            for item in val_ds:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")
    
    print(f"✓ Subset criado: {subset_dir} ({len(train_subset)} train, {len(val_ds) if val_ds else 0} val)")
    return subset_dir


def run_single(config_dict: dict, base_config: dict) -> SweepResult:
    """Executa um único treino LoRA."""
    name = config_dict["name"]
    print(f"\n{'='*60}")
    print(f"🚀 Iniciando {name}")
    print(f"   lr={config_dict['lr']}, rank={config_dict['rank']}, alpha={config_dict['alpha']}")
    print(f"{'='*60}")
    
    # Cria TrainConfig
    out_dir = Path("data/sweep") / name
    if out_dir.exists():
        print(f"⚠️  {out_dir} já existe, pulando")
        return SweepResult(
            name=name,
            lr=config_dict["lr"],
            rank=config_dict["rank"],
            alpha=config_dict["alpha"],
            train_loss=None,
            val_loss=None,
            elapsed_s=0,
            success=False,
            error="já existe"
        )
    
    cfg = TrainConfig(
        name=name,
        data_dir=Path(base_config["dataset_subset"]),
        base_model=base_config["base_model"],
        out_dir=out_dir,
        rank=config_dict["rank"],
        alpha=config_dict["alpha"],
        dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        epochs=base_config["epochs"],
        batch_size=base_config["batch_size"],
        grad_accum=2,
        lr=config_dict["lr"],
        max_length=base_config["max_length"],
        warmup_ratio=0.03,
        logging_steps=5,
        save_strategy="epoch",
        eval_strategy="epoch",
        patience=1,
        device="cpu",
        dtype="fp32",
        qlora=False,
        seed=base_config["seed"],
        watchdog_timeout=3600,  # 1 hora para o sweep
    )
    
    # Executa treino
    t0 = time.time()
    try:
        result = train_lora(cfg)
        elapsed = time.time() - t0
        
        if result.success:
            print(f"✅ {name} concluído em {elapsed:.1f}s")
            print(f"   train_loss={result.final_loss}, val_loss={result.val_loss}")
            return SweepResult(
                name=name,
                lr=config_dict["lr"],
                rank=config_dict["rank"],
                alpha=config_dict["alpha"],
                train_loss=result.final_loss,
                val_loss=result.val_loss,
                elapsed_s=elapsed,
                success=True
            )
        else:
            error = "; ".join(result.errors)
            print(f"❌ {name} falhou: {error}")
            return SweepResult(
                name=name,
                lr=config_dict["lr"],
                rank=config_dict["rank"],
                alpha=config_dict["alpha"],
                train_loss=None,
                val_loss=None,
                elapsed_s=elapsed,
                success=False,
                error=error
            )
    except Exception as e:
        elapsed = time.time() - t0
        print(f"❌ {name} exceção: {e}")
        return SweepResult(
            name=name,
            lr=config_dict["lr"],
            rank=config_dict["rank"],
            alpha=config_dict["alpha"],
            train_loss=None,
            val_loss=None,
            elapsed_s=elapsed,
            success=False,
            error=str(e)
        )


def generate_leaderboard(results: list[SweepResult], output_path: Path):
    """Gera leaderboard.csv ordenado por val_loss."""
    # Filtra apenas sucessos
    successful = [r for r in results if r.success and r.val_loss is not None]
    
    if not successful:
        print("⚠️  Nenhum treino bem-sucedido com val_loss")
        return
    
    # Ordena por val_loss (menor é melhor)
    successful.sort(key=lambda r: r.val_loss)
    
    # Gera CSV
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("rank,name,lr,rank_param,alpha,train_loss,val_loss,elapsed_s\n")
        for i, r in enumerate(successful, 1):
            f.write(f"{i},{r.name},{r.lr},{r.rank},{r.alpha},{r.train_loss},{r.val_loss},{r.elapsed_s:.1f}\n")
    
    print(f"\n{'='*60}")
    print(f"🏆 LEADERBOARD (ordenado por val_loss)")
    print(f"{'='*60}")
    print(f"{'Rank':<6}{'Name':<12}{'LR':<10}{'Rank':<6}{'Alpha':<6}{'Train Loss':<12}{'Val Loss':<12}{'Time':<8}")
    print(f"{'-'*60}")
    for i, r in enumerate(successful, 1):
        print(f"{i:<6}{r.name:<12}{r.lr:<10.2e}{r.rank:<6}{r.alpha:<6}{r.train_loss:<12.4f}{r.val_loss:<12.4f}{r.elapsed_s:<8.1f}s")
    
    print(f"\n✓ Leaderboard salvo em: {output_path}")
    print(f"\n🎯 Vencedor: {successful[0].name} (val_loss={successful[0].val_loss:.4f})")
    print(f"   Próximo passo: orn models merge {successful[0].name} --base <gguf> --out <output>")


def main():
    if len(sys.argv) < 2:
        print("Uso: python scripts/run_sweep.py <config.json>")
        sys.exit(1)
    
    config_path = Path(sys.argv[1])
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)
    
    print(f"📋 Configurando Mega-Step Sweep")
    print(f"   Dataset: {config['dataset']}")
    print(f"   Subset: {config['subset_size']} amostras")
    print(f"   Combinações: {len(config['combinations'])}")
    print(f"   Tempo estimado: {len(config['combinations']) * 5} min")
    
    # Cria subset
    dataset_path = Path(config["dataset"])
    subset_path = create_subset(dataset_path, config["subset_size"], config.get("seed", 42))
    config["dataset_subset"] = str(subset_path)
    
    # Executa sweep
    results = []
    for combo in config["combinations"]:
        result = run_single(combo, config)
        results.append(result)
    
    # Gera leaderboard
    leaderboard_path = Path("data/sweep/leaderboard.csv")
    leaderboard_path.parent.mkdir(parents=True, exist_ok=True)
    generate_leaderboard(results, leaderboard_path)
    
    # Salva resultados brutos
    results_path = Path("data/sweep/results.json")
    with open(results_path, "w", encoding="utf-8") as f:
        json.dump([r.__dict__ for r in results], f, indent=2, ensure_ascii=False)
    print(f"✓ Resultados brutos salvos em: {results_path}")


if __name__ == "__main__":
    main()
