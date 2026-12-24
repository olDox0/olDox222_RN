@echo off
setlocal

gcc -O2 -mavx2 -mfma -fopenmp pico.c -o pico.exe
if errorlevel 1 (
    echo [ERRO] falha ao compilar. Confira se o w64devkit esta no PATH.
    exit /b 1
)

echo == livre (o Windows escolhe os nucleos)
pico.exe

echo == preso aos processadores logicos 0 e 2
start "" /b /wait /affinity 5 pico.exe