# Gestión comercial

## Crear un suscriptor
1. **Suscriptores → Suscriptores → Nuevo**.
2. Datos del usuario, dirección, barrio, ruta y orden de lectura, uso, estrato y servicios (acueducto, alcantarillado, aseo).
3. Instale el medidor en **Medidores** (estado instalado y lectura inicial) o con una orden de trabajo de instalación.

## Barrios, veredas y rutas
- **Barrios / veredas**: cree cada barrio o vereda con su sector y la zona (urbana o rural). Se escoge en la ficha del suscriptor y sirve para filtrar listas e informes. Créelos antes de crear suscriptores.
- **Rutas**: cada ruta agrupa los suscriptores que lee un mismo lector, con su ciclo de facturación y el lector asignado. El orden de lectura de cada suscriptor dentro de la ruta se escribe en su ficha.

## Tarifas de acueducto y alcantarillado
**Tarifas → Nuevo**: por uso y estrato, con vigencia: cargo fijo y valor del m³ de cada servicio y el porcentaje de subsidio (negativo) o contribución (positivo). Use el **Simulador** para verificar.

## Tarifas de aseo
**Aseo → Tarifas de aseo**: registre por uso y estrato los costos del estudio tarifario (CRA 720 de 2015 o 853 de 2018): CCS, CLUS, CBLS, CRT, CDF, CTL, VBA y las toneladas por suscriptor (TRBL, TRLU, TRNA, TRRA, TA). La tarifa se calcula como [CFT + CVNA × toneladas + VBA × TA] × (1 ± subsidio o contribución).
- Grandes productores y multiusuarios: **Aseo → Aforos y multiusuarios** (las toneladas del aforo reemplazan el promedio).
- Si el aseo lo presta otra empresa: **Aseo → Prestadores**, desmarque «Lo presta la misma empresa» y escoja el tercero. La factura lo cobra a nombre de ese prestador y se contabiliza como recaudo a favor de terceros. El **Informe de aseo** muestra lo que se le debe transferir menos la comisión.

## Tomar lecturas
1. **Lecturas → Periodos → Siguiente periodo** crea el mes.
2. Digite en **Digitar por ruta**, o use la **app Android** (ver manual de la app): las lecturas tomadas en campo llegan solas al servidor.
3. **Crítica** muestra consumos atípicos (desviación mayor al porcentaje configurado) y negativos para revisarlos antes de facturar.

## Facturar el periodo
1. **Facturación → Generar facturación**: escoja el periodo (y opcionalmente la ruta) y genere.
2. Se liquidan cargos fijos, consumo básico, complementario y suntuario, subsidios, contribuciones, aseo, intereses de mora, cuotas de acuerdos y cargos adicionales.
3. **Facturas** permite imprimir una o varias facturas y anular con motivo (genera el reverso contable).
