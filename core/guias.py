"""Guía de cada pantalla de SIAA: para qué sirve, cómo se hace paso a paso y qué cuidar para no tener problemas.

Se muestra con el botón «Ayuda» de cada pantalla (se escoge la entrada cuyo prefijo de dirección coincida más largo),
junto con el diagnóstico del módulo (core.diagnostico) y lo que puede hacer el usuario según su rol y dependencia.
Los enlaces se comprueban al mostrarse: si una dirección no existe se muestra solo el texto.
"""

# (prefijo, módulo para el diagnóstico, capítulo del manual, título, para qué sirve, pasos, cuidado)
G = []


def guia(prefijo, modulo, capitulo, titulo, para, pasos=(), cuidado=()):
    G.append({"prefijo": prefijo, "modulo": modulo, "capitulo": capitulo, "titulo": titulo, "para": para,
              "pasos": list(pasos), "cuidado": list(cuidado)})


# ------------------------------------------------------------------------------------------- inicio y configuración
guia("/", "general", "00_inicio", "Tablero de inicio",
     "Resumen del día: facturación, recaudo, cartera y lo que requiere su atención.",
     ["Revise primero la «Revisión del sistema»: le dice qué falta configurar o qué está vencido.",
      "Use el menú de la izquierda: solo aparecen los módulos que su rol puede usar.",
      "En cualquier pantalla, el botón «Ayuda» le explica qué hacer allí."],
     ["Si un número no le cuadra, ábralo: cada indicador lleva al listado que lo explica."])
guia("/configuracion/empresa", "configuracion", "01_configuracion", "Datos de la empresa y parámetros",
     "Razón social, NIT, servicios que presta, módulos activos y parámetros comerciales (consumo básico, mora, "
     "días de pago, reconexión, plazos de PQR).",
     ["Complete la razón social, el NIT y la dirección: salen en facturas, certificados y reportes.",
      "Marque solo los servicios que presta (acueducto, alcantarillado, aseo) y los módulos que usará.",
      "Revise los parámetros comerciales con la resolución tarifaria vigente."],
     ["Cambiar un parámetro afecta lo que se liquide desde ese momento, no lo ya facturado.",
      "El NIT de ejemplo (900.000.000-0) debe cambiarse antes de facturar o reportar a la DIAN."])
guia("/configuracion/dependencias", "roles", "01_configuracion#crear-una-dependencia-y-definir-que-puede-hacer",
     "Dependencias y permisos",
     "Cada dependencia (Comercial, Tesorería, Talento humano…) tiene un rol: lo que pueden ver, crear, modificar o "
     "anular sus funcionarios en cada módulo.",
     ["Cree la dependencia con su código de la TRD y su jefe.",
      "En la matriz marque, por módulo, qué puede hacer: Ver, Crear, Modificar/aprobar, Anular/borrar.",
      "Marque «Solo sus registros» si cada funcionario debe ver únicamente lo de su dependencia.",
      "Después asigne los usuarios a la dependencia en «Usuarios»."],
     ["Dé solo los permisos necesarios: es más fácil agregar que corregir un error de alguien con permisos de más.",
      "«Anular / borrar» deja rastro en la auditoría, pero piense bien a quién se lo da.",
      "Un usuario sin dependencia ni rol no ve ningún módulo: SIAA lo avisa en la revisión del sistema."])
guia("/configuracion/usuarios", "roles", "01_configuracion#crear-un-usuario-y-decidir-que-puede-trabajar",
     "Usuarios",
     "Crear las cuentas de los funcionarios, asignarles dependencia y limitar qué información ven (rutas, puntos de "
     "recaudo, bodegas, dependencias).",
     ["Cree el usuario con su documento, nombre y una clave inicial; pídale que la cambie al entrar.",
      "Asígnele la dependencia: con eso recibe los permisos de ese rol.",
      "Si solo debe trabajar ciertas rutas, puntos de recaudo o bodegas, márquelos (vacío = todos)."],
     ["Cuando alguien se retira, desactive su usuario el mismo día: no lo borre (se pierde el rastro de auditoría).",
      "No comparta usuarios: cada acción queda a nombre de quien la hizo.",
      "Las cuentas de ciudadanos de la app de recolección no pueden entrar a SIAA."])
guia("/configuracion/auditoria", "general", "01_configuracion#auditoria", "Auditoría",
     "Quién creó, modificó o borró cada registro, cuándo y desde qué equipo.",
     ["Filtre por usuario, módulo o fecha para revisar un cambio."],
     ["La auditoría no se puede modificar: es la prueba ante los entes de control."])
guia("/configuracion-inicial", "configuracion", "01_configuracion", "Configuración inicial",
     "Asistente que se hace una sola vez al instalar: tipo de empresa, datos básicos y catálogo contable.",
     ["Siga los pasos en orden y al final cambie la clave del administrador."])
guia("/sistema/respaldos", "respaldos", "21_respaldos_completos", "Respaldos de la información",
     "Copias completas de la base de datos y de los archivos, programadas y manuales.",
     ["Programe un respaldo diario y una carpeta en un disco distinto al del servidor.",
      "Una vez al mes, pruebe restaurar un respaldo en otro equipo."],
     ["Un respaldo que nunca se ha probado puede no servir el día que se necesite.",
      "Restaurar reemplaza la información actual: hágalo solo con el soporte de ERAsoft."])
guia("/sincronizacion", "sincronizacion", "00_inicio#los-tres-modos-de-trabajo", "Sincronización con la nube",
     "Estado de la copia entre el servidor de la oficina y Supabase (la versión web y las apps usan la nube).",
     ["Verifique que diga «En línea con la nube» y que los pendientes bajen a cero.",
      "Si queda «Sin internet», SIAA sigue trabajando y sube todo al volver la conexión."],
     ["Si pasa más de un día sin sincronizar, lo que se registre en la web o en las apps no llegará a la oficina.",
      "La conexión debe ser la dirección «Session pooler» de Supabase."])

# ------------------------------------------------------------------------------------------- comercial
guia("/suscriptores", "comercial", "02_comercial#crear-un-suscriptor", "Suscriptores y medidores",
     "Catastro de usuarios: código, titular, dirección, barrio, ruta, uso, estrato, servicios, estado y medidor.",
     ["Cree primero los barrios y las rutas.",
      "Cree el suscriptor con uso y estrato (residencial siempre con estrato).",
      "Instale su medidor (Suscriptores → Medidores) con la lectura inicial."],
     ["Un residencial sin estrato no se puede facturar: SIAA lo avisa.",
      "El orden en la ruta define el recorrido del lector: manténgalo actualizado.",
      "Para cambiar el titular use la PQR de «Cambio de datos»: queda el soporte."])
guia("/tarifas", "tarifas", "02_comercial#tarifas-de-acueducto-y-alcantarillado", "Tarifas",
     "Cargo fijo y valor del m³ de acueducto y alcantarillado por estrato y uso, con subsidios y contribuciones.",
     ["Registre una tarifa por cada estrato y uso, con la fecha desde la que rige.",
      "Use el simulador para comprobar una factura antes de liquidar el periodo."],
     ["Si falta la tarifa de un estrato o uso, esos suscriptores no se facturan.",
      "Una tarifa nueva no cambia facturas ya emitidas: rige para los periodos siguientes."])
guia("/lecturas", "lecturas", "02_comercial#tomar-lecturas", "Lecturas",
     "Periodos de facturación, digitación de lecturas por ruta, novedades y crítica de consumos.",
     ["Abra el periodo del mes.",
      "Digite las lecturas por ruta o recíbalas de la app Android.",
      "Revise la crítica: consumos muy altos, muy bajos o negativos.",
      "Cuando todo esté revisado, pase a Facturación."],
     ["Una lectura sin revisar en la crítica puede generar una factura equivocada y un reclamo.",
      "Si no se pudo leer (predio cerrado, medidor dañado), registre la novedad: SIAA factura por promedio."])
guia("/facturacion", "facturacion", "02_comercial#facturar-el-periodo", "Facturación",
     "Generación masiva o individual de facturas, impresión y anulación.",
     ["Verifique que la crítica de lecturas esté revisada.",
      "Genere el periodo y revise el resumen (cantidades y totales).",
      "Imprima o envíe las facturas; los usuarios con la app reciben aviso de su factura."],
     ["Antes de generar: tarifas vigentes para todos los estratos y usos, y lecturas criticadas.",
      "Anular una factura hace el reverso contable: hágalo solo con el soporte del error.",
      "Revise que el número de facturas sea igual al de suscriptores activos."])
guia("/facturacion/impresion", "facturacion", "17_impresion_facturas", "Impresión de facturas",
     "Formato de impresión sobre el papel preimpreso de la empresa y su calibración.",
     ["Cree el formato, calibre con una hoja de prueba y luego imprima el periodo."],
     ["Calibre de nuevo si cambia de impresora."])
guia("/aseo", "aseo", "02_comercial#tarifas-de-aseo", "Aseo",
     "Prestadores, tarifas del servicio de aseo (metodología CRA) y aforos de grandes generadores.",
     ["Registre el prestador y sus tarifas por estrato y uso.",
      "Registre los aforos de los grandes productores."],
     ["Sin tarifa de aseo vigente, los suscriptores con aseo no se facturan completos."])
guia("/recoleccion", "recoleccion", "23_recoleccion", "Recolección (camiones y ciudadanos)",
     "Lo que usaba el administrador del Recolector: mapa en vivo, historial, vehículos, conductores, empleados, "
     "novedades, horarios y comentarios. Los ciudadanos usan la app pública; aquí se maneja todo.",
     ["Cree los conductores y empleados con su clave (Usuarios, conductores y empleados).",
      "Cree los vehículos y asigne su conductor.",
      "Publique los horarios de recolección por barrio.",
      "Publique novedades: llegan como aviso a los celulares."],
     ["Un conductor sin vehículo asignado no puede transmitir desde la app.",
      "Si cambia la clave de un conductor o lo bloquea, su celular deja de transmitir de inmediato.",
      "Sin las claves de avisos (VAPID) configuradas, los ciudadanos no reciben avisos."])
guia("/recoleccion/historial", "recoleccion", "23_recoleccion", "Historial de ubicaciones",
     "Búsqueda de los puntos que enviaron los camiones, exportación a Excel y borrado.",
     ["Filtre por vehículo, conductor, fechas o mes y exporte a Excel."],
     ["Borrar puntos no se puede deshacer: exporte antes si los necesita como soporte."])

# ------------------------------------------------------------------------------------------- recaudo y cartera
guia("/recaudo", "recaudo", "03_recaudo_cartera#registrar-un-pago", "Recaudo",
     "Registro de pagos en caja o por bancos, recibos y cuadre de caja.",
     ["Escoja el suscriptor, revise las facturas pendientes y registre el pago.",
      "Al final del día haga el cuadre de caja."],
     ["Cada cajero debe tener su punto de recaudo asignado.",
      "Un pago mayor a la deuda queda como saldo a favor del suscriptor.",
      "Para corregir un pago, anúlelo (queda el rastro) y regístrelo de nuevo."])
guia("/cartera", "cartera", "03_recaudo_cartera#cartera-acuerdos-y-suspensiones", "Cartera",
     "Morosos, edades de cartera, acuerdos de pago y suspensiones.",
     ["Revise los morosos por edades.",
      "Haga acuerdos de pago: las cuotas se cobran en las facturas siguientes."],
     ["Suspenda solo con la factura vencida según los días del parámetro y con la notificación hecha."])
guia("/coactivo", "cartera", "03_recaudo_cartera#cobro-persuasivo-y-coactivo", "Cobro persuasivo y coactivo",
     "Procesos de cobro de cartera de difícil recaudo y otras carteras.",
     ["Abra el proceso, registre cada actuación con su soporte y sus plazos."],
     ["Respete los términos legales de cada etapa: un vencimiento puede hacer caer el proceso."])

# ------------------------------------------------------------------------------------------- atención y documental
guia("/pqr", "pqr", "04_pqr_documental#radicar-una-pqr-de-servicios-publicos", "PQR",
     "Peticiones, quejas, reclamos y recursos de los suscriptores, con su término de respuesta (incluye las que "
     "llegan desde la app de recolección).",
     ["Radique la PQR con el suscriptor y la factura reclamada (si aplica).",
      "Asigne el responsable y responda dentro del plazo.",
      "Registre la notificación al usuario."],
     ["Una PQR sin respuesta a tiempo puede generar silencio administrativo positivo a favor del usuario.",
      "Las PQR de la app tienen la marca «Radicada desde la app» y el adjunto del usuario."])
guia("/documental", "documental", "04_pqr_documental#radicar-correspondencia-ventanilla-unica",
     "Gestión documental",
     "Ventanilla única de correspondencia, bandeja de cada dependencia, TRD, expedientes, préstamos y "
     "transferencias.",
     ["Radique toda la correspondencia que entra y sale.",
      "Cada dependencia revisa su bandeja y responde a tiempo.",
      "Archive los documentos en el expediente según la TRD."],
     ["Los plazos se cuentan en días hábiles con los festivos de Colombia.",
      "Sin TRD aprobada no se pueden crear expedientes de esa serie."])

# ------------------------------------------------------------------------------------------- operaciones y almacén
guia("/operaciones", "operaciones", "05_operaciones_almacen#ordenes-de-trabajo", "Operaciones",
     "Órdenes de trabajo (daños, instalaciones, cortes, reconexiones) y materiales usados.",
     ["Cree la orden, asígnela al técnico y ciérrela con los materiales usados."],
     ["Cierre las órdenes el mismo día: los materiales descuentan del inventario y los cobros pasan a la factura."])
guia("/almacen", "almacen", "05_operaciones_almacen#entrada-de-almacen-por-compra", "Almacén y activos fijos",
     "Entradas, salidas, traslados, bajas, kardex, toma física, activos fijos y depreciación.",
     ["Cree las bodegas y los elementos.",
      "Registre las entradas por compra con su factura.",
      "Registre las salidas a la dependencia u orden que las usa."],
     ["Una salida sin existencia suficiente no se deja registrar: revise el kardex.",
      "Haga la toma física al menos una vez al año y concílie las diferencias.",
      "Deprecie los activos cada mes antes del cierre contable."])

# ------------------------------------------------------------------------------------------- financiero
guia("/tesoreria", "tesoreria", "06_tesoreria#bancos-y-cajas-lo-primero-que-se-configura", "Tesorería",
     "Bancos y cajas, cuentas por pagar, egresos, recibos de caja, conciliación bancaria y retenciones.",
     ["Configure primero las cuentas bancarias con su cuenta contable.",
      "Cause la cuenta por pagar (con el registro presupuestal si maneja presupuesto) y luego pague con el egreso.",
      "Concilie cada banco al cierre del mes."],
     ["No pague sin causar: la causación calcula las retenciones y deja el soporte.",
      "Revise los conceptos de retención al cambiar el año (UVT nueva)."])
guia("/presupuesto", "presupuesto", "07_presupuesto#cargar-el-presupuesto-aprobado", "Presupuesto",
     "Rubros, CDP, registros presupuestales, modificaciones, PAC y ejecución.",
     ["Cargue el presupuesto aprobado de la vigencia.",
      "Expida el CDP antes de comprometer, luego el registro presupuestal, la obligación y el pago."],
     ["Sin CDP no hay compromiso válido.",
      "Las modificaciones deben tener su acto administrativo."])
guia("/contabilidad", "contabilidad", "08_contabilidad", "Contabilidad",
     "Comprobantes automáticos y notas, plan de cuentas, libros, estados financieros, terceros, centros de costo y "
     "vigencias fiscales.",
     ["Los módulos contabilizan solos; registre a mano solo las notas de ajuste.",
      "Revise el balance de prueba cada mes y cierre el periodo."],
     ["Cierre el mes solo cuando todo esté registrado: después no se pueden hacer movimientos en ese mes.",
      "Registre cada año la UVT, el salario mínimo y el auxilio de transporte en Vigencias."])
guia("/contabilidad/vigenciafiscal", "nomina", "01_configuracion#vigencias-fiscales-uvt-salario-minimo-y-auxilio-de-transporte",
     "Vigencias fiscales", "UVT, salario mínimo y auxilio de transporte de cada año.",
     ["Al comenzar el año registre los valores que fijó el Gobierno."],
     ["Sin la vigencia del año no se puede liquidar nómina ni calcular retenciones."])
guia("/contabilidad/tercero", "contabilidad", "06_tesoreria#terceros", "Terceros",
     "Proveedores, contratistas, empleados y demás personas o empresas con las que hay movimientos.",
     ["Cree el tercero con su documento y su información tributaria."],
     ["Un documento mal escrito duplica el tercero y descuadra los certificados de retención."])
guia("/dian", "dian", "15_facturacion_electronica", "Facturación electrónica DIAN",
     "Configuración del proveedor tecnológico, numeración autorizada y documentos electrónicos.",
     ["Registre la numeración autorizada por la DIAN.",
      "Haga las pruebas de habilitación antes de pasar a producción."],
     ["Revise la vigencia y el rango de la numeración: si se agota, no se pueden emitir facturas."])

# ------------------------------------------------------------------------------------------- personas
guia("/nomina", "nomina", "09_nomina", "Nómina",
     "Empleados, novedades, liquidación con aportes y provisiones, contabilización, pago y liquidación por retiro.",
     ["Registre las novedades del periodo (horas extras, incapacidades, libranzas) o envíelas desde Talento humano.",
      "Liquide el periodo, revise y contabilice.",
      "Envíe a pago y pague en Tesorería."],
     ["Sin la vigencia del año (salario mínimo) no se puede liquidar.",
      "Si agrega una novedad después de liquidar, vuelva a liquidar el periodo.",
      "Una vez contabilizado el periodo no se puede modificar."])
guia("/talento", "talento", "22_talento_humano", "Talento humano",
     "Planta de cargos, hojas de vida, contratos, vacaciones, incapacidades, SST, capacitación, evaluación y "
     "disciplinarios.",
     ["Revise el tablero de alertas cada semana.",
      "Registre vacaciones e incapacidades, apruébelas y envíelas a la nómina."],
     ["Una ausencia aprobada que no se envía a la nómina se paga como salario normal.",
      "El reporte del accidente a la ARL tiene plazo de 2 días hábiles.",
      "El preaviso de no prórroga de un contrato a término fijo es de 30 días."])
guia("/contratacion", "contratacion", "18_contratacion", "Contratación",
     "Plan anual de adquisiciones, contratos, actas y órdenes de compra.",
     ["Registre el plan anual de adquisiciones.",
      "Cree el contrato con su CDP y registro presupuestal, y registre las actas."],
     ["Controle las fechas de terminación: un contrato vencido sin liquidar es un hallazgo de auditoría."])

# ------------------------------------------------------------------------------------------- alcaldía e informes
guia("/tributos", "tributos", "10_tributos_planeacion", "Predial e industria y comercio",
     "Predios, liquidación del impuesto predial, establecimientos y declaraciones de ICA.",
     ["Actualice los avalúos de la vigencia antes de liquidar."],
     ["Revise las tarifas del acuerdo municipal vigente."])
guia("/planeacion", "planeacion", "10_tributos_planeacion#plan-de-desarrollo-y-seguimiento", "Planeación",
     "Plan de desarrollo, metas, proyectos y avances.",
     ["Registre los avances de las metas con su soporte cada trimestre."])
guia("/reportes", "informes", "11_informes_asistente", "Informes",
     "Panel gerencial, reportes de facturación, recaudo, consumos, indicadores e informes a entes de control.",
     ["Revise «Qué debe estar bien registrado» antes de descargar un informe para un ente de control."],
     ["Un informe sale bien solo si los módulos están al día: cierre la facturación y la contabilidad del periodo."])
guia("/asistente", "general", "11_informes_asistente#asistente-en-lenguaje-natural", "Asistente",
     "Pregunte en palabras normales («¿cuánto se recaudó este mes?») y SIAA responde con los datos que su rol puede "
     "ver.",
     ["Escriba la pregunta como se la haría a un compañero."],
     ["El asistente solo lee información: no modifica nada."])
guia("/migracion", "migracion", "16_migracion_sigam", "Migración desde SIGAM",
     "Pasar la información del sistema anterior: total, por partes o por dependencia, con guía paso a paso.",
     ["Siga la guía de la derecha en orden.", "Valide antes de importar y cuadre los totales con SIGAM."],
     ["No deje de usar SIGAM hasta que los totales cuadren en SIAA."])
guia("/ayuda", "general", "00_inicio", "Manual de usuario",
     "Todo el manual de SIAA, con buscador.", ["Escriba en el buscador lo que necesita hacer."])
guia("/licencia", "general", "00_inicio", "Licencia", "Estado de la licencia de SIAA.",
     ["Si está por vencer, comuníquese con ERAsoft."])

# ------------------------------------------------------------------------------------------- roles
ROLES = {
    "Gerente / Administrador": {
        "que": "Ve y administra todo SIAA: configuración, dependencias, usuarios y todos los módulos.",
        "pasos": [("Revise la revisión del sistema en el tablero", "/"),
                  ("Cree las dependencias y sus permisos", "/configuracion/dependencias/"),
                  ("Cree los usuarios y asígneles dependencia", "/configuracion/usuarios/"),
                  ("Programe los respaldos", "/sistema/respaldos/")]},
    "Comercial y facturación": {
        "que": "Suscriptores, lecturas, tarifas (consulta), facturación, aseo y cartera.",
        "pasos": [("Abra el periodo y revise las lecturas", "/lecturas/periodo/"),
                  ("Revise la crítica de consumos", "/lecturas/critica/"),
                  ("Genere la facturación", "/facturacion/generar/")]},
    "Lector de medidores": {
        "que": "Registra las lecturas de su ruta (en SIAA o con la app Android).",
        "pasos": [("Digite las lecturas de su ruta", "/lecturas/digitar/")]},
    "Tesorería / Caja": {
        "que": "Registra pagos, cuadra caja, causa y paga cuentas, y concilia bancos.",
        "pasos": [("Registre los pagos del día", "/recaudo/registrar/"), ("Haga el cuadre de caja", "/recaudo/cuadre/"),
                  ("Pague las cuentas causadas", "/tesoreria/egreso/nuevo/")]},
    "Almacén e inventarios": {
        "que": "Entradas, salidas, traslados, existencias, toma física y activos fijos.",
        "pasos": [("Registre las entradas por compra", "/almacen/nuevo/entrada_compra/"),
                  ("Revise las existencias", "/almacen/existencias/")]},
    "Gestión documental y archivo": {
        "que": "Ventanilla única, TRD, expedientes, préstamos y transferencias.",
        "pasos": [("Radique la correspondencia", "/documental/radicar/"), ("Revise la bandeja", "/documental/bandeja/")]},
    "Talento humano y nómina": {
        "que": "Planta, hojas de vida, contratos, vacaciones, incapacidades, SST, capacitación y nómina.",
        "pasos": [("Revise el tablero de talento humano", "/talento/"),
                  ("Registre las novedades del periodo", "/nomina/novedad/"),
                  ("Liquide la nómina", "/nomina/periodonomina/")]},
    "Jurídica y cobro coactivo": {
        "que": "Procesos de cobro coactivo, contratación y consulta de cartera.",
        "pasos": [("Revise los procesos", "/coactivo/proceso/"), ("Revise los contratos", "/contratacion/contrato/")]},
    "Hacienda y tributos": {
        "que": "Impuesto predial e industria y comercio.",
        "pasos": [("Liquide el predial", "/tributos/predial/liquidar/")]},
    "Planeación": {"que": "Plan de desarrollo, metas, proyectos y avances.",
                   "pasos": [("Registre los avances de las metas", "/planeacion/avancemeta/")]},
    "Presupuesto": {"que": "Rubros, CDP, registros, modificaciones, PAC y ejecución.",
                    "pasos": [("Expida un CDP", "/presupuesto/cdp/nuevo/"),
                              ("Revise la ejecución de gastos", "/presupuesto/ejecucion/gastos/")]},
    "Atención al usuario (PQR)": {
        "que": "Radica y responde las PQR y atiende a los suscriptores.",
        "pasos": [("Revise las PQR por responder", "/pqr/pqr/"), ("Radique una PQR", "/pqr/pqr/nuevo/")]},
    "Operaciones y mantenimiento": {
        "que": "Órdenes de trabajo, medidores y materiales.",
        "pasos": [("Revise las órdenes abiertas", "/operaciones/ordentrabajo/")]},
    "Contabilidad": {
        "que": "Comprobantes, notas, libros, estados financieros, cierre y vigencias.",
        "pasos": [("Revise el balance de prueba", "/contabilidad/balance/"),
                  ("Cierre el periodo", "/contabilidad/periodos/")]},
    "Recolección (camiones y ciudadanos)": {
        "que": "Maneja la app de recolección: vehículos, conductores, empleados, horarios, novedades y recorridos.",
        "pasos": [("Vea el mapa en vivo", "/recoleccion/mapa/"),
                  ("Publique los horarios", "/recoleccion/rutarecoleccion/"),
                  ("Publique una novedad", "/recoleccion/novedad/nuevo/")]},
}


def para_ruta(ruta):
    """Entrada de la guía con el prefijo más largo que coincide con la dirección."""
    candidatas = [g for g in G if ruta == g["prefijo"] or (g["prefijo"] != "/" and ruta.startswith(g["prefijo"]))]
    if not candidatas:
        return next(g for g in G if g["prefijo"] == "/")
    return max(candidatas, key=lambda g: len(g["prefijo"]))
