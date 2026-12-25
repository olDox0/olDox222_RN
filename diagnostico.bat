@echo off
setlocal

findstr /c:"--flush-denormal" treino_rapido.py >nul
if errorlevel 1 (
    echo [ERRO] treino_rapido.py desatualizado. Substitua pela versao nova.
    exit /b 1
)
if not exist clock.bat (
    echo [ERRO] clock.bat nao encontrado nesta pasta.
    exit /b 1
)

if exist clock.csv del clock.csv
echo Abrindo o monitor de clock em uma janela minimizada...
start "relogio_orn" /min cmd /c clock.bat

python treino_rapido.py --data data/processed/orn_bench/train.jsonl --samples 0 --epochs 2 --out diag_normal

rem encerra somente a janela do monitor aberta acima
taskkill /fi "WINDOWTITLE eq relogio_orn*" /t /f >nul 2>&1

echo.
echo Envie: diag_normal\progresso.csv e clock.csv