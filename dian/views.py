import json

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render

from core.forms import BaseModelForm

from . import servicios
from .models import ConfiguracionDIAN, DocumentoElectronico


class ConfigForm(BaseModelForm):
    token = forms.CharField(label="Token de acceso que entregó el proveedor", required=False,
                            widget=forms.PasswordInput, help_text="Déjelo vacío para conservar el actual. Se guarda "
                                                                   "en la configuración privada del servidor.")

    class Meta:
        model = ConfiguracionDIAN
        exclude = ["variable_token"]


@login_required
@permission_required("dian.change_configuraciondian", raise_exception=True)
def configuracion(request):
    form = ConfigForm(request.POST or None, instance=ConfiguracionDIAN.get())
    if request.method == "POST" and form.is_valid():
        cfg = form.save()
        if form.cleaned_data.get("token"):
            from core.entorno import poner
            poner({cfg.variable_token: form.cleaned_data["token"].strip()})
        messages.success(request, "Configuración guardada.")
        return redirect("dian:configuracion")
    return render(request, "core/formulario.html", {
        "form": form, "titulo": "Facturación electrónica — conexión con el proveedor tecnológico",
        "ayuda": "Antes de activar: contrate un proveedor tecnológico autorizado por la DIAN (o habilite software "
                 "propio), solicite la numeración en el portal de la DIAN y regístrela en «Numeraciones», y escriba el "
                 "token del proveedor aquí abajo. Empiece en ambiente de habilitación."})


def _regenerar(doc):
    if doc.factura_id and doc.tipo in ("DE_SPD", "FACTURA"):
        contenido = servicios.construir_servicios(doc.factura)
    elif doc.factura_id:
        ref = doc.referencia
        contenido = {"motivo": doc.factura.motivo_anulacion, "documento_referencia": ref.numero if ref else "",
                     "cufe_referencia": ref.cufe if ref else "", **servicios.construir_servicios(doc.factura)}
    elif doc.cuenta_por_pagar_id:
        contenido = servicios.construir_doc_soporte(doc.cuenta_por_pagar)
    elif doc.liquidacion_nomina_id:
        contenido = servicios.construir_nomina(doc.liquidacion_nomina)
    else:
        raise servicios.ErrorDIAN("El documento no tiene origen.")
    if not doc.numero and doc.tipo != "NOMINA":
        doc.numeracion, doc.numero = servicios.numerar(doc.tipo)
    cfg = ConfiguracionDIAN.get()
    doc.contenido = {"tipo": doc.tipo, "numero": doc.numero, "ambiente": cfg.ambiente, **contenido}
    doc.estado, doc.intentos, doc.mensajes = "PENDIENTE", 0, ""
    doc.save()


@login_required
@permission_required("dian.view_documentoelectronico", raise_exception=True)
def documento(request, pk):
    doc = get_object_or_404(DocumentoElectronico, pk=pk)
    if request.method == "POST" and request.user.has_perm("dian.change_documentoelectronico"):
        try:
            if request.POST.get("accion") == "regenerar":
                _regenerar(doc)
                messages.success(request, "Documento regenerado y puesto en cola.")
            else:
                servicios.enviar(doc)
                messages.success(request, f"Envío realizado: {doc.get_estado_display()}.")
        except Exception as e:  # noqa: BLE001
            messages.error(request, f"No se pudo: {e}")
        return redirect("dian:documento", doc.pk)
    return render(request, "dian/documento.html", {
        "d": doc, "json": json.dumps(doc.contenido, ensure_ascii=False, indent=1),
        "resp": json.dumps(doc.respuesta, ensure_ascii=False, indent=1)})
