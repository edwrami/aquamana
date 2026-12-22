from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.models import Empresa
from operaciones.models import Material, MovimientoInventario

from . import services
from .forms import (ActivoForm, BajaActivoForm, ItemsFormSet, MovimientoActivoForm, PeriodoForm,
                    documento_form)
from .models import Activo, Bodega, Depreciacion, DocumentoAlmacen, Existencia, ItemDocumento, TomaFisica


def _error(request, e):
    messages.error(request, "; ".join(getattr(e, "messages", None) or [str(e)]))


@login_required
@permission_required("almacen.add_documentoalmacen", raise_exception=True)
def tipos(request):
    return render(request, "almacen/tipos.html", {"tipos": DocumentoAlmacen.TIPOS})


@login_required
@permission_required("almacen.add_documentoalmacen", raise_exception=True)
def nuevo_documento(request, tipo):
    if tipo not in dict(DocumentoAlmacen.TIPOS):
        return redirect("almacen:documentoalmacen_lista")
    Form = documento_form(tipo, Empresa.get().maneja_presupuesto)
    doc = DocumentoAlmacen(tipo=tipo, bodega=Bodega.principal())
    form = Form(request.POST or None, instance=doc)
    formset = ItemsFormSet(request.POST or None, instance=doc)
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            doc = form.save(commit=False)
            doc.tipo, doc.creado_por = tipo, request.user
            doc.save()
            form.save_m2m()
            formset.instance = doc
            items = formset.save(commit=False)
            for it in items:
                it.costo_unitario = it.costo_unitario or Decimal("0")
                it.iva_pct = it.iva_pct or Decimal("0")
                it.save()
        if "aprobar" in request.POST:
            try:
                services.aprobar(doc, request.user)
                messages.success(request, f"Documento {doc.numero} aprobado.")
            except (services.ErrorAlmacen, ValidationError, Exception) as e:
                _error(request, e)
        return redirect("almacen:documento", doc.pk)
    return render(request, "almacen/documento_form.html",
                  {"form": form, "formset": formset, "tipo": dict(DocumentoAlmacen.TIPOS)[tipo], "codigo_tipo": tipo})


@login_required
@permission_required("almacen.view_documentoalmacen", raise_exception=True)
def documento(request, pk):
    doc = get_object_or_404(DocumentoAlmacen.objects.select_related("bodega", "tercero", "orden"), pk=pk)
    if request.method == "POST":
        accion = request.POST.get("accion")
        try:
            if accion == "aprobar" and request.user.has_perm("almacen.change_documentoalmacen"):
                services.aprobar(doc, request.user)
                messages.success(request, "Documento aprobado: kardex y contabilidad actualizados.")
            elif accion == "anular" and request.user.has_perm("almacen.delete_documentoalmacen"):
                services.anular(doc, request.user, request.POST.get("motivo", ""))
                messages.success(request, "Documento anulado.")
            elif accion == "eliminar" and doc.estado == "BORRADOR":
                doc.delete()
                messages.success(request, "Borrador eliminado.")
                return redirect("almacen:documentoalmacen_lista")
            else:
                messages.error(request, "No tiene permiso para esta acción.")
        except Exception as e:
            _error(request, e)
        return redirect("almacen:documento", doc.pk)
    return render(request, "almacen/documento.html", {"d": doc, "items": doc.items.select_related("material")})


@login_required
@permission_required("operaciones.view_movimientoinventario", raise_exception=True)
def kardex(request, pk):
    m = get_object_or_404(Material, pk=pk)
    movs = m.movimientos.select_related("bodega", "documento_almacen").order_by("fecha", "id")
    bodega = request.GET.get("bodega")
    if bodega:
        movs = movs.filter(bodega_id=bodega)
    desde, hasta = request.GET.get("desde"), request.GET.get("hasta")
    if desde:
        movs = movs.filter(fecha__date__gte=desde)
    if hasta:
        movs = movs.filter(fecha__date__lte=hasta)
    return render(request, "almacen/kardex.html", {
        "m": m, "movs": movs, "bodegas": Bodega.objects.all(), "bodega": bodega, "desde": desde or "",
        "hasta": hasta or "", "existencias": m.existencias.select_related("bodega")})


@login_required
@permission_required("almacen.view_existencia", raise_exception=True)
def existencias(request):
    bodega = request.GET.get("bodega")
    qs = Existencia.objects.select_related("material", "bodega").filter(cantidad__gt=0)
    if bodega:
        qs = qs.filter(bodega_id=bodega)
    filas = [(e, (e.cantidad * e.material.costo_unitario).quantize(Decimal("0.01"))) for e in
             qs.order_by("bodega__codigo", "material__nombre")]
    total = sum((v for _, v in filas), Decimal("0"))
    bajos = Material.objects.filter(activo=True, stock__lte=F("stock_minimo")).exclude(tipo_bien="SERVICIO")
    return render(request, "almacen/existencias.html", {"filas": filas, "total": total, "bajos": bajos,
                                                        "bodegas": Bodega.objects.all(), "bodega": bodega})


# ------------------------------------------------------------------------------ toma física
@login_required
@permission_required("almacen.add_tomafisica", raise_exception=True)
def nueva_toma(request):
    if request.method == "POST":
        bodega = get_object_or_404(Bodega, pk=request.POST.get("bodega"))
        toma = services.iniciar_toma(bodega, request.POST.get("responsables", ""))
        messages.success(request, "Toma física iniciada con las existencias actuales. Registre los conteos.")
        return redirect("almacen:toma", toma.pk)
    return render(request, "almacen/toma_nueva.html", {"bodegas": Bodega.objects.filter(activa=True)})


@login_required
@permission_required("almacen.view_tomafisica", raise_exception=True)
def toma(request, pk):
    t = get_object_or_404(TomaFisica, pk=pk)
    items = list(t.items.select_related("material"))
    if request.method == "POST" and t.estado == "ABIERTA" and request.user.has_perm("almacen.change_tomafisica"):
        for it in items:
            v = request.POST.get(f"c_{it.pk}", "").replace(",", ".").strip()
            it.cantidad_contada = Decimal(v) if v else None
            it.save(update_fields=["cantidad_contada"])
        if request.POST.get("accion") == "aplicar":
            try:
                docs = services.aplicar_toma(t, request.user)
                messages.success(request, f"Toma aplicada: {len(docs)} documento(s) de ajuste generados.")
            except Exception as e:
                _error(request, e)
        else:
            messages.success(request, "Conteos guardados.")
        return redirect("almacen:toma", t.pk)
    return render(request, "almacen/toma.html", {"t": t, "items": items})


# ------------------------------------------------------------------------------ activos
@login_required
@permission_required("almacen.view_activo", raise_exception=True)
def activo(request, pk):
    a = get_object_or_404(Activo.objects.select_related("grupo", "responsable", "tercero"), pk=pk)
    accion = request.POST.get("accion")
    form_mov = MovimientoActivoForm(request.POST if accion == "movimiento" else None)
    form_baja = BajaActivoForm(request.POST if accion == "baja" else None, initial={"fecha": timezone.localdate()})
    if request.method == "POST" and request.user.has_perm("almacen.change_activo"):
        try:
            if request.POST.get("accion") == "movimiento" and form_mov.is_valid():
                mov = form_mov.save(commit=False)
                mov.activo, mov.usuario = a, request.user
                mov.save()
                if mov.tipo in ("ASIGNACION", "TRASLADO"):
                    a.responsable, a.dependencia, a.estado = mov.responsable, mov.dependencia or a.dependencia, "SERVICIO"
                elif mov.tipo == "REINTEGRO":
                    a.responsable, a.estado = None, "BODEGA"
                elif mov.tipo == "MANTENIMIENTO":
                    a.estado = "MANTENIMIENTO"
                a.save()
                messages.success(request, "Movimiento registrado.")
                return redirect("almacen:activo", a.pk)
            if request.POST.get("accion") == "baja" and form_baja.is_valid():
                services.dar_baja(a, form_baja.cleaned_data["fecha"], form_baja.cleaned_data["acta"], request.user,
                                  form_baja.cleaned_data["observacion"])
                messages.success(request, "Activo dado de baja y contabilizado.")
                return redirect("almacen:activo", a.pk)
        except Exception as e:
            _error(request, e)
    return render(request, "almacen/activo.html", {
        "a": a, "movs": a.movimientos.select_related("responsable"), "deps": a.depreciaciones.select_related(
            "depreciacion").order_by("-depreciacion__anio", "-depreciacion__mes")[:60],
        "form_mov": form_mov, "form_baja": form_baja})


@login_required
@permission_required("almacen.add_depreciacion", raise_exception=True)
def depreciar(request):
    hoy = timezone.localdate()
    form = PeriodoForm(request.POST or None, initial={"anio": hoy.year, "mes": hoy.month})
    if request.method == "POST" and form.is_valid():
        try:
            d = services.depreciar(form.cleaned_data["anio"], form.cleaned_data["mes"], request.user)
            messages.success(request, f"Depreciación calculada: ${d.total:,.0f}".replace(",", "."))
            return redirect("almacen:depreciacion_lista")
        except Exception as e:
            _error(request, e)
    return render(request, "core/formulario.html", {
        "form": form, "titulo": "Calcular depreciación mensual",
        "ayuda": "Línea recta: (costo − valor residual) / vida útil en meses, desde el mes de inicio de uso. "
                 "Genera el comprobante contable por grupo de activos."})


@login_required
@permission_required("almacen.view_ordencompra", raise_exception=True)
def orden_compra(request, pk):
    from django.forms import inlineformset_factory

    from .forms import ItemForm
    from .models import ItemOrdenCompra, OrdenCompra
    oc = get_object_or_404(OrdenCompra.objects.select_related("proveedor", "bodega"), pk=pk)
    Items = inlineformset_factory(OrdenCompra, ItemOrdenCompra, fields=["material", "cantidad", "costo_unitario",
                                                                         "iva_pct"], extra=5, can_delete=True)
    fs = Items(request.POST or None, instance=oc) if oc.estado == "BORRADOR" else None
    if request.method == "POST" and request.user.has_perm("almacen.change_ordencompra"):
        accion = request.POST.get("accion")
        if accion == "items" and fs is not None and fs.is_valid():
            fs.save()
            messages.success(request, "Elementos guardados.")
        elif accion == "aprobar" and oc.estado == "BORRADOR" and oc.items.exists():
            oc.estado = "APROBADA"
            oc.save(update_fields=["estado"])
        elif accion == "recibir" and oc.estado in ("APROBADA", "PARCIAL"):
            doc = DocumentoAlmacen.objects.create(
                tipo="ENTRADA_COMPRA", bodega=oc.bodega, tercero=oc.proveedor, contrato=oc.numero,
                registro_presupuestal=oc.registro_presupuestal, orden_compra=oc, creado_por=request.user,
                observacion=f"Recepción de la orden de compra {oc.numero}")
            for i in oc.items.all():
                if i.pendiente > 0:
                    ItemDocumento.objects.create(documento=doc, material=i.material, cantidad=i.pendiente,
                                                 costo_unitario=i.costo_unitario, iva_pct=i.iva_pct)
            messages.success(request, "Entrada creada en borrador: escriba la factura del proveedor, ajuste lo "
                                      "recibido y apruebe.")
            return redirect("almacen:documento", doc.pk)
        elif accion == "anular" and oc.estado in ("BORRADOR", "APROBADA"):
            oc.estado = "ANULADA"
            oc.save(update_fields=["estado"])
        return redirect("almacen:orden_compra", oc.pk)
    return render(request, "almacen/orden_compra.html", {"oc": oc, "fs": fs, "items": oc.items.select_related("material")})
