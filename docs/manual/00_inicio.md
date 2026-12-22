# Inicio y funcionamiento general

## Palabras que va a encontrar en este manual
- **Computador servidor**: el computador de la oficina donde vive la información de SIAA. Debe estar encendido para que los demás puedan trabajar.
- **Computador cliente**: cualquier otro computador de la oficina que usa SIAA conectándose al servidor.
- **Red local**: los cables o el wifi que unen los computadores de la oficina a través del router (la cajita con luces que da el internet). Funciona aunque no haya internet.
- **Internet**: la conexión hacia afuera de la oficina. SIAA la usa para guardar una copia en la nube, recibir las lecturas de los celulares, enviar documentos a la DIAN y usar el asistente Claude.
- **Navegador**: el programa con el que se abren páginas (Google Chrome, Microsoft Edge o Firefox). SIAA se usa dentro del navegador.
- **Dirección (URL)**: lo que se escribe arriba en el navegador para entrar, por ejemplo `http://192.168.1.43:8000`. Es la dirección del servidor dentro de la oficina, no una página de internet.
- **Nube (Supabase)**: un servidor en internet donde SIAA guarda una copia de todo, por seguridad.
- **PDF**: archivo para ver e imprimir documentos tal como quedan en papel.
- **CSV / Excel**: archivos de tablas que se abren con Excel.
- **Menú**: la columna de opciones a la izquierda de la pantalla.

## Qué pasa si no hay internet
**SIAA sigue funcionando.** La dirección con la que se entra (`http://192.168.x.x:8000`) es la del computador servidor dentro de la oficina; no pasa por internet. Mientras el servidor y el router estén encendidos, todos los computadores trabajan normalmente: facturar, recaudar, radicar, registrar en almacén, tesorería o contabilidad.

Mientras no hay internet:
- La copia en la nube se detiene y los cambios quedan en espera. En el menú aparece **Sin conexión · N por subir**. Cuando vuelve el internet se suben solos, sin hacer nada.
- Los documentos electrónicos de la DIAN quedan en cola y se envían al volver la conexión.
- La app de lecturas sigue guardando las lecturas en el celular; llegan cuando el celular y el servidor tengan internet.
- El asistente usa el modelo local (si está instalado) en lugar de Claude.

Si se apaga el **router**, los computadores clientes pierden la conexión con el servidor (la red local depende del router). En ese caso solo se puede trabajar en el mismo computador servidor, entrando a `http://127.0.0.1:8000`. Si se va la luz, al volver encienda primero el router y luego el servidor; SIAA arranca solo.

## Qué es SIAA
SIAA es el sistema integral de la empresa de acueducto, alcantarillado y aseo. Reúne la parte comercial (suscriptores, lecturas, facturación, recaudo, cartera y PQR), la operativa (órdenes de trabajo, almacén, activos), la financiera (tesorería, presupuesto, contabilidad, nómina), la gestión documental, el cobro coactivo y, si la entidad es una alcaldía, el predial y el impuesto de industria y comercio. Cada funcionario ve únicamente los módulos de su dependencia.

## Cómo está instalado: servidor y equipos de la oficina
- Un computador de la oficina es el **servidor**: guarda la base de datos y debe permanecer encendido en horario de trabajo. En él se ejecuta `iniciar.bat`, que actualiza el programa, prepara la base, abre la ventana de sincronización y deja el sistema disponible en la red.
- Los demás computadores son **clientes**: ejecutan `iniciar_cliente.bat` (la primera vez preguntan la dirección IP del servidor, que aparece en la ventana negra del servidor, por ejemplo 192.168.1.43) y se abre SIAA en el navegador.
- Si el servidor se apaga, los clientes no pueden trabajar hasta que se vuelva a encender.

## Trabajo sin internet
- Todo se guarda primero en el servidor de la oficina, así que **un corte de internet no detiene el trabajo**: se puede facturar, recaudar, radicar y registrar normalmente.
- La ventana «SIAA - Sincronización» copia los cambios a la nube (Supabase) cada 30 segundos cuando hay conexión. En el menú, abajo, se ve **En línea** o **Sin conexión** y cuántos cambios faltan por subir.
- Para forzar la sincronización: menú **Sistema → En línea / Sin conexión → Sincronizar ahora**.
- Las fotos y documentos quedan también en la carpeta **SIAA_Archivos** del Escritorio del servidor; los respaldos diarios de la base quedan en **SIAA_Archivos\respaldos**.

## Ingresar y cambiar la contraseña
1. Abra SIAA y escriba su usuario y contraseña.
2. El administrador crea los usuarios en **Sistema → Usuarios**. Para cambiar una contraseña, el administrador abre el usuario y escribe la nueva en «Contraseña».
3. Cambie la clave inicial `admin123` del usuario administrador el primer día.

## El menú y los permisos
El menú de la izquierda muestra solo las opciones que su dependencia tiene permitidas. Si necesita una opción que no ve, pídala al administrador: se asigna en **Sistema → Dependencias y permisos**.

## Imprimir y exportar
Casi todas las pantallas tienen el botón de impresora. Los informes contables y para entes de control tienen el botón **CSV**, que abre en Excel.
