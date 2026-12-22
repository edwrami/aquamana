@echo off
chcp 65001 >nul
title SIAA - Servidor
cd /d "%~dp0"

if not exist .env (
  echo.
  echo  Falta el archivo .env con las claves de Supabase.
  echo  Copie .env.example como .env y complete la contrasena de la base de datos.
  echo.
  pause
  exit /b 1
)

where git >nul 2>nul && if exist .git (
  echo Buscando actualizaciones...
  git pull --ff-only
)

if not exist .venv\Scripts\python.exe (
  echo Creando el entorno de Python de SIAA...
  python -m venv .venv
)
set PY=.venv\Scripts\python.exe
echo Verificando dependencias...
%PY% -m pip install -q -r requirements.txt

%PY% manage.py migrate
%PY% manage.py migrate --database nube 2>nul
%PY% manage.py preparar_equipo
%PY% manage.py preparar_movil >nul 2>nul
%PY% manage.py collectstatic --noinput >nul
%PY% manage.py generar_manual >nul 2>nul

rem Sincronizacion con Supabase en otra ventana: sigue funcionando sin internet y sube todo al volver
start "SIAA - Sincronizacion" /min %PY% manage.py sincronizar --continuo

for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do set IP=%%a
set IP=%IP: =%
echo.
echo  ============================================================
echo   SIAA funcionando en este equipo:   http://127.0.0.1:8000
echo   Otros equipos de la oficina:       http://%IP%:8000
echo   (en ellos ejecute iniciar_cliente.bat)
echo   Usuario inicial: admin / admin123  - cambie la clave
echo   Deje esta ventana abierta. Ctrl+C para detener.
echo  ============================================================
echo.
start "" http://127.0.0.1:8000
%PY% -m waitress --listen=0.0.0.0:8000 --threads=8 config.wsgi:application
