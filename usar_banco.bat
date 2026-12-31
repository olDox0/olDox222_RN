@echo off
rem Uso: usar_banco docs_python     (ou codereview, thoth)
if "%~1"=="" goto :uso
set "ORN_THOTH_CWD=%USERPROFILE%\Documents\thoth_proj\Thotharchive"
if not exist "%ORN_THOTH_CWD%\data\%~1.db" goto :sem_banco
set "ORN_THOTH_CMD=python "%~dp0engine\tools\orn_thoth_api.py" --db data\%~1.db"
set "ORN_FIX_PASS=0"
echo THOTH ligado: data\%~1.db
goto :eof

:uso
echo Uso: usar_banco NOME_DO_BANCO
dir /b "%USERPROFILE%\Documents\thoth_proj\Thotharchive\data\*.db"
goto :eof

:sem_banco
echo Banco nao encontrado: "%ORN_THOTH_CWD%\data\%~1.db"
