@echo off
chcp 65001 >nul
title SIAA - Acueducto y Alcantarillado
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

echo Verificando dependencias...
python -m pip install -q -r requirements.txt

python manage.py migrate
python manage.py preparar_equipo

echo.
echo  SIAA disponible en http://127.0.0.1:8000   (usuario: admin / clave: admin123)
echo  Copias locales en la carpeta SIAA_Archivos del Escritorio.
echo  Presione Ctrl+C para detener.
echo.
start "" http://127.0.0.1:8000
python manage.py runserver
