# SIAA: Sistema Integral de Acueducto y Alcantarillado

Software comercial, operativo y contable para empresas de servicios públicos domiciliarios de
acueducto y alcantarillado, construido con Django 5.2 y Python 3.11 o superior.

## Inicio rápido

Doble clic en **`iniciar.bat`**, o en una terminal:

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py cargar_demo          # roles, PUC, parámetros y datos de ejemplo
python manage.py runserver
```

Abra http://127.0.0.1:8000.

| Usuario     | Clave       | Rol                            |
|-------------|-------------|--------------------------------|
| `admin`     | `admin123`  | Superusuario (todo)            |
| `comercial` | `demo12345` | Comercial y facturación        |
| `lector`    | `demo12345` | Lector de medidores            |
| `cajero`    | `demo12345` | Tesorería / caja               |
| `atencion`  | `demo12345` | Atención al usuario (PQR)      |
| `tecnico`   | `demo12345` | Operaciones y mantenimiento    |
| `contador`  | `demo12345` | Contabilidad                   |

Para una instalación real sin datos de ejemplo use `python manage.py cargar_demo --sin-demo` y
cambie la clave de `admin`.

## Instalación en cada computador (Supabase)

Todos los computadores comparten la misma base de datos PostgreSQL y el Storage `aquamana` en Supabase.

1. Instale Python 3.11 o superior y Git.
2. `git clone https://github.com/edwrami/aquamana.git` y entre a la carpeta.
3. Copie `.env.example` como `.env` y complete la contraseña de la base de datos y `SUPABASE_SERVICE_KEY`.
   **El archivo `.env` no se sube a GitHub**: páselo a cada computador por un medio privado.
4. Doble clic en `iniciar.bat`. En cada arranque baja las actualizaciones del repositorio, aplica
   migraciones, sincroniza archivos y guarda un respaldo.

**Copias locales:** cada computador tiene la carpeta `SIAA_Archivos` en su Escritorio, con:

- `archivos/`: fotos y demás archivos subidos. Cada archivo se guarda aquí y se sube al bucket
  `aquamana` de Supabase. Si no hay internet, queda pendiente y se sube en el siguiente arranque
  (`python manage.py sincronizar_archivos`). Los archivos subidos desde otros computadores se descargan aquí.
- `respaldos/`: un respaldo JSON diario de la base de datos (se conservan los últimos 15).

Los datos de demostración se cargan una sola vez, cuando la base de Supabase no tiene suscriptores.

## Módulos

| Módulo | Contenido |
|---|---|
| **Configuración** (`core`) | Datos de la empresa y parámetros: rangos de consumo básico/complementario (16/32 m³), recargo suntuario, interés de mora, días de pago, facturas vencidas para suspender, valor de reconexión, desviación para crítica, meses de promedio, días hábiles de PQR. Consecutivos controlados. |
| **Suscriptores** | Catastro de usuarios: código de cuenta, documento, dirección, barrio/vereda, ruta y orden de lectura, uso (residencial, comercial, industrial, oficial, especial), estrato, servicios contratados, estado (activo, suspendido, cortado, retirado), georreferencia, saldo a favor. Ficha con estado de cuenta, histórico de consumo, facturas, pagos, PQR, órdenes y medidores. |
| **Medidores** | Parque de medidores: serial, marca, tipo, diámetro, estado (bodega, instalado, retirado, dañado), lectura inicial, instalación, calibración. |
| **Tarifas** | Tarifa por estrato/uso con vigencia: cargo fijo y valor m³ para acueducto y alcantarillado, % de subsidio (negativo) o contribución (positivo). Simulador de liquidación. |
| **Lecturas** | Periodos de facturación con fechas automáticas. Digitación masiva por ruta, registro individual con foto y coordenadas, novedades (sin acceso, medidor dañado, predio desocupado, fuga, fraude...). Cálculo automático de consumo, promedio y consumo a facturar. Crítica de desviaciones y consumos negativos. |
| **Facturación** | Generación masiva o individual: cargo fijo, consumo básico, complementario y suntuario; subsidios sobre cargo fijo + básico; contribución sobre el total; intereses de mora; cuotas de acuerdos de pago; cargos adicionales; saldo a favor; deuda anterior. Factura imprimible con histórico de consumo. Anulación con reverso contable. Exportación CSV. |
| **Recaudo** | Pagos por caja, banco, corresponsal o PSE. Aplicación automática a las facturas más antiguas; el excedente queda como saldo a favor. Recibo imprimible, anulación, cuadre de caja diario. |
| **Cartera** | Cartera por edades (corriente, 30, 60, 90, +90). Morosos y generación masiva de órdenes de suspensión. Acuerdos de pago con cuota inicial, interés y tabla de amortización (sistema francés); las cuotas se cobran en las facturas siguientes. |
| **PQR** | Peticiones, quejas, reclamos y recursos (Ley 142/1994): radicado consecutivo, causal, medio, plazo en días hábiles, responsable, respuesta, decisión, notificación; generación de órdenes de trabajo. |
| **Operaciones** | Órdenes de trabajo: suspensión, corte, reconexión, reinstalación, acometidas, instalación y cambio de medidor, revisión, daños de acueducto y alcantarillado, limpieza, mantenimiento. Al ejecutarlas se actualiza el estado del suscriptor y el parque de medidores, y se generan cobros. Reconexión automática cuando un suspendido se pone al día. |
| **Tipo de empresa** | En *Empresa y parámetros* el administrador escoge la naturaleza jurídica (oficial, mixta, privada, comunitaria), el marco contable (CGN Res. 414/2014; NIIF plenas, NIIF Pymes o simplificada del Decreto 2420/2015), si maneja presupuesto público, los servicios que presta y su condición tributaria (IVA, agente de retención, ReteIVA, ReteICA). El sistema activa los módulos y cuentas que corresponden. |
| **Almacén** | Bodegas, elementos de consumo y devolutivos, kardex por promedio ponderado con existencias por bodega. Documentos numerados: entrada por compra (causa la cuenta por pagar con retenciones y la obligación presupuestal), donación/sobrante, devolución, salida a dependencia u orden de trabajo, traslado, baja, ajustes. Toma física con ajustes automáticos. Cada documento genera su comprobante contable. |
| **Activos fijos** | Grupos con vida útil y cuentas, hoja de vida del activo, asignación a funcionario y dependencia, traslados, reintegros, depreciación mensual por línea recta con comprobante, baja con acta. |
| **Tesorería** | Terceros con NIT y DV, cuentas bancarias y cajas, tabla de retenciones editable (bases en UVT, tarifa declarante / no declarante / persona jurídica, ReteIVA, ReteICA), causación de cuentas por pagar, programación de pagos, comprobantes de egreso (transferencia, cheque), recibos de caja, conciliación bancaria con importación del extracto y cruce automático, certificados de retención. |
| **Presupuesto** | (Empresas oficiales y mixtas, Decreto 115/1996 compilado en el Decreto 1068/2015.) Rubros por vigencia (CCPET), importación del presupuesto aprobado, adiciones, reducciones y traslados, CDP, registro presupuestal, obligación (desde la cuenta por pagar) y pago (desde el egreso) con validación de saldos, ejecución de gastos con reservas y cuentas por pagar presupuestales, ejecución de ingresos traída desde la contabilidad. |
| **Reportes** | Tablero con indicadores, facturación por periodo, eficiencia de recaudo, recaudo por punto/medio/mes, consumos por uso y estrato, indicadores de micromedición y oportunidad en PQR. |
| **API móvil** | `GET /api/suscriptores/` y `GET/POST /api/lecturas/` para tomar lecturas desde una app, con los mismos campos que el backend de prueba de Aquamana (`id`, `nombre`, `direccion`, `lectura_anterior`). |

## Flujo mensual

1. **Lecturas → Periodos → «Siguiente periodo»** crea el mes con sus fechas.
2. **Digitar por ruta** (o la app móvil) para registrar las lecturas.
3. **Crítica** para revisar consumos atípicos.
4. **Generar facturación** para liquidar el periodo e imprimir las facturas.
5. **Registrar pago** en caja; la cartera y la contabilidad se actualizan solas.
6. **Morosos** para generar órdenes de suspensión; al ejecutarlas el suscriptor queda suspendido, y cuando paga se crea la reconexión.

## API de lecturas

```http
GET  /api/suscriptores/?ruta=R01
POST /api/lecturas/
Content-Type: application/json
Authorization: Token <SIAA_API_TOKEN>

{"suscriptor_id": "000001", "lectura_actual": 523, "novedad": "NORMAL",
 "latitud": 4.61, "longitud": -74.08, "periodo": "2026-12"}
```

Si la variable de entorno `SIAA_API_TOKEN` está vacía, la API no exige token (solo para desarrollo).

## Pruebas

```bash
python manage.py test core
```

Cubren la liquidación (rangos, subsidio, contribución), la facturación y su asiento contable, el promedio
y los intereses de mora, los cargos y la anulación, los pagos FIFO con saldo a favor, la anulación de
pagos, la suspensión y reconexión, los acuerdos de pago, la crítica de lecturas, la API, los permisos por
rol y la carga de todas las pantallas.

## Producción

- Variables de entorno: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS`, `SIAA_API_TOKEN`.
- Cambie SQLite por PostgreSQL en `config/settings.py` (`DATABASES`).
- `python manage.py collectstatic` y sirva la aplicación con gunicorn o waitress detrás de un proxy.

## Limitaciones conocidas

- Los días hábiles de PQR no descuentan festivos colombianos.
- El plan de cuentas es simplificado. Ajústelo al catálogo de la CGN o la NIIF que aplique a su empresa.
- No incluye facturación electrónica DIAN ni reportes en formato SUI; los modelos tienen los datos
  necesarios para construirlos.
