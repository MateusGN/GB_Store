@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Execute primeiro o "instalar.bat".
    pause
    exit /b 1
)
echo Instalando PyInstaller...
".venv\Scripts\python.exe" -m pip install pyinstaller
echo Gerando o executavel (pode levar alguns minutos)...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean GestorDeEstoque.spec
if errorlevel 1 (
    echo.
    echo Nao foi possivel gerar o executavel. Se o programa estiver aberto, feche e tente de novo.
    pause
    exit /b 1
)
echo.
echo Pronto! O programa esta em: dist\GestorDeEstoque\GestorDeEstoque.exe
echo Voce pode copiar a pasta dist\GestorDeEstoque para onde quiser
echo e criar um atalho do .exe na Area de Trabalho.
pause
