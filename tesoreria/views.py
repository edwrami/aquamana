from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from contabilidad.models import Tercero
from core.models import Empresa

from . import services
from .forms import CertificadoForm, CuentaPorPagarForm, EgresoForm, ReciboCajaForm
from .models import Conciliacion, CuentaPorPagar, Egreso, MovimientoConciliado, ReciboCaja


def _error(request, e):
    messages.error(request, "; ".join(getattr(e, "messages", None) or [str(e)]))


@login_required
@permission_required("tesoreria.add_cuentaporpagar", raise_exception=True)
def nueva_cxp(request):
    ppto = Empresa.get().maneja_presupuesto
    form = CuentaPorPagarForm(request.POST or None, presupuesto=ppto, initial={"fecha": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                cxp = form.save(commit=False)
                services.causar_cxp(cxp, conceptos=list(form.cleaned_data["conceptos_retencion"]),
                                    usuario=request.user, rubro=form.cleaned_data.get("rubro"))
            messages.success(request, f"Cuenta por pagar {cxp.numero} causada. Neto a pagar ${cxp.neto_pagar:,.0f}"
                             .replace(",", "."))
            return redirect("tesoreria:cxp", cxp.pk)
        except Exception as e:
            _error(request, e)
    return render(request, "core/formulario.html", {
        "form": form, "titulo": "Causar cuenta por pagar",
        "ayuda": "Las retenciones se calculan solas según la condición tributaria del tercero, las bases en UVT de "
                 "la vigencia y las tarifas de la tabla de conceptos. Se contabiliza la causación"
                 + (" y se crea la obligación presupuestal contra el RP." if ppto else ".")})


@login_required
@permission_required("tesoreria.view_cuentaporpagar", raise_exception=True)
def cxp(request, pk):
    c = get_object_or_404(CuentaPorPagar.objects.select_related("tercero", "cuenta_debito", "registro_presupuestal"),
                          pk=pk)
    if request.method == "POST" and request.user.has_perm("tesoreria.delete_cuentaporpagar"):
        try:
            if c.documentos_almacen.exists():
                raise services.ErrorTesoreria("Esta cuenta viene de una entrada de almacén: anule el documento de almacén.")
            services.anular_cxp(c, request.user, request.POST.get("motivo", ""))
            messages.success(request, "Cuenta por pagar anulada.")
        except Exception as e:
            _error(request, e)
        return redirect("tesoreria:cxp", c.pk)
    return render(request, "tesoreria/cxp.html", {"c": c, "retenciones": c.retenciones.select_related("concepto"),
                                                  "pagos": c.pagos.select_related("egreso"),
                                                  "obligaciones": c.obligaciones.select_related("rp", "rubro")})


@login_required
@permission_required("tesoreria.add_egreso", raise_exception=True)
def nuevo_egreso(request):
    tercero = None
    if request.GET.get("tercero") or request.POST.get("tercero"):
        tercero = get_object_or_404(Tercero, pk=request.GET.get("tercero") or request.POST.get("tercero"))
    pendientes = (CuentaPorPagar.objects.filter(tercero=tercero, estado__in=["CAUSADA", "PARCIAL"]).order_by("fecha")
                  if tercero else [])
    form = EgresoForm(request.POST or None, initial={"fecha": timezone.localdate(),
                                                     "concepto": f"Pago a {tercero.nombre}" if tercero else ""})
    if request.method == "POST" and tercero and form.is_valid():
        pagos = []
        try:
            for c in pendientes:
                v = request.POST.get(f"pago_{c.pk}", "").strip().replace(",", ".")
                if v and Decimal(v) > 0:
                    pagos.append((c, Decimal(v)))
            d = form.cleaned_data
            e = services.registrar_egreso(tercero, d["cuenta_bancaria"], pagos, d["concepto"], d["medio"],
                                          d["numero_cheque"], d["fecha"], request.user)
            messages.success(request, f"Comprobante de egreso {e.numero} registrado.")
            return redirect("tesoreria:egreso", e.pk)
        except (InvalidOperation, Exception) as ex:
            _error(request, ex)
    return render(request, "tesoreria/egreso_form.html", {
        "form": form, "tercero": tercero, "pendientes": pendientes,
        "terceros": Tercero.objects.filter(cuentas_por_pagar__estado__in=["CAUSADA", "PARCIAL"]).distinct()})


@login_required
@permission_required("tesoreria.view_egreso", raise_exception=True)
def egreso(request, pk):
    e = get_object_or_404(Egreso.objects.select_related("tercero", "cuenta_bancaria"), pk=pk)
    if request.method == "POST" and request.user.has_perm("tesoreria.delete_egreso"):
        try:
            services.anular_egreso(e, request.user, request.POST.get("motivo", ""))
            messages.success(request, "Egreso anulado.")
        except Exception as ex:
            _error(request, ex)
        return redirect("tesoreria:egreso", e.pk)
    detalle = e.detalle.select_related("cuenta_por_pagar")
    retenciones = [r for d in detalle for r in d.cuenta_por_pagar.retenciones.select_related("concepto")]
    return render(request, "tesoreria/egreso.html", {"e": e, "detalle": detalle, "retenciones": retenciones})


@login_required
@permission_required("tesoreria.add_recibocaja", raise_exception=True)
def nuevo_recibo(request):
    ppto = Empresa.get().maneja_presupuesto
    form = ReciboCajaForm(request.POST or None, presupuesto=ppto, initial={"fecha": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        try:
            r = services.registrar_recibo(form.save(commit=False), request.user)
            messages.success(request, f"Recibo de caja {r.numero} registrado.")
            return redirect("tesoreria:recibo", r.pk)
        except Exception as e:
            _error(request, e)
    return render(request, "core/formulario.html", {
        "form": form, "titulo": "Recibo de caja (otros ingresos)",
        "ayuda": "Para ingresos distintos al pago de facturas de usuarios: rendimientos financieros, aportes, "
                 "convenios, giros de subsidios del FSRI, etc. El pago de facturas se registra en Recaudo."})


@login_required
@permission_required("tesoreria.view_recibocaja", raise_exception=True)
def recibo(request, pk):
    r = get_object_or_404(ReciboCaja.objects.select_related("tercero", "cuenta_bancaria", "cuenta_credito"), pk=pk)
    if request.method == "POST" and request.user.has_perm("tesoreria.delete_recibocaja"):
        try:
            services.anular_recibo(r, request.user)
            messages.success(request, "Recibo anulado.")
        except Exception as e:
            _error(request, e)
        return redirect("tesoreria:recibo", r.pk)
    return render(request, "tesoreria/recibo.html", {"r": r})


@login_required
@permission_required("tesoreria.view_conciliacion", raise_exception=True)
def conciliacion(request, pk):
    c = get_object_or_404(Conciliacion.objects.select_related("cuenta_bancaria"), pk=pk)
    puede = request.user.has_perm("tesoreria.change_conciliacion") and c.estado == "ABIERTA"
    if request.method == "POST" and puede:
        accion = request.POST.get("accion")
        try:
            if accion == "importar" and request.FILES.get("archivo"):
                contenido = request.FILES["archivo"].read().decode("utf-8-sig", errors="replace")
                n = services.importar_extracto(c, contenido)
                messages.success(request, f"{n} líneas del extracto importadas.")
            elif accion == "auto":
                n = services.auto_conciliar(c)
                messages.success(request, f"{n} partidas cruzadas automáticamente.")
            elif accion == "marcar":
                ids = request.POST.getlist("mov")
                for mid in ids:
                    MovimientoConciliado.objects.get_or_create(conciliacion=c, movimiento_id=mid)
                messages.success(request, f"{len(ids)} movimientos marcados como conciliados.")
            elif accion == "saldo":
                c.saldo_extracto = Decimal(request.POST.get("saldo_extracto", "0").strip().replace(",", ".") or "0")
                c.save(update_fields=["saldo_extracto"])
            elif accion == "cerrar":
                c.estado, c.elaboro = "CERRADA", request.user
                c.save(update_fields=["estado", "elaboro"])
                messages.success(request, "Conciliación cerrada.")
        except Exception as e:
            _error(request, e)
        return redirect("tesoreria:conciliacion", c.pk)
    return render(request, "tesoreria/conciliacion.html", {"c": c, "r": services.resumen_conciliacion(c),
                                                           "puede": puede})


@login_required
@permission_required("tesoreria.view_cuentaporpagar", raise_exception=True)
def certificado(request):
    form = CertificadoForm(request.GET or None, initial={"anio": timezone.localdate().year - 1})
    datos = None
    if request.GET and form.is_valid():
        t, anio = form.cleaned_data["tercero"], form.cleaned_data["anio"]
        filas = services.certificado_retenciones(t, anio)
        datos = {"t": t, "anio": anio, "filas": filas, "total": sum((f["valor"] for f in filas), Decimal("0")),
                 "fecha": timezone.localdate()}
    return render(request, "tesoreria/certificado.html", {"form": form, "datos": datos})


@login_required
@permission_required("tesoreria.view_cuentaporpagar", raise_exception=True)
def programacion(request):
    pend = (CuentaPorPagar.objects.filter(estado__in=["CAUSADA", "PARCIAL"]).select_related("tercero")
            .order_by("vencimiento", "fecha"))
    hoy = timezone.localdate()
    return render(request, "tesoreria/programacion.html", {
        "pend": pend, "hoy": hoy, "total": sum((c.saldo for c in pend), Decimal("0")),
        "vencido": sum((c.saldo for c in pend if c.vencimiento and c.vencimiento < hoy), Decimal("0"))})
