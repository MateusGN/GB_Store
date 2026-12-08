@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ===============================================
echo   Gestor de Estoque - Instalacao
echo ===============================================
where python >nul 2>nul
if errorlevel 1 (
    echo Python nao encontrado. Instale em https://www.python.org/downloads/
    echo e marque a opcao "Add Python to PATH".
    pause
    exit /b 1
)
if not exist ".venv" (
    echo Criando ambiente virtual...
    python -m venv .venv
)
echo Instalando dependencias...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
echo.
echo Pronto! Para abrir o programa, de dois cliques em "executar.bat".
pause
