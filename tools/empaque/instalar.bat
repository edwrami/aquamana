@echo off
chcp 65001 >nul
title Instalación de SIAA
cd /d "%~dp0"
cls
echo.
echo  ============================================
echo        INSTALACIÓN DE SIAA
echo        Creado por ERAsoft - Edwin Ramírez
echo  ============================================
echo.
echo   1 = Este computador será el SERVIDOR de la oficina
echo       (guarda la información; debe quedar encendido)
echo.
echo   2 = Este computador solo USARÁ SIAA
echo       (se conecta al servidor de la oficina)
echo.
choice /c 12 /n /m "  Escriba 1 o 2: "
if errorlevel 2 goto cliente

:servidor
echo.
echo  Copiando SIAA en C:\SIAA (si ya estaba instalado, se actualiza sin borrar la información)...
powershell -NoProfile -Command "Expand-Archive -LiteralPath '%~dp0SIAA.zip' -DestinationPath 'C:\' -Force"
if errorlevel 1 (
  echo  No se pudo copiar. Cierre SIAA si está abierto y vuelva a ejecutar el instalador.
  pause
  exit /b 1
)
echo 1> C:\SIAA\paquetes.marca
echo.
echo  Windows le va a pedir permiso para abrir SIAA a la red de la oficina: responda SÍ.
powershell -NoProfile -Command "Start-Process cmd -Verb RunAs -Wait -ArgumentList '/c C:\SIAA\permisos.bat'"
powershell -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut([Environment]::GetFolderPath('Desktop')+'\SIAA servidor.lnk'); $s.TargetPath='C:\SIAA\SIAA.bat'; $s.WorkingDirectory='C:\SIAA'; $s.WindowStyle=7; $s.IconLocation='C:\SIAA\app\static\siaa.ico'; $s.Save(); $s=$w.CreateShortcut([Environment]::GetFolderPath('Startup')+'\SIAA servidor.lnk'); $s.TargetPath='C:\SIAA\SIAA.bat'; $s.WorkingDirectory='C:\SIAA'; $s.WindowStyle=7; $s.Save()"
(echo [InternetShortcut]& echo URL=http://127.0.0.1:8000) > "%USERPROFILE%\Desktop\Abrir SIAA.url"
echo.
echo  Instalación terminada. SIAA se abrirá en el navegador en unos minutos
echo  (la primera vez tarda más). Ingrese con usuario admin y contraseña admin123.
echo.
start "" C:\SIAA\SIAA.bat
pause
exit /b 0

:cliente
echo.
echo  En el computador servidor, la ventana negra de SIAA muestra una dirección
echo  como 192.168.1.43  (después de "En los demás computadores").
echo.
set /p IP=  Escriba esa dirección y pulse Enter: 
(echo [InternetShortcut]& echo URL=http://%IP%:8000) > "%USERPROFILE%\Desktop\SIAA.url"
echo.
echo  Listo. En el Escritorio quedó el acceso "SIAA". Ábralo para entrar.
start "" "http://%IP%:8000"
pause
