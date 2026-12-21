import csv
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from . import services
from .models import Liquidacion, PeriodoNomina


@login_required
@permission_required("nomina.view_periodonomina", raise_exception=True)
def periodo(request, pk):
    p = get_object_or_404(PeriodoNomina, pk=pk)
    if request.method == "POST" and request.user.has_perm("nomina.change_periodonomina"):
        accion = request.POST.get("accion")
        try:
            if accion == "liquidar":
                n = services.liquidar_periodo(p, request.user)
                messages.success(request, f"{n} empleados liquidados.")
            elif accion == "contabilizar":
                c = services.contabilizar(p, request.user)
                messages.success(request, f"Nómina contabilizada en {c.numero}.")
            elif accion == "pagar":
                n = services.generar_pagos(p, request.user)
                messages.success(request, f"{n} cuentas por pagar creadas: páguelas en Tesorería → Egresos.")
        except Exception as e:
            messages.error(request, str(e))
        return redirect("nomina:periodo", p.pk)
    liqs = p.liquidaciones.select_related("empleado__tercero")
    tot = {k: sum(getattr(l, k) for l in liqs) for k in ("devengado", "deducido", "neto", "aportes_empleador",
                                                         "provisiones")}
    return render(request, "nomina/periodo.html", {"p": p, "liqs": liqs, "tot": tot,
                                                   "aportes": services.resumen_aportes(p) if liqs else []})


@login_required
@permission_required("nomina.view_liquidacion", raise_exception=True)
def desprendible(request, pk):
    l = get_object_or_404(Liquidacion.objects.select_related("empleado__tercero", "periodo"), pk=pk)
    lineas = l.lineas.select_related("concepto")
    return render(request, "nomina/desprendible.html", {
        "l": l, "devengos": [x for x in lineas if x.concepto.tipo == "DEVENGO"],
        "deducciones": [x for x in lineas if x.concepto.tipo == "DEDUCCION"]})


@login_required
@permission_required("nomina.view_liquidacion", raise_exception=True)
def exportar(request, pk):
    """Archivo para el proveedor tecnológico de nómina electrónica (DIAN) o para auditoría."""
    p = get_object_or_404(PeriodoNomina, pk=pk)
    if request.GET.get("formato") == "json":
        datos = []
        for l in p.liquidaciones.select_related("empleado__tercero"):
            t = l.empleado.tercero
            datos.append({"periodo": str(p), "fecha_pago": str(p.fecha_pago), "tipo_documento": t.tipo_documento,
                          "documento": t.documento, "nombre": t.nombre, "cargo": l.empleado.cargo,
                          "salario": str(l.empleado.salario), "dias": str(l.dias), "ibc": str(l.ibc),
                          "devengado": str(l.devengado), "deducido": str(l.deducido), "neto": str(l.neto),
                          "conceptos": [{"codigo": x.concepto.codigo, "nombre": x.concepto.nombre,
                                         "tipo": x.concepto.tipo, "cantidad": str(x.cantidad), "valor": str(x.valor)}
                                        for x in l.lineas.select_related("concepto")]})
        r = HttpResponse(json.dumps(datos, ensure_ascii=False, indent=1), content_type="application/json")
        r["Content-Disposition"] = f'attachment; filename="nomina_{p.anio}_{p.mes:02d}.json"'
        return r
    r = HttpResponse(content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="nomina_{p.anio}_{p.mes:02d}.csv"'
    r.write("\ufeff")
    w = csv.writer(r, delimiter=";")
    w.writerow(["Documento", "Nombre", "Concepto", "Tipo", "Cantidad", "Base", "Valor"])
    for l in p.liquidaciones.select_related("empleado__tercero"):
        for x in l.lineas.select_related("concepto"):
            w.writerow([l.empleado.tercero.documento, l.empleado.tercero.nombre, x.concepto.nombre, x.concepto.tipo,
                        x.cantidad, x.base, x.valor])
    return r
