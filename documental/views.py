from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.forms import BaseModelForm

from .models import Documento, Expediente, Prestamo, Radicado, RetencionDocumental, Transferencia


def _dep_usuario(user):
    perfil = getattr(user, "perfil", None)
    return perfil.dependencia if perfil else None


def filtrar_dependencia(qs, user, campo="dependencia"):
    """Si la dependencia del usuario está marcada como «solo sus registros», limita lo que ve."""
    dep = _dep_usuario(user)
    from core.alcance import es_administrador
    if es_administrador(user) or not dep or not dep.solo_sus_registros:
        return qs
    if qs.model is Radicado:
        return qs.filter(Q(dependencia=dep) | Q(responsable=user))
    return qs.filter(**{campo: dep})


class RadicadoForm(BaseModelForm):
    class Meta:
        model = Radicado
        fields = ["tipo", "medio", "remitente", "identificacion", "direccion", "destinatario", "dependencia",
                  "responsable", "asunto", "tramite", "folios", "anexos", "archivo", "suscriptor", "expediente",
                  "observacion"]


@login_required
@permission_required("documental.add_radicado", raise_exception=True)
def radicar(request):
    form = RadicadoForm(request.POST or None, request.FILES or None,
                        initial={"tipo": request.GET.get("tipo", "E"), "dependencia": _dep_usuario(request.user)})
    if request.method == "POST" and form.is_valid():
        r = form.save(commit=False)
        r.radicado_por = request.user
        if r.responsable:
            r.estado = "ASIGNADO"
        r.save()
        origen = request.GET.get("responde")
        if origen:
            o = Radicado.objects.filter(pk=origen).first()
            if o:
                o.respuesta, o.estado, o.fecha_respuesta = r, "RESPONDIDO", timezone.localdate()
                o.save()
        messages.success(request, f"Radicado {r.numero}.")
        return redirect("documental:radicado", r.pk)
    return render(request, "core/formulario.html", {
        "form": form, "titulo": "Radicar comunicación",
        "ayuda": "El número y la hora se asignan automáticamente (Acuerdo AGN 060 de 2001). El plazo de respuesta "
                 "se calcula en días hábiles según el tipo de trámite, sin contar festivos."})


@login_required
@permission_required("documental.view_radicado", raise_exception=True)
def bandeja(request):
    qs = filtrar_dependencia(Radicado.objects.select_related("dependencia", "responsable", "tramite"), request.user)
    estado = request.GET.get("estado", "pendientes")
    if estado == "pendientes":
        qs = qs.filter(estado__in=["RADICADO", "ASIGNADO", "EN_TRAMITE"])
    elif estado:
        qs = qs.filter(estado=estado)
    if request.GET.get("tipo"):
        qs = qs.filter(tipo=request.GET["tipo"])
    if request.GET.get("q"):
        q = request.GET["q"]
        qs = qs.filter(Q(numero__icontains=q) | Q(asunto__icontains=q) | Q(remitente__icontains=q) |
                       Q(identificacion__icontains=q))
    if request.GET.get("mios"):
        qs = qs.filter(responsable=request.user)
    return render(request, "documental/bandeja.html", {"radicados": qs[:300], "estado": estado, "g": request.GET,
                                                       "estados": Radicado.ESTADOS})


@login_required
@permission_required("documental.view_radicado", raise_exception=True)
def radicado(request, pk):
    r = get_object_or_404(filtrar_dependencia(Radicado.objects.all(), request.user), pk=pk)
    if request.method == "POST" and request.user.has_perm("documental.change_radicado"):
        accion = request.POST.get("accion")
        if accion == "estado" and request.POST.get("estado") in dict(Radicado.ESTADOS):
            r.estado = request.POST["estado"]
            if r.estado == "RESPONDIDO" and not r.fecha_respuesta:
                r.fecha_respuesta = timezone.localdate()
        elif accion == "asignar":
            from django.contrib.auth.models import User
            r.responsable = User.objects.filter(pk=request.POST.get("responsable")).first()
            r.estado = "ASIGNADO" if r.responsable else r.estado
        elif accion == "archivar" and request.POST.get("expediente"):
            exp = get_object_or_404(Expediente, pk=request.POST["expediente"])
            r.expediente = exp
            Documento.objects.create(expediente=exp, tipo_documental="Comunicación oficial", asunto=r.asunto,
                                     fecha=timezone.localtime(r.fecha).date(), folios=r.folios, archivo=r.archivo.name or "",
                                     radicado=r, agregado_por=request.user)
        r.save()
        messages.success(request, "Radicado actualizado.")
        return redirect("documental:radicado", r.pk)
    from django.contrib.auth.models import User
    return render(request, "documental/radicado.html", {
        "r": r, "estados": Radicado.ESTADOS, "usuarios": User.objects.filter(is_active=True).order_by("username"),
        "expedientes": Expediente.objects.filter(estado="ABIERTO", dependencia=r.dependencia)[:200]})


@login_required
@permission_required("documental.view_radicado", raise_exception=True)
def rotulo(request, pk):
    return render(request, "documental/rotulo.html", {"r": get_object_or_404(Radicado, pk=pk)})


class DocumentoForm(BaseModelForm):
    class Meta:
        model = Documento
        fields = ["tipo_documental", "asunto", "fecha", "folios", "archivo"]


@login_required
@permission_required("documental.view_expediente", raise_exception=True)
def expediente(request, pk):
    e = get_object_or_404(filtrar_dependencia(Expediente.objects.select_related("dependencia", "subserie__serie"),
                                              request.user), pk=pk)
    form = DocumentoForm(request.POST or None, request.FILES or None)
    trd = e.trd
    if trd:
        form.fields["tipo_documental"].widget = forms.Select(choices=[(t, t) for t in trd.tipos()] + [("Otro", "Otro")],
                                                            attrs={"class": "form-select"})
    if request.method == "POST":
        accion = request.POST.get("accion")
        if accion == "documento" and request.user.has_perm("documental.add_documento") and form.is_valid():
            if e.estado != "ABIERTO":
                messages.error(request, "El expediente está cerrado.")
            else:
                d = form.save(commit=False)
                d.expediente, d.agregado_por = e, request.user
                d.save()
                messages.success(request, "Documento agregado al expediente.")
        elif accion == "cerrar" and request.user.has_perm("documental.change_expediente"):
            e.estado, e.fecha_cierre = "CERRADO", timezone.localdate()
            e.save()
        elif accion == "prestar" and request.user.has_perm("documental.add_prestamo"):
            from django.contrib.auth.models import User
            Prestamo.objects.create(expediente=e, solicitante=User.objects.get(pk=request.POST["solicitante"]),
                                    devolver_el=request.POST["devolver_el"], observacion=request.POST.get("obs", ""))
        elif accion == "devolver":
            Prestamo.objects.filter(expediente=e, estado="PRESTADO").update(estado="DEVUELTO",
                                                                            devuelto_el=timezone.localdate())
        return redirect("documental:expediente", e.pk)
    from django.contrib.auth.models import User
    return render(request, "documental/expediente.html", {
        "e": e, "docs": e.documentos.all(), "form": form, "trd": trd, "prestamos": e.prestamos.select_related("solicitante"),
        "usuarios": User.objects.filter(is_active=True).order_by("username")})


@login_required
@permission_required("documental.view_retenciondocumental", raise_exception=True)
def trd(request):
    from core.models import Dependencia
    dep = Dependencia.objects.filter(pk=request.GET.get("dependencia")).first()
    filas = RetencionDocumental.objects.select_related("subserie__serie", "dependencia")
    if dep:
        filas = filas.filter(dependencia=dep)
    return render(request, "documental/trd.html", {"filas": filas, "dep": dep,
                                                   "deps": Dependencia.objects.filter(activa=True)})


@login_required
@permission_required("documental.view_transferencia", raise_exception=True)
def transferencia(request, pk):
    t = get_object_or_404(Transferencia, pk=pk)
    if request.method == "POST" and request.user.has_perm("documental.change_transferencia"):
        if request.POST.get("accion") == "agregar":
            t.expedientes.add(*Expediente.objects.filter(pk__in=request.POST.getlist("exp")))
        elif request.POST.get("accion") == "ejecutar" and t.estado == "PREPARACION":
            nuevo = {"PRIMARIA": "CENTRAL", "SECUNDARIA": "HISTORICO", "ELIMINACION": "ELIMINADO"}[t.tipo]
            t.expedientes.update(estado=nuevo)
            t.estado = "ENTREGADA"
            t.save()
            messages.success(request, "Transferencia ejecutada.")
        return redirect("documental:transferencia", t.pk)
    origen = {"PRIMARIA": "CERRADO", "SECUNDARIA": "CENTRAL", "ELIMINACION": "CENTRAL"}[t.tipo]
    candidatos = Expediente.objects.filter(dependencia=t.dependencia, estado=origen).exclude(transferencias=t)
    return render(request, "documental/fuid.html", {"t": t, "exps": t.expedientes.select_related("subserie__serie"),
                                                    "candidatos": candidatos})
