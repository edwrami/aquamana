# Instalar SIAA en el servidor de la empresa y conectar los demás computadores

## Qué se necesita
- Un computador para servidor con Windows 10 u 11, al menos 8 GB de memoria y disco con espacio libre, que pueda quedar encendido en horario de trabajo (ideal con UPS o regulador).
- Conexión a la red de la oficina (mejor por cable que por wifi).
- Internet para la instalación (después funciona sin él).
- El archivo `.env` con las claves de la empresa (lo entrega quien administra el sistema; no se descarga de internet).

## Paso 1: instalar Python
1. En el navegador entre a `python.org/downloads` y descargue la versión 3.12 para Windows.
2. Abra el archivo descargado. **Marque la casilla «Add python.exe to PATH»** (abajo, en la primera ventana) y pulse **Install Now**.
3. Al terminar pulse **Close**.

## Paso 2: instalar Git
1. Entre a `git-scm.com/download/win` y descargue el instalador.
2. Ábralo y pulse **Next** en todas las ventanas, dejando las opciones como vienen, y al final **Install**.

## Paso 3: descargar SIAA
1. Abra el menú Inicio, escriba `cmd` y abra **Símbolo del sistema**.
2. Escriba exactamente y pulse Enter: `cd %USERPROFILE%\Desktop`
3. Escriba y pulse Enter: `git clone https://github.com/edwrami/aquamana.git SIAA`
4. En el Escritorio aparece la carpeta **SIAA**.

## Paso 4: poner las claves
Copie el archivo `.env` que le entregaron dentro de la carpeta **SIAA** (al lado de `iniciar.bat`). Si no lo tiene, copie `.env.example`, cámbiele el nombre a `.env`, ábralo con el Bloc de notas y escriba la contraseña de la base de datos donde dice `CONTRASENA_AQUI`.

## Paso 5: preparar el servidor
1. Dentro de la carpeta SIAA haga doble clic en **instalar_servidor.bat** y acepte la ventana de Windows que pide permiso.
2. El programa abre el puerto 8000 en el firewall (para que los demás computadores entren), hace que SIAA arranque solo al encender el computador, crea un acceso directo «SIAA» en el Escritorio y evita que el computador se suspenda.
3. Al final muestra la **dirección del servidor**, por ejemplo `192.168.1.43`. Anótela.

## Paso 6: dejar fija la dirección del servidor
La dirección puede cambiar si el router se reinicia. Pida a quien maneja el router (o al proveedor de internet) que haga una **reserva DHCP** (dirección fija) para el computador servidor con la dirección anotada. Así los demás computadores siempre lo encuentran.

## Paso 7: iniciar SIAA
Haga doble clic en **iniciar.bat** (o en el acceso directo SIAA). La primera vez tarda varios minutos: prepara Python, descarga la información de la nube y abre el navegador. Deje abierta la ventana negra (puede minimizarla). También queda una ventana minimizada «SIAA - Sincronización»: no la cierre.

## Paso 8: conectar los demás computadores
1. Copie a cada computador la carpeta SIAA (o solo el archivo `iniciar_cliente.bat`).
2. Haga doble clic en **iniciar_cliente.bat**. La primera vez pide la dirección del servidor: escriba la anotada (por ejemplo `192.168.1.43`) y pulse Enter.
3. Se abre SIAA en el navegador. Guarde la página en favoritos.
También puede entrar desde cualquier computador o tableta de la oficina escribiendo en el navegador `http://192.168.1.43:8000` (con la dirección de su servidor).

## Si un computador no logra entrar
- Verifique que el servidor esté encendido y la ventana de SIAA abierta.
- Verifique que el computador esté conectado a la misma red (mismo wifi o cable).
- En el servidor ejecute otra vez `instalar_servidor.bat` (vuelve a abrir el firewall).
- Si la dirección del servidor cambió, en el cliente borre el archivo `servidor.txt` y ejecute de nuevo `iniciar_cliente.bat`.

## Copias de seguridad
Cada día se guarda una copia de la base en `Escritorio\SIAA_Archivos\respaldos` (se conservan 15) y todo queda además en la nube. Copie esa carpeta cada semana en un disco externo.
