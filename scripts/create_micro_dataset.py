#!/usr/bin/env python3
"""
Cria dataset micro (~100 amostras) para treino oneshot rápido.
Pega as primeiras 100 linhas do dataset_foco_correcao.
"""
import json
from pathlib import Path

def create_micro_dataset(
    source_name: str = "dataset_foco_correcao",
    target_name: str = "dataset_micro_oneshot",
    max_samples: int = 100,
    split_ratio: float = 0.9,
):
    source_dir = Path("data/processed") / source_name
    target_dir = Path("data/processed") / target_name
    
    # Ler train.jsonl
    train_path = source_dir / "train.jsonl"
    if not train_path.exists():
        print(f"❌ Arquivo não encontrado: {train_path}")
        return
    
    with open(train_path, "r", encoding="utf-8") as f:
        lines = f.readlines()
    
    print(f"📊 Dataset original: {len(lines)} amostras")
    
    # Pegar primeiras N amostras
    micro_lines = lines[:max_samples]
    print(f"📦 Dataset micro: {len(micro_lines)} amostras")
    
    # Split
    n_train = int(len(micro_lines) * split_ratio)
    train_data = micro_lines[:n_train]
    val_data = micro_lines[n_train:]
    
    print(f"🎯 Train: {len(train_data)}, Val: {len(val_data)}")
    
    # Criar diretório
    target_dir.mkdir(parents=True, exist_ok=True)
    
    # Escrever train.jsonl
    train_out = target_dir / "train.jsonl"
    with open(train_out, "w", encoding="utf-8") as f:
        f.writelines(train_data)
    
    # Escrever val.jsonl
    val_out = target_dir / "val.jsonl"
    with open(val_out, "w", encoding="utf-8") as f:
        f.writelines(val_data)
    
    # Manifest
    manifest = {
        "name": target_name,
        "created_at": "2026-12-26T00:00:00+00:00",
        "sources": [str(train_path)],
        "config": {
            "dedup": "hash",
            "strict": False,
            "split": split_ratio,
            "by": "line",
        },
        "stats": {
            "total": len(micro_lines),
            "train": len(train_data),
            "val": len(val_data),
            "by_lang": {},
            "by_task": {},
            "avg_chars": 0,
        },
        "files": {
            "train_jsonl": str(train_out),
            "val_jsonl": str(val_out),
        },
        "sufficient": len(micro_lines) >= 50,
        "warning": None if len(micro_lines) >= 50 else f"dataset com {len(micro_lines)} amostras (<50)",
    }
    
    manifest_path = target_dir / "manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    
    print(f"✅ Dataset criado: {target_dir}")
    print(f"📄 Train: {train_out}")
    print(f"📄 Val: {val_out}")
    print(f"📄 Manifest: {manifest_path}")

if __name__ == "__main__":
    create_micro_dataset()
