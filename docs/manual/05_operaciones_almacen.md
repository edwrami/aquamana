# Operaciones, almacén y activos fijos

## Órdenes de trabajo
**Operaciones → Órdenes de trabajo → Nuevo**: tipo (suspensión, corte, reconexión, instalación de medidor, daño…), suscriptor, técnico y fecha. En la orden se entregan materiales (generan una salida de almacén) y se registra la ejecución, que actualiza el estado del suscriptor y los cobros.

## Órdenes de compra
Antes de comprar puede expedir una orden de compra (ver capítulo de contratación). Al recibir el pedido, la orden crea la entrada por compra.

## Entrada de almacén por compra
1. **Almacén → Entradas y salidas → Nuevo documento → Entrada por compra**.
2. Proveedor, factura, contrato, vencimiento del pago, retenciones que aplican y (si maneja presupuesto) el registro presupuestal.
3. Elementos, cantidades, costo unitario sin IVA e IVA.
4. **Guardar y aprobar**: entra al kardex (promedio ponderado), se causa la cuenta por pagar con sus retenciones y la obligación presupuestal. Si la empresa no es responsable de IVA, el IVA queda como mayor valor del inventario.

## Salidas, devoluciones, traslados y bajas
Mismo menú: **Salida a dependencia**, **Salida a orden de trabajo**, **Devolución**, **Traslado entre bodegas**, **Baja** (con acta). Las salidas se valoran al costo promedio y se cargan a la cuenta de gasto o costo del elemento. Un documento aprobado se anula con motivo y se reversan kardex y contabilidad.

## Kardex y existencias
**Elementos y kardex**: abra un elemento para ver el kardex con saldo y costo promedio después de cada movimiento. **Existencias** muestra el inventario valorizado por bodega y los elementos bajo el stock mínimo.

## Toma física de inventario
1. **Toma física → Iniciar toma física**: escoja la bodega (se toma la existencia del sistema).
2. Imprima la planilla, cuente y registre las cantidades.
3. **Aplicar ajustes**: genera los ajustes de sobrantes y faltantes con su comprobante.

## Activos fijos
- **Activos fijos → Nuevo**: placa, grupo (define cuentas y vida útil), costo, valor residual, inicio de uso, dependencia y responsable.
- En la hoja de vida: asignar, trasladar, reintegrar, mantenimiento o **dar de baja** (contabiliza la pérdida del valor en libros).
- **Calcular depreciación** cada mes (línea recta). Genera el comprobante por grupo.
