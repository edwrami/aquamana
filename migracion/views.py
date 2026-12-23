import csv

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from . import servicios
from .lector import EXTENSIONES
from .models import LoteMigracion, Migracion
from .plantillas import ENTIDADES, consejo, mapeo_automatico


class VariosArchivos(forms.ClearableFileInput):
    allow_multiple_selected = True

    def value_from_datadict(self, data, files, name):
        return files.getlist(name) or files.getlist("archivo")  # «archivo»: formulario anterior (un solo archivo)


class CampoArchivos(forms.FileField):
    def clean(self, data, initial=None):
        datos = data if isinstance(data, (list, tuple)) else [data]
        limpios = [super(CampoArchivos, self).clean(d, initial) for d in datos if d]
        if not limpios:
            raise forms.ValidationError("Escoja al menos un archivo.")
        for a in limpios:
            if not a.name.lower().endswith(EXTENSIONES):
                raise forms.ValidationError(f"«{a.name}»: use Excel (.xlsx o .xls), CSV, TXT o ZIP.")
        return limpios


class CargaForm(forms.Form):
    entidad = forms.ChoiceField(label="Qué información contiene", choices=[])
    archivos = CampoArchivos(label="Archivos", widget=VariosArchivos(attrs={
        "class": "form-control", "accept": ",".join(EXTENSIONES), "multiple": True}))
    dependencia = forms.ModelChoiceField(label="Dependencia que migra", queryset=None, required=False,
                                         empty_label="Toda la entidad (migración total)")
    actualizar = forms.BooleanField(label="Actualizar en SIAA lo que ya exista", required=False, initial=True,
                                    help_text="Desmárquelo si otra dependencia ya cargó información compartida "
                                              "(por ejemplo terceros) y no quiere modificarla.")

    def __init__(self, usuario, *a, **k):
        super().__init__(*a, **k)
        from core.models import Dependencia
        opciones = servicios.permitidas(usuario)
        self.fields["entidad"].choices = [("auto", "Reconocer automáticamente (recomendado)")] + [
            (k, f"{v['orden']}. {v['nombre']}") for k, v in sorted(opciones.items(), key=lambda x: x[1]["orden"])]
        self.fields["entidad"].widget.attrs["class"] = "form-select"
        self.fields["dependencia"].widget.attrs["class"] = "form-select"
        self.fields["actualizar"].widget.attrs["class"] = "form-check-input"
        if servicios.es_admin(usuario):
            self.fields["dependencia"].queryset = Dependencia.objects.filter(activa=True)
        else:
            propia = servicios.dependencia_de(usuario)
            self.fields["dependencia"].queryset = Dependencia.objects.filter(pk=getattr(propia, "pk", None))
            self.fields["dependencia"].initial = propia
            self.fields["dependencia"].disabled = True
            self.fields["dependencia"].empty_label = "Sin dependencia asignada"


def _migracion(request, pk):
    m = get_object_or_404(servicios.visibles(request.user), pk=pk)
    if m.entidad not in servicios.permitidas(request.user):
        raise PermissionDenied
    return m


@login_required
@permission_required("migracion.add_migracion", raise_exception=True)
def inicio(request):
    form = CargaForm(request.user, request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        dependencia = d["dependencia"] if servicios.es_admin(request.user) else servicios.dependencia_de(request.user)
        try:
            archivos = d["archivos"]
            if d["entidad"] != "auto" and len(archivos) == 1:
                m, hojas = servicios.cargar(d["entidad"], archivos[0], request.user, dependencia=dependencia,
                                            actualizar=d["actualizar"])
                messages.success(request, f"Archivo cargado: {m.filas} filas"
                                 + (f" ({m.descartadas} filas de totales o títulos descartadas)" if m.descartadas else "")
                                 + ". Revise cómo se relacionaron las columnas.")
                return redirect("migracion:mapear", m.pk)
            lote = servicios.cargar_lote(archivos, request.user, dependencia, d["actualizar"])
            partes = lote.partes.count()
            messages.success(request, f"Se reconocieron {partes} hoja(s) o archivo(s). Revise que cada uno tenga el "
                                      "tipo correcto y valide el lote completo.")
            return redirect("migracion:lote", lote.pk)
        except Exception as e:  # noqa: BLE001
            messages.error(request, f"No se pudo leer el archivo: {e}")
    lotes = LoteMigracion.objects.filter(pk__in=servicios.visibles(request.user).exclude(lote=None)
                                         .values("lote")).order_by("-fecha")[:20]
    return render(request, "migracion/inicio.html", {
        "form": form, "guia": servicios.guia(request.user), "lotes": lotes,
        "historial": servicios.visibles(request.user).select_related("dependencia")[:50],
        "entidades": sorted(servicios.permitidas(request.user).items(), key=lambda x: x[1]["orden"])})


@login_required
@permission_required("migracion.add_migracion", raise_exception=True)
def lote(request, pk):
    lt = get_object_or_404(LoteMigracion, pk=pk, pk__in=servicios.visibles(request.user).values("lote"))
    opciones = servicios.permitidas(request.user)
    if request.method == "POST":
        accion = request.POST.get("accion")
        for m in lt.partes.all():  # cambiar el tipo reconocido de una hoja
            nuevo = request.POST.get(f"entidad_{m.pk}")
            if nuevo == "omitir":
                m.delete()
            elif nuevo and nuevo != m.entidad and nuevo in opciones:
                m.entidad, m.confianza, m.detectada = nuevo, 100, False
                m.mapeo = mapeo_automatico(nuevo, m.columnas, [f.datos for f in m.filas_origen.all()[:200]])
                m.estado = "CARGADO"
                m.save()
        if accion in ("validar", "importar"):
            faltan = [f"{m.nombre_archivo}: {', '.join(servicios.falta_llave(m))}" for m in lt.partes.all()
                      if servicios.falta_llave(m)]
            if faltan:
                messages.error(request, "Relacione las columnas obligatorias de: " + "; ".join(faltan))
            elif not servicios.iniciar(lt, accion == "importar", request.POST.get("modo", "todo") == "todo",
                                       request.user):
                messages.info(request, "Ya hay un proceso en curso para este lote: espere a que termine.")
        return redirect("migracion:lote", lt.pk)
    _mostrar_mensaje(request, lt)
    partes = servicios.partes_ordenadas(lt)
    filas = []
    for m in partes:
        previos = [ENTIDADES[r]["nombre"] for r in ENTIDADES[m.entidad].get("requiere", [])
                   if not any(p.entidad == r for p in partes) and not servicios._hay(r)
                   and not Migracion.objects.filter(entidad=r, estado="IMPORTADO").exists()]
        filas.append({"m": m, "faltan": servicios.falta_llave(m), "avisos": servicios.advertencias(m), "previos": previos,
                      "cuadre": servicios.cuadre(m) if m.estado != "CARGADO" else None})
    return render(request, "migracion/lote.html", {
        "lt": lt, "filas": filas, "opciones": sorted(opciones.items(), key=lambda x: x[1]["orden"]),
        "listo": all(not f["faltan"] for f in filas), "guia": servicios.guia(request.user),
        "avance": servicios.estado_avance(lt)})


def _mostrar_mensaje(request, objeto):
    msg = servicios.tomar_mensaje(objeto)
    if msg:
        getattr(messages, msg[0] if msg[0] in ("success", "warning", "error", "info") else "info")(request, msg[1])


def _opciones_columnas(m):
    """Columnas del archivo y, si SIAA unió varias (nombres partidos), esa combinación."""
    combos = [v for v in m.mapeo.values() if isinstance(v, list)]
    return [(servicios.SEP.join(c), " + ".join(c)) for c in combos] + [(c, c) for c in m.columnas]


@login_required
@permission_required("migracion.add_migracion", raise_exception=True)
def mapear(request, pk):
    m = _migracion(request, pk)
    ent = ENTIDADES[m.entidad]
    if request.method == "POST":
        nuevo = request.POST.get("entidad")
        if nuevo and nuevo != m.entidad and nuevo in servicios.permitidas(request.user) and m.estado != "IMPORTADO":
            m.entidad, m.confianza, m.detectada, m.estado = nuevo, 100, False, "CARGADO"
            m.mapeo = mapeo_automatico(nuevo, m.columnas, [f.datos for f in m.filas_origen.all()[:200]])
            m.save()
            messages.info(request, f"Tipo cambiado a «{ENTIDADES[nuevo]['nombre']}». Revise las columnas.")
            return redirect("migracion:mapear", m.pk)
        mapeo = {}
        for c in ent["campos"]:
            v = request.POST.get(f"c_{c['clave']}", "")
            if servicios.SEP in v:
                partes = [x for x in v.split(servicios.SEP) if x in m.columnas]
                v = partes if len(partes) > 1 else (partes[0] if partes else "")
            elif v and v not in m.columnas:
                v = ""
            mapeo[c["clave"]] = v
        m.mapeo = mapeo
        m.save(update_fields=["mapeo"])
        accion = request.POST.get("accion")
        if accion in ("validar", "importar"):
            if servicios.falta_llave(m):
                messages.error(request, "Relacione las columnas obligatorias: " + ", ".join(servicios.falta_llave(m)))
            elif not servicios.iniciar(m, accion == "importar", request.POST.get("modo", "todo") == "todo",
                                       request.user):
                messages.info(request, "Ya hay un proceso en curso para este archivo: espere a que termine.")
        return redirect("migracion:mapear", m.pk)
    _mostrar_mensaje(request, m)
    con_error = list(m.filas_origen.filter(estado="ERROR")[:200])
    for f in con_error:
        f.consejo = consejo(f.error)
    seleccion = {k: (servicios.SEP.join(v) if isinstance(v, list) else v) for k, v in m.mapeo.items()}
    campos = [dict(c, seleccion=seleccion.get(c["clave"], "")) for c in ent["campos"]]
    return render(request, "migracion/mapear.html", {
        "m": m, "ent": ent, "campos": campos, "columnas": _opciones_columnas(m),
        "muestra": list(m.filas_origen.all()[:8]), "con_error": con_error,
        "faltan": servicios.falta_llave(m), "avisos": servicios.advertencias(m),
        "previos": [ENTIDADES[r]["nombre"] for r in ent.get("requiere", []) if not servicios._hay(r)
                    and not Migracion.objects.filter(entidad=r, estado="IMPORTADO").exists()
                    and not (m.lote and m.lote.partes.filter(entidad=r).exists())],
        "cuadre": servicios.cuadre(m) if m.estado != "CARGADO" else None,
        "opciones": sorted(servicios.permitidas(request.user).items(), key=lambda x: x[1]["orden"]),
        "guia": servicios.guia(request.user), "avance": servicios.estado_avance(m),
        "conteo": {e: m.filas_origen.filter(estado=e).count() for e in
                   ("VALIDA", "CREADO", "ACTUALIZADO", "SIN_CAMBIOS", "ERROR", "NO_IMPORTADA", "OMITIDA")}})


@login_required
@permission_required("migracion.view_migracion", raise_exception=True)
def errores(request, pk):
    m = _migracion(request, pk)
    r = HttpResponse(content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="errores_{m.entidad}_{m.pk}.csv"'
    r.write("﻿")
    w = csv.writer(r, delimiter=";")
    w.writerow(["Fila", "Error", "Cómo corregirlo"] + m.columnas)
    for f in m.filas_origen.filter(estado="ERROR"):
        w.writerow([f.numero, f.error, consejo(f.error)] + [f.datos.get(c, "") for c in m.columnas])
    return r


@login_required
def plantilla(request, entidad):
    if entidad not in ENTIDADES:
        raise PermissionDenied
    ent = ENTIDADES[entidad]
    r = HttpResponse(content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="plantilla_{entidad}.csv"'
    r.write("﻿")
    csv.writer(r, delimiter=";").writerow([c["etiqueta"] for c in ent["campos"]])
    return r
