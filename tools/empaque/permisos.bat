@echo off
rem Pasos que necesitan permiso de administrador (los ejecuta el instalador)
netsh advfirewall firewall delete rule name="SIAA servidor" >nul 2>&1
netsh advfirewall firewall add rule name="SIAA servidor" dir=in action=allow protocol=TCP localport=8000 profile=private,domain >nul
powercfg /change standby-timeout-ac 0
