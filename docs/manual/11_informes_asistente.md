# Informes y asistente

## Panel gerencial
**Reportes → Panel gerencial**: suscriptores, facturación, eficiencia de recaudo, cartera, bancos, cuentas por pagar, resultado del año, ejecución presupuestal, PQR y correspondencia vencidas, almacén.

## Reportes de facturación, recaudo, consumos e indicadores
Todos se arman solos con lo registrado en SIAA.
- **Reportes → Facturación**: por cada uno de los últimos 24 periodos, número de facturas, valor facturado, metros cúbicos, lo recaudado, lo pendiente y la eficiencia de recaudo. No cuenta las facturas anuladas.
- **Reportes → Recaudo**: escoja desde y hasta; muestra lo recaudado por punto de recaudo, por medio de pago y por mes. El botón **CSV** baja el detalle de cada recibo (número, fecha, suscriptor, valor, medio, punto y referencia). Solo cuenta los pagos aplicados, no los anulados.
- **Reportes → Consumos**: escoja el periodo; muestra por uso y estrato cuántos suscriptores se leyeron, los metros cúbicos facturados y el consumo promedio.
- **Reportes → Indicadores**: porcentaje de **micromedición** (suscriptores con medidor instalado), PQR por causal, **oportunidad de respuesta** de las PQR (respondidas a tiempo), órdenes de trabajo por tipo y estado, y suscriptores por estado.

## Informes a entes de control y DIAN
**Reportes → Informes entes de control** reúne los informes que se presentan a la CGN, MinHacienda, la Contraloría, la Superservicios, la DIAN y el municipio.

## ¿Hay que alimentar los informes antes de descargarlos?
No. Los informes **se arman solos** en el momento en que pulsa **Descargar**, con la información que ya está registrada en SIAA (cuentas por pagar, retenciones, nómina, contabilidad, presupuesto, bancos y facturas). No existe una pantalla aparte para llenarlos.
Por eso, un informe sale completo y correcto solo si el trabajo del día a día se registró completo en SIAA. Si algo se hizo por fuera del sistema, no aparece en el informe.

## Cómo descargar un informe
1. Entre a **Reportes → Informes entes de control**.
2. En la fila del informe escriba el **año** y, según el informe, el **trimestre** o el **mes** (de 1 a 12).
3. Pulse **Descargar**. Se baja un archivo **CSV**, que se abre con doble clic en Excel.
4. Revise el archivo antes de presentarlo (vea más abajo lo que debe completar a mano).
Puede descargar el mismo informe las veces que quiera: si corrige algo en SIAA, vuelva a descargarlo y ya sale con la corrección.

## De dónde saca SIAA cada informe
- **CHIP CGN (trimestral)**: saldo inicial, movimientos débito y crédito y saldo final de cada cuenta a 6 dígitos, tomados de los comprobantes contables del trimestre.
- **CUIPO ingresos y gastos (trimestral)**: la ejecución presupuestal del año hasta el trimestre escogido (presupuesto inicial y definitivo, reconocimientos y recaudos; CDP, compromisos, obligaciones y pagos).
- **SIA Contraloría F03 (mensual)**: cada cuenta bancaria con su saldo en libros y el saldo del extracto de la conciliación de ese mes.
- **SUI comercial (mensual)**: una línea por factura del mes, con consumo, cargos fijos y totales de acueducto, alcantarillado y aseo, subsidios y contribuciones. No incluye las facturas anuladas.
- **Exógena DIAN formato 1001 (anual)**: lo pagado o causado a cada tercero en el año, el IVA y las retenciones de renta e IVA que se le practicaron, agrupado por tercero y por concepto.
- **Formulario 350 (mensual)**: el total de la base y de lo retenido en el mes por cada concepto de retención en la fuente y de ReteIVA, más la retención de la nómina.
- **ReteICA (mensual)**: el total de la base y de lo retenido en el mes por cada concepto de retención de industria y comercio.

## Qué debe estar bien registrado para que los informes salgan completos
1. **Todo pago a proveedores, contratistas y arrendadores debe pasar por Tesorería → Cuentas por pagar**, con sus retenciones. La exógena, el 350 y el ReteICA solo leen las cuentas por pagar. Un pago registrado únicamente como comprobante contable manual **no aparece** en estos informes.
2. **Los terceros deben estar completos** en Contabilidad → Terceros: tipo y número de documento, persona natural o jurídica, dirección y municipio. Si falta un dato, el informe sale con esa casilla vacía.
3. **Cada concepto de Tesorería → Retenciones debe tener bien escogido su impuesto** (renta, IVA o ICA). Así sabe SIAA si la retención va al 350 o al ReteICA.
4. **El tipo de la cuenta por pagar** (honorarios, servicios, arrendamiento, compras, obra, etc.) decide el concepto de la exógena: honorarios 5002, servicios y obra 5004, arrendamientos 5005, compras 5007, nómina 5001, impuestos y otros 5016. Escójalo bien al causar.
5. **La nómina debe liquidarse en SIAA** para que su retención en la fuente aparezca en el formulario 350.
6. **La contabilidad, el presupuesto y la conciliación bancaria del periodo deben estar al día** para CHIP, CUIPO y SIA.
7. Las cuentas por pagar y las facturas **anuladas no se cuentan** en ningún informe.

## Lo que debe completar o revisar a mano antes de presentar
Hoy algunos informes no traen todo lo que pide la entidad. Revise estos puntos antes de presentarlos:
- **Los archivos salen en CSV**, no en el formato final de cada entidad. Para la DIAN, copie los datos al prevalidador de la DIAN, que es el que genera el archivo que se presenta.
- **Exógena: solo se genera el formato 1001.** Los demás formatos que le correspondan a la empresa (por ejemplo 1003, 1007, 1008, 1009 o 2276) hay que prepararlos aparte, con ayuda de los auxiliares de Contabilidad.
- **Exógena, personas naturales:** el nombre completo sale en una sola columna. La DIAN lo pide separado en primer apellido, segundo apellido, primer nombre y otros nombres.
- **Exógena, dirección:** el municipio sale escrito, no con su código. La DIAN pide el código del departamento y el del municipio.
- **Exógena, columnas en cero:** «Pago no deducible», «IVA no deducible», «Retención asumida» y «ReteIVA no domiciliados» siempre salen en 0. Si la empresa tiene valores de ese tipo, escríbalos a mano.
- **ReteICA:** sale **resumido por concepto**, sin el detalle de cada tercero al que se le retuvo. Si su municipio pide el detalle por tercero, sáquelo de Contabilidad → Auxiliar por tercero.
- **Todas las entidades cambian sus formatos cada año.** Antes de presentar, compare las columnas con el instructivo vigente de la CGN, MinHacienda, la Contraloría, la Superservicios, la DIAN o el municipio.

## Certificados de retención
Los certificados para cada tercero no están en esta pantalla: se sacan en **Tesorería → Certificados**, escogiendo el tercero y el año gravable. También se arman solos con las cuentas por pagar registradas.

## Asistente en lenguaje natural
**Asistente** en el menú: escriba preguntas como «¿cuánto se recaudó este mes?», «los 10 suscriptores con más deuda» o «¿cómo hago un CDP?». Consulta solo lo que su usuario puede ver, no modifica nada y explica los filtros que usó. Con internet usa Claude; sin internet usa el modelo local del servidor (Ollama). Las preguntas quedan registradas en **Asistente → historial** para auditoría.
