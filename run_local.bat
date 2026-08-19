@echo off
setlocal
cd /d "%~dp0"
title CapTura
python main.py
if errorlevel 1 (
    echo.
    echo O CapTura foi encerrado com erro.
    pause
)
