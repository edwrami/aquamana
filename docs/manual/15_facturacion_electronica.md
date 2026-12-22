# Facturación electrónica y obligaciones con la DIAN

## Qué exige la ley a la empresa
- Desde el **1 de noviembre de 2024** las empresas de servicios públicos domiciliarios deben expedir el **documento equivalente electrónico de servicios públicos (DE-SPD)** o factura electrónica de venta (Resolución DIAN 000165 de 2023, compilada en la 000227 de 2025).
- Cuando se anula o corrige una factura se expide una **nota de ajuste** (o nota crédito / débito).
- Las compras a personas **no obligadas a facturar** requieren el **documento soporte electrónico** (Resolución 000167 de 2021).
- Los pagos de nómina requieren el **documento soporte de nómina electrónica** (Resolución 000013 de 2021).
- Además: retención en la fuente mensual (formulario 350), información exógena anual (formato 1001 y otros) y certificados de retención; SIAA genera los insumos en **Reportes → Informes entes de control** y **Tesorería → Certificados**.

## Qué hace SIAA y qué hace el proveedor
- **SIAA** arma cada documento con todos los datos (empresa, suscriptor, periodo, lecturas, consumos, conceptos, subsidios, contribuciones, totales), lo numera con la resolución autorizada, lo guarda en cola y lo envía cuando hay internet; recibe y guarda el CUFE/CUDE, el XML y el código QR, y los imprime en la factura.
- **El proveedor tecnológico** (empresa autorizada por la DIAN que la empresa contrata) firma digitalmente el documento, lo envía a la DIAN, devuelve la validación y entrega la copia al usuario.
- SIAA no firma directamente ante la DIAN: eso exige certificado de firma digital y la habilitación de un software, que normalmente resuelve el proveedor.

## Paso 1: contratar un proveedor tecnológico
1. Pida cotización a dos o tres proveedores tecnológicos autorizados por la DIAN que manejen **documento equivalente de servicios públicos** y que ofrezcan **API** (conexión automática).
2. Pregunte: precio por documento o por paquete, si incluyen nota de ajuste, documento soporte y nómina electrónica, si dan ambiente de pruebas y si su API recibe JSON.
3. Pida al proveedor: la **dirección del API**, el **token** de acceso, el manual técnico y el **TestSetId** para las pruebas.

## Paso 2: registrarse en la DIAN
1. Con el representante legal, actualice el **RUT** con la responsabilidad de facturador electrónico.
2. Entre a la plataforma de habilitación de la DIAN (servicios en línea → factura electrónica) con la firma o usuario de la empresa, regístrese como **facturador** y escoja **proveedor tecnológico** como modo de operación, indicando el proveedor contratado.
3. Solicite la **numeración** (prefijo y rango) para el documento equivalente SPD, notas, documento soporte y nómina; la DIAN entrega una resolución con número, fecha, rango y vigencia.

## Paso 3: configurar SIAA
1. Menú **Facturación → Facturación electrónica DIAN → Configuración**:
   - Modo: **Proveedor tecnológico por API** (o «Archivos» si el proveedor solo da un portal).
   - Ambiente: **Habilitación / pruebas** mientras se hacen las pruebas.
   - Proveedor, dirección del API, TestSetId, responsabilidades fiscales del RUT (ej. O-13, O-15, R-99-PN) y correo de recepción.
   - Documento para servicios públicos: DE-SPD.
2. **Numeraciones → Nuevo**: registre cada resolución (tipo, prefijo, número de resolución, fecha, rango desde/hasta, vigencia y clave técnica si el proveedor la pide).
3. En el servidor, abra el archivo `.env` con el Bloc de notas y agregue la línea `DIAN_PROVEEDOR_TOKEN=` seguida del token del proveedor. Reinicie SIAA.
4. En **Contabilidad → Terceros**, desmarque «Obligado a facturar» en los proveedores que no facturan (para el documento soporte).

## Paso 4: pruebas (habilitación)
1. Genere la facturación de un periodo de prueba o una factura individual.
2. En **Facturación electrónica DIAN** verá cada documento: Pendiente → Enviado → **Validado por la DIAN** (con CUDE) o **Rechazado** (con el motivo).
3. Abra un rechazado, lea el motivo, corrija el dato (por ejemplo el documento del suscriptor) y pulse **Regenerar** y **Enviar ahora**.
4. Complete el set de pruebas que exige la DIAN. El proveedor le confirma cuando quedó habilitado.

## Paso 5: producción
Cambie el ambiente a **Producción** y registre la numeración de producción. Desde ahí, cada factura que genere SIAA se envía sola y la factura impresa muestra el CUDE y el QR.

## Si no hay internet (contingencia)
Las facturas se generan e imprimen igual; los documentos quedan en cola y salen apenas vuelva la conexión. Verifique con su proveedor el plazo máximo que da la DIAN para transmitir los documentos expedidos en contingencia.

## Nota para el técnico del proveedor
El documento que arma SIAA se ve completo en cada registro de la bandeja («Datos enviados»). Si el API del proveedor usa otros nombres de campos, el único punto a ajustar es la función `adaptar_al_proveedor` del archivo `dian/servicios.py`. SIAA envía `POST {dirección}/documentos` con `Authorization: Bearer {token}` y espera de respuesta un JSON con `estado`, `cude` (o `cufe`), `qr`, `xml_base64` y `mensajes`. El modo «Archivos» deja los JSON en `Escritorio\SIAA_Archivos\dian\pendientes` y lee las respuestas en `dian\respuestas`.
