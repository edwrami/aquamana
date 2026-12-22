@echo off
chcp 65001 >nul
title SIAA - Instalar este equipo como servidor
cd /d "%~dp0"
rem Pide permisos de administrador (necesarios para el firewall)
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Se necesitan permisos de administrador. Acepte la ventana de Windows que aparece.
  powershell -Command "Start-Process '%~f0' -Verb RunAs"
  exit /b
)
echo.
echo 1. Abriendo el puerto 8000 en el firewall de Windows para la red de la oficina...
netsh advfirewall firewall delete rule name="SIAA servidor" >nul 2>&1
netsh advfirewall firewall add rule name="SIAA servidor" dir=in action=allow protocol=TCP localport=8000 profile=private,domain
echo.
echo 2. Configurando SIAA para que arranque solo al encender el computador...
powershell -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Startup')+'\SIAA servidor.lnk'); $s.TargetPath='%~dp0iniciar.bat'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Save()"
echo.
echo 3. Creando acceso directo en el Escritorio...
powershell -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\SIAA.lnk'); $s.TargetPath='%~dp0iniciar.bat'; $s.WorkingDirectory='%~dp0'; $s.Save()"
echo.
echo 4. Evitando que el computador se suspenda mientras está conectado a la corriente...
powercfg /change standby-timeout-ac 0
echo.
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do set IP=%%a
set IP=%IP: =%
echo  ============================================================
echo   Listo. La dirección de este servidor en la red es: %IP%
echo   Pida a quien administra el router que deje esa dirección FIJA
echo   (reserva DHCP) para que no cambie.
echo   En los demás computadores ejecute iniciar_cliente.bat
echo   y escriba: %IP%
echo  ============================================================
pause
