@echo off
setlocal enabledelayedexpansion

echo Compilando llama_wrapper.c...

gcc -shared -o llama_wrapper.dll ^
    llama_wrapper.c ^
    -I"C:\Users\Victor Alexandre\Documents\ORN_proj\llama.cpp\include" ^
    -I"C:\Users\Victor Alexandre\Documents\ORN_proj\llama.cpp\ggml\include" ^
    -L"C:\Users\Victor Alexandre\Documents\ORN_proj\llama.cpp\build\bin" ^
    -lllama ^
    -Wl,-rpath,"C:\Users\Victor Alexandre\Documents\ORN_proj\llama.cpp\build\bin"

if errorlevel 1 (
    echo ERRO: Falha na compilacao
    exit /b 1
)

if exist llama_wrapper.dll (
    echo SUCESSO: llama_wrapper.dll criado
    echo.
    echo Agora execute: python test_generation.py
) else (
    echo ERRO: Arquivo nao foi criado
    exit /b 1
)

pause
