# Tesorería

## Terceros
**Contabilidad → Terceros → Nuevo**: tipo y número de documento (el dígito de verificación del NIT se calcula), nombre, persona natural o jurídica, responsable de IVA, declarante, autorretenedor, régimen simple y cuenta bancaria. De esto depende el cálculo de las retenciones.

## Causar una cuenta por pagar
1. **Tesorería → Cuentas por pagar → Causar cuenta por pagar**.
2. Tercero, factura o documento soporte, concepto, cuenta de gasto, costo o activo, valor antes de IVA, IVA y retenciones que aplican.
3. Si la empresa maneja presupuesto, escoja el registro presupuestal (RP).
4. Al guardar, el sistema calcula cada retención con la base mínima en UVT y la tarifa según el tercero, contabiliza y crea la obligación presupuestal.

## Pagar: comprobante de egreso
1. **Tesorería → Egresos → Nuevo egreso** (o «Pagar» en la cuenta por pagar o en Programación de pagos).
2. Escoja el tercero: aparecen sus cuentas pendientes; ajuste el valor de cada una (pagos parciales permitidos).
3. Cuenta bancaria, medio (transferencia, cheque…), número de cheque o transacción, concepto.
4. Imprima el comprobante para las firmas. El pago presupuestal se registra solo.

## Recibos de caja (otros ingresos)
**Tesorería → Recibos de caja → Nuevo**: ingresos distintos a facturas de usuarios (rendimientos, aportes, convenios, subsidios del FSRI). Escoja la cuenta de ingreso y, si aplica, el rubro presupuestal.

## Conciliación bancaria
1. **Tesorería → Conciliación bancaria → Nuevo**: cuenta, año, mes y saldo del extracto.
2. Importe el extracto en CSV (fecha;descripción;referencia;valor).
3. **Cruzar automáticamente** (mismo valor y fecha cercana) y marque a mano lo demás.
4. Revise consignaciones en tránsito, cheques pendientes y notas del banco hasta que la diferencia sea cero; **Cerrar conciliación**.

## Retenciones y certificados
- **Retenciones**: tabla de conceptos con base en UVT y tarifas (declarante, no declarante, persona jurídica). Actualícela cuando cambie la ley. ReteICA viene apagada: active y escriba la tarifa del acuerdo municipal.
- **Certificados**: escoja tercero y año gravable e imprima el certificado de retenciones.
- **Informes entes de control → Formulario 350 / ReteICA** resume lo retenido en el mes para declarar.
