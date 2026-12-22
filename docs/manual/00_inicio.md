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

## Los tres modos de trabajo
El administrador escoge en **Sistema → Modo de trabajo y sincronización** dónde trabaja SIAA:

- **Servidor local y nube (recomendado).** La información está en el computador servidor de la oficina y en la nube, y las dos son idénticas. Con internet, cada 30 segundos sube a la nube lo que se hizo en la oficina y baja a la oficina lo que se hizo en la nube (por ejemplo desde otra sede). Si se cae internet, todos siguen trabajando en el servidor de la oficina y, apenas vuelve la conexión, las dos se actualizan solas.
- **Solo nube.** SIAA trabaja únicamente con la información de la nube. Sin internet no se puede trabajar: aparece el aviso «Sin conexión con la nube».
- **Solo servidor local.** SIAA trabaja únicamente en el computador servidor de la oficina, sin internet. No hay copia en la nube ni funciona la app de lecturas.

## Por qué la información no se duplica
- Cada registro tiene un número único: los que se crean en la oficina se numeran desde mil millones y los de la nube por debajo, así nunca coinciden.
- Los números de facturas, recibos, radicados y demás documentos se toman de bloques reservados en la nube. La oficina siempre tiene números guardados para seguir trabajando sin internet, y nadie más los puede usar.
- Lo que la oficina sube no vuelve a bajar, y lo que baja no vuelve a subir.
- Solo puede haber un servidor de oficina conectado a la nube; si alguien instala otro por error, SIAA lo detiene y avisa.
- Si un mismo dato se cambió en la oficina y en la nube durante un corte, se conserva el cambio más reciente y queda en la lista **Registros modificados en los dos lados** para que el administrador lo revise.

## Qué pasa si no hay internet (modo servidor local y nube)
La dirección con la que se entra (`http://192.168.x.x:8000`) es la del computador servidor dentro de la oficina; no pasa por internet. Mientras el servidor y el router estén encendidos, todos trabajan normalmente. En el menú aparece **Sin internet: trabajando local · N por subir**; cuando vuelve la conexión se actualiza solo. Mientras tanto quedan en espera la app de lecturas (guarda en el celular), los documentos de la DIAN y el asistente Claude (usa el modelo local).

Si se apaga el **router**, los demás computadores no llegan al servidor: solo se puede trabajar en el propio servidor, entrando a `http://127.0.0.1:8000`. Si se va la luz, al volver encienda primero el router y luego el servidor; SIAA arranca solo.

## Qué es SIAA
SIAA fue creado por **ERAsoft · Edwin Ramírez**.
SIAA es el sistema integral de la empresa de acueducto, alcantarillado y aseo. Reúne la parte comercial (suscriptores, lecturas, facturación, recaudo, cartera y PQR), la operativa (órdenes de trabajo, almacén, activos), la financiera (tesorería, presupuesto, contabilidad, nómina), la gestión documental, el cobro coactivo y, si la entidad es una alcaldía, el predial y el impuesto de industria y comercio. Cada funcionario ve únicamente los módulos de su dependencia.

## Cómo está instalado: servidor y equipos de la oficina
- Un computador de la oficina es el **servidor**: guarda la información y debe permanecer encendido en horario de trabajo. SIAA arranca solo al encenderlo y muestra una ventana negra que dice «SIAA está funcionando»: no la cierre (puede minimizarla).
- Los demás computadores entran con el acceso directo **SIAA** del Escritorio, que abre el navegador en la dirección del servidor.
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
El menú es largo: ponga el ratón encima y baje con la rueda, o use la barra delgada de la derecha del menú, para llegar a las últimas opciones (Reportes y Sistema). El administrador ve todos los módulos (vea «Qué ve el administrador» en el capítulo de configuración).

## El tablero (pantalla de inicio)
Al entrar, **Tablero** muestra cómo va la empresa:
- Suscriptores activos y suspendidos o cortados.
- Lo facturado en el último periodo, lo recaudado de ese periodo y la **eficiencia de recaudo** (recaudado ÷ facturado).
- Cartera total y cartera vencida, y lo recaudado hoy.
- PQR abiertas y vencidas, órdenes de trabajo abiertas y lecturas pendientes de crítica.
- Una gráfica de los últimos 6 periodos (facturado contra recaudado y metros cúbicos).
- Las PQR más próximas a vencer, las órdenes de trabajo más urgentes y los materiales de almacén por debajo del mínimo.
Todo se calcula solo con lo registrado en SIAA; no hay que alimentarlo.

## Trabajar con las listas
Casi todas las opciones del menú abren una lista (suscriptores, terceros, rutas, contratos…):
- **Buscar**: escriba en la casilla de búsqueda (nombre, código, documento…) y pulse Enter.
- **Filtrar**: use las casillas de filtro de arriba (estado, tipo, ruta…).
- Se muestran 25 registros por página; use los botones de página de abajo para ver los demás.
- **Nuevo** crea un registro; el lápiz lo modifica y la papelera lo borra (solo si su permiso lo deja y el registro no está en uso).

## El manual dentro de SIAA
**Manual de usuario** en el menú abre este mismo manual sin necesidad de internet. A la izquierda están los capítulos; arriba hay una casilla para **buscar** una palabra (por ejemplo «CDP» o «exógena») y ver las secciones donde aparece. El manual completo en PDF queda en el Escritorio del servidor como **Manual de usuario SIAA.pdf** y se actualiza solo cada vez que arranca SIAA.

## Imprimir y exportar
Casi todas las pantallas tienen el botón de impresora. Los informes contables y para entes de control tienen el botón **CSV**, que abre en Excel.
