# Imprimir facturas en el papel preimpreso de la empresa

## Cómo funciona
El papel preimpreso ya trae el logo, los rótulos y las casillas. SIAA imprime **solo los datos** en el lugar exacto de cada casilla. Para eso se define un **formato**: dónde va cada dato, medido en milímetros desde la esquina superior izquierda de la hoja. SIAA produce un PDF con una factura por hoja, en el orden de la ruta.

## Paso 1: preparar la impresora
1. Use una impresora láser o de inyección que acepte el papel preimpreso (si es papel continuo, configure el tamaño de la forma).
2. En Windows: **Configuración → Bluetooth y dispositivos → Impresoras**, escoja la impresora → **Preferencias de impresión**: tamaño de papel igual al preimpreso (Carta, Oficio o personalizado), orientación vertical, bandeja manual si va a alimentar hoja por hoja.
3. Coloque las hojas preimpresas en la bandeja en la posición correcta (haga una prueba con una hoja marcada para saber por qué cara y en qué sentido imprime).

## Paso 2: crear el formato
1. Menú **Facturación → Formato de impresión**.
2. Escriba el nombre, el ancho y alto del papel en milímetros (Carta 215,9 × 279,4; Oficio 215,9 × 330) y deje marcado «Imprimir solo los datos».
3. Marque «predeterminado» y guarde.

## Paso 3: calibrar
1. Pulse **Hoja de calibración** e imprímala en una hoja blanca: trae una cuadrícula cada 10 mm y un punto rojo con el nombre donde caerá cada dato.
2. Ponga la hoja impresa encima de una factura preimpresa, contra la luz de una ventana.
3. Para cada dato mire en la cuadrícula dónde está la casilla que le corresponde y cambie en el formato su **x** (milímetros desde el borde izquierdo) y su **y** (milímetros desde el borde de arriba). La tabla de conceptos se ubica con su propia x, y, alto de cada fila y x del valor.
4. Si todo queda corrido igual (por ejemplo 3 mm a la derecha), no cambie dato por dato: use **Corrección horizontal** (−3) o **Corrección vertical**.
5. Pulse **Prueba con una factura** e imprímala en un preimpreso. Repita hasta que quede perfecto.

## Paso 4: imprimir el periodo completo
1. **Facturación → Imprimir facturas**: escoja el periodo, la ruta (o todas), si quiere un rango de códigos, y el formato.
2. Se abre el PDF con todas las facturas en el orden de la ruta. Pulse imprimir y en las opciones escoja **Tamaño real** o **100 %** (nunca «Ajustar a la página») y desactive «encabezados y pies de página».
3. Alimente las hojas preimpresas en el mismo orden; revise las primeras.

## Imprimir usuario por usuario
Abra la factura (Facturación → Facturas → la factura) y pulse **En papel preimpreso**: abre el PDF de esa sola factura. Útil para reimpresiones y para quien llega a la ventanilla.

## Código de barras y QR
El formato incluye un código de barras (código del suscriptor + número de factura + valor) para el recaudo en bancos y corresponsales; si el banco exige otra estructura (por ejemplo GS1-128 con su código de convenio), pídala al banco y ajústela. Cuando la facturación electrónica está activa se imprimen el CUDE y el código QR que exige la DIAN.
