#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# scripts/download_codealpaca.py
"""
Baixa HuggingFaceH4/CodeAlpaca_20K e filtra apenas Python.
Converte para formato compatível com DatasetBuilder.
"""
import json
import sys
from pathlib import Path

def download_and_filter():
    try:
        from datasets import load_dataset
    except ImportError:
        print("Erro: datasets não instalado. Rode: pip install datasets")
        sys.exit(1)
    
    print("Baixando CodeAlpaca_20K...")
    ds = load_dataset("HuggingFaceH4/CodeAlpaca_20K", split="train")
    
    print(f"Total de samples: {len(ds)}")
    
    # Filtrar apenas Python
    python_samples = []
    for item in ds:
        instruction = item.get("prompt", "")
        response = item.get("completion", "")
        
        # Heurística: verificar se é Python
        is_python = (
            "python" in instruction.lower() or
            "def " in response or
            "import " in response or
            "class " in response or
            "```python" in response or
            response.strip().startswith(("def ", "import ", "class ", "from "))
        )
        
        if is_python and response.strip():
            # Extrair código se estiver em markdown
            code = response
            if "```python" in response:
                import re
                match = re.search(r"```python\s*(.*?)```", response, re.DOTALL)
                if match:
                    code = match.group(1).strip()
            elif "```" in response:
                import re
                match = re.search(r"```\s*(.*?)```", response, re.DOTALL)
                if match:
                    code = match.group(1).strip()
            
            python_samples.append({
                "messages": [
                    {"role": "user", "content": instruction.strip()},
                    {"role": "assistant", "content": code.strip()}
                ]
            })
    
    print(f"Samples Python filtrados: {len(python_samples)}")
    
    # Salvar
    out_dir = Path("data/raw")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "codealpaca_python.jsonl"
    
    with out_path.open("w", encoding="utf-8") as f:
        for sample in python_samples:
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")
    
    print(f"Salvo em: {out_path}")
    print(f"Tamanho: {out_path.stat().st_size / 1024:.1f} KB")
    
    # Mostrar exemplos
    print("\nExemplos:")
    for i, sample in enumerate(python_samples[:3], 1):
        print(f"\n[{i}] Instrução: {sample['messages'][0]['content'][:80]}...")
        print(f"    Código: {sample['messages'][1]['content'][:80]}...")

if __name__ == "__main__":
    download_and_filter()
