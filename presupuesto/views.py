import csv
import io
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from . import services
from .forms import (CDPForm, ConsolidarForm, ImportarRubrosForm, LineaModificacionForm, LineasFormSet, RPForm)
from .models import CDP, Modificacion, RegistroPresupuestal, Rubro


def _error(request, e):
    messages.error(request, "; ".join(getattr(e, "messages", None) or [str(e)]))


def _anio(request):
    try:
        return int(request.GET.get("anio") or request.POST.get("anio") or timezone.localdate().year)
    except ValueError:
        return timezone.localdate().year


def _lineas(formset):
    return [(f.cleaned_data["rubro"], f.cleaned_data["valor"]) for f in formset
            if f.cleaned_data.get("rubro") and f.cleaned_data.get("valor")]


@login_required
@permission_required("presupuesto.add_cdp", raise_exception=True)
def nuevo_cdp(request):
    anio = _anio(request)
    rubros = Rubro.objects.filter(anio=anio, tipo="GASTO", acepta_movimiento=True)
    form = CDPForm(request.POST or None, initial={"fecha": timezone.localdate()})
    formset = LineasFormSet(request.POST or None, form_kwargs={"rubros": rubros})
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        try:
            d = form.cleaned_data
            cdp = services.expedir_cdp(anio, d["objeto"], _lineas(formset), request.user, d["fecha"],
                                       d["dependencia"], d["solicitante"])
            messages.success(request, f"CDP {cdp.numero} expedido.")
            return redirect("presupuesto:cdp", cdp.pk)
        except Exception as e:
            _error(request, e)
    return render(request, "presupuesto/lineas_form.html", {
        "form": form, "formset": formset, "titulo": f"Expedir CDP — vigencia {anio}", "anio": anio,
        "ayuda": "Certifica que existe apropiación disponible y libre de afectación para asumir el compromiso. "
                 "Sin CDP no se puede expedir registro presupuestal.", "rubros": rubros})


@login_required
@permission_required("presupuesto.view_cdp", raise_exception=True)
def cdp(request, pk):
    c = get_object_or_404(CDP, pk=pk)
    if request.method == "POST" and request.user.has_perm("presupuesto.change_cdp"):
        try:
            services.liberar_cdp(c)
            messages.success(request, "Saldo del CDP liberado." if c.estado == "VIGENTE" else "CDP anulado.")
        except Exception as e:
            _error(request, e)
        return redirect("presupuesto:cdp", c.pk)
    return render(request, "presupuesto/cdp.html", {"c": c, "lineas": c.lineas.select_related("rubro"),
                                                    "registros": c.registros.select_related("tercero")})


@login_required
@permission_required("presupuesto.add_registropresupuestal", raise_exception=True)
def nuevo_rp(request, cdp_pk):
    c = get_object_or_404(CDP, pk=cdp_pk, estado="VIGENTE")
    rubros = Rubro.objects.filter(pk__in=c.lineas.values("rubro"))
    form = RPForm(request.POST or None, initial={"fecha": timezone.localdate(), "objeto": c.objeto})
    inicial = [{"rubro": l.rubro, "valor": l.saldo} for l in c.lineas.select_related("rubro") if l.saldo > 0]
    formset = LineasFormSet(request.POST or None, initial=inicial, form_kwargs={"rubros": rubros})
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        try:
            d = form.cleaned_data
            rp = services.registrar_rp(c, d["tercero"], d["objeto"], _lineas(formset), d["contrato"], request.user,
                                       d["fecha"])
            messages.success(request, f"Registro presupuestal {rp.numero} expedido.")
            return redirect("presupuesto:rp", rp.pk)
        except Exception as e:
            _error(request, e)
    return render(request, "presupuesto/lineas_form.html", {
        "form": form, "formset": formset, "titulo": f"Registro presupuestal contra el CDP {c.numero}",
        "ayuda": f"Saldo del CDP: ${c.saldo:,.0f}. El registro perfecciona el compromiso y afecta "
                 "definitivamente la apropiación.".replace(",", ".")})


@login_required
@permission_required("presupuesto.view_registropresupuestal", raise_exception=True)
def rp(request, pk):
    r = get_object_or_404(RegistroPresupuestal.objects.select_related("cdp", "tercero"), pk=pk)
    if request.method == "POST" and request.user.has_perm("presupuesto.change_registropresupuestal"):
        try:
            services.liberar_rp(r)
            messages.success(request, "Saldo del registro liberado.")
        except Exception as e:
            _error(request, e)
        return redirect("presupuesto:rp", r.pk)
    return render(request, "presupuesto/rp.html", {
        "r": r, "lineas": r.lineas.select_related("rubro"),
        "obligaciones": r.obligaciones.select_related("rubro", "cuenta_por_pagar")})


@login_required
@permission_required("presupuesto.view_modificacion", raise_exception=True)
def modificacion(request, pk):
    m = get_object_or_404(Modificacion, pk=pk)
    form = LineaModificacionForm(request.POST or None, anio=m.anio)
    if request.method == "POST" and request.user.has_perm("presupuesto.change_modificacion"):
        try:
            if request.POST.get("accion") == "aprobar":
                services.aprobar_modificacion(m)
                messages.success(request, f"Modificación {m.numero} aprobada.")
            elif request.POST.get("accion") == "quitar" and m.estado == "BORRADOR":
                m.lineas.filter(pk=request.POST.get("linea")).delete()
            elif m.estado == "BORRADOR" and form.is_valid():
                linea = form.save(commit=False)
                linea.modificacion = m
                linea.save()
        except Exception as e:
            _error(request, e)
        return redirect("presupuesto:modificacion", m.pk)
    return render(request, "presupuesto/modificacion.html", {"m": m, "lineas": m.lineas.select_related("rubro"),
                                                             "form": form})


@login_required
@permission_required("presupuesto.view_rubro", raise_exception=True)
def ejecucion(request, tipo):
    anio = _anio(request)
    filas = services.ejecucion_gastos(anio) if tipo == "gastos" else services.ejecucion_ingresos(anio)
    return render(request, f"presupuesto/ejecucion_{tipo}.html", {"filas": filas, "anio": anio})


@login_required
@permission_required("presupuesto.add_rubro", raise_exception=True)
def importar_rubros(request):
    form = ImportarRubrosForm(request.POST or None, request.FILES or None,
                              initial={"anio": timezone.localdate().year})
    if request.method == "POST" and form.is_valid():
        anio = form.cleaned_data["anio"]
        contenido = form.cleaned_data["archivo"].read().decode("utf-8-sig", errors="replace")
        delim = ";" if contenido[:2048].count(";") >= contenido[:2048].count(",") else ","
        n = 0
        for row in csv.reader(io.StringIO(contenido), delimiter=delim):
            if len(row) < 3 or not row[0].strip()[:1].isdigit():
                continue
            try:
                aprop = Decimal((row[3] if len(row) > 3 else "0").strip().replace(".", "").replace(",", ".") or "0")
            except InvalidOperation:
                aprop = Decimal("0")
            tipo = "INGRESO" if row[2].strip().upper().startswith("I") else "GASTO"
            detalle = (row[4].strip().upper() != "N") if len(row) > 4 and row[4].strip() else True
            Rubro.objects.update_or_create(anio=anio, codigo=row[0].strip(), defaults={
                "nombre": row[1].strip(), "tipo": tipo, "apropiacion_inicial": aprop, "acepta_movimiento": detalle,
                "fuente": row[5].strip() if len(row) > 5 and row[5].strip() else "Recursos propios"})
            n += 1
        messages.success(request, f"{n} rubros importados para {anio}.")
        return redirect("presupuesto:rubro_lista")
    return render(request, "core/formulario.html", {
        "form": form, "titulo": "Importar presupuesto aprobado",
        "ayuda": "Cargue el presupuesto aprobado por la Junta Directiva / Concejo (acuerdo o resolución de "
                 "aprobación) en un CSV. Los rubros agregadores llevan 'N' en la columna detalle."})


@login_required
@permission_required("presupuesto.add_ejecucioningreso", raise_exception=True)
def consolidar(request):
    hoy = timezone.localdate()
    form = ConsolidarForm(request.POST or None, initial={"anio": hoy.year, "mes": hoy.month})
    if request.method == "POST" and form.is_valid():
        n = services.consolidar_ingresos(form.cleaned_data["anio"], form.cleaned_data["mes"])
        messages.success(request, f"Ejecución de ingresos actualizada ({n} registros).")
        return redirect(f"/presupuesto/ejecucion/ingresos/?anio={form.cleaned_data['anio']}")
    return render(request, "core/formulario.html", {
        "form": form, "titulo": "Traer reconocimiento y recaudo desde la contabilidad",
        "ayuda": "Para cada rubro de ingreso, toma los créditos de las cuentas de ingreso (clase 4) como "
                 "reconocimiento y los recaudos de las cuentas por cobrar (clase 1) configuradas en el rubro. "
                 "Se puede repetir: reemplaza lo calculado antes para ese mes."})


@login_required
@permission_required("presupuesto.view_pac", raise_exception=True)
def pac(request):
    from django.db.models import Sum
    from django.db.models.functions import ExtractMonth

    from .models import PAC, PagoPresupuestal
    anio = _anio(request)
    rubros = list(Rubro.objects.filter(anio=anio, tipo="GASTO", acepta_movimiento=True).order_by("codigo"))
    if request.method == "POST" and request.user.has_perm("presupuesto.change_pac"):
        for r in rubros:
            for m in range(1, 13):
                v = request.POST.get(f"p_{r.pk}_{m}", "").strip().replace(".", "").replace(",", ".")
                if v != "":
                    PAC.objects.update_or_create(rubro=r, mes=m, defaults={"valor": Decimal(v or "0")})
        messages.success(request, "PAC guardado.")
        return redirect(f"{request.path}?anio={anio}")
    prog = {(p.rubro_id, p.mes): p.valor for p in PAC.objects.filter(rubro__in=rubros)}
    pagos = {(x["obligacion__rubro"], x["m"]): x["t"] for x in
             PagoPresupuestal.objects.filter(obligacion__rubro__in=rubros, anulado=False, fecha__year=anio)
             .annotate(m=ExtractMonth("fecha")).values("obligacion__rubro", "m").annotate(t=Sum("valor"))}
    filas = []
    for r in rubros:
        meses = [(m, prog.get((r.pk, m), Decimal("0")), pagos.get((r.pk, m), Decimal("0"))) for m in range(1, 13)]
        total = sum(p for _, p, _ in meses)
        filas.append({"rubro": r, "meses": meses, "total": total, "pagado": sum(x for _, _, x in meses),
                      "cuadra": total == r.definitiva})
    return render(request, "presupuesto/pac.html", {"filas": filas, "anio": anio, "meses": range(1, 13)})
