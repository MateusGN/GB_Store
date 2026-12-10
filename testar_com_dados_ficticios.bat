@echo off
REM Gera dados ficticios numa pasta de TESTE separada e abre o programa usando essa pasta.
REM O banco real da loja (Documentos\GestorDeEstoque_Dados) nao e alterado.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Execute primeiro o "instalar.bat".
    pause
    exit /b 1
)
".venv\Scripts\python.exe" popular_teste.py %*
if errorlevel 1 (
    pause
    exit /b 1
)
set "GESTOR_DADOS=%USERPROFILE%\Documents\GestorDeEstoque_Teste"
start "" ".venv\Scripts\pythonw.exe" main.py
