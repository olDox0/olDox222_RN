@echo off
setlocal

findstr /c:"--dropout" bench_cache.py >nul
if errorlevel 1 (
    echo [ERRO] bench_cache.py desatualizado. Substitua pela versao nova.
    exit /b 1
)

set "ARGS=--data data/processed/orn_bench/train.jsonl --samples 10 --epochs 2"

echo A: livre, dropout 0.05
python bench_cache.py %ARGS% > conf_A.txt
echo B: preso, dropout 0.05
start "" /b /wait /affinity 5 python bench_cache.py %ARGS% > conf_B.txt
echo C: preso, dropout 0
start "" /b /wait /affinity 5 python bench_cache.py %ARGS% --dropout 0 > conf_C.txt
echo D: livre, dropout 0.05 de novo (controle)
python bench_cache.py %ARGS% > conf_D.txt

echo.
findstr "RESUMO" conf_A.txt conf_B.txt conf_C.txt conf_D.txt