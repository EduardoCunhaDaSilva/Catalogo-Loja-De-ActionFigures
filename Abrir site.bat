@echo off
title Landing Homem de Ferro - servidor local
cd /d "%~dp0"

rem Se o servidor ja estiver rodando, so abre o navegador
netstat -ano | findstr ":8000" | findstr "LISTENING" >nul
if %errorlevel%==0 (
  start "" "http://localhost:8000/"
  exit /b
)

echo.
echo  Servidor rodando em http://localhost:8000
echo  Feche esta janela para desligar o servidor.
echo.
start "" "http://localhost:8000/"
python -m http.server 8000
pause
