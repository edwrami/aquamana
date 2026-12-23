"""Migración desde SIGAM u otro sistema: por partes (un archivo), total (varios archivos u hojas a la vez) o por
dependencia (cada una carga lo suyo con sus permisos, y lo importado queda a su nombre)."""
import hashlib
from decimal import Decimal

from django.core.files.base import ContentFile
from django.db import transaction

from .lector import hojas as leer_hojas
from .lector import numero
from .models import FilaMigracion, LoteMigracion, Migracion
from .plantillas import ENTIDADES, TODOS_LOS_SINONIMOS, Contexto, consejo, detectar, mapeo_automatico

CERO = Decimal("0")
SEP = "||"  # columnas unidas (nombres partidos) en el formulario


class Revertir(Exception):
    pass


# ------------------------------------------------------------------------------------------- permisos
def es_admin(usuario):
    from core.alcance import es_administrador
    return es_administrador(usuario)


def dependencia_de(usuario):
    perfil = getattr(usuario, "perfil", None)
    return getattr(perfil, "dependencia", None)


def permitidas(usuario):
    """Entidades que el usuario puede migrar: las de los módulos en que su dependencia tiene permiso de crear."""
    if es_admin(usuario):
        return dict(ENTIDADES)
    return {k: e for k, e in ENTIDADES.items() if usuario.has_perm(e["permiso"])}


def visibles(usuario, qs=None):
    """El administrador ve todas las cargas; cada dependencia, las suyas."""
    from django.db.models import Q
    qs = qs if qs is not None else Migracion.objects.all()
    if es_admin(usuario):
        return qs
    deps = set()
    perfil = getattr(usuario, "perfil", None)
    if perfil:
        if perfil.dependencia_id:
            deps.add(perfil.dependencia_id)
        if hasattr(perfil, "dependencias"):
            deps |= set(perfil.dependencias.values_list("pk", flat=True))
    return qs.filter(Q(usuario=usuario) | Q(dependencia_id__in=deps)).distinct()


# ------------------------------------------------------------------------------------------- carga
def _crear(entidad, hoja, contenido_archivo, nombre_archivo, huella, usuario, dependencia, actualizar, lote=None,
           detectada=False, confianza=100, mapeo=None, original=None):
    m = Migracion(entidad=entidad, nombre_archivo=nombre_archivo[:255], usuario=usuario, huella=huella,
                  hoja=(hoja["hoja"] or "")[:100], columnas=hoja["columnas"], filas=len(hoja["filas"]),
                  mapeo=mapeo if mapeo is not None else mapeo_automatico(entidad, hoja["columnas"], hoja["filas"]),
                  dependencia=dependencia, actualizar=actualizar, lote=lote, detectada=detectada,
                  confianza=confianza, descartadas=hoja["descartadas"], fila_titulos=hoja["fila_titulos"])
    m.archivo.save(original or hoja["archivo"], ContentFile(contenido_archivo), save=False)  # archivo tal como llegó
    m.save()
    FilaMigracion.objects.bulk_create([FilaMigracion(migracion=m, numero=hoja["fila_titulos"] + i + 1, datos=f)
                                       for i, f in enumerate(hoja["filas"])], batch_size=500)
    return m


def _puntaje(clave, hoja):
    ent = ENTIDADES[clave]
    por_titulos = mapeo_automatico(clave, hoja["columnas"])
    mapeo = mapeo_automatico(clave, hoja["columnas"], hoja["filas"])
    req = [c for c in ent["campos"] if c["requerido"]]
    puntos = sum(10 for c in req if c["clave"] in por_titulos) + 8 * sum(1 for d in ent["distintivos"] if d in por_titulos)
    confianza = round(100 * sum(1 for c in req if c["clave"] in mapeo) / len(req)) if req else 0
    return puntos, confianza, mapeo


def _detectar(hoja, opciones):
    ent, conf, mapeo = detectar(hoja["columnas"], hoja["filas"], f"{hoja['archivo']} {hoja['hoja']}")
    if ent not in opciones:  # lo más parecido entre lo que este usuario puede migrar
        ent, (puntos, conf, mapeo) = max(((k, _puntaje(k, hoja)) for k in opciones), key=lambda x: x[1][0])
        conf = min(conf, 40)  # se avisa que revise el tipo
    return ent, conf, mapeo


def cargar(entidad, archivo, usuario, hoja=None, dependencia=None, actualizar=True):
    """Un archivo (una hoja). entidad vacía o «auto» = reconocerla sola. Devuelve (migracion, nombres_de_hojas)."""
    contenido = archivo.read()
    todas = leer_hojas(archivo.name, contenido, TODOS_LOS_SINONIMOS)
    if not todas:
        raise ValueError("El archivo no tiene filas de datos.")
    h = next((x for x in todas if x["hoja"] == hoja), todas[0])
    opciones = permitidas(usuario)
    detectada, confianza, mapeo = False, 100, None
    if not entidad or entidad == "auto":
        entidad, confianza, mapeo = _detectar(h, opciones)
        detectada = True
    if entidad not in opciones:
        raise ValueError("Su dependencia no tiene permiso para migrar esa información.")
    m = _crear(entidad, h, contenido, archivo.name, hashlib.sha256(contenido).hexdigest(), usuario,
               dependencia, actualizar, detectada=detectada, confianza=confianza, mapeo=mapeo, original=archivo.name)
    return m, [x["hoja"] for x in todas if x["hoja"]]


def cargar_lote(archivos, usuario, dependencia=None, actualizar=True, nombre=""):
    """Varios archivos (Excel con varias hojas, CSV, ZIP): cada hoja se reconoce y se ordena sola."""
    opciones = permitidas(usuario)
    if not opciones:
        raise ValueError("Su dependencia no tiene permiso para migrar información.")
    lote = LoteMigracion.objects.create(
        usuario=usuario, dependencia=dependencia, actualizar=actualizar,
        nombre=(nombre or (f"Migración {dependencia}" if dependencia else "Migración total"))[:150])
    total = 0
    for archivo in archivos:
        contenido = archivo.read()
        huella = hashlib.sha256(contenido).hexdigest()
        for h in leer_hojas(archivo.name, contenido, TODOS_LOS_SINONIMOS):
            ent, conf, mapeo = _detectar(h, opciones)
            etiqueta = h["archivo"] + (f" [{h['hoja']}]" if h["hoja"] else "")
            _crear(ent, h, contenido, etiqueta, huella, usuario, dependencia, actualizar, lote=lote, detectada=True,
                   confianza=conf, mapeo=mapeo, original=archivo.name)
            total += 1
    if not total:
        lote.delete()
        raise ValueError("Los archivos no tienen hojas con datos.")
    return lote


# ------------------------------------------------------------------------------------------- importación
def _mapear(m, datos):
    salida = {}
    for campo, col in m.mapeo.items():
        if isinstance(col, list):
            salida[campo] = " ".join(str(datos.get(c, "")).strip() for c in col if str(datos.get(c, "")).strip())
        elif col:
            salida[campo] = str(datos.get(col, "")).strip()
    return salida


def faltan_obligatorias(m):
    ent = ENTIDADES[m.entidad]
    return [c["etiqueta"] for c in ent["campos"] if c["requerido"] and not m.mapeo.get(c["clave"])]


def falta_llave(m):
    """La llave (código, documento, placa...) siempre es obligatoria: sin ella no se sabe a qué registro va cada fila.
    Las demás columnas obligatorias pueden faltar si el archivo solo complementa registros que ya existen."""
    ent = ENTIDADES[m.entidad]
    if ent.get("lote") or not ent.get("existe"):
        return faltan_obligatorias(m)
    llave = next(c for c in ent["campos"] if c["clave"] == ent["llave"])
    return [] if m.mapeo.get(llave["clave"]) else [llave["etiqueta"]]


def advertencias(m):
    """Avisos sobre el archivo completo, antes de validar, para que la migración quede bien."""
    avisos = []
    ent = ENTIDADES[m.entidad]
    faltan = faltan_obligatorias(m)
    if faltan and not falta_llave(m):
        avisos.append(f"El archivo no trae: {', '.join(faltan)}. Solo podrá actualizar registros que ya existan en "
                      "SIAA (por ejemplo, completar datos de un archivo anterior); los nuevos quedarán con error.")
    if m.entidad == "suscriptores" and not m.mapeo.get("estrato") and not m.mapeo.get("uso"):
        avisos.append("El archivo no trae estrato ni uso, y SIAA los necesita para liquidar las tarifas. Exporte de SIGAM "
                      "el listado que los incluye, o cargue después otro archivo con la matrícula, el uso y el estrato: "
                      "SIAA completará solo esos datos.")
    if m.entidad == "cartera" and not m.mapeo.get("periodo"):
        avisos.append("El archivo no trae el periodo de cada deuda: se registrará en el mes actual.")
    if m.entidad == "empleados" and not m.mapeo.get("dependencia"):
        avisos.append(f"Los empleados quedarán en la dependencia «{m.dependencia}»." if m.dependencia else
                      "El archivo no trae la dependencia de cada empleado: asígnela después en Talento humano.")
    if m.detectada and m.confianza < 70:
        avisos.append(f"SIAA no está seguro de que el archivo sea «{ent['nombre']}». Confirme el tipo.")
    if not m.actualizar:
        avisos.append("Lo que ya existe en SIAA no se modificará: esas filas aparecerán como «ya existía».")
    return avisos


def _ejecutar(m, ctx, combinados=None, avance=None):
    """Importa dentro de la transacción en curso. Devuelve (resultados, creados, actualizados, sin_cambios, errores).
    combinados: {llave: datos} de todos los archivos del mismo tipo en el lote (se completan entre sí)."""
    ent = ENTIDADES[m.entidad]
    filas = list(m.filas_origen.all())
    res, creados, actualizados, sin_cambios, errores = {}, 0, 0, 0, 0
    if ent.get("lote"):
        try:
            with transaction.atomic():
                comp = ent["lote"]([_mapear(m, f.datos) for f in filas], ctx)
            for f in filas:
                res[f.pk] = ("CREADO", "", comp.numero if comp else "")
            creados = len(filas)
        except Exception as e:  # noqa: BLE001
            errores = len(filas)
            for f in filas:
                res[f.pk] = ("ERROR", str(e)[:500], "")
        return res, creados, actualizados, sin_cambios, errores
    vistos = {}
    llave = ent.get("llave")
    for i, f in enumerate(filas):
        if avance and i % 100 == 0:
            avance(m, i)
        d = _mapear(m, f.datos)
        if combinados and llave and d.get(llave) in combinados:
            d = {**combinados[d[llave]], **{k: v for k, v in d.items() if v}}
        falta = [c["etiqueta"] for c in ent["campos"] if c["requerido"] and not d.get(c["clave"])]
        if falta and ent.get("existe") and d.get(llave) and ent["existe"](d[llave]):
            falta = []  # ya existe: el archivo solo complementa sus datos
        try:
            if falta:
                raise ValueError("Falta: " + ", ".join(falta))
            if llave and d.get(llave) and m.entidad not in ("cartera", "lecturas"):
                previa = vistos.get(d[llave])
                if previa is not None and previa != d:
                    raise ValueError(f"«{d[llave]}» se repite en el archivo con datos distintos (duplicate)")
                vistos[d[llave]] = d
            with transaction.atomic():
                obj, creado = ent["importar"](d, ctx)
            if obj is None:
                res[f.pk] = ("OMITIDA", "Sin valor", "")
            elif creado is None:
                sin_cambios += 1
                res[f.pk] = ("SIN_CAMBIOS", "Ya existía: no se modificó", f"{obj._meta.label}#{obj.pk}")
            else:
                creados += bool(creado)
                actualizados += not creado
                res[f.pk] = ("CREADO" if creado else "ACTUALIZADO", "", f"{obj._meta.label}#{obj.pk}")
        except Exception as e:  # noqa: BLE001
            errores += 1
            res[f.pk] = ("ERROR", str(e)[:500], "")
    return res, creados, actualizados, sin_cambios, errores


def _registrar(m, res, totales, guardar, todo_o_nada, errores_que_bloquean):
    creados, actualizados, sin_cambios, errores = totales
    filas = list(m.filas_origen.all())
    aplicado = guardar and not (todo_o_nada and errores_que_bloquean)
    for f in filas:
        estado, error, objeto = res.get(f.pk, ("PENDIENTE", "", ""))
        if not guardar and estado in ("CREADO", "ACTUALIZADO", "SIN_CAMBIOS"):
            estado = "VALIDA"
        if guardar and todo_o_nada and errores_que_bloquean and estado != "ERROR":
            estado = "NO_IMPORTADA"
        f.estado, f.error, f.objeto = estado, error, objeto if aplicado else ""
    FilaMigracion.objects.bulk_update(filas, ["estado", "error", "objeto"], batch_size=500)
    m.errores = errores
    if aplicado:
        m.estado, m.creados, m.actualizados, m.sin_cambios = "IMPORTADO", creados, actualizados, sin_cambios
    else:
        m.estado = "CON_ERRORES" if errores else "VALIDADO"
    m.save()


def _ctx(m, usuario):
    return Contexto(usuario=usuario or m.usuario, dependencia=m.dependencia, actualizar=m.actualizar)


def procesar(m, guardar, todo_o_nada=True, usuario=None, avance=None):
    """Valida (guardar=False, no deja nada en la base) o importa un archivo. Devuelve (creados, actualizados, errores)."""
    faltan = falta_llave(m)
    if faltan:
        raise ValueError("Relacione las columnas obligatorias: " + ", ".join(faltan))
    salida = {}
    try:
        with transaction.atomic():
            res, *totales = _ejecutar(m, _ctx(m, usuario), avance=avance)
            salida = {"res": res, "totales": totales}
            if not guardar or (todo_o_nada and totales[3]):
                raise Revertir()
    except Revertir:
        pass
    _registrar(m, salida["res"], salida["totales"], guardar, todo_o_nada, salida["totales"][3])
    c, a, _, e = salida["totales"]
    return c, a, e


def partes_ordenadas(lote):
    return sorted(lote.partes.all(), key=lambda m: (ENTIDADES[m.entidad]["orden"], m.pk))


def procesar_lote(lote, guardar, todo_o_nada=True, usuario=None, avance=None):
    """Valida o importa todo el lote en el orden correcto: lo que depende de otra parte (cartera de suscriptores,
    saldos del plan de cuentas) se valida contra lo que trae el mismo lote. Devuelve {migracion: (c, a, s, e)}."""
    partes = partes_ordenadas(lote)
    sin_relacion = [f"{m.nombre_archivo}: {', '.join(falta_llave(m))}" for m in partes if falta_llave(m)]
    if sin_relacion:
        raise ValueError("Relacione las columnas obligatorias de: " + "; ".join(sin_relacion))
    combinados = {}  # archivos del mismo tipo (p. ej. nombres en uno y estratos en otro) se unen por la llave
    for m in partes:
        ent = ENTIDADES[m.entidad]
        if ent.get("lote") or not ent.get("llave") or m.entidad in ("cartera", "lecturas"):
            continue
        if sum(1 for p in partes if p.entidad == m.entidad) < 2:
            continue
        grupo = combinados.setdefault(m.entidad, {})
        for f in m.filas_origen.all():
            d = _mapear(m, f.datos)
            if d.get(ent["llave"]):
                previo = grupo.setdefault(d[ent["llave"]], {})
                previo.update({k: v for k, v in d.items() if v and not previo.get(k)})
    resultados = {}
    try:
        with transaction.atomic():
            for m in partes:
                res, *totales = _ejecutar(m, _ctx(m, usuario), combinados.get(m.entidad), avance)
                resultados[m.pk] = (res, totales)
            errores = sum(t[3] for _, t in resultados.values())
            if not guardar or (todo_o_nada and errores):
                raise Revertir()
    except Revertir:
        pass
    errores = sum(t[3] for _, t in resultados.values())
    for m in partes:
        res, totales = resultados[m.pk]
        _registrar(m, res, totales, guardar, todo_o_nada, errores if todo_o_nada else totales[3])
    if guardar and not (todo_o_nada and errores):
        lote.estado = "PARCIAL" if errores else "IMPORTADO"
    else:
        lote.estado = "CON_ERRORES" if errores else "VALIDADO"
    lote.save(update_fields=["estado"])
    return {m: tuple(resultados[m.pk][1]) for m in partes}


# ------------------------------------------------------------------------------------------- guía y cuadre
def _hay(clave):
    """¿Ya hay en SIAA información de este tipo (aunque no haya llegado por migración)?"""
    from contabilidad.models import CuentaContable, Tercero
    from suscriptores.models import Suscriptor
    return {"suscriptores": Suscriptor.objects.exists, "terceros": Tercero.objects.exists,
            "cuentas": CuentaContable.objects.exists}.get(clave, lambda: False)()


def guia(usuario):
    """Pasos de la migración en orden, con su estado y lo que sigue, para lo que este usuario puede migrar."""
    cargas = visibles(usuario)
    pasos, siguiente = [], None
    for clave, ent in sorted(permitidas(usuario).items(), key=lambda x: x[1]["orden"]):
        ultima = cargas.filter(entidad=clave).order_by("-fecha").first()
        importada = cargas.filter(entidad=clave, estado="IMPORTADO").exists()
        previos = [ENTIDADES[r]["nombre"] for r in ent.get("requiere", [])
                   if not (_hay(r) or Migracion.objects.filter(entidad=r, estado="IMPORTADO").exists())]
        if importada:
            estado, texto = "IMPORTADO", "Importado"
        elif ultima and ultima.estado == "VALIDADO":
            estado, texto = "VALIDADO", "Validado sin errores: falta importar"
        elif ultima and ultima.estado == "CON_ERRORES":
            estado, texto = "CON_ERRORES", f"{ultima.errores} filas por corregir"
        elif ultima:
            estado, texto = "CARGADO", "Cargado: revise las columnas y valide"
        else:
            estado, texto = "PENDIENTE", "Pendiente"
        paso = {"clave": clave, "nombre": ent["nombre"], "orden": ent["orden"], "estado": estado, "texto": texto,
                "ultima": ultima, "previos": previos}
        if siguiente is None and estado != "IMPORTADO" and not previos:
            siguiente = paso
        pasos.append(paso)
    hechos = sum(1 for p in pasos if p["estado"] == "IMPORTADO")
    return {"pasos": pasos, "siguiente": siguiente, "hechos": hechos, "total": len(pasos),
            "avance": round(100 * hechos / len(pasos)) if pasos else 0}


def _suma(m, filas, campo):
    total = CERO
    for f in filas:
        try:
            total += numero(_mapear(m, f.datos).get(campo), CERO) or CERO
        except ValueError:
            pass
    return total


def cuadre(m):
    """Totales de control: lo que trae el archivo frente a lo que quedó en SIAA (para comparar con SIGAM)."""
    ent = ENTIDADES[m.entidad]
    filas = list(m.filas_origen.all())
    buenas = [f for f in filas if f.estado in ("CREADO", "ACTUALIZADO", "SIN_CAMBIOS", "VALIDA")]
    datos = {"filas_archivo": len(filas), "descartadas": m.descartadas, "correctas": len(buenas),
             "errores": sum(1 for f in filas if f.estado == "ERROR"), "valores": []}
    campos = ["debito", "credito"] if m.entidad == "saldos" else ([ent["total"]] if ent.get("total") else [])
    for campo in campos:
        if m.mapeo.get(campo):
            etiqueta = next(c["etiqueta"] for c in ent["campos"] if c["clave"] == campo)
            datos["valores"].append({"campo": etiqueta, "archivo": _suma(m, filas, campo),
                                     "correctas": _suma(m, buenas, campo)})
    return datos


# ------------------------------------------------------------------------------------------- segundo plano
# Validar o importar miles de filas contra la base en la nube puede tardar más de lo que el servidor espera una
# respuesta: se hace en segundo plano y la pantalla muestra el avance (memoria compartida entre procesos).
def _memoria():
    from django.core.cache import caches
    return caches["compartido"]


def clave_avance(objeto):
    return f"migracion:avance:{objeto._meta.model_name}:{objeto.pk}"


def estado_avance(objeto):
    return _memoria().get(clave_avance(objeto))


def tomar_mensaje(objeto):
    """Mensaje final del proceso en segundo plano (se muestra una vez)."""
    clave = clave_avance(objeto) + ":mensaje"
    msg = _memoria().get(clave)
    if msg:
        _memoria().delete(clave)
    return msg


def mensaje_resultado(guardar, todo, creados, actualizados, sin_cambios, errores, filas):
    if not guardar:
        if errores:
            return "warning", f"Validación: {filas - errores} filas correctas y {errores} con error. No se guardó nada."
        return "success", "Validación sin errores: no se guardó nada. Ya puede importar."
    if errores and todo:
        return "error", (f"No se importó nada porque hay {errores} filas con error. Corríjalas, o importe solo las "
                         "correctas.")
    return "success", (f"Importación terminada: {creados} creados, {actualizados} actualizados"
                       + (f", {sin_cambios} ya existían y no se modificaron" if sin_cambios else "")
                       + (f"; {errores} filas con error quedaron sin importar." if errores else "."))


def iniciar(objeto, guardar, todo, usuario):
    """Valida o importa (una carga o un lote) en segundo plano. Devuelve False si ya hay un proceso en curso."""
    import threading

    from django.conf import settings
    from django.db import close_old_connections
    clave = clave_avance(objeto)
    actual = _memoria().get(clave)
    if actual and actual.get("en_curso"):
        return False
    es_lote = isinstance(objeto, LoteMigracion)
    partes = partes_ordenadas(objeto) if es_lote else [objeto]
    total = sum(p.filas for p in partes) or 1
    hechas_antes = {p.pk: sum(q.filas for q in partes[:i]) for i, p in enumerate(partes)}
    fase = "Importando" if guardar else "Validando"
    _memoria().set(clave, {"en_curso": True, "hechas": 0, "total": total, "fase": f"{fase}…", "guardar": guardar})

    def avance(m, i):
        _memoria().set(clave, {"en_curso": True, "hechas": hechas_antes.get(m.pk, 0) + i, "total": total,
                               "fase": f"{fase} {ENTIDADES[m.entidad]['nombre'].lower()}", "guardar": guardar})

    def trabajo():
        try:
            if es_lote:
                r = procesar_lote(objeto, guardar, todo, usuario, avance)
                tot = [sum(x[i] for x in r.values()) for i in range(4)]
            else:
                c, a, e = procesar(objeto, guardar, todo, usuario, avance)
                objeto.refresh_from_db()
                tot = [c, a, objeto.sin_cambios, e]
            msg = mensaje_resultado(guardar, todo, *tot, total)
        except ValueError as ex:
            msg = ("error", str(ex))
        except Exception as ex:  # noqa: BLE001
            msg = ("error", f"El proceso se detuvo por un error inesperado: {ex}. No se guardó nada; intente de nuevo "
                            "y, si se repite, avise al soporte con este mensaje.")
        finally:
            _memoria().set(clave, {"en_curso": False, "hechas": total, "total": total, "fase": "Terminado"})
        _memoria().set(clave + ":mensaje", msg, 3600)

    if getattr(settings, "TESTING", False):
        trabajo()
        return True

    def en_hilo():
        try:
            trabajo()
        finally:
            close_old_connections()
    threading.Thread(target=en_hilo, daemon=True, name=f"migracion-{objeto.pk}").start()
    return True
