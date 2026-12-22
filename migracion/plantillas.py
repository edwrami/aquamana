"""Qué se puede migrar y cómo. Cada entidad define sus campos (con sinónimos para reconocer las columnas que exporta
SIGAM u otro sistema) y la función que crea o actualiza el registro. Importar dos veces el mismo archivo no duplica:
se actualiza por la llave (código, documento, placa...)."""
import datetime
from decimal import Decimal

from django.utils import timezone

from .lector import fecha, numero, normalizar, si

CERO = Decimal("0")


def C(clave, etiqueta, requerido=False, sinonimos=""):
    return {"clave": clave, "etiqueta": etiqueta, "requerido": requerido,
            "sinonimos": [normalizar(s) for s in [clave, etiqueta] + sinonimos.split(",") if s.strip()]}


USOS = {"residencial": "RESIDENCIAL", "res": "RESIDENCIAL", "comercial": "COMERCIAL", "com": "COMERCIAL",
        "industrial": "INDUSTRIAL", "ind": "INDUSTRIAL", "oficial": "OFICIAL", "ofi": "OFICIAL",
        "especial": "ESPECIAL", "educativo": "ESPECIAL"}
ESTADOS = {"activo": "ACTIVO", "act": "ACTIVO", "suspendido": "SUSPENDIDO", "sus": "SUSPENDIDO", "cortado": "CORTADO",
           "retirado": "RETIRADO", "inactivo": "RETIRADO"}


def _tercero(documento, nombre="", **extra):
    from contabilidad.models import Tercero
    doc = "".join(c for c in str(documento).split("-")[0] if c.isalnum())
    if not doc:
        raise ValueError("Falta el documento del tercero")
    t, creado = Tercero.objects.get_or_create(documento=doc, defaults={"nombre": nombre or doc, **extra})
    return t


def _periodo(texto):
    from lecturas.models import Periodo
    t = str(texto).strip().replace("/", "-")
    if len(t) == 6 and t.isdigit():
        anio, mes = int(t[:4]), int(t[4:])
    else:
        partes = t.split("-")
        anio, mes = (int(partes[0]), int(partes[1])) if len(partes[0]) == 4 else (int(partes[1]), int(partes[0]))
    p = Periodo.objects.filter(anio=anio, mes=mes).first()
    if p:
        return p
    ini = datetime.date(anio, mes, 1)
    fin = (ini.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
    return Periodo.objects.create(anio=anio, mes=mes, fecha_inicio=ini, fecha_fin=fin, fecha_emision=fin,
                                  fecha_vencimiento=fin, fecha_suspension=fin, estado="CERRADO")


# ------------------------------------------------------------------------------------------- importadores
def imp_terceros(f, u):
    from contabilidad.models import Tercero
    doc = "".join(c for c in str(f["documento"]).split("-")[0] if c.isalnum())
    tipo = normalizar(f.get("tipo_documento")).upper() or ("NIT" if len(doc) == 9 and doc[0] in "89" else "CC")
    defaults = {"nombre": f["nombre"], "tipo_documento": tipo if tipo in dict(Tercero.TIPOS_DOC) else "CC",
                "tipo_persona": "JURIDICA" if tipo == "NIT" else "NATURAL", "direccion": f.get("direccion", ""),
                "municipio": f.get("municipio", ""), "telefono": f.get("telefono", ""), "email": f.get("email", "")}
    if f.get("responsable_iva"):
        defaults["responsable_iva"] = si(f["responsable_iva"], False)
    if f.get("declarante"):
        defaults["declarante_renta"] = si(f["declarante"], True)
    return Tercero.objects.update_or_create(documento=doc, defaults=defaults)


def imp_suscriptores(f, u):
    from suscriptores.models import Barrio, Medidor, Ruta, Suscriptor
    barrio = Barrio.objects.get_or_create(nombre=(f.get("barrio") or "Sin barrio")[:100])[0]
    rcod = (f.get("ruta") or "SIN-RUTA")[:20]
    ruta = Ruta.objects.get_or_create(codigo=rcod, defaults={"nombre": f"Ruta {rcod}"})[0]
    uso = USOS.get(normalizar(f.get("uso")), "RESIDENCIAL")
    estrato = int(numero(f.get("estrato"), 0) or 0) or None
    if uso == "RESIDENCIAL" and not estrato:
        raise ValueError("Uso residencial sin estrato")
    defaults = {"nombre": f["nombre"], "numero_documento": f.get("documento") or f["codigo"],
                "direccion": f["direccion"], "barrio": barrio, "ruta": ruta,
                "orden_ruta": int(numero(f.get("orden_ruta"), 0) or 0), "uso": uso,
                "estrato": estrato if uso == "RESIDENCIAL" else None,
                "estado": ESTADOS.get(normalizar(f.get("estado")), "ACTIVO"),
                "servicio_acueducto": si(f.get("acueducto"), True), "servicio_alcantarillado": si(f.get("alcantarillado"), True),
                "servicio_aseo": si(f.get("aseo"), False), "telefono": f.get("telefono", ""), "email": f.get("email", ""),
                "latitud": numero(f.get("latitud")), "longitud": numero(f.get("longitud"))}
    if f.get("fecha_vinculacion"):
        defaults["fecha_vinculacion"] = fecha(f["fecha_vinculacion"])
    s, creado = Suscriptor.objects.update_or_create(codigo=str(f["codigo"]).strip(), defaults=defaults)
    if f.get("medidor"):
        Medidor.objects.update_or_create(serial=str(f["medidor"]).strip(), defaults={
            "suscriptor": s, "estado": "INSTALADO", "lectura_inicial": int(numero(f.get("lectura_actual"), 0) or 0),
            "marca": f.get("marca_medidor", "")})
    return s, creado


def imp_cartera(f, u):
    """Deuda vencida de cada suscriptor al corte de la migración (queda como factura de saldo inicial)."""
    from facturacion.models import DetalleFactura, Factura
    from suscriptores.models import Suscriptor
    s = Suscriptor.objects.filter(codigo=str(f["codigo"]).strip()).first()
    if not s:
        raise ValueError(f"No existe el suscriptor {f['codigo']}: migre primero los suscriptores")
    valor = numero(f["valor"])
    if not valor:
        return None, False
    p = _periodo(f.get("periodo") or timezone.localdate().strftime("%Y-%m"))
    numero_mig = f"MIG-{s.codigo}-{p.anio}{p.mes:02d}"
    vence = fecha(f.get("fecha_vencimiento"), p.fecha_vencimiento)
    fac, creado = Factura.objects.update_or_create(numero=numero_mig, defaults={
        "suscriptor": s, "periodo": p, "fecha_emision": p.fecha_emision, "fecha_vencimiento": vence,
        "total_mes": valor, "total_pagar": valor, "saldo": valor, "estado": "PENDIENTE"})
    fac.detalles.all().delete()
    DetalleFactura.objects.create(factura=fac, tipo="CARGO_ADICIONAL", valor=valor,
                                  concepto=(f.get("concepto") or "Saldo migrado del sistema anterior")[:150])
    return fac, creado


def imp_lecturas(f, u):
    from lecturas.models import Lectura
    from suscriptores.models import Suscriptor
    s = Suscriptor.objects.filter(codigo=str(f["codigo"]).strip()).first()
    if not s:
        raise ValueError(f"No existe el suscriptor {f['codigo']}")
    p = _periodo(f["periodo"])
    consumo = int(numero(f.get("consumo"), 0) or 0)
    lectura = int(numero(f.get("lectura"), 0) or 0) if f.get("lectura") else None
    lec, creado = Lectura.objects.get_or_create(periodo=p, suscriptor=s, defaults={"lectura_actual": lectura})
    Lectura.objects.filter(pk=lec.pk).update(lectura_actual=lectura, consumo=consumo, consumo_facturado=consumo,
                                             tipo_consumo="LEIDO", requiere_critica=False, critica_revisada=True)
    return lec, creado


def imp_cuentas(f, u):
    from contabilidad.models import CuentaContable
    cod = "".join(c for c in str(f["codigo"]) if c.isdigit())
    nat = normalizar(f.get("naturaleza"))[:1].upper() or ("D" if cod[:1] in "15679" else "C")
    return CuentaContable.objects.update_or_create(codigo=cod, defaults={
        "nombre": f["nombre"][:200], "naturaleza": "C" if nat in ("C", "A") else "D",
        "acepta_movimiento": si(f.get("auxiliar"), len(cod) >= 6)})


def imp_saldos(filas, u, fecha_corte=None):
    """Todas las filas forman un solo comprobante de saldos iniciales (debe cuadrar)."""
    from contabilidad.models import CuentaContable
    from contabilidad.services import registrar
    lineas = []
    for f in filas:
        cod = "".join(c for c in str(f["cuenta"]) if c.isdigit())
        cta = CuentaContable.objects.filter(codigo=cod).first()
        if not cta:
            raise ValueError(f"La cuenta {cod} no existe: migre primero el plan de cuentas")
        d, c = numero(f.get("debito"), CERO) or CERO, numero(f.get("credito"), CERO) or CERO
        if f.get("saldo") and not (d or c):
            s = numero(f["saldo"])
            d, c = (s, CERO) if (s >= 0) == (cta.naturaleza == "D") else (CERO, abs(s))
        tercero = _tercero(f["tercero"], f.get("nombre_tercero", "")) if f.get("tercero") else None
        lineas.append((cta, d, c, f.get("detalle", "Saldo inicial"), 0))
        if tercero:
            lineas[-1] = (cta, d, c, f"{tercero.documento} {tercero.nombre}"[:200], 0)
    fecha_corte = fecha(filas[0].get("fecha")) if filas and filas[0].get("fecha") else fecha_corte
    return registrar("APERTURA", "Saldos iniciales migrados", lineas, fecha=fecha_corte or timezone.localdate(),
                     usuario=u)


def imp_elementos(f, u):
    from almacen.models import Bodega
    from operaciones.models import Material, MovimientoInventario
    m, creado = Material.objects.update_or_create(codigo=str(f["codigo"]).strip(), defaults={
        "nombre": f["nombre"][:150], "unidad": (f.get("unidad") or "UND")[:6].upper(),
        "stock_minimo": numero(f.get("stock_minimo"), CERO) or CERO})
    cant = numero(f.get("cantidad"), CERO) or CERO
    if cant > 0 and creado:
        bodega = Bodega.objects.get_or_create(codigo=(f.get("bodega") or "PRINCIPAL")[:20],
                                              defaults={"nombre": f.get("bodega") or "Almacén principal"})[0]
        MovimientoInventario(material=m, bodega=bodega, tipo="ENTRADA", cantidad=cant,
                             costo_unitario=numero(f.get("costo_unitario"), CERO) or CERO,
                             documento="Saldo inicial migración", observacion="Saldo inicial migrado", usuario=u).save()
    return m, creado


def imp_activos(f, u):
    from almacen.models import Activo, GrupoActivo
    g = GrupoActivo.objects.filter(nombre__iexact=f["grupo"]).first() or GrupoActivo.objects.filter(
        nombre__icontains=f["grupo"]).first()
    if not g:
        raise ValueError(f"No existe el grupo de activos '{f['grupo']}' (créelo en Activos fijos → Grupos)")
    a, creado = Activo.objects.update_or_create(placa=str(f["placa"]).strip(), defaults={
        "nombre": f["nombre"][:200], "grupo": g, "costo": numero(f["costo"]), "serial": f.get("serial", ""),
        "marca": f.get("marca", ""), "fecha_adquisicion": fecha(f.get("fecha_adquisicion"), timezone.localdate()),
        "fecha_inicio_uso": fecha(f.get("fecha_adquisicion"), timezone.localdate()), "dependencia": f.get("dependencia", ""),
        "ubicacion": f.get("ubicacion", ""),
        "responsable": _tercero(f["responsable"]) if f.get("responsable") else None})
    if f.get("depreciacion_acumulada"):
        Activo.objects.filter(pk=a.pk).update(depreciacion_acumulada=numero(f["depreciacion_acumulada"]))
    return a, creado


def imp_empleados(f, u):
    from nomina.models import Empleado
    t = _tercero(f["documento"], f["nombre"], tipo_documento="CC", tipo_persona="NATURAL", es_empleado=True)
    return Empleado.objects.update_or_create(tercero=t, defaults={
        "cargo": f["cargo"][:120], "salario": numero(f["salario"]), "fecha_ingreso": fecha(f["fecha_ingreso"]),
        "area": "OPERATIVA" if normalizar(f.get("area")).startswith("oper") else "ADMINISTRATIVA",
        "eps": f.get("eps", ""), "afp": f.get("afp", ""), "caja": f.get("caja", ""),
        "riesgo_arl": int(numero(f.get("riesgo_arl"), 1) or 1)})


def imp_predios(f, u):
    from tributos.models import Predio
    t = _tercero(f["propietario"], f.get("nombre_propietario", ""))
    return Predio.objects.update_or_create(codigo_catastral=str(f["codigo_catastral"]).strip(), defaults={
        "direccion": f["direccion"][:200], "propietario": t, "avaluo": numero(f["avaluo"]),
        "anio_avaluo": int(numero(f.get("anio_avaluo"), timezone.localdate().year)),
        "matricula": f.get("matricula", ""), "destino": (f.get("destino") or "HABITACIONAL").upper()[:15]})


def imp_rubros(f, u):
    from presupuesto.models import Rubro
    return Rubro.objects.update_or_create(anio=int(numero(f["anio"])), codigo=str(f["codigo"]).strip(), defaults={
        "nombre": f["nombre"][:255], "tipo": "INGRESO" if normalizar(f["tipo"]).startswith("i") else "GASTO",
        "apropiacion_inicial": numero(f.get("apropiacion"), CERO) or CERO,
        "acepta_movimiento": si(f.get("detalle"), True), "fuente": f.get("fuente") or "Recursos propios"})


ENTIDADES = {
    "terceros": {"nombre": "Terceros (proveedores, contratistas, empleados)", "orden": 1, "importar": imp_terceros,
                 "campos": [C("documento", "Documento / NIT", True, "nit,cedula,identificacion,numerodocumento,cc"),
                            C("nombre", "Nombre o razón social", True, "razonsocial,nombres,tercero,proveedor"),
                            C("tipo_documento", "Tipo de documento", False, "tipodoc,tipoid"),
                            C("direccion", "Dirección"), C("municipio", "Municipio", False, "ciudad"),
                            C("telefono", "Teléfono", False, "celular,tel"), C("email", "Correo", False, "correo,mail"),
                            C("responsable_iva", "Responsable de IVA", False, "iva,regimen"),
                            C("declarante", "Declarante de renta", False, "declarante")]},
    "suscriptores": {"nombre": "Suscriptores (usuarios del servicio) con su medidor", "orden": 2,
                     "importar": imp_suscriptores,
                     "campos": [C("codigo", "Código / NIU / matrícula", True, "niu,matricula,codigousuario,cuenta,contrato,codigo"),
                                C("nombre", "Nombre", True, "usuario,nombreusuario,suscriptor,propietario"),
                                C("documento", "Documento", False, "cedula,nit,identificacion"),
                                C("direccion", "Dirección", True, "direccionpredio,dir"),
                                C("barrio", "Barrio / vereda", False, "sector,vereda"),
                                C("ruta", "Ruta / ciclo", False, "ciclo,libreta"),
                                C("orden_ruta", "Orden en la ruta", False, "secuencia,orden,consecutivoruta"),
                                C("uso", "Uso / clase", False, "clase,tipouso,usoservicio"),
                                C("estrato", "Estrato", False, "estratosocioeconomico"),
                                C("estado", "Estado", False, "estadousuario,situacion"),
                                C("acueducto", "Tiene acueducto (S/N)", False, "acueducto"),
                                C("alcantarillado", "Tiene alcantarillado (S/N)", False, "alcantarillado"),
                                C("aseo", "Tiene aseo (S/N)", False, "aseo"),
                                C("medidor", "Serial del medidor", False, "medidor,serialmedidor,numeromedidor"),
                                C("marca_medidor", "Marca del medidor", False, "marca"),
                                C("lectura_actual", "Última lectura", False, "lectura,ultimalectura,lecturaactual"),
                                C("telefono", "Teléfono", False, "celular"), C("email", "Correo", False, "correo"),
                                C("fecha_vinculacion", "Fecha de vinculación", False, "fechaconexion,fechainstalacion"),
                                C("latitud", "Latitud"), C("longitud", "Longitud")]},
    "cartera": {"nombre": "Cartera de suscriptores (deuda vencida al corte)", "orden": 3, "importar": imp_cartera,
                "campos": [C("codigo", "Código del suscriptor", True, "niu,matricula,cuenta,codigousuario"),
                           C("valor", "Saldo / deuda", True, "saldo,deuda,valor,totaldeuda,saldocartera"),
                           C("periodo", "Periodo (AAAA-MM)", False, "periodo,mesfacturado"),
                           C("fecha_vencimiento", "Fecha de vencimiento", False, "vencimiento,fechavence"),
                           C("concepto", "Concepto", False, "descripcion")]},
    "lecturas": {"nombre": "Histórico de lecturas y consumos (para promedios)", "orden": 4, "importar": imp_lecturas,
                 "campos": [C("codigo", "Código del suscriptor", True, "niu,matricula,cuenta"),
                            C("periodo", "Periodo (AAAA-MM)", True, "periodo,mes,aniomes"),
                            C("lectura", "Lectura", False, "lecturaactual"),
                            C("consumo", "Consumo m³", True, "consumo,consumom3,m3")]},
    "cuentas": {"nombre": "Plan de cuentas", "orden": 5, "importar": imp_cuentas,
                "campos": [C("codigo", "Código", True, "cuenta,codigocuenta"), C("nombre", "Nombre", True, "nombrecuenta,descripcion"),
                           C("naturaleza", "Naturaleza (D/C)", False), C("auxiliar", "Es auxiliar (S/N)", False, "movimiento")]},
    "saldos": {"nombre": "Saldos contables iniciales (un solo comprobante que debe cuadrar)", "orden": 6,
               "importar": None, "lote": imp_saldos,
               "campos": [C("cuenta", "Cuenta", True, "codigo,codigocuenta"), C("debito", "Débito", False, "debe,debitos"),
                          C("credito", "Crédito", False, "haber,creditos"), C("saldo", "Saldo", False, "saldofinal"),
                          C("tercero", "NIT del tercero", False, "nit,documento"),
                          C("nombre_tercero", "Nombre del tercero"), C("fecha", "Fecha de corte"), C("detalle", "Detalle")]},
    "elementos": {"nombre": "Elementos de almacén con existencias", "orden": 7, "importar": imp_elementos,
                  "campos": [C("codigo", "Código", True, "codigoelemento,referencia"), C("nombre", "Nombre", True, "descripcion,elemento"),
                             C("unidad", "Unidad", False, "unidadmedida"), C("cantidad", "Existencia", False, "existencia,saldo,stock"),
                             C("costo_unitario", "Costo unitario", False, "costo,valorunitario,costopromedio"),
                             C("bodega", "Bodega"), C("stock_minimo", "Stock mínimo", False, "minimo")]},
    "activos": {"nombre": "Activos fijos", "orden": 8, "importar": imp_activos,
                "campos": [C("placa", "Placa", True, "codigo,placainventario"), C("nombre", "Descripción", True, "descripcion,nombre"),
                           C("grupo", "Grupo", True, "clase,tipo"), C("costo", "Costo histórico", True, "valor,costo,valorcompra"),
                           C("depreciacion_acumulada", "Depreciación acumulada", False, "depreciacion"),
                           C("fecha_adquisicion", "Fecha de adquisición", False, "fechacompra,fecha"),
                           C("serial", "Serial"), C("marca", "Marca"), C("dependencia", "Dependencia", False, "area"),
                           C("responsable", "Documento del responsable", False, "responsable,cedularesponsable"),
                           C("ubicacion", "Ubicación")]},
    "empleados": {"nombre": "Empleados", "orden": 9, "importar": imp_empleados,
                  "campos": [C("documento", "Documento", True, "cedula,identificacion"), C("nombre", "Nombre", True, "nombres,empleado"),
                             C("cargo", "Cargo", True), C("salario", "Salario básico", True, "sueldo,asignacionbasica"),
                             C("fecha_ingreso", "Fecha de ingreso", True, "ingreso,fechavinculacion"),
                             C("area", "Área (operativa / administrativa)"), C("eps", "EPS"), C("afp", "Fondo de pensiones", False, "pension,fondo"),
                             C("caja", "Caja de compensación"), C("riesgo_arl", "Clase de riesgo ARL", False, "riesgo,arl")]},
    "predios": {"nombre": "Predios (impuesto predial)", "orden": 10, "importar": imp_predios,
                "campos": [C("codigo_catastral", "Número predial", True, "fichacatastral,codigopredial,cedulacatastral"),
                           C("direccion", "Dirección", True), C("propietario", "Documento del propietario", True, "documento,cedula,nit"),
                           C("nombre_propietario", "Nombre del propietario", False, "propietario,nombre"),
                           C("avaluo", "Avalúo", True, "avaluocatastral"), C("anio_avaluo", "Vigencia del avalúo", False, "vigencia,anio"),
                           C("matricula", "Matrícula inmobiliaria"), C("destino", "Destino económico", False, "destino")]},
    "rubros": {"nombre": "Rubros presupuestales", "orden": 11, "importar": imp_rubros,
               "campos": [C("anio", "Vigencia", True, "vigencia,ano,anio"), C("codigo", "Código", True, "rubro,codigorubro"),
                          C("nombre", "Nombre", True, "descripcion"), C("tipo", "Tipo (ingreso / gasto)", True),
                          C("apropiacion", "Apropiación inicial", False, "presupuestoinicial,aforo,valor"),
                          C("detalle", "Es de detalle (S/N)", False, "movimiento"), C("fuente", "Fuente")]},
}


def mapeo_automatico(entidad, columnas):
    campos = ENTIDADES[entidad]["campos"]
    normal = {c: normalizar(c) for c in columnas}
    mapeo, usadas = {}, set()
    for campo in campos:
        for col, n in normal.items():
            if col not in usadas and n in campo["sinonimos"]:
                mapeo[campo["clave"]] = col
                usadas.add(col)
                break
    for campo in campos:  # coincidencia parcial
        if campo["clave"] in mapeo:
            continue
        for col, n in normal.items():
            if col not in usadas and any(s and len(s) > 3 and s in n for s in campo["sinonimos"]):
                mapeo[campo["clave"]] = col
                usadas.add(col)
                break
    return mapeo
