# Informes y asistente

## Panel gerencial
**Reportes → Panel gerencial**: suscriptores, facturación, eficiencia de recaudo, cartera, bancos, cuentas por pagar, resultado del año, ejecución presupuestal, PQR y correspondencia vencidas, almacén.

## Informes a entes de control y DIAN
**Reportes → Informes entes de control**: CHIP (saldos y movimientos), CUIPO (ejecución de ingresos y gastos), SIA F03 (bancos), SUI comercial (facturación por suscriptor), exógena formato 1001, formulario 350 y ReteICA. Se descargan en CSV; antes de cargarlos compare las columnas con el instructivo vigente de cada entidad.

## Asistente en lenguaje natural
**Asistente** en el menú: escriba preguntas como «¿cuánto se recaudó este mes?», «los 10 suscriptores con más deuda» o «¿cómo hago un CDP?». Consulta solo lo que su usuario puede ver, no modifica nada y explica los filtros que usó. Con internet usa Claude; sin internet usa el modelo local del servidor (Ollama). Las preguntas quedan registradas en **Asistente → historial** para auditoría.
