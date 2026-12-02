@echo off
echo Compilando llama_wrapper.dll...

gcc -shared -o llama_wrapper.dll -O2 ^
    llama_wrapper.c ^
    -Illama.cpp/include ^
    -Illama.cpp/ggml/include ^
    -Lllama.cpp/build/bin ^
    -lllama ^
    -Wl,--out-implib,libllama_wrapper.a

if %errorlevel% neq 0 (
    echo.
    echo ERRO na compilação!
    echo Verifique se:
    echo 1. O llama.cpp foi compilado com sucesso
    echo 2. Os headers estão em llama.cpp/include
    echo 3. A libllama.dll está em llama.cpp/build/bin
    exit /b 1
)

echo.
echo Compilação bem-sucedida!
echo Arquivos criados:
echo   - llama_wrapper.dll (biblioteca compartilhada)
echo   - libllama_wrapper.a (biblioteca estática para linking)
echo.
echo Para usar no Python:
echo   1. Copie llama_wrapper.dll para o mesmo diretório do script Python
echo   2. Ou adicione ao PATH
