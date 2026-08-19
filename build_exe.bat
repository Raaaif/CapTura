@echo off
setlocal
cd /d "%~dp0"
title CapTura - Build EXE

echo ========================================
echo          CapTura - Build EXE
echo ========================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo Python nao foi encontrado no PATH.
    echo Abra esta pasta no VS Code e execute este arquivo pelo terminal onde Python funciona.
    pause
    exit /b 1
)

echo [1/3] Instalando dependencias de build...
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :erro

echo.
echo [2/3] Limpando build anterior...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist CapTura.spec del /q CapTura.spec

echo.
echo [3/3] Gerando CapTura.exe...
python -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name CapTura ^
  --icon "assets\captura.ico" ^
  --manifest "CapTura.manifest" ^
  --add-data "assets;assets" ^
  main.py
if errorlevel 1 goto :erro

echo.
echo ========================================
echo PRONTO!
echo EXE criado em:
echo %CD%\dist\CapTura.exe
echo ========================================
explorer "%CD%\dist"
pause
exit /b 0

:erro
echo.
echo O build falhou. Veja a mensagem acima.
pause
exit /b 1
