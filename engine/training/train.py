# -*- coding: utf-8 -*-
"""
Training pipeline for ORN models.
Deus: Hefesto (forja) + Dionísio (experimentação).
"""
from __future__ import annotations
import json
import os
import sys
import time
import traceback
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Otimizações de performance
os.environ['TORCH_DISTRIBUTED_DEBUG'] = 'OFF'
os.environ['HF_HOME'] = str(Path('./cache/huggingface').resolve())
os.environ['TRANSFORMERS_CACHE'] = str(Path('./cache/huggingface').resolve())

# Aumenta timeout do watchdog para 1 hora (era 15 min)
WATCHDOG_TIMEOUT = 3600  # segundos

@dataclass
class TrainConfig:
    """Configuração de treino."""
    name: str
    data_dir: Path
    base_model: str = "HuggingFaceTB/SmolLM2-135M-Instruct"
    out_dir: Path | None = None
    
    # LoRA
    rank: int = 8
    alpha: int = 16
    dropout: float = 0.05
    target_modules: list[str] = field(default_factory=lambda: ["q_proj", "k_proj", "v_proj", "o_proj"])
    
    # Treino
    epochs: int = 3
    batch_size: int = 4
    grad_accum: int = 2
    lr: float = 5e-5
    max_length: int = 512
    patience: int = 2
    
    # Hardware
    device: str = "cpu"
    dtype: str = "fp32"
    qlora: bool = False
    
    # Debug
    verbose: bool = False

@dataclass
class TrainResult:
    """Resultado do treino."""
    success: bool
    adapter_dir: Path | None = None
    final_loss: float | None = None
    val_loss: float | None = None
    elapsed_s: float = 0.0
    errors: list[str] = field(default_factory=list)

def _load_datasets(data_dir: Path):
    """Carrega datasets de treino e validação."""
    from datasets import load_dataset
    
    train_path = data_dir / "train.jsonl"
    val_path = data_dir / "val.jsonl"
    
    if not train_path.exists():
        raise FileNotFoundError(f"train.jsonl não encontrado: {train_path}")
    
    print(f"[DEBUG] Carregando train: {train_path}")
    train = load_dataset("json", data_files=str(train_path), split="train")
    print(f"[DEBUG] Train carregado: {len(train)} amostras")
    
    val = None
    if val_path.exists():
        print(f"[DEBUG] Carregando val: {val_path}")
        val = load_dataset("json", data_files=str(val_path), split="train")
        print(f"[DEBUG] Val carregado: {len(val)} amostras")
    else:
        print(f"[DEBUG] val.jsonl não encontrado, pulando validação")
    
    return train, val

def _load_model(cfg: TrainConfig):
    """Carrega modelo base e tokenizer."""
    print(f"[DEBUG] Carregando modelo base: {cfg.base_model}")
    from transformers import AutoModelForCausalLM, AutoTokenizer
    
    tokenizer = AutoTokenizer.from_pretrained(cfg.base_model)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    
    print(f"[DEBUG] Tokenizer carregado: vocab_size={tokenizer.vocab_size}")
    
    # Determina dtype
    import torch
    if cfg.dtype == "fp16":
        dtype = torch.float16
    elif cfg.dtype == "bf16":
        dtype = torch.bfloat16
    else:
        dtype = torch.float32
    
    print(f"[DEBUG] Dtype: {dtype}")
    
    # Carrega modelo
    load_kwargs = {
        "dtype": dtype,
        "device_map": None,
    }
    
    if cfg.qlora:
        from transformers import BitsAndBytesConfig
        load_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_compute_dtype=torch.float32,
            bnb_4bit_use_double_quant=True,
            bnb_4bit_quant_type="nf4",
        )
        print(f"[DEBUG] QLoRA ativado")
    
    print(f"[DEBUG] Carregando modelo (pode demorar)...")
    model = AutoModelForCausalLM.from_pretrained(cfg.base_model, **load_kwargs)
    print(f"[DEBUG] Modelo carregado: {model.config.model_type}")
    
    return model, tokenizer

def _prepare_dataset(train, val, tokenizer, cfg: TrainConfig):
    """Tokeniza e prepara datasets."""
    from datasets import Dataset
    
    print(f"[DEBUG] Preparando dataset (max_length={cfg.max_length})")
    
    pad_id = tokenizer.pad_token_id or 0
    eos_id = tokenizer.eos_token_id or 0
    
    def _process_one(sample: dict) -> dict:
        """Processa uma amostra."""
        messages = list(sample.get("messages", []))
        
        # Adiciona system prompt se não houver
        if not any(m.get("role") == "system" for m in messages):
            messages = [{"role": "system", "content": "Você é um assistente de código Python."}] + messages
        
        # Monta prompt ChatML
        parts = [f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages]
        parts.append("<|im_start|>assistant\n")
        text = "".join(parts)
        
        # Tokeniza
        enc = tokenizer(text, truncation=True, max_length=cfg.max_length, padding=False)
        ids = enc["input_ids"]
        
        # Garante que é lista plana
        depth = 0
        while isinstance(ids, list) and len(ids) >= 1 and isinstance(ids[0], list):
            ids = ids[0]
            depth += 1
            if depth > 5:
                break
        
        try:
            ids = [int(t) for t in ids]
        except (TypeError, ValueError):
            ids = [eos_id]
        
        if not ids:
            ids = [eos_id]
        
        # Labels: -100 para tokens de padding
        labels = [tok if tok != pad_id else -100 for tok in ids]
        
        return {
            "input_ids": list(ids),
            "attention_mask": [1] * len(ids),
            "labels": list(labels),
        }
    
    # Processa train
    print(f"[DEBUG] Processando {len(train)} amostras de train...")
    train_rows = []
    for i, sample in enumerate(train):
        if cfg.verbose and i % 50 == 0:
            print(f"  [{i}/{len(train)}]")
        try:
            train_rows.append(_process_one(sample))
        except Exception as e:
            print(f"[WARN] Erro na amostra {i}: {e}")
            continue
    
    print(f"[DEBUG] Train processado: {len(train_rows)} amostras válidas")
    
    # Diagnóstico de lengths
    lens = [len(r["input_ids"]) for r in train_rows]
    if lens:
        truncated = sum(1 for l in lens if l >= cfg.max_length)
        print(f"[DIAG] lens: min={min(lens)} max={max(lens)} avg={sum(lens)//len(lens)} max_cfg={cfg.max_length} truncated={truncated}/{len(lens)}")
        if truncated > 0:
            print(f"[WARN-TRUNC] {truncated} samples batendo max_length")
    
    # Valida labels
    for i, row in enumerate(train_rows):
        if row["labels"] and isinstance(row["labels"][0], list):
            raise RuntimeError(f"[DIAG] sample {i} nested labels: {row['labels'][:3]}")
        if any(not isinstance(t, int) for t in row["labels"]):
            raise RuntimeError(f"[DIAG] sample {i} non-int labels: {row['labels'][:3]}")
    
    tokenized_train = Dataset.from_list(train_rows)
    
    # Processa val
    tokenized_val = None
    if val is not None and len(val) > 0:
        print(f"[DEBUG] Processando {len(val)} amostras de val...")
        val_rows = []
        for i, sample in enumerate(val):
            try:
                val_rows.append(_process_one(sample))
            except Exception as e:
                print(f"[WARN] Erro na amostra val {i}: {e}")
                continue
        print(f"[DEBUG] Val processado: {len(val_rows)} amostras válidas")
        tokenized_val = Dataset.from_list(val_rows)
    
    return tokenized_train, tokenized_val

def _watchdog(timeout: int = WATCHDOG_TIMEOUT):
    """Watchdog que aborta o treino se demorar demais."""
    def _watchdog_thread():
        import time
        start = time.time()
        while True:
            elapsed = time.time() - start
            if elapsed > timeout:
                print(f"\n[WATCHDOG] Treino excedeu {timeout}s ({elapsed:.1f}s) — abortando", flush=True)
                import os
                import signal
                os.kill(os.getpid(), signal.SIGINT)
                break
            time.sleep(10)  # Verifica a cada 10s
    
    thread = threading.Thread(target=_watchdog_thread, daemon=True)
    thread.start()
    return thread

def train_lora(cfg: TrainConfig) -> TrainResult:
    """Executa treino LoRA."""
    t0 = time.monotonic()
    
    print(f"\n{'='*60}")
    print(f"TRAIN LORA: {cfg.name}")
    print(f"{'='*60}")
    print(f"Base model: {cfg.base_model}")
    print(f"Data dir: {cfg.data_dir}")
    print(f"Rank: {cfg.rank}, Alpha: {cfg.alpha}")
    print(f"Epochs: {cfg.epochs}, Batch: {cfg.batch_size}")
    print(f"Max length: {cfg.max_length}")
    print(f"Watchdog: {WATCHDOG_TIMEOUT}s")
    print(f"{'='*60}\n")
    
    # Verifica se output já existe
    out_dir = Path(cfg.out_dir) if cfg.out_dir else (Path("data/training") / cfg.name)
    if out_dir.exists() and (out_dir / "adapter_model.safetensors").exists():
        return TrainResult(
            success=False,
            errors=[f"adapter já existe em {out_dir} (delete ou use outro --out)"],
            elapsed_s=round(time.monotonic() - t0, 2),
        )
    
    # Inicia watchdog
    print(f"[DEBUG] Iniciando watchdog ({WATCHDOG_TIMEOUT}s)")
    watchdog_thread = _watchdog(WATCHDOG_TIMEOUT)
    
    try:
        # Importa dependências
        print(f"[DEBUG] Importando transformers, peft, torch...")
        import torch
        from transformers import Trainer, TrainingArguments
        from peft import LoraConfig, get_peft_model, TaskType
        
        # Carrega datasets
        print(f"[DEBUG] Carregando datasets...")
        train_ds, val_ds = _load_datasets(cfg.data_dir)
        
        # Carrega modelo
        print(f"[DEBUG] Carregando modelo...")
        model, tokenizer = _load_model(cfg)
        
        # Prepara datasets
        print(f"[DEBUG] Preparando datasets...")
        train_tok, val_tok = _prepare_dataset(train_ds, val_ds, tokenizer, cfg)
        
        if len(train_tok) < 2:
            return TrainResult(
                success=False,
                errors=[f"train vazio ({len(train_tok)} amostras)"],
                elapsed_s=round(time.monotonic() - t0, 2),
            )
        
        # Configura LoRA
        print(f"[DEBUG] Configurando LoRA (rank={cfg.rank}, alpha={cfg.alpha})...")
        lora_cfg = LoraConfig(
            task_type=TaskType.CAUSAL_LM,
            r=cfg.rank,
            lora_alpha=cfg.alpha,
            lora_dropout=cfg.dropout,
            target_modules=cfg.target_modules,
            bias="none",
        )
        model = get_peft_model(model, lora_cfg)
        print(f"[DEBUG] LoRA configurado: {model.print_trainable_parameters()}")
        
        # Configura TrainingArguments
        has_val = val_tok is not None and len(val_tok) > 0
        
        # Usa warmup_steps em vez de warmup_ratio (compatibilidade)
        total_steps = (len(train_tok) // cfg.batch_size) * cfg.epochs
        warmup_steps = int(total_steps * 0.03)  # 3% de warmup
        
        args_kwargs = {
            "output_dir": str(out_dir),
            "num_train_epochs": cfg.epochs,
            "per_device_train_batch_size": cfg.batch_size,
            "gradient_accumulation_steps": cfg.grad_accum,
            "learning_rate": cfg.lr,
            "warmup_steps": warmup_steps,  # Substitui warmup_ratio
            "logging_steps": 10,
            "save_strategy": "epoch" if has_val else "no",
            "save_total_limit": 1 if has_val else None,
            "report_to": "none",
            "use_cpu": cfg.device == "cpu",
            "seed": 42,
            "eval_strategy": "epoch" if has_val else "no",
            "dataloader_num_workers": 0,
            "load_best_model_at_end": has_val,
            "metric_for_best_model": "eval_loss" if has_val else None,
            "greater_is_better": False if has_val else None,
            "remove_unused_columns": False,
            "dataloader_pin_memory": False,
            "gradient_checkpointing": False,
            "logging_first_step": False,
            "logging_strategy": "steps",
            "fp16": cfg.dtype == "fp16",
            "bf16": cfg.dtype == "bf16",
        }
        
        print(f"[DEBUG] Criando TrainingArguments...")
        training_args = TrainingArguments(**{k: v for k, v in args_kwargs.items() if v is not None})
        
        # Data collator
        def _manual_collator(features):
            max_len = max(len(f["input_ids"]) for f in features)
            max_len = ((max_len + 7) // 8) * 8  # Alinha a 8
            pad_id = tokenizer.pad_token_id or 0
            
            input_ids_batch = []
            attention_mask_batch = []
            labels_batch = []
            
            for f in features:
                ids = list(f["input_ids"])
                mask = list(f["attention_mask"])
                lbl = list(f["labels"])
                
                pad_len = max_len - len(ids)
                input_ids_batch.append(ids + [pad_id] * pad_len)
                attention_mask_batch.append(mask + [0] * pad_len)
                labels_batch.append(lbl + [-100] * pad_len)
            
            return {
                "input_ids": torch.tensor(input_ids_batch, dtype=torch.long),
                "attention_mask": torch.tensor(attention_mask_batch, dtype=torch.long),
                "labels": torch.tensor(labels_batch, dtype=torch.long),
            }
        
        # Cria Trainer
        print(f"[DEBUG] Criando Trainer...")
        trainer = Trainer(
            model=model,
            args=training_args,
            train_dataset=train_tok,
            eval_dataset=val_tok if has_val else None,
            data_collator=_manual_collator,
        )
        
        # Treina
        print(f"[DEBUG] Iniciando treino...")
        train_output = trainer.train()
        print(f"[DEBUG] Treino concluído")
        
        # Salva adapter
        print(f"[DEBUG] Salvando adapter em {out_dir}...")
        out_dir.mkdir(parents=True, exist_ok=True)
        model.save_pretrained(str(out_dir))
        tokenizer.save_pretrained(str(out_dir))
        print(f"[DEBUG] Adapter salvo")
        
        # Extrai métricas
        trainer_state = None
        state_path = out_dir / "trainer_state.json"
        if state_path.exists():
            try:
                trainer_state = json.loads(state_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        
        final_loss = getattr(train_output, "training_loss", None)
        if final_loss is None:
            try:
                final_loss = float(train_output.metrics.get("train_loss"))
            except Exception:
                final_loss = None
        
        val_loss = None
        if trainer_state and isinstance(trainer_state.get("log_history"), list):
            for entry in reversed(trainer_state["log_history"]):
                if "eval_loss" in entry:
                    val_loss = float(entry["eval_loss"])
                    break
        
        elapsed = round(time.monotonic() - t0, 2)
        print(f"\n{'='*60}")
        print(f"✅ TREINO CONCLUÍDO em {elapsed}s")
        print(f"   train_loss: {final_loss}")
        print(f"   val_loss: {val_loss}")
        print(f"   adapter: {out_dir}")
        print(f"{'='*60}\n")
        
        return TrainResult(
            success=True,
            adapter_dir=out_dir,
            final_loss=round(float(final_loss), 4) if final_loss is not None else None,
            val_loss=round(val_loss, 4) if val_loss is not None else None,
            elapsed_s=elapsed,
        )
    
    except KeyboardInterrupt:
        print(f"\n[WARN] Treino interrompido pelo usuário (Ctrl+C)")
        return TrainResult(
            success=False,
            errors=["Interrompido pelo usuário"],
            elapsed_s=round(time.monotonic() - t0, 2),
        )
    
    except Exception as e:
        print(f"\n[ERRO] Treino falhou: {e}")
        traceback.print_exc()
        return TrainResult(
            success=False,
            errors=[str(e)],
            elapsed_s=round(time.monotonic() - t0, 2),
        )

if __name__ == "__main__":
    # Teste rápido
    cfg = TrainConfig(
        name="test",
        data_dir=Path("data/processed/python_format_v1"),
        epochs=1,
        batch_size=2,
        verbose=True,
    )
    result = train_lora(cfg)
    print(f"\nResultado: {result}")
