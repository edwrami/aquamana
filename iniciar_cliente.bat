@echo off
chcp 65001 >nul
title SIAA - Cliente
cd /d "%~dp0"
if not exist servidor.txt (
  echo.
  set /p SERVIDOR=Escriba la direccion IP del computador servidor de SIAA ^(ej. 192.168.1.43^): 
  call echo %%SERVIDOR%%> servidor.txt
)
set /p SERVIDOR=<servidor.txt
echo Abriendo SIAA en http://%SERVIDOR%:8000 ...
start "" http://%SERVIDOR%:8000
