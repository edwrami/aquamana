from decimal import Decimal

from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from .models import Comprobante, CuentaContable, Movimiento


def _rango(request):
    hoy = timezone.localdate()
    desde = request.GET.get("desde") or hoy.replace(month=1, day=1).isoformat()
    hasta = request.GET.get("hasta") or hoy.isoformat()
    return desde, hasta


@login_required
@permission_required("contabilidad.view_comprobante", raise_exception=True)
def comprobante(request, pk):
    c = get_object_or_404(Comprobante, pk=pk)
    return render(request, "contabilidad/comprobante.html",
                  {"c": c, "movs": c.movimientos.select_related("cuenta").order_by("-debito", "cuenta__codigo")})


@login_required
@permission_required("contabilidad.view_comprobante", raise_exception=True)
def balance(request):
    desde, hasta = _rango(request)
    filas = []
    td = tc = Decimal("0")
    datos = (Movimiento.objects.filter(comprobante__fecha__range=(desde, hasta))
             .values("cuenta__codigo", "cuenta__nombre", "cuenta__naturaleza", "cuenta_id")
             .annotate(d=Sum("debito"), c=Sum("credito")).order_by("cuenta__codigo"))
    for f in datos:
        saldo = f["d"] - f["c"] if f["cuenta__naturaleza"] == "D" else f["c"] - f["d"]
        filas.append({**f, "saldo": saldo})
        td += f["d"]
        tc += f["c"]
    return render(request, "contabilidad/balance.html",
                  {"filas": filas, "td": td, "tc": tc, "desde": desde, "hasta": hasta})


@login_required
@permission_required("contabilidad.view_comprobante", raise_exception=True)
def auxiliar(request, pk):
    cta = get_object_or_404(CuentaContable, pk=pk)
    desde, hasta = _rango(request)
    previos = Movimiento.objects.filter(cuenta=cta, comprobante__fecha__lt=desde).aggregate(
        d=Sum("debito"), c=Sum("credito"))
    signo = 1 if cta.naturaleza == "D" else -1
    saldo = signo * ((previos["d"] or 0) - (previos["c"] or 0))
    inicial = saldo
    filas = []
    for m in (Movimiento.objects.filter(cuenta=cta, comprobante__fecha__range=(desde, hasta))
              .select_related("comprobante").order_by("comprobante__fecha", "id")):
        saldo += signo * (m.debito - m.credito)
        filas.append((m, saldo))
    return render(request, "contabilidad/auxiliar.html",
                  {"cta": cta, "filas": filas, "inicial": inicial, "desde": desde, "hasta": hasta})


# ================================================================================ ampliación
import csv
import datetime
import io

from django import forms
from django.contrib import messages
from django.forms import formset_factory
from django.http import HttpResponse
from django.shortcuts import redirect

from core.forms import BaseForm, EstiloBootstrapMixin
from core.models import Empresa

from . import services
from .models import PeriodoContable, Tercero


def _csv(nombre, encabezados, filas):
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{nombre}.csv"'
    resp.write("\ufeff")
    w = csv.writer(resp, delimiter=";")
    w.writerow(encabezados)
    for f in filas:
        w.writerow(f)
    return resp


class LineaNotaForm(EstiloBootstrapMixin, forms.Form):
    cuenta = forms.ModelChoiceField(queryset=CuentaContable.objects.filter(activa=True, acepta_movimiento=True),
                                    required=False)
    tercero = forms.ModelChoiceField(queryset=Tercero.objects.filter(activo=True), required=False)
    detalle = forms.CharField(required=False)
    debito = forms.DecimalField(max_digits=16, decimal_places=2, required=False, min_value=0)
    credito = forms.DecimalField(max_digits=16, decimal_places=2, required=False, min_value=0)


LineasNota = formset_factory(LineaNotaForm, extra=8)


class NotaForm(BaseForm):
    TIPOS = [("DIARIO", "Nota de contabilidad"), ("AJUSTE", "Ajuste / reclasificación"),
             ("APERTURA", "Saldos iniciales")]
    tipo = forms.ChoiceField(choices=TIPOS)
    fecha = forms.DateField()
    descripcion = forms.CharField(label="Descripción", max_length=255)
    referencia = forms.CharField(label="Documento soporte", max_length=60, required=False)


@login_required
@permission_required("contabilidad.add_comprobante", raise_exception=True)
def nota(request):
    form = NotaForm(request.POST or None, initial={"fecha": timezone.localdate()})
    formset = LineasNota(request.POST or None)
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        lineas, tercero_ref = [], None
        for f in formset:
            d = f.cleaned_data
            if d.get("cuenta") and (d.get("debito") or d.get("credito")):
                if d["cuenta"].requiere_tercero and not d.get("tercero"):
                    messages.error(request, f"La cuenta {d['cuenta'].codigo} exige tercero.")
                    break
                lineas.append((d["cuenta"], d.get("debito") or 0, d.get("credito") or 0, d.get("detalle") or ""))
                tercero_ref = tercero_ref or d.get("tercero")
        else:
            try:
                c = services.registrar(form.cleaned_data["tipo"], form.cleaned_data["descripcion"], lineas,
                                       fecha=form.cleaned_data["fecha"], referencia=form.cleaned_data["referencia"],
                                       usuario=request.user, tercero_ref=tercero_ref)
                if c:
                    messages.success(request, f"Comprobante {c.numero} registrado.")
                    return redirect("contabilidad:comprobante", c.pk)
                messages.error(request, "Registre al menos un débito y un crédito.")
            except (services.DescuadreContable, services.PeriodoCerrado) as e:
                messages.error(request, str(e))
    return render(request, "contabilidad/nota.html", {"form": form, "formset": formset})


@login_required
@permission_required("contabilidad.view_periodocontable", raise_exception=True)
def periodos(request):
    hoy = timezone.localdate()
    anio = int(request.GET.get("anio") or hoy.year)
    for mes in range(1, 13):
        PeriodoContable.objects.get_or_create(anio=anio, mes=mes)
    if request.method == "POST" and request.user.has_perm("contabilidad.change_periodocontable"):
        p = PeriodoContable.objects.get(pk=request.POST.get("periodo"))
        if request.POST.get("accion") == "cierre_anual":
            try:
                c = services.cerrar_ejercicio(p.anio, request.user)
                messages.success(request, f"Cierre del ejercicio {p.anio} registrado ({c.numero if c else 'sin saldos'}).")
            except Exception as e:
                messages.error(request, str(e))
        else:
            p.cerrado = not p.cerrado
            p.cerrado_por, p.fecha_cierre = request.user, timezone.now()
            p.save()
            messages.success(request, f"Periodo {p} actualizado.")
        return redirect(f"{request.path}?anio={anio}")
    return render(request, "contabilidad/periodos.html",
                  {"periodos": PeriodoContable.objects.filter(anio=anio).order_by("mes"), "anio": anio})


class CatalogoForm(BaseForm):
    marco = forms.ChoiceField(choices=Empresa.MARCOS, label="Marco contable")
    archivo = forms.FileField(required=False, label="Catálogo oficial en CSV (opcional)",
                              help_text="código;nombre;naturaleza (D/C). Si no se adjunta, se carga el catálogo base.")
    reparametrizar = forms.BooleanField(required=False, label="Volver a apuntar la contabilización automática "
                                                              "a las cuentas de este marco")


@login_required
@permission_required("contabilidad.add_cuentacontable", raise_exception=True)
def catalogo(request):
    from .management.commands.cargar_catalogo import cargar

    form = CatalogoForm(request.POST or None, request.FILES or None,
                        initial={"marco": Empresa.get().marco_contable})
    if request.method == "POST" and form.is_valid():
        ruta = None
        if form.cleaned_data["archivo"]:
            import tempfile
            with tempfile.NamedTemporaryFile("wb", suffix=".csv", delete=False) as tmp:
                tmp.write(form.cleaned_data["archivo"].read())
                ruta = tmp.name
        creadas, total = cargar(form.cleaned_data["marco"], ruta, form.cleaned_data["reparametrizar"])
        messages.success(request, f"Catálogo cargado: {creadas} cuentas nuevas de {total}.")
        return redirect("contabilidad:cuentacontable_lista")
    return render(request, "core/formulario.html", {
        "form": form, "titulo": "Cargar o importar el catálogo de cuentas",
        "ayuda": "El catálogo base es un punto de partida: el contador debe validarlo contra el catálogo vigente "
                 "de la CGN (empresas oficiales) o el plan de cuentas bajo NIIF (privadas y comunitarias)."})


def _fechas(request):
    hoy = timezone.localdate()
    desde = request.GET.get("desde") or hoy.replace(month=1, day=1).isoformat()
    hasta = request.GET.get("hasta") or hoy.isoformat()
    return desde, hasta


@login_required
@permission_required("contabilidad.view_comprobante", raise_exception=True)
def libro_diario(request):
    desde, hasta = _fechas(request)
    movs = (Movimiento.objects.filter(comprobante__fecha__range=(desde, hasta))
            .select_related("comprobante", "cuenta").order_by("comprobante__fecha", "comprobante__numero", "id"))
    if request.GET.get("csv"):
        return _csv("libro_diario", ["Fecha", "Comprobante", "Tipo", "Cuenta", "Nombre", "Tercero", "Detalle",
                                     "Débito", "Crédito"],
                    ([m.comprobante.fecha, m.comprobante.numero, m.comprobante.get_tipo_display(), m.cuenta.codigo,
                      m.cuenta.nombre, m.tercero, m.detalle, m.debito, m.credito] for m in movs.iterator()))
    tot = movs.aggregate(d=Sum("debito"), c=Sum("credito"))
    return render(request, "contabilidad/diario.html", {"movs": movs[:3000], "desde": desde, "hasta": hasta,
                                                        "td": tot["d"] or 0, "tc": tot["c"] or 0,
                                                        "recortado": movs.count() > 3000})


@login_required
@permission_required("contabilidad.view_comprobante", raise_exception=True)
def libro_mayor(request):
    desde, hasta = _fechas(request)
    nivel = int(request.GET.get("nivel") or 4)
    previos = services.saldos(hasta=(datetime.date.fromisoformat(desde) - datetime.timedelta(days=1)))
    periodo = services.saldos(desde=desde, hasta=hasta)
    nombres = dict(CuentaContable.objects.values_list("codigo", "nombre"))
    filas = {}
    for fuente, idx in ((previos, 0), (periodo, 1)):
        for codigo, (d, c) in fuente.items():
            k = codigo[:nivel]
            f = filas.setdefault(k, [Decimal("0")] * 4)
            if idx == 0:
                f[0] += d - c
            else:
                f[1] += d
                f[2] += c
    resultado = []
    for k in sorted(filas):
        ini, d, c, _ = filas[k]
        nat_d = k[:1] in "15679"
        resultado.append({"codigo": k, "nombre": nombres.get(k, k), "inicial": ini if nat_d else -ini, "d": d, "c": c,
                          "final": (ini + d - c) if nat_d else -(ini + d - c)})
    if request.GET.get("csv"):
        return _csv("libro_mayor", ["Cuenta", "Nombre", "Saldo inicial", "Débitos", "Créditos", "Saldo final"],
                    ([f["codigo"], f["nombre"], f["inicial"], f["d"], f["c"], f["final"]] for f in resultado))
    return render(request, "contabilidad/mayor.html", {"filas": resultado, "desde": desde, "hasta": hasta,
                                                       "nivel": nivel})


@login_required
@permission_required("contabilidad.view_comprobante", raise_exception=True)
def estados(request, tipo):
    desde, hasta = _fechas(request)
    nivel = int(request.GET.get("nivel") or 4)
    if tipo == "situacion":
        filas = services.estado_financiero("123", hasta, nivel_codigo=nivel)
        # el resultado del ejercicio en curso (aún sin cierre) se presenta dentro del patrimonio
        utilidad = sum((services.saldo_cuenta(c, hasta=hasta, desde=f"{hasta[:4]}-01-01") for c in "4"), Decimal("0")) - \
            sum((services.saldo_cuenta(c, hasta=hasta, desde=f"{hasta[:4]}-01-01") for c in "567"), Decimal("0"))
        tot = {f["codigo"]: f["valor"] for f in filas if f["nivel"] == 1}
        ctx = {"filas": filas, "utilidad": utilidad, "activo": tot.get("1", 0), "pasivo": tot.get("2", 0),
               "patrimonio": tot.get("3", 0) + utilidad, "titulo": "Estado de situación financiera",
               "pasivo_patrimonio": tot.get("2", 0) + tot.get("3", 0) + utilidad}
    else:
        filas = services.estado_financiero("4567", hasta, desde=desde, nivel_codigo=nivel)
        tot = {f["codigo"]: f["valor"] for f in filas if f["nivel"] == 1}
        ingresos = tot.get("4", 0)
        gastos = tot.get("5", 0) + tot.get("6", 0) + tot.get("7", 0)
        ctx = {"filas": filas, "ingresos": ingresos, "gastos": gastos, "utilidad": ingresos - gastos,
               "titulo": "Estado de resultados"}
    if request.GET.get("csv"):
        return _csv(tipo, ["Código", "Nombre", "Valor"], ([f["codigo"], f["nombre"], f["valor"]] for f in filas))
    ctx.update({"desde": desde, "hasta": hasta, "nivel": nivel, "tipo": tipo})
    return render(request, "contabilidad/estado.html", ctx)


@login_required
@permission_required("contabilidad.view_comprobante", raise_exception=True)
def auxiliar_tercero(request):
    desde, hasta = _fechas(request)
    tercero = Tercero.objects.filter(pk=request.GET.get("tercero")).first() if request.GET.get("tercero") else None
    movs = []
    if tercero:
        movs = (Movimiento.objects.filter(tercero_ref=tercero, comprobante__fecha__range=(desde, hasta))
                .select_related("comprobante", "cuenta").order_by("cuenta__codigo", "comprobante__fecha"))
    return render(request, "contabilidad/auxiliar_tercero.html", {
        "tercero": tercero, "movs": movs, "desde": desde, "hasta": hasta,
        "terceros": Tercero.objects.filter(activo=True).order_by("nombre")})
