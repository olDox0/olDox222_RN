@echo off
setlocal

findstr /c:"--full-loss" bench_cache.py >nul
if errorlevel 1 (
    echo [ERRO] bench_cache.py desatualizado ou ausente. Substitua pela versao nova.
    exit /b 1
)

python bench_cache.py --data data/processed/orn_bench/train.jsonl --samples 10 --epochs 2 > resultado_perfil.txt
if errorlevel 1 (
    echo [ERRO] o benchmark falhou. Veja a mensagem acima.
    exit /b 1
)

type resultado_perfil.txt