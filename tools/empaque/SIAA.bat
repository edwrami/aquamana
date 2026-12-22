@echo off
chcp 65001 >nul
title SIAA - Servidor (no cierre esta ventana; puede minimizarla)
cd /d "%~dp0"
set SIAA_RAIZ=%~dp0
set SIAA_INSTALADO=1
set PYTHONNOUSERSITE=1
set SIAA_ENV_FILE=%~dp0config\.env
set SIAA_BD_LOCAL=%~dp0datos\siaa.sqlite3
set PY=%~dp0python\python.exe
if not exist "%~dp0config" mkdir "%~dp0config"
if not exist "%~dp0datos" mkdir "%~dp0datos"
:inicio
cd /d "%~dp0app"
echo Preparando SIAA, espere por favor...
if exist "%SIAA_RAIZ%paquetes.marca" (
  "%PY%" -m pip install -q -r requirements.txt --disable-pip-version-check
  del "%SIAA_RAIZ%paquetes.marca"
)
"%PY%" manage.py migrate --noinput >nul
"%PY%" manage.py migrate --database nube --noinput >nul 2>nul
"%PY%" manage.py preparar_equipo
"%PY%" manage.py preparar_movil >nul 2>nul
"%PY%" manage.py collectstatic --noinput >nul
"%PY%" manage.py generar_manual >nul 2>nul
taskkill /FI "WINDOWTITLE eq SIAA - Sincronizacion*" /F >nul 2>nul
start "SIAA - Sincronizacion" /min "%PY%" manage.py sincronizar --continuo
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do set IP=%%a
set IP=%IP: =%
cls
echo.
echo  ==============================================================
echo    SIAA está funcionando.  NO CIERRE ESTA VENTANA.
echo    Creado por ERAsoft - Edwin Ramírez
echo.
echo    En este computador:          http://127.0.0.1:8000
echo    En los demás computadores:   http://%IP%:8000
echo  ==============================================================
echo.
if not exist "%SIAA_RAIZ%reiniciado.marca" start "" http://127.0.0.1:8000
if exist "%SIAA_RAIZ%reiniciado.marca" del "%SIAA_RAIZ%reiniciado.marca"
"%PY%" -m waitress --listen=0.0.0.0:8000 --threads=8 config.wsgi:application >> "%SIAA_RAIZ%datos\servidor.log" 2>&1
if exist "%SIAA_RAIZ%reiniciar.marca" (
  del "%SIAA_RAIZ%reiniciar.marca"
  echo 1> "%SIAA_RAIZ%reiniciado.marca"
  goto inicio
)
