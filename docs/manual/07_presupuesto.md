# Presupuesto

## Cargar el presupuesto aprobado
**Presupuesto → Rubros → Importar presupuesto (CSV)**: código (CCPET), nombre, tipo (INGRESO/GASTO), apropiación, detalle (S/N) y fuente. Los rubros agregadores (detalle N) suman los de detalle. En ingresos, escriba en «Cuentas contables asociadas» los prefijos de la cuenta de ingreso y de la cuenta por cobrar (por ejemplo 4321,1318) para traer la ejecución desde la contabilidad.

## Cómo hago un CDP
1. **Presupuesto → CDP → Expedir CDP**.
2. Vigencia, fecha, dependencia solicitante y objeto.
3. Rubros y valores: el sistema no deja superar el saldo disponible de cada rubro.
4. Imprima el certificado. Si no se usa, ábralo y **Anular / Liberar saldo**.

## Registro presupuestal (compromiso)
Abra el CDP → **Expedir registro presupuestal**: beneficiario, contrato y valores por rubro (hasta el saldo del CDP). Imprima el RP. Al terminar el contrato, **Liberar saldo** devuelve lo no obligado.

## Obligación y pago
La obligación se crea sola al causar la cuenta por pagar con el RP (Tesorería o entrada de almacén), y el pago presupuestal al registrar el egreso.

## Modificaciones presupuestales
**Modificaciones → Nuevo**: adición, reducción o traslado y el acto administrativo. Agregue los rubros con crédito o contracrédito y **Aprobar**. El sistema valida que la adición y la reducción cuadren entre ingresos y gastos y que el traslado tenga créditos iguales a contracréditos.

## PAC
**Presupuesto → PAC**: programe por mes el monto máximo de pagos de cada rubro; debajo de cada mes se ve lo pagado (en rojo si se excede). La suma debe ser igual a la apropiación definitiva.

## Ejecución presupuestal
- **Ejecución de gastos**: inicial, modificaciones, definitiva, CDP, compromisos, obligaciones, pagos, saldo disponible, reservas y cuentas por pagar presupuestales.
- **Ejecución de ingresos**: aforo, definitivo, reconocido, recaudado y porcentaje. Use **Traer desde contabilidad** cada mes.
