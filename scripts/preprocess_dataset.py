#!/usr/bin/env python3
"""
Pré-processa dataset para acelerar treino.
Tokeniza uma vez e salva em disco para reutilização.
"""
import sys
from pathlib import Path

def preprocess_dataset(dataset_name: str, model_name: str, output_dir: str):
    """Tokeniza e salva dataset para uso futuro."""
    
    print(f"[PREPROCESS] Carregando dataset: {dataset_name}")
    from datasets import load_dataset
    
    train_path = Path(f"data/processed/{dataset_name}/train.jsonl")
    val_path = Path(f"data/processed/{dataset_name}/val.jsonl")
    
    if not train_path.exists():
        print(f"❌ Dataset não encontrado: {train_path}")
        sys.exit(1)
    
    train_data = load_dataset("json", data_files=str(train_path), split="train")
    val_data = load_dataset("json", data_files=str(val_path), split="train") if val_path.exists() else None
    
    print(f"[PREPROCESS] Carregando tokenizer: {model_name}")
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    
    def tokenize_function(examples):
        """Tokeniza um batch de exemplos."""
        texts = []
        for messages in examples["messages"]:
            # Monta prompt ChatML
            parts = [f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages]
            parts.append("<|im_start|>assistant\n")
            text = "".join(parts)
            texts.append(text)
        
        return tokenizer(texts, truncation=True, max_length=384, padding="max_length")
    
    print(f"[PREPROCESS] Tokenizando train ({len(train_data)} amostras)...")
    tokenized_train = train_data.map(tokenize_function, batched=True, remove_columns=["messages"])
    
    tokenized_val = None
    if val_data:
        print(f"[PREPROCESS] Tokenizando val ({len(val_data)} amostras)...")
        tokenized_val = val_data.map(tokenize_function, batched=True, remove_columns=["messages"])
    
    print(f"[PREPROCESS] Salvando em: {output_dir}")
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    tokenized_train.save_to_disk(str(output_path / "train"))
    if tokenized_val:
        tokenized_val.save_to_disk(str(output_path / "val"))
    
    print(f"[PREPROCESS] Concluído!")
    print(f"  Train: {len(tokenized_train)} amostras tokenizadas")
    if tokenized_val:
        print(f"  Val:   {len(tokenized_val)} amostras tokenizadas")
    print(f"  Salvo em: {output_path}")

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Pré-processa dataset para treino")
    parser.add_argument("--dataset", default="python_format_v1", help="Nome do dataset")
    parser.add_argument("--model", default="HuggingFaceTB/SmolLM2-135M-Instruct", help="Modelo base")
    parser.add_argument("--output", default="data/tokenized/python_format_v1", help="Diretório de saída")
    
    args = parser.parse_args()
    
    preprocess_dataset(
        dataset_name=args.dataset,
        model_name=args.model,
        output_dir=args.output
    )
