@echo off
setlocal

powercfg /getactivescheme

echo.
echo ===== bench_mm LIVRE =====
python bench_mm.py

echo.
echo ===== bench_mm PRESO aos processadores logicos 0 e 2 =====
start "" /b /wait /affinity 5 python bench_mm.py
