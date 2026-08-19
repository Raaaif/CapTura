@echo off
setlocal
cd /d "%~dp0"
title CapTura - Build Instalador

echo ========================================
echo       CapTura - Build Instalador
echo ========================================
echo.

if not exist "dist\CapTura.exe" (
    echo O EXE ainda nao existe. Gerando primeiro...
    call build_exe.bat
    if errorlevel 1 exit /b 1
)

set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"

if not defined ISCC (
    echo Inno Setup 6 nao foi encontrado.
    echo Instale o Inno Setup e execute este arquivo novamente.
    echo O script pronto esta em: installer\CapTura.iss
    pause
    exit /b 1
)

if exist dist_installer rmdir /s /q dist_installer

echo Gerando instalador com termos de uso...
"%ISCC%" "installer\CapTura.iss"
if errorlevel 1 goto :erro

echo.
echo ========================================
echo PRONTO!
echo Instalador criado em:
echo %CD%\dist_installer\CapTura-Setup.exe
echo ========================================
explorer "%CD%\dist_installer"
pause
exit /b 0

:erro
echo.
echo O build do instalador falhou. Veja a mensagem acima.
pause
exit /b 1
