@echo off
setlocal
set "DATA=data/processed/orn_bench/train.jsonl"

for %%t in (2 4 8 12) do (
    echo ===== %%t threads =====
    python bench_treino.py --data %DATA% --steps 10 --threads %%t --out bench_t%%t
)

echo.
echo ===== RESUMO =====
for %%t in (2 4 8 12) do findstr "threads tok_s seg_por" bench_t%%t\telemetria_resumo.json