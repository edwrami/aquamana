# Pasar la información desde SIGAM (Excel o CSV)

SIAA recibe los listados exportados de SIGAM u otro sistema y los adapta solo a su base de datos. Se puede migrar de tres formas:

- **Total:** todos los archivos de una vez (varios archivos, un Excel con varias hojas o un ZIP).
- **Por partes:** un archivo a la vez, cuando se tenga.
- **Por dependencia:** cada dependencia carga la información de sus módulos y lo importado queda a su nombre. Sirve cuando la implementación se hace dependencia por dependencia.

La **guía de la migración**, en la misma pantalla, muestra en orden cada paso con su estado (pendiente, cargado, validado, con errores, importado), cuál sigue y qué debe migrarse antes.

## Antes de empezar
- Escoja una **fecha de corte** y exporte todo de SIGAM a esa fecha, en un día sin movimiento (por ejemplo un fin de semana).
- Guarde una copia de los archivos exportados.
- No borre nada en SIGAM hasta comprobar que en SIAA cuadran los totales.

## Paso 1: exportar desde SIGAM
En SIGAM busque cada listado o informe y expórtelo a **Excel** (.xlsx o .xls) o **CSV**:
1. Terceros (proveedores y contratistas).
2. Suscriptores con dirección, barrio, ruta, uso, estrato, estado, servicios y medidor con su última lectura.
3. Cartera: deuda de cada suscriptor a la fecha de corte.
4. Histórico de consumos de los últimos 6 meses (para calcular promedios).
5. Plan de cuentas.
6. Balance de prueba a la fecha de corte (saldos por cuenta y, si aplica, por tercero).
7. Inventario del almacén con existencias y costo.
8. Activos fijos con costo y depreciación acumulada.
9. Empleados.
10. Predios (si es alcaldía).
11. Presupuesto de la vigencia (rubros).

**No hace falta arreglar los archivos.** SIAA hace esto solo:
- encuentra la fila de títulos aunque arriba haya encabezados de informe;
- descarta las filas de totales, de pie de página («Página 1 de 5», «Generado por…») y los títulos repetidos entre páginas;
- entiende valores con puntos de miles ($1.500.000), negativos entre paréntesis, documentos con dígito de verificación (900.123.456-7), estratos como «Estrato 3», «E3» o «III», periodos como «Enero 2026», «01/2026» o «202601», y fechas como 31/12/2025 o 15-ENE-2026;
- une los nombres que vienen partidos (primer nombre, segundo nombre, primer apellido, segundo apellido).

Si SIGAM no tiene la opción de exportar un listado, pida el archivo a su proveedor de SIGAM. Si lo prefiere, use las **plantillas** de la pantalla de migración.

## Paso 2: cargar en SIAA
1. Menú **Sistema → Migrar datos**.
2. Escoja uno o varios archivos. Deje «Reconocer automáticamente»: SIAA identifica qué información trae cada archivo u hoja y en qué columna está cada dato.
3. **Dependencia que migra:** el administrador escoge la dependencia, o «Toda la entidad» para la migración total. Los demás usuarios cargan siempre a nombre de su propia dependencia y solo ven lo que esta puede manejar según sus permisos. Por ejemplo, Talento humano carga terceros y empleados, y Contabilidad el plan de cuentas y los saldos.
4. **Actualizar lo que ya exista:** desmárquelo si otra dependencia ya cargó información compartida (por ejemplo, terceros) y no quiere modificarla.

## Paso 3: revisar lo que reconoció SIAA
- Con **varios archivos** se abre el **lote**: una fila por archivo u hoja con el tipo reconocido, ordenados en el orden en que se deben importar. Corrija el tipo si no es el correcto, o escoja «No migrar este archivo».
- En **Columnas y errores** se ve cómo quedó relacionado cada dato con las columnas del archivo (los obligatorios tienen asterisco rojo) y las primeras filas.
- Los avisos amarillos explican lo que conviene revisar. Por ejemplo: «El archivo no trae estrato ni uso…», o «SIAA no está seguro de que el archivo sea…».

## Paso 4: validar y luego importar
1. **Validar (no guarda):** revisa todas las filas. En un lote valida todo junto y en orden, así que la cartera se revisa contra los suscriptores del mismo lote.
2. Las filas con error muestran **el error y cómo corregirlo**. Con **Descargar para corregir** se baja un archivo con esas filas, el error y el consejo; corríjalo en Excel y cárguelo de nuevo.
3. Cuando la validación quede sin errores, pulse **Importar** con «Todo o nada». También puede importar solo las filas correctas y dejar las demás para después.

## Archivos que se complementan
SIGAM a veces entrega la información en varios listados. SIAA los une así:
- **En un mismo lote**, los archivos del mismo tipo se unen por la llave (matrícula, documento, placa…). Por ejemplo, uno con nombres y direcciones y otro con uso y estrato.
- **En cargas separadas**, un archivo que trae solo la llave y algunas columnas actualiza **solo esas columnas** de los registros que ya existen, sin borrar lo demás.

## Paso 5: cuadrar con SIGAM
Cada carga validada o importada muestra su **cuadre**: filas del archivo, filas descartadas, filas correctas y con error, y los totales de control. Estos son:
- cartera: total de deuda;
- saldos: débitos y créditos;
- consumos;
- costo de los activos;
- salarios;
- existencias;
- avalúos;
- apropiaciones.

Compárelos con el mismo informe de SIGAM a la fecha de corte: deben ser iguales. Revise además la cantidad de suscriptores, el total de cartera y el balance de prueba (Contabilidad → Balance de prueba).

Cada archivo cargado queda guardado tal como llegó, con todas sus columnas (aunque SIAA no las use) y una huella digital que prueba que no se modificó. Importar dos veces el mismo archivo no duplica: SIAA actualiza los registros existentes por su código.

## Orden
La guía lo indica:
1. Terceros y suscriptores.
2. Cartera y consumos.
3. Plan de cuentas y saldos contables. El comprobante de saldos debe cuadrar (débitos = créditos), así que lo carga una sola vez Contabilidad para toda la entidad.
4. Almacén, activos, empleados, predios y presupuesto.

SIAA avisa si algo depende de un dato que aún no existe.
