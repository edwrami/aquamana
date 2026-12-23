"""Qué se puede migrar y cómo.

Cada entidad define:
- sus campos, con sinónimos para reconocer solas las columnas que exporta SIGAM u otro sistema;
- la función que crea o actualiza cada registro (importar dos veces no duplica: se actualiza por la llave);
- el permiso que debe tener quien la carga (migración por dependencias);
- lo que debe existir antes (la guía indica el orden);
- totales de control para cuadrar contra SIGAM, y consejos para corregir cada error.
"""
import datetime
import difflib
from decimal import Decimal

from django.utils import timezone

from .lector import documento, estrato, fecha, normalizar, numero, periodo, si

CERO = Decimal("0")


class Contexto:
    """Quién importa, para qué dependencia y si puede modificar lo que ya existe."""

    def __init__(self, usuario=None, dependencia=None, actualizar=True):
        self.usuario, self.dependencia, self.actualizar = usuario, dependencia, actualizar


def C(clave, etiqueta, requerido=False, sinonimos="", tipo="texto"):
    return {"clave": clave, "etiqueta": etiqueta, "requerido": requerido, "tipo": tipo,
            "sinonimos": [normalizar(s) for s in [clave, etiqueta] + sinonimos.split(",") if s.strip()]}


def _opcion(texto, opciones, defecto):
    """Valor de una lista por coincidencia exacta o por el comienzo (res, resid, residencial → RESIDENCIAL)."""
    t = normalizar(texto)
    if not t:
        return defecto
    if t in opciones:
        return opciones[t]
    for k, v in opciones.items():
        if len(t) >= 3 and (k.startswith(t) or t.startswith(k)):
            return v
    return None


USOS = {"residencial": "RESIDENCIAL", "res": "RESIDENCIAL", "comercial": "COMERCIAL", "com": "COMERCIAL",
        "industrial": "INDUSTRIAL", "ind": "INDUSTRIAL", "oficial": "OFICIAL", "ofi": "OFICIAL",
        "especial": "ESPECIAL", "educativo": "ESPECIAL", "provisional": "ESPECIAL"}
ESTADOS = {"activo": "ACTIVO", "act": "ACTIVO", "normal": "ACTIVO", "suspendido": "SUSPENDIDO", "sus": "SUSPENDIDO",
           "cortado": "CORTADO", "retirado": "RETIRADO", "inactivo": "RETIRADO", "anulado": "RETIRADO"}


def guardar(modelo, ctx, defaults, f=None, origen=None, **llave):
    """update_or_create que respeta «no modificar lo que ya existe» (lo cargado por otra dependencia) y, en un
    registro que ya existe, cambia solo lo que trae el archivo: así un archivo complementa a otro (por ejemplo uno
    con matrícula, estrato y uso actualiza solo esos datos). origen: {campo del modelo: dato del archivo}."""
    existente = modelo.objects.filter(**llave).first()
    if existente is not None and not ctx.actualizar:
        return existente, None  # None = ya existía y no se tocó
    if existente is not None and f is not None and origen:
        defaults = {k: v for k, v in defaults.items() if origen.get(k) is None or origen[k] in f}
    return modelo.objects.update_or_create(defaults=defaults, **llave)


def _tercero(doc, nombre="", **extra):
    from contabilidad.models import Tercero
    d = documento(doc)
    if not d:
        raise ValueError("Falta el documento del tercero")
    return Tercero.objects.get_or_create(documento=d, defaults={"nombre": nombre or d, **extra})[0]


def _periodo(texto):
    from lecturas.models import Periodo
    anio, mes = periodo(texto)
    p = Periodo.objects.filter(anio=anio, mes=mes).first()
    if p:
        return p
    ini = datetime.date(anio, mes, 1)
    fin = (ini.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
    return Periodo.objects.create(anio=anio, mes=mes, fecha_inicio=ini, fecha_fin=fin, fecha_emision=fin,
                                  fecha_vencimiento=fin, fecha_suspension=fin, estado="CERRADO")


def _dependencia(texto, ctx):
    from core.models import Dependencia
    t = (texto or "").strip()
    if t:
        d = (Dependencia.objects.filter(codigo__iexact=t).first() or Dependencia.objects.filter(nombre__iexact=t).first()
             or Dependencia.objects.filter(nombre__icontains=t).first())
        if d:
            return d
    return ctx.dependencia


# ------------------------------------------------------------------------------------------- importadores
def imp_terceros(f, ctx):
    from contabilidad.models import Tercero
    doc = documento(f["documento"])
    tipo = normalizar(f.get("tipo_documento")).upper() or ("NIT" if len(doc) == 9 and doc[0] in "89" else "CC")
    defaults = {"nombre": f.get("nombre", "")[:200], "tipo_documento": tipo if tipo in dict(Tercero.TIPOS_DOC) else "CC",
                "tipo_persona": "JURIDICA" if tipo == "NIT" else "NATURAL", "direccion": f.get("direccion", "")[:200],
                "municipio": f.get("municipio", "")[:100], "telefono": f.get("telefono", "")[:50],
                "email": f.get("email", "") if "@" in f.get("email", "") else ""}
    if f.get("responsable_iva"):
        defaults["responsable_iva"] = si(f["responsable_iva"], False)
    if f.get("declarante"):
        defaults["declarante_renta"] = si(f["declarante"], True)
    return guardar(Tercero, ctx, defaults, f, {"nombre": "nombre", "tipo_documento": "tipo_documento",
                                              "tipo_persona": "tipo_documento", "direccion": "direccion",
                                              "municipio": "municipio", "telefono": "telefono", "email": "email"},
                   documento=doc)


def imp_suscriptores(f, ctx):
    from suscriptores.models import Barrio, Medidor, Ruta, Suscriptor
    codigo = str(f["codigo"]).strip()
    ya = Suscriptor.objects.filter(codigo=codigo).first()
    uso = _opcion(f.get("uso"), USOS, ya.uso if ya else "RESIDENCIAL")
    if uso is None:
        raise ValueError(f"Uso «{f.get('uso')}» desconocido (residencial, comercial, industrial, oficial o especial)")
    est = estrato(f.get("estrato")) or (ya.estrato if ya and not f.get("estrato") else None)
    if uso == "RESIDENCIAL" and not est:
        raise ValueError("Uso residencial sin estrato")
    estado = _opcion(f.get("estado"), ESTADOS, ya.estado if ya else "ACTIVO")
    if estado is None:
        raise ValueError(f"Estado «{f.get('estado')}» desconocido (activo, suspendido, cortado o retirado)")
    barrio = Barrio.objects.get_or_create(nombre=(f.get("barrio") or "Sin barrio").strip()[:100])[0]
    rcod = (f.get("ruta") or "SIN-RUTA").strip()[:20]
    ruta = Ruta.objects.get_or_create(codigo=rcod, defaults={"nombre": f"Ruta {rcod}"})[0]
    defaults = {"nombre": f.get("nombre", "")[:200], "numero_documento": documento(f.get("documento")) or codigo,
                "direccion": f.get("direccion", "")[:200], "barrio": barrio, "ruta": ruta,
                "orden_ruta": int(numero(f.get("orden_ruta"), 0) or 0), "uso": uso,
                "estrato": est if uso == "RESIDENCIAL" else None, "estado": estado,
                "servicio_acueducto": si(f.get("acueducto"), True), "servicio_alcantarillado": si(f.get("alcantarillado"), True),
                "servicio_aseo": si(f.get("aseo"), False), "telefono": f.get("telefono", "")[:50],
                "email": f.get("email", "") if "@" in f.get("email", "") else "",
                "latitud": numero(f.get("latitud")), "longitud": numero(f.get("longitud"))}
    if f.get("fecha_vinculacion"):
        defaults["fecha_vinculacion"] = fecha(f["fecha_vinculacion"])
    s, creado = guardar(Suscriptor, ctx, defaults, f, {
        "nombre": "nombre", "numero_documento": "documento", "direccion": "direccion", "barrio": "barrio",
        "ruta": "ruta", "orden_ruta": "orden_ruta", "uso": "uso", "estrato": "estrato", "estado": "estado",
        "servicio_acueducto": "acueducto", "servicio_alcantarillado": "alcantarillado", "servicio_aseo": "aseo",
        "telefono": "telefono", "email": "email", "latitud": "latitud", "longitud": "longitud",
        "fecha_vinculacion": "fecha_vinculacion"}, codigo=codigo)
    if creado is not None and f.get("medidor"):
        Medidor.objects.update_or_create(serial=str(f["medidor"]).strip(), defaults={
            "suscriptor": s, "estado": "INSTALADO", "lectura_inicial": int(numero(f.get("lectura_actual"), 0) or 0),
            "marca": f.get("marca_medidor", "")[:60]})
    return s, creado


def _suscriptor(codigo):
    from suscriptores.models import Suscriptor
    s = Suscriptor.objects.filter(codigo=str(codigo).strip()).first()
    if not s:
        raise ValueError(f"No existe el suscriptor {codigo}: migre primero los suscriptores")
    return s


def imp_cartera(f, ctx):
    """Deuda vencida de cada suscriptor al corte de la migración (queda como factura de saldo inicial)."""
    from facturacion.models import DetalleFactura, Factura
    s = _suscriptor(f["codigo"])
    valor = numero(f["valor"])
    if not valor:
        return None, False
    if valor < 0:
        raise ValueError("Saldo negativo: regístrelo como saldo a favor del suscriptor, no como cartera")
    p = _periodo(f.get("periodo") or timezone.localdate().strftime("%Y-%m"))
    numero_mig = f"MIG-{s.codigo}-{p.anio}{p.mes:02d}"
    vence = fecha(f.get("fecha_vencimiento"), p.fecha_vencimiento)
    fac, creado = guardar(Factura, ctx, {
        "suscriptor": s, "periodo": p, "fecha_emision": p.fecha_emision, "fecha_vencimiento": vence,
        "total_mes": valor, "total_pagar": valor, "saldo": valor, "estado": "PENDIENTE"}, numero=numero_mig)
    if creado is not None:
        fac.detalles.all().delete()
        DetalleFactura.objects.create(factura=fac, tipo="CARGO_ADICIONAL", valor=valor,
                                      concepto=(f.get("concepto") or "Saldo migrado del sistema anterior")[:150])
    return fac, creado


def imp_lecturas(f, ctx):
    from lecturas.models import Lectura
    s = _suscriptor(f["codigo"])
    p = _periodo(f["periodo"])
    consumo = int(numero(f.get("consumo"), 0) or 0)
    if consumo < 0:
        raise ValueError("Consumo negativo")
    lectura = int(numero(f.get("lectura"), 0) or 0) if f.get("lectura") else None
    lec, creado = Lectura.objects.get_or_create(periodo=p, suscriptor=s, defaults={"lectura_actual": lectura})
    if not creado and not ctx.actualizar:
        return lec, None
    Lectura.objects.filter(pk=lec.pk).update(lectura_actual=lectura, consumo=consumo, consumo_facturado=consumo,
                                             tipo_consumo="LEIDO", requiere_critica=False, critica_revisada=True)
    return lec, creado


def imp_cuentas(f, ctx):
    from contabilidad.models import CuentaContable
    cod = "".join(c for c in str(f["codigo"]) if c.isdigit())
    if not cod:
        raise ValueError(f"«{f['codigo']}» no es un código de cuenta")
    nat = normalizar(f.get("naturaleza"))[:1].upper() or ("D" if cod[:1] in "15679" else "C")
    return guardar(CuentaContable, ctx, {"nombre": f["nombre"][:200], "naturaleza": "C" if nat in ("C", "A") else "D",
                                         "acepta_movimiento": si(f.get("auxiliar"), len(cod) >= 6)}, codigo=cod)


def imp_saldos(filas, ctx, fecha_corte=None):
    """Todas las filas forman un solo comprobante de saldos iniciales (debe cuadrar)."""
    from contabilidad.models import CuentaContable
    from contabilidad.services import registrar
    lineas, faltan = [], []
    for f in filas:
        cod = "".join(c for c in str(f["cuenta"]) if c.isdigit())
        cta = CuentaContable.objects.filter(codigo=cod).first()
        if not cta:
            faltan.append(cod or str(f["cuenta"]))
            continue
        d, c = numero(f.get("debito"), CERO) or CERO, numero(f.get("credito"), CERO) or CERO
        if f.get("saldo") and not (d or c):
            s = numero(f["saldo"])
            d, c = (s, CERO) if (s >= 0) == (cta.naturaleza == "D") else (CERO, abs(s))
        if not (d or c):
            continue
        detalle = f.get("detalle") or "Saldo inicial"
        if f.get("tercero"):
            t = _tercero(f["tercero"], f.get("nombre_tercero", ""))
            detalle = f"{t.documento} {t.nombre}"
        lineas.append((cta, d, c, detalle[:200], 0))
    if faltan:
        raise ValueError(f"Estas cuentas no existen: {', '.join(sorted(set(faltan))[:15])}. Migre primero el plan de cuentas")
    deb = sum((x[1] for x in lineas), CERO)
    cre = sum((x[2] for x in lineas), CERO)
    if deb != cre:
        raise ValueError(f"El comprobante no cuadra: débitos {deb:,.2f} y créditos {cre:,.2f} (diferencia "
                         f"{deb - cre:,.2f}). Revise que el archivo sea el balance de prueba completo")
    fecha_corte = fecha(filas[0].get("fecha")) if filas and filas[0].get("fecha") else fecha_corte
    return registrar("APERTURA", "Saldos iniciales migrados", lineas, fecha=fecha_corte or timezone.localdate(),
                     usuario=ctx.usuario)


def imp_elementos(f, ctx):
    from almacen.models import Bodega
    from operaciones.models import Material, MovimientoInventario
    m, creado = guardar(Material, ctx, {"nombre": f["nombre"][:150], "unidad": (f.get("unidad") or "UND")[:6].upper(),
                                        "stock_minimo": numero(f.get("stock_minimo"), CERO) or CERO},
                        codigo=str(f["codigo"]).strip())
    cant = numero(f.get("cantidad"), CERO) or CERO
    if cant < 0:
        raise ValueError("Existencia negativa")
    if cant > 0 and creado:
        bodega = Bodega.objects.get_or_create(codigo=(f.get("bodega") or "PRINCIPAL")[:20],
                                              defaults={"nombre": f.get("bodega") or "Almacén principal"})[0]
        MovimientoInventario(material=m, bodega=bodega, tipo="ENTRADA", cantidad=cant,
                             costo_unitario=numero(f.get("costo_unitario"), CERO) or CERO,
                             documento="Saldo inicial migración", observacion="Saldo inicial migrado",
                             usuario=ctx.usuario).save()
    return m, creado


def imp_activos(f, ctx):
    from almacen.models import Activo, GrupoActivo
    g = GrupoActivo.objects.filter(nombre__iexact=f["grupo"]).first() or GrupoActivo.objects.filter(
        nombre__icontains=f["grupo"]).first()
    if not g:
        raise ValueError(f"No existe el grupo de activos «{f['grupo']}» (créelo en Activos fijos → Grupos)")
    dep = f.get("dependencia") or (ctx.dependencia.nombre if ctx.dependencia else "")
    a, creado = guardar(Activo, ctx, {
        "nombre": f["nombre"][:200], "grupo": g, "costo": numero(f["costo"]), "serial": f.get("serial", "")[:60],
        "marca": f.get("marca", "")[:60], "fecha_adquisicion": fecha(f.get("fecha_adquisicion"), timezone.localdate()),
        "fecha_inicio_uso": fecha(f.get("fecha_adquisicion"), timezone.localdate()), "dependencia": dep[:100],
        "ubicacion": f.get("ubicacion", "")[:100],
        "responsable": _tercero(f["responsable"]) if f.get("responsable") else None}, placa=str(f["placa"]).strip())
    if creado is not None and f.get("depreciacion_acumulada"):
        Activo.objects.filter(pk=a.pk).update(depreciacion_acumulada=numero(f["depreciacion_acumulada"]))
    return a, creado


def imp_empleados(f, ctx):
    from nomina.models import Empleado
    t = _tercero(f["documento"], f.get("nombre", ""), tipo_documento="CC", tipo_persona="NATURAL", es_empleado=True)
    ya = Empleado.objects.filter(tercero=t).first()
    defaults = {"cargo": f.get("cargo", "")[:120], "salario": numero(f.get("salario")) if f.get("salario") else (ya.salario if ya else None),
                "fecha_ingreso": fecha(f["fecha_ingreso"]) if f.get("fecha_ingreso") else (ya.fecha_ingreso if ya else None),
                "area": "OPERATIVA" if normalizar(f.get("area")).startswith("oper") else "ADMINISTRATIVA",
                "eps": f.get("eps", "")[:80], "afp": f.get("afp", "")[:80], "caja": f.get("caja", "")[:80],
                "riesgo_arl": min(max(int(numero(f.get("riesgo_arl"), 1) or 1), 1), 5),
                "dependencia": _dependencia(f.get("dependencia"), ctx)}
    if defaults["salario"] is None or defaults["salario"] <= 0:
        raise ValueError("Salario vacío o en cero")
    return guardar(Empleado, ctx, defaults, f, {
        "cargo": "cargo", "salario": "salario", "fecha_ingreso": "fecha_ingreso", "area": "area", "eps": "eps",
        "afp": "afp", "caja": "caja", "riesgo_arl": "riesgo_arl",
        "dependencia": None if not ya else "dependencia"}, tercero=t)


def imp_predios(f, ctx):
    from tributos.models import Predio
    t = _tercero(f["propietario"], f.get("nombre_propietario", ""))
    return guardar(Predio, ctx, {
        "direccion": f["direccion"][:200], "propietario": t, "avaluo": numero(f["avaluo"]),
        "anio_avaluo": int(numero(f.get("anio_avaluo"), timezone.localdate().year)),
        "matricula": f.get("matricula", "")[:40], "destino": (f.get("destino") or "HABITACIONAL").upper()[:15]},
        codigo_catastral=str(f["codigo_catastral"]).strip())


def imp_rubros(f, ctx):
    from presupuesto.models import Rubro
    return guardar(Rubro, ctx, {
        "nombre": f["nombre"][:255], "tipo": "INGRESO" if normalizar(f["tipo"]).startswith("i") else "GASTO",
        "apropiacion_inicial": numero(f.get("apropiacion"), CERO) or CERO,
        "acepta_movimiento": si(f.get("detalle"), True), "fuente": f.get("fuente") or "Recursos propios"},
        anio=int(numero(f["anio"])), codigo=str(f["codigo"]).strip())


# ------------------------------------------------------------------------------------------- catálogo
ENTIDADES = {
    "terceros": {"distintivos": "tipo_documento,responsable_iva,declarante".split(","), "nombre": "Terceros (proveedores, contratistas, empleados)", "orden": 1, "importar": imp_terceros,
                 "permiso": "contabilidad.add_tercero", "pistas": "tercero,proveedor,contratista,nit",
                 "total": None, "llave": "documento",
                 "campos": [C("documento", "Documento / NIT", True, "nit,cedula,identificacion,numerodocumento,cc,numeroid"),
                            C("nombre", "Nombre o razón social", True, "razonsocial,nombres,tercero,proveedor,nombrecompleto"),
                            C("tipo_documento", "Tipo de documento", False, "tipodoc,tipoid,tipoidentificacion"),
                            C("direccion", "Dirección"), C("municipio", "Municipio", False, "ciudad"),
                            C("telefono", "Teléfono", False, "celular,tel,movil"), C("email", "Correo", False, "correo,mail,email,correoelectronico"),
                            C("responsable_iva", "Responsable de IVA", False, "iva,regimen"),
                            C("declarante", "Declarante de renta", False, "declarante")]},
    "suscriptores": {"distintivos": "direccion,estrato,medidor,uso,ruta".split(","), "nombre": "Suscriptores (usuarios del servicio) con su medidor", "orden": 2,
                     "importar": imp_suscriptores, "permiso": "suscriptores.add_suscriptor",
                     "pistas": "suscriptor,usuario,catastro,matricula", "total": None, "llave": "codigo",
                     "campos": [C("codigo", "Código / NIU / matrícula", True, "niu,matricula,codigousuario,cuenta,contrato,codigo,codigosuscriptor"),
                                C("nombre", "Nombre", True, "usuario,nombreusuario,suscriptor,propietario,nombresuscriptor"),
                                C("documento", "Documento", False, "cedula,nit,identificacion"),
                                C("direccion", "Dirección", True, "direccionpredio,dir,direccioninmueble"),
                                C("barrio", "Barrio / vereda", False, "sector,vereda,nombrebarrio"),
                                C("ruta", "Ruta / ciclo", False, "ciclo,libreta,codigoruta"),
                                C("orden_ruta", "Orden en la ruta", False, "secuencia,orden,consecutivoruta", "numero"),
                                C("uso", "Uso / clase", False, "clase,tipouso,usoservicio,claseuso"),
                                C("estrato", "Estrato", False, "estratosocioeconomico,estrato"),
                                C("estado", "Estado", False, "estadousuario,situacion,estadoservicio"),
                                C("acueducto", "Tiene acueducto (S/N)", False, "acueducto"),
                                C("alcantarillado", "Tiene alcantarillado (S/N)", False, "alcantarillado"),
                                C("aseo", "Tiene aseo (S/N)", False, "aseo"),
                                C("medidor", "Serial del medidor", False, "medidor,serialmedidor,numeromedidor,nromedidor"),
                                C("marca_medidor", "Marca del medidor", False, "marca,marcamedidor"),
                                C("lectura_actual", "Última lectura", False, "lectura,ultimalectura,lecturaactual", "numero"),
                                C("telefono", "Teléfono", False, "celular,movil"), C("email", "Correo", False, "correo,email"),
                                C("fecha_vinculacion", "Fecha de vinculación", False, "fechaconexion,fechainstalacion,fechaingreso", "fecha"),
                                C("latitud", "Latitud", False, "lat", "numero"), C("longitud", "Longitud", False, "lon,lng", "numero")]},
    "cartera": {"distintivos": "valor,fecha_vencimiento".split(","), "nombre": "Cartera de suscriptores (deuda vencida al corte)", "orden": 3, "importar": imp_cartera,
                "permiso": "facturacion.add_factura", "requiere": ["suscriptores"], "pistas": "cartera,deuda,saldo,mora",
                "total": "valor", "llave": "codigo",
                "campos": [C("codigo", "Código del suscriptor", True, "niu,matricula,cuenta,codigousuario,codigo"),
                           C("valor", "Saldo / deuda", True, "saldo,deuda,valor,totaldeuda,saldocartera,saldototal", "numero"),
                           C("periodo", "Periodo (AAAA-MM)", False, "periodo,mesfacturado"),
                           C("fecha_vencimiento", "Fecha de vencimiento", False, "vencimiento,fechavence", "fecha"),
                           C("concepto", "Concepto", False, "descripcion")]},
    "lecturas": {"distintivos": "consumo,periodo,lectura".split(","), "nombre": "Histórico de lecturas y consumos (para promedios)", "orden": 4, "importar": imp_lecturas,
                 "permiso": "lecturas.add_lectura", "requiere": ["suscriptores"], "pistas": "lectura,consumo,historico",
                 "total": "consumo", "llave": "codigo",
                 "campos": [C("codigo", "Código del suscriptor", True, "niu,matricula,cuenta,codigo"),
                            C("periodo", "Periodo (AAAA-MM)", True, "periodo,mes,aniomes,periodofacturacion"),
                            C("lectura", "Lectura", False, "lecturaactual", "numero"),
                            C("consumo", "Consumo m³", True, "consumo,consumom3,m3,consumofacturado", "numero")]},
    "cuentas": {"distintivos": "naturaleza,auxiliar".split(","), "nombre": "Plan de cuentas", "orden": 5, "importar": imp_cuentas, "permiso": "contabilidad.add_cuentacontable",
                "pistas": "plandecuentas,puc,cuentas", "total": None, "llave": "codigo",
                "campos": [C("codigo", "Código", True, "cuenta,codigocuenta"), C("nombre", "Nombre", True, "nombrecuenta,descripcion"),
                           C("naturaleza", "Naturaleza (D/C)", False), C("auxiliar", "Es auxiliar (S/N)", False, "movimiento")]},
    "saldos": {"distintivos": "debito,credito,saldo".split(","), "nombre": "Saldos contables iniciales (un solo comprobante que debe cuadrar)", "orden": 6,
               "importar": None, "lote": imp_saldos, "permiso": "contabilidad.add_comprobante", "requiere": ["cuentas"],
               "pistas": "balance,saldos,balancedeprueba", "total": "debito", "llave": "cuenta",
               "campos": [C("cuenta", "Cuenta", True, "codigo,codigocuenta"), C("debito", "Débito", False, "debe,debitos,saldodebito", "numero"),
                          C("credito", "Crédito", False, "haber,creditos,saldocredito", "numero"),
                          C("saldo", "Saldo", False, "saldofinal,saldoactual", "numero"),
                          C("tercero", "NIT del tercero", False, "nit,documento"),
                          C("nombre_tercero", "Nombre del tercero"), C("fecha", "Fecha de corte", False, "", "fecha"),
                          C("detalle", "Detalle")]},
    "elementos": {"distintivos": "cantidad,costo_unitario,unidad,stock_minimo".split(","), "nombre": "Elementos de almacén con existencias", "orden": 7, "importar": imp_elementos,
                  "permiso": "operaciones.add_material", "pistas": "almacen,inventario,elementos,kardex",
                  "total": "cantidad", "llave": "codigo",
                  "campos": [C("codigo", "Código", True, "codigoelemento,referencia"), C("nombre", "Nombre", True, "descripcion,elemento"),
                             C("unidad", "Unidad", False, "unidadmedida"),
                             C("cantidad", "Existencia", False, "existencia,saldo,stock,cantidad", "numero"),
                             C("costo_unitario", "Costo unitario", False, "costo,valorunitario,costopromedio", "numero"),
                             C("bodega", "Bodega"), C("stock_minimo", "Stock mínimo", False, "minimo", "numero")]},
    "activos": {"distintivos": "placa,depreciacion_acumulada,grupo,costo".split(","), "nombre": "Activos fijos", "orden": 8, "importar": imp_activos, "permiso": "almacen.add_activo",
                "pistas": "activos,inventariodeactivos,propiedadplanta", "total": "costo", "llave": "placa",
                "campos": [C("placa", "Placa", True, "codigo,placainventario,codigoactivo"), C("nombre", "Descripción", True, "descripcion,nombre"),
                           C("grupo", "Grupo", True, "clase,tipo,grupoactivo"), C("costo", "Costo histórico", True, "valor,costo,valorcompra,costohistorico", "numero"),
                           C("depreciacion_acumulada", "Depreciación acumulada", False, "depreciacion", "numero"),
                           C("fecha_adquisicion", "Fecha de adquisición", False, "fechacompra,fecha", "fecha"),
                           C("serial", "Serial"), C("marca", "Marca"), C("dependencia", "Dependencia", False, "area,oficina"),
                           C("responsable", "Documento del responsable", False, "responsable,cedularesponsable"),
                           C("ubicacion", "Ubicación")]},
    "empleados": {"distintivos": "cargo,salario,fecha_ingreso,eps,afp".split(","), "nombre": "Empleados", "orden": 9, "importar": imp_empleados, "permiso": "nomina.add_empleado",
                  "pistas": "empleados,nomina,personal,funcionarios,planta", "total": "salario", "llave": "documento",
                  "campos": [C("documento", "Documento", True, "cedula,identificacion"), C("nombre", "Nombre", True, "nombres,empleado,funcionario,nombrecompleto"),
                             C("cargo", "Cargo", True, "denominacion,empleo"), C("salario", "Salario básico", True, "sueldo,asignacionbasica,basico", "numero"),
                             C("fecha_ingreso", "Fecha de ingreso", True, "ingreso,fechavinculacion,fechaposesion", "fecha"),
                             C("dependencia", "Dependencia", False, "area,oficina,seccion"),
                             C("area", "Área (operativa / administrativa)", False, "tipoarea"), C("eps", "EPS"),
                             C("afp", "Fondo de pensiones", False, "pension,fondo,fondopensiones"),
                             C("caja", "Caja de compensación", False, "cajacompensacion"),
                             C("riesgo_arl", "Clase de riesgo ARL", False, "riesgo,arl,claseriesgo", "numero")]},
    "predios": {"distintivos": "codigo_catastral,avaluo,matricula".split(","), "nombre": "Predios (impuesto predial)", "orden": 10, "importar": imp_predios, "permiso": "tributos.add_predio",
                "pistas": "predios,predial,catastro", "total": "avaluo", "llave": "codigo_catastral",
                "campos": [C("codigo_catastral", "Número predial", True, "fichacatastral,codigopredial,cedulacatastral,numeropredial"),
                           C("direccion", "Dirección", True), C("propietario", "Documento del propietario", True, "documento,cedula,nit"),
                           C("nombre_propietario", "Nombre del propietario", False, "propietario,nombre"),
                           C("avaluo", "Avalúo", True, "avaluocatastral", "numero"),
                           C("anio_avaluo", "Vigencia del avalúo", False, "vigencia,anio", "numero"),
                           C("matricula", "Matrícula inmobiliaria"), C("destino", "Destino económico", False, "destino")]},
    "rubros": {"distintivos": "apropiacion,tipo,fuente".split(","), "nombre": "Rubros presupuestales", "orden": 11, "importar": imp_rubros, "permiso": "presupuesto.add_rubro",
               "pistas": "presupuesto,rubros,apropiacion", "total": "apropiacion", "llave": "codigo",
               "campos": [C("anio", "Vigencia", True, "vigencia,ano,anio", "numero"), C("codigo", "Código", True, "rubro,codigorubro"),
                          C("nombre", "Nombre", True, "descripcion"), C("tipo", "Tipo (ingreso / gasto)", True),
                          C("apropiacion", "Apropiación inicial", False, "presupuestoinicial,aforo,valor,apropiacioninicial", "numero"),
                          C("detalle", "Es de detalle (S/N)", False, "movimiento"), C("fuente", "Fuente")]},
}

def _existe(modelo_ruta, campo, transformar=str):
    def f(valor):
        from django.apps import apps
        try:
            v = transformar(valor)
        except ValueError:
            return False
        return bool(v) and apps.get_model(modelo_ruta).objects.filter(**{campo: v}).exists()
    return f


for _c, _ruta, _campo, _tr in [("terceros", "contabilidad.Tercero", "documento", documento),
                               ("suscriptores", "suscriptores.Suscriptor", "codigo", lambda v: str(v).strip()),
                               ("empleados", "nomina.Empleado", "tercero__documento", documento),
                               ("activos", "almacen.Activo", "placa", lambda v: str(v).strip()),
                               ("elementos", "operaciones.Material", "codigo", lambda v: str(v).strip()),
                               ("predios", "tributos.Predio", "codigo_catastral", lambda v: str(v).strip())]:
    ENTIDADES[_c]["existe"] = _existe(_ruta, _campo, _tr)

TODOS_LOS_SINONIMOS = frozenset(s for e in ENTIDADES.values() for c in e["campos"] for s in c["sinonimos"])

# Consejos para corregir cada error (se buscan en el texto del error)
CONSEJOS = [
    ("sin estrato", "Escriba el estrato (1 a 6) en la columna Estrato, o cambie el uso si no es residencial."),
    ("no existe el suscriptor", "Cargue primero el archivo de suscriptores, o revise que el código sea el mismo en los dos archivos."),
    ("no existe el grupo de activos", "Cree el grupo en Almacén → Activos fijos → Grupos, o use el nombre de un grupo que ya exista."),
    ("cuentas no existen", "Cargue primero el plan de cuentas completo (incluidas las cuentas auxiliares)."),
    ("no cuadra", "Use el balance de prueba completo a la fecha de corte, sin filtros: débitos y créditos deben ser iguales."),
    ("no es un número", "Deje solo números en esa columna (sin letras ni textos como «N/A»)."),
    ("no es una fecha", "Escriba la fecha como día/mes/año, por ejemplo 31/12/2025."),
    ("no es un periodo", "Escriba el periodo como año-mes, por ejemplo 2025-12."),
    ("no es un estrato", "El estrato debe ser un número del 1 al 6."),
    ("desconocido", "Use uno de los valores que indica el mensaje."),
    ("falta:", "Complete la columna obligatoria en el archivo, o relacione la columna correcta arriba."),
    ("salario vacío", "Escriba el salario básico mensual del empleado."),
    ("saldo negativo", "Los saldos a favor del usuario no son cartera: quítelos de este archivo."),
    ("duplicate", "Hay dos filas con la misma llave (código o documento) y datos distintos: deje solo una."),
]


def consejo(error):
    e = (error or "").lower()
    return next((c for patron, c in CONSEJOS if patron in e), "Revise el valor de esa fila en el archivo.")


# ------------------------------------------------------------------------------------------- reconocimiento
def _es_tipo(valores, tipo):
    llenos = [v for v in valores if v][:60]
    if not llenos:
        return False
    ok = 0
    for v in llenos:
        try:
            (numero if tipo == "numero" else fecha)(v)
            ok += 1
        except ValueError:
            pass
    return ok >= len(llenos) * 0.8


APELLIDOS = ("primerapellido", "apellido1", "apellidos", "apellido", "segundoapellido", "apellido2")
NOMBRES = ("primernombre", "nombre1", "nombres", "segundonombre", "nombre2")


def mapeo_automatico(entidad, columnas, filas=None):
    """Relaciona cada campo con una columna: por sinónimo exacto, por parte del nombre, por parecido y, para los
    obligatorios, por el tipo de contenido. Los nombres partidos (nombres + apellidos) se unen solos."""
    campos = ENTIDADES[entidad]["campos"]
    normal = {c: normalizar(c) for c in columnas}
    mapeo, usadas = {}, set()

    def asignar(campo, col):
        mapeo[campo["clave"]] = col
        usadas.add(col)

    for campo in campos:  # 1. exacto
        col = next((c for c, n in normal.items() if c not in usadas and n in campo["sinonimos"]), None)
        if col:
            asignar(campo, col)
    for campo in campos:  # 2. el nombre de la columna contiene el sinónimo
        if campo["clave"] in mapeo:
            continue
        col = next((c for c, n in normal.items() if c not in usadas
                    and any(len(s) > 3 and s in n for s in campo["sinonimos"])), None)
        if col:
            asignar(campo, col)
    for campo in campos:  # 3. parecido (errores de digitación, abreviaturas)
        if campo["clave"] in mapeo:
            continue
        mejor = max(((difflib.SequenceMatcher(None, n, s).ratio(), c) for c, n in normal.items() if c not in usadas
                     for s in campo["sinonimos"] if len(s) > 3), default=(0, None))
        if mejor[0] >= 0.88:
            asignar(campo, mejor[1])
    # 4. nombre partido en varias columnas (Primer nombre, Segundo nombre, Primer apellido...)
    partes = [c for c, n in normal.items() if n in NOMBRES + APELLIDOS and c not in usadas]
    if any(c["clave"] == "nombre" for c in campos):
        actual = mapeo.get("nombre")
        if actual and normal.get(actual) in NOMBRES and partes:
            partes = [actual] + partes
        if len(partes) >= 2 and (not actual or normal.get(actual) in NOMBRES):
            orden = {n: i for i, n in enumerate(("primernombre", "nombre1", "nombres", "segundonombre", "nombre2",
                                                  "primerapellido", "apellido1", "apellidos", "apellido",
                                                  "segundoapellido", "apellido2"))}
            mapeo["nombre"] = sorted(set(partes), key=lambda c: orden.get(normal[c], 99))
            usadas.update(partes)
    # 5. obligatorios sin columna: por el tipo de contenido (fechas, números)
    if filas:
        for campo in campos:
            if campo["clave"] in mapeo or not campo["requerido"] or campo["tipo"] == "texto":
                continue
            candidatas = [c for c in columnas if c not in usadas and _es_tipo([f.get(c, "") for f in filas], campo["tipo"])]
            if len(candidatas) == 1:
                asignar(campo, candidatas[0])
    return mapeo


def detectar(columnas, filas=None, nombre=""):
    """(entidad, confianza 0-100, mapeo) más probable para una hoja, según sus columnas y el nombre del archivo."""
    pista = normalizar(nombre)
    mejor = (None, -1, {}, 0)
    for clave, ent in ENTIDADES.items():
        mapeo = mapeo_automatico(clave, columnas)  # el tipo se decide por las columnas, no por el contenido
        req = [c for c in ent["campos"] if c["requerido"]]
        ok_req = sum(1 for c in req if c["clave"] in mapeo)
        ok_opc = sum(1 for c in ent["campos"] if not c["requerido"] and c["clave"] in mapeo)
        puntos = ok_req * 10 + ok_opc * 2 - (len(req) - ok_req) * 12
        puntos += 8 * sum(1 for d in ent["distintivos"] if d in mapeo)  # columnas propias de este tipo
        if pista and any(p and normalizar(p) in pista for p in ent["pistas"].split(",")):
            puntos += 15
        confianza = round(100 * ok_req / len(req)) if req else 0
        if puntos > mejor[1]:
            mejor = (clave, puntos, mapeo, confianza)
    if mejor[0] and filas:  # ya escogido el tipo, completa por contenido lo obligatorio que falte
        mapeo = mapeo_automatico(mejor[0], columnas, filas)
        req = [c for c in ENTIDADES[mejor[0]]["campos"] if c["requerido"]]
        return mejor[0], round(100 * sum(1 for c in req if c["clave"] in mapeo) / len(req)), mapeo
    return mejor[0], mejor[3], mejor[2]
