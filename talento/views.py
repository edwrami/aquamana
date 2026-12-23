import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.alcance import aplicar
from nomina.models import Empleado

from . import services
from .forms import CertificadoForm, EnviarNominaForm
from .models import Ausencia, Cargo


def _empleados(request, activos=True):
    qs = aplicar(Empleado.objects.all(), request.user)
    return qs.filter(activo=True) if activos else qs


@login_required
@permission_required("nomina.view_empleado", raise_exception=True)
def tablero(request):
    emps = _empleados(request)
    return render(request, "talento/tablero.html", {
        "ind": services.indicadores(empleados=emps), "al": services.alertas(empleados=emps),
        "hoy": timezone.localdate()})


@login_required
@permission_required("nomina.view_empleado", raise_exception=True)
def ficha(request, pk):
    emp = get_object_or_404(_empleados(request, activos=False).select_related(
        "tercero", "dependencia", "cargo_planta", "centro_costo"), pk=pk)
    hv = getattr(emp, "hoja_vida", None)
    return render(request, "talento/ficha.html", {
        "e": emp, "hv": hv, "vac": services.libro_vacaciones(emp),
        "contratos": emp.contratos.select_related("cargo"), "ausencias": emp.ausencias.all()[:30],
        "familiares": emp.familiares.all(), "estudios": emp.estudios.all(), "experiencias": emp.experiencias.all(),
        "documentos": emp.documentos.all(), "examenes": emp.examenes.all(), "eventos": emp.eventos_sst.all(),
        "dotaciones": emp.dotaciones.all()[:20], "participaciones": emp.participaciones.select_related("actividad"),
        "evaluaciones": emp.evaluaciones.all(), "procesos": emp.procesos.all(),
        "liquidaciones": emp.liquidaciones.select_related("periodo")[:12], "hoy": timezone.localdate(),
        "nxt": f"?empleado={emp.pk}&next={request.path}"})


@login_required
@permission_required("nomina.view_empleado", raise_exception=True)
def certificado(request, pk):
    emp = get_object_or_404(_empleados(request, activos=False).select_related("tercero", "cargo_planta"), pk=pk)
    form = CertificadoForm(request.GET or None)
    datos = form.cleaned_data if form.is_valid() else None
    return render(request, "talento/certificado.html", {"e": emp, "form": form, "datos": datos,
                                                       "contratos": emp.contratos.order_by("fecha_inicio"),
                                                       "hoy": timezone.localdate()})


@login_required
@permission_required("nomina.view_empleado", raise_exception=True)
def vacaciones(request):
    filas = [services.libro_vacaciones(e) for e in _empleados(request).select_related("tercero")]
    return render(request, "talento/vacaciones.html", {"filas": filas, "hoy": timezone.localdate()})


@login_required
@permission_required("talento.view_cargo", raise_exception=True)
def planta(request):
    cargos = Cargo.objects.filter(activo=True).select_related("dependencia").prefetch_related("empleados__tercero")
    sin_cargo = _empleados(request).filter(cargo_planta__isnull=True).select_related("tercero")
    return render(request, "talento/planta.html", {"cargos": cargos, "sin_cargo": sin_cargo})


@login_required
@permission_required("talento.view_cargo", raise_exception=True)
def manual_funciones(request, pk):
    c = get_object_or_404(Cargo.objects.select_related("dependencia", "jefe_inmediato"), pk=pk)
    return render(request, "talento/manual_funciones.html", {"c": c})


@login_required
@permission_required("talento.view_ausencia", raise_exception=True)
def ausencia(request, pk):
    a = get_object_or_404(aplicar(Ausencia.objects.all(), request.user).select_related("empleado__tercero"), pk=pk)
    form = EnviarNominaForm(request.POST if request.POST.get("accion") == "nomina" else None)
    if request.method == "POST":
        if not request.user.has_perm("talento.change_ausencia"):
            messages.error(request, "No tiene permiso para aprobar ni registrar en nómina.")
            return redirect("talento:ausencia", a.pk)
        accion = request.POST.get("accion")
        try:
            if accion in ("aprobar", "rechazar"):
                services.aprobar(a, request.user, accion == "aprobar")
                messages.success(request, "Solicitud aprobada." if accion == "aprobar" else "Solicitud rechazada.")
            elif accion == "nomina":
                if not request.user.has_perm("nomina.add_novedad"):
                    raise services.ErrorTalento("No tiene permiso para crear novedades de nómina.")
                if form.is_valid():
                    p = form.cleaned_data["periodo"]
                    nov = services.enviar_a_nomina(a, p)
                    messages.success(request, f"Novedad creada en {p}: {nov.cantidad} días, valor {nov.valor:,.0f}."
                                     + (" Vuelva a liquidar el periodo." if p.estado == "LIQUIDADO" else ""))
                else:
                    raise services.ErrorTalento("Escoja el periodo de nómina.")
            elif accion == "recobrado":
                a.recobrado = True
                a.save(update_fields=["recobrado"])
                messages.success(request, "Marcada como recobrada a la entidad.")
        except services.ErrorTalento as e:
            messages.error(request, str(e))
        return redirect("talento:ausencia", a.pk)
    return render(request, "talento/ausencia.html", {
        "a": a, "form": EnviarNominaForm(), "novedades": a.novedades.select_related("periodo", "concepto"),
        "afecta_nomina": a.tipo in services.AFECTA_NOMINA, "vac": services.libro_vacaciones(a.empleado)
        if a.tipo == "VACACIONES" else None})


@login_required
@permission_required("nomina.view_empleado", raise_exception=True)
def exportar(request):
    """Base de datos del personal en CSV (Excel)."""
    r = HttpResponse(content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="personal_{timezone.localdate():%Y%m%d}.csv"'
    r.write("﻿")
    w = csv.writer(r, delimiter=";")
    w.writerow(["Tipo doc.", "Documento", "Nombre", "Cargo", "Cargo en planta", "Dependencia", "Área", "Contrato",
                "Salario", "Ingreso", "Retiro", "Activo", "EPS", "Pensión", "Cesantías", "Caja", "Riesgo ARL",
                "Nacimiento", "Sexo", "Grupo sanguíneo", "Nivel educativo", "Celular", "Correo", "Dirección",
                "Vacaciones pendientes"])
    for e in _empleados(request, activos=request.GET.get("todos") != "1").select_related(
            "tercero", "cargo_planta", "dependencia", "hoja_vida"):
        hv = getattr(e, "hoja_vida", None)
        t = e.tercero
        w.writerow([t.tipo_documento, t.documento, t.nombre, e.cargo, e.cargo_planta or "", e.dependencia or "",
                    e.get_area_display(), e.get_tipo_contrato_display(), e.salario, e.fecha_ingreso,
                    e.fecha_retiro or "", "Sí" if e.activo else "No", e.eps, e.afp, e.fondo_cesantias, e.caja,
                    e.riesgo_arl, hv and hv.fecha_nacimiento or "", hv and hv.get_sexo_display() or "",
                    hv and hv.grupo_sanguineo or "", hv and hv.get_nivel_educativo_display() or "",
                    hv and hv.celular or t.telefono, hv and hv.correo_personal or t.email, t.direccion,
                    str(services.libro_vacaciones(e)["pendientes"]).replace(".", ",")])
    return r
