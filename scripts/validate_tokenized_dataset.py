#!/usr/bin/env python3
"""
Valida que o dataset tokenizado foi criado corretamente.
"""
from pathlib import Path
from datasets import load_from_disk

def validate():
    """Valida dataset tokenizado."""
    tokenized_dir = Path("data/tokenized/python_format_v1")
    
    if not tokenized_dir.exists():
        print(f"❌ Diretório não existe: {tokenized_dir}")
        return False
    
    print(f"✅ Diretório existe: {tokenized_dir}")
    
    # Carrega train
    train_path = tokenized_dir / "train"
    if not train_path.exists():
        print(f"❌ Train não existe: {train_path}")
        return False
    
    train_data = load_from_disk(str(train_path))
    print(f"✅ Train carregado: {len(train_data)} amostras")
    
    # Verifica colunas
    expected_cols = {"input_ids", "attention_mask", "labels"}
    actual_cols = set(train_data.column_names)
    
    if expected_cols.issubset(actual_cols):
        print(f"✅ Colunas corretas: {actual_cols}")
    else:
        print(f"❌ Colunas faltando: {expected_cols - actual_cols}")
        return False
    
    # Verifica primeira amostra
    sample = train_data[0]
    print(f"\n📝 Amostra de exemplo:")
    print(f"   input_ids: {len(sample['input_ids'])} tokens")
    print(f"   attention_mask: {len(sample['attention_mask'])} tokens")
    print(f"   labels: {len(sample['labels'])} tokens")
    
    # Carrega val
    val_path = tokenized_dir / "val"
    if val_path.exists():
        val_data = load_from_disk(str(val_path))
        print(f"\n✅ Val carregado: {len(val_data)} amostras")
    else:
        print(f"\n⚠️  Val não existe (opcional)")
    
    print("\n" + "=" * 80)
    print("✅ Dataset tokenizado validado com sucesso!")
    print("=" * 80)
    return True

if __name__ == "__main__":
    validate()
