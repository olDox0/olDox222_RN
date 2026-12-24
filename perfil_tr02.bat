@echo off
setlocal
python bench_tr02.py --data data/processed/orn_bench/train.jsonl --samples 10 --threads 2 --repeats 5 --out tr02_resultado.json
if errorlevel 1 (
    echo [ERRO] TR-02 falhou.
    exit /b 1
)
echo [OK] Resultado: tr02_resultado.json
