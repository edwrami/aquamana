# Instalar SIAA en la empresa

## Qué se necesita
- Un computador para servidor con Windows 10 u 11 y al menos 8 GB de memoria, que pueda quedar encendido en horario de trabajo (ideal con regulador o UPS), conectado a la red de la oficina, mejor por cable.
- El archivo **SIAA_Instalador.exe** (lo entrega quien administra el sistema o se descarga del enlace que le compartan).
- Internet durante la instalación. Después SIAA funciona aunque no haya internet.
- Los datos de la nube de la empresa (los entrega quien administra el sistema): dirección del proyecto Supabase, contraseña de la base de datos y las dos claves.

No hay que instalar ningún otro programa: el instalador trae todo lo que SIAA necesita.

## Paso 1: instalar en el computador servidor
1. Copie **SIAA_Instalador.exe** al computador servidor y haga doble clic.
2. Si Windows muestra «Windows protegió su PC», pulse **Más información** y luego **Ejecutar de todas formas**.
3. Pulse **Sí** cuando pregunte «¿Desea instalar SIAA en este computador?». Si Windows pregunta si permite que la aplicación haga cambios, pulse **Sí**. Unos segundos después se abre una ventana negra llamada **Instalación de SIAA** que pregunta qué será este computador: escriba **1** (servidor). Si la ventana no aparece, mírela en la barra de tareas de abajo.
4. Cuando Windows pida permiso para abrir SIAA a la red de la oficina, pulse **Sí**.
5. Espere unos minutos. Al terminar, en el Escritorio quedan los accesos **SIAA servidor** y **Abrir SIAA**, y SIAA se abre en el navegador. SIAA quedará arrancando solo cada vez que se encienda el computador.

## Paso 2: configuración inicial (una sola vez)
1. Ingrese con usuario **admin** y contraseña **admin123**.
2. SIAA muestra la pantalla **Bienvenido a SIAA**: escriba los datos de la empresa, el tipo de empresa y una contraseña nueva para el administrador (anótela en un lugar seguro).
3. Deje marcado **Guardar copia en la nube** y escriba los cuatro datos de Supabase que le entregaron.
4. Pulse **Guardar y empezar**. SIAA se reinicia solo; espere un minuto y vuelva a ingresar con la contraseña nueva.

## Paso 3: dejar fija la dirección del servidor
La ventana negra de SIAA en el servidor muestra una línea «En los demás computadores: http://192.168.1.43:8000». Esa dirección puede cambiar si el router se reinicia. Pida a quien maneja el router o al proveedor de internet que haga una **reserva de dirección (reserva DHCP)** para el computador servidor con esa dirección.

## Paso 4: instalar en los demás computadores
1. Copie **SIAA_Instalador.exe** al computador y haga doble clic.
2. Cuando pregunte qué será este computador, escriba **2**.
3. Escriba la dirección del servidor que muestra la ventana negra del servidor (por ejemplo `192.168.1.43`) y pulse Enter.
4. En el Escritorio queda el acceso **SIAA**: con él se entra siempre.
También se puede entrar desde cualquier computador, tableta o celular conectado a la red de la oficina, escribiendo en el navegador `http://192.168.1.43:8000` (con la dirección de su servidor).

## Crear los usuarios
En **Sistema → Dependencias y permisos** revise las dependencias y en **Sistema → Usuarios** cree un usuario para cada funcionario. Cada uno entra con su propio usuario y contraseña.

## Actualizar SIAA
Cuando haya una versión nueva, el administrador entra a **Sistema → Actualizar SIAA** y pulsa **Actualizar ahora** (necesita internet). No se borra ninguna información. Hágalo cuando nadie esté trabajando: SIAA se reinicia y en un minuto vuelve a estar disponible.

## Si un computador no logra entrar
- Verifique que el servidor esté encendido y su ventana negra de SIAA abierta. Si la cerraron, haga doble clic en **SIAA servidor** del Escritorio del servidor.
- Verifique que el computador esté conectado a la red de la oficina (mismo wifi o cable).
- Si la dirección del servidor cambió, vuelva a ejecutar el instalador en ese computador con la opción 2.

## Si el instalador pregunta «¿Desea instalar?» y no pasa nada más
Las versiones anteriores del instalador abrían la ventana negra escondida: el instalador quedaba esperando una respuesta que no se veía. Use el **SIAA_Instalador.exe** más reciente, que ya muestra la ventana.
Si lo intentó varias veces con el instalador anterior, quedan ventanas escondidas abiertas. Para cerrarlas, **reinicie el computador**, o abra el Administrador de tareas (**Ctrl + Shift + Esc**), busque **Instalación de SIAA** o **Procesador de comandos de Windows**, haga clic derecho y elija **Finalizar tarea**. Después vuelva a ejecutar el instalador.

## Copias de seguridad
Cada día se guarda una copia de la información en la carpeta **SIAA_Archivos\respaldos** del Escritorio del servidor (se conservan 15) y todo queda además en la nube. Una vez por semana copie esa carpeta en una memoria o disco externo.

## Si el servidor se daña
Instale SIAA en otro computador con la opción 1 y haga la configuración inicial con los mismos datos de la nube: la información se descarga sola.
