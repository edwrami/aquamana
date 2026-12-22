import csv

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from . import servicios
from .models import Migracion
from .plantillas import ENTIDADES


class CargaForm(forms.Form):
    entidad = forms.ChoiceField(choices=[(k, f"{v['orden']}. {v['nombre']}") for k, v in
                                         sorted(ENTIDADES.items(), key=lambda x: x[1]["orden"])],
                                widget=forms.Select(attrs={"class": "form-select"}))
    archivo = forms.FileField(widget=forms.ClearableFileInput(attrs={"class": "form-control", "accept": ".xlsx,.csv,.txt"}))


@login_required
@permission_required("migracion.add_migracion", raise_exception=True)
def inicio(request):
    form = CargaForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            m, _ = servicios.cargar(form.cleaned_data["entidad"], form.cleaned_data["archivo"], request.user)
            messages.success(request, f"Archivo cargado: {m.filas} filas. Revise cómo se relacionaron las columnas.")
            return redirect("migracion:mapear", m.pk)
        except Exception as e:  # noqa: BLE001
            messages.error(request, f"No se pudo leer el archivo: {e}")
    entidades = sorted(ENTIDADES.items(), key=lambda x: x[1]["orden"])
    return render(request, "migracion/inicio.html", {"form": form, "entidades": entidades,
                                                     "historial": Migracion.objects.all()[:50]})


@login_required
@permission_required("migracion.add_migracion", raise_exception=True)
def mapear(request, pk):
    m = get_object_or_404(Migracion, pk=pk)
    ent = ENTIDADES[m.entidad]
    if request.method == "POST":
        m.mapeo = {c["clave"]: request.POST.get(f"c_{c['clave']}", "") for c in ent["campos"]}
        m.save(update_fields=["mapeo"])
        accion = request.POST.get("accion")
        try:
            if accion in ("validar", "importar"):
                guardar = accion == "importar"
                todo = request.POST.get("modo", "todo") == "todo"
                c, a, e = servicios.procesar(m, guardar, todo, request.user)
                if not guardar:
                    (messages.warning if e else messages.success)(
                        request, f"Validación: {m.filas - e} filas correctas y {e} con error. No se guardó nada.")
                elif e and todo:
                    messages.error(request, f"No se importó nada porque hay {e} filas con error. Corríjalas y vuelva "
                                            "a cargar el archivo, o importe solo las correctas.")
                else:
                    messages.success(request, f"Importación terminada: {c} creados, {a} actualizados"
                                              + (f", {e} filas con error quedaron sin importar." if e else "."))
        except ValueError as ex:
            messages.error(request, str(ex))
        return redirect("migracion:mapear", m.pk)
    filas = list(m.filas_origen.all()[:300])
    return render(request, "migracion/mapear.html", {
        "m": m, "ent": ent, "campos": ent["campos"], "muestra": filas[:8],
        "con_error": [f for f in m.filas_origen.filter(estado="ERROR")[:200]],
        "conteo": {e: m.filas_origen.filter(estado=e).count() for e in
                   ("VALIDA", "CREADO", "ACTUALIZADO", "ERROR", "NO_IMPORTADA", "OMITIDA")}})


@login_required
@permission_required("migracion.view_migracion", raise_exception=True)
def errores(request, pk):
    m = get_object_or_404(Migracion, pk=pk)
    r = HttpResponse(content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="errores_{m.entidad}_{m.pk}.csv"'
    r.write("\ufeff")
    w = csv.writer(r, delimiter=";")
    w.writerow(["Fila", "Error"] + m.columnas)
    for f in m.filas_origen.filter(estado="ERROR"):
        w.writerow([f.numero, f.error] + [f.datos.get(c, "") for c in m.columnas])
    return r


@login_required
def plantilla(request, entidad):
    ent = ENTIDADES[entidad]
    r = HttpResponse(content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="plantilla_{entidad}.csv"'
    r.write("\ufeff")
    csv.writer(r, delimiter=";").writerow([c["etiqueta"] for c in ent["campos"]])
    return r
