# Pasar la información desde SIGAM (Excel o CSV)

## Antes de empezar
- Haga la migración en un día sin movimiento (por ejemplo un fin de semana) y fije una **fecha de corte**: todo lo de SIGAM hasta esa fecha.
- Guarde una copia de los archivos exportados en una memoria USB.
- No borre nada en SIGAM hasta comprobar que en SIAA cuadran los totales.

## Paso 1: exportar desde SIGAM
En SIGAM busque cada listado o informe y use la opción de exportar a **Excel** o **CSV**:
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
Si SIGAM no tiene la opción de exportar un listado, pida el archivo a su proveedor de SIGAM.

## Paso 2: revisar el archivo en Excel
- Que la primera fila tenga los títulos de las columnas.
- Que no haya filas de totales ni subtotales al final (bórrelas).
- Que cada suscriptor tenga código único.
- Los valores pueden venir con puntos de miles ($1.500.000): SIAA los entiende.
- SIAA trae **plantillas** con las columnas que espera (botón «plantilla» en la pantalla de migración) por si prefiere copiar los datos en ellas.

## Paso 3: cargar en SIAA
1. Menú **Sistema → Migrar datos (Excel / CSV)**.
2. Escoja qué información contiene el archivo, seleccione el archivo y pulse **Cargar**.
3. SIAA muestra cómo relacionó cada dato con las columnas del archivo. Revise y corrija las listas si alguna quedó mal (los obligatorios tienen asterisco rojo). Debajo se ven las primeras filas del archivo.
4. Pulse **Validar (no guarda)**: revisa todas las filas y muestra cuáles tienen error y por qué (por ejemplo «Uso residencial sin estrato»).
5. Si hay errores, pulse **Descargar para corregir**, corrija en Excel y cargue el archivo de nuevo (o vuelva a SIGAM).
6. Cuando la validación quede sin errores, pulse **Importar** con la opción «Todo o nada».

## Paso 4: comprobar que no se perdió nada
- Compare la cantidad de suscriptores, el total de cartera y el balance de prueba de SIAA (Contabilidad → Balance de prueba) con los de SIGAM.
- Cada archivo cargado queda guardado con todas sus columnas originales (aunque SIAA no las use) y una huella digital que prueba que no se modificó.
- Si importa dos veces el mismo archivo no se duplica: SIAA actualiza los registros existentes por su código.

## Orden obligatorio
Primero terceros y suscriptores; después cartera y consumos; luego plan de cuentas y saldos contables (el comprobante de saldos debe cuadrar: débitos = créditos); después almacén, activos, empleados, predios y presupuesto. SIAA avisa si algo depende de un dato que aún no existe.
