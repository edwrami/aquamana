import hashlib

from django.db import transaction

from .lector import leer
from .models import FilaMigracion, Migracion
from .plantillas import ENTIDADES, mapeo_automatico


class Revertir(Exception):
    pass


def cargar(entidad, archivo, usuario, hoja=None):
    contenido = archivo.read()
    hojas, columnas, filas = leer(archivo.name, contenido, hoja)
    if not filas:
        raise ValueError("El archivo no tiene filas de datos.")
    archivo.seek(0)
    m = Migracion.objects.create(entidad=entidad, archivo=archivo, nombre_archivo=archivo.name[:255], usuario=usuario,
                                 huella=hashlib.sha256(contenido).hexdigest(), hoja=hoja or (hojas[0] if hojas else ""),
                                 columnas=columnas, filas=len(filas), mapeo=mapeo_automatico(entidad, columnas))
    FilaMigracion.objects.bulk_create([FilaMigracion(migracion=m, numero=i + 2, datos=f) for i, f in enumerate(filas)],
                                      batch_size=500)
    return m, hojas


def _mapear(m, datos):
    return {campo: str(datos.get(col, "")).strip() for campo, col in m.mapeo.items() if col}


def procesar(m, guardar, todo_o_nada=True, usuario=None):
    """Valida (guardar=False, no deja nada en la base) o importa. Devuelve (creados, actualizados, errores)."""
    ent = ENTIDADES[m.entidad]
    faltan = [c["etiqueta"] for c in ent["campos"] if c["requerido"] and not m.mapeo.get(c["clave"])]
    if faltan:
        raise ValueError("Relacione las columnas obligatorias: " + ", ".join(faltan))
    filas = list(m.filas_origen.all())
    creados = actualizados = errores = 0
    resultados = {}
    try:
        with transaction.atomic():
            if ent.get("lote"):
                datos = [_mapear(m, f.datos) for f in filas]
                try:
                    with transaction.atomic():
                        comp = ent["lote"](datos, usuario)
                    for f in filas:
                        resultados[f.pk] = ("CREADO", "", comp.numero if comp else "")
                    creados = len(filas)
                except Exception as e:  # noqa: BLE001
                    errores = len(filas)
                    for f in filas:
                        resultados[f.pk] = ("ERROR", str(e), "")
            else:
                for f in filas:
                    d = _mapear(m, f.datos)
                    falta = [c["etiqueta"] for c in ent["campos"] if c["requerido"] and not d.get(c["clave"])]
                    try:
                        if falta:
                            raise ValueError("Falta: " + ", ".join(falta))
                        with transaction.atomic():
                            obj, creado = ent["importar"](d, usuario)
                        if obj is None:
                            resultados[f.pk] = ("OMITIDA", "Sin valor", "")
                            continue
                        creados += bool(creado)
                        actualizados += not creado
                        resultados[f.pk] = ("CREADO" if creado else "ACTUALIZADO", "", f"{obj._meta.label}#{obj.pk}")
                    except Exception as e:  # noqa: BLE001
                        errores += 1
                        resultados[f.pk] = ("ERROR", str(e)[:500], "")
            if not guardar or (todo_o_nada and errores):
                raise Revertir()
    except Revertir:
        pass
    for f in filas:
        estado, error, objeto = resultados.get(f.pk, ("PENDIENTE", "", ""))
        if not guardar and estado in ("CREADO", "ACTUALIZADO"):
            estado = "VALIDA"
        if guardar and todo_o_nada and errores and estado != "ERROR":
            estado = "NO_IMPORTADA"
        f.estado, f.error, f.objeto = estado, error, objeto if guardar and not (todo_o_nada and errores) else ""
    FilaMigracion.objects.bulk_update(filas, ["estado", "error", "objeto"], batch_size=500)
    m.errores = errores
    if guardar and not (todo_o_nada and errores):
        m.estado, m.creados, m.actualizados = "IMPORTADO", creados, actualizados
    else:
        m.estado = "CON_ERRORES" if errores else "VALIDADO"
    m.save()
    return creados, actualizados, errores
