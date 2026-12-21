# Inicio y funcionamiento general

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
