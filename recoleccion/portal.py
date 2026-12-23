"""Portal del usuario dentro de la app de recolección: sus cuentas de servicios (facturas, consumos, pagos),
horarios de recolección, PQRS, publicaciones y avisos. Solo existe en el servicio «solo recolección».

Cada usuario ve únicamente las cuentas que vinculó (código de cuenta + documento del titular) o que le vinculó el
administrador desde SIAA."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import PQRAppForm, VincularCuentaForm
from .models import Notificacion, Novedad, RutaRecoleccion, SolicitudApp

LOGIN = "/recoleccion/ingresar/"


def _perfil(request):
    p = getattr(request.user, "recoleccion", None)
    if p is None:
        raise Http404
    return p


def _cuenta(request, pk):
    s = _perfil(request).suscriptores.filter(pk=pk).select_related("barrio", "ruta").first()
    if not s:
        raise Http404  # no es una cuenta suya
    return s


def no_leidas(usuario):
    return Notificacion.objects.filter(usuario=usuario, leida=False).count()


def _ctx(request, **k):
    k.setdefault("avisos_sin_leer", no_leidas(request.user))
    return k


@login_required(login_url=LOGIN)
def mi_cuenta(request):
    p = _perfil(request)
    form = VincularCuentaForm(p, request.POST or None)
    if request.method == "POST" and form.is_valid():
        p.suscriptores.add(form.suscriptor)
        messages.success(request, f"Cuenta {form.suscriptor.codigo} vinculada.")
        return redirect("recoleccion:mi_cuenta")
    cuentas = []
    for s in p.suscriptores.select_related("barrio").order_by("codigo"):
        ultima = s.facturas.exclude(estado="ANULADA").select_related("periodo").order_by("-fecha_emision").first()
        cuentas.append({"s": s, "ultima": ultima, "deuda": s.deuda_total, "vencida": s.deuda_vencida})
    return render(request, "recoleccion/portal/mi_cuenta.html", _ctx(request, form=form, cuentas=cuentas, p=p))


@login_required(login_url=LOGIN)
@require_POST
def desvincular(request, pk):
    s = _cuenta(request, pk)
    _perfil(request).suscriptores.remove(s)
    messages.info(request, f"La cuenta {s.codigo} ya no aparece en su app.")
    return redirect("recoleccion:mi_cuenta")


@login_required(login_url=LOGIN)
def cuenta(request, pk):
    from lecturas.models import Lectura
    s = _cuenta(request, pk)
    facturas = list(s.facturas.select_related("periodo").order_by("-fecha_emision")[:24])
    lecturas = list(Lectura.objects.filter(suscriptor=s).select_related("periodo")
                    .order_by("-periodo__anio", "-periodo__mes")[:12])
    lecturas.reverse()
    maximo = max([l.consumo_facturado for l in lecturas] + [1])
    consumo = [(l, int(l.consumo_facturado * 100 / maximo)) for l in lecturas]
    promedio = round(sum(l.consumo_facturado for l in lecturas) / len(lecturas), 1) if lecturas else 0
    pagos = s.pagos.filter(estado="APLICADO").order_by("-fecha")[:24]
    return render(request, "recoleccion/portal/cuenta.html", _ctx(
        request, s=s, facturas=facturas, consumo=consumo, promedio=promedio, pagos=pagos,
        deuda=s.deuda_total, vencida=s.deuda_vencida,
        pagado_anio=s.pagos.filter(estado="APLICADO", fecha__year=timezone.localdate().year)
        .aggregate(t=Sum("valor"))["t"] or 0))


@login_required(login_url=LOGIN)
def factura(request, pk):
    from facturacion.models import Factura
    from lecturas.models import Lectura, Periodo
    f = get_object_or_404(Factura.objects.select_related("suscriptor__barrio", "suscriptor__ruta", "periodo",
                                                          "lectura__medidor"),
                          pk=pk, suscriptor__in=_perfil(request).suscriptores.all())
    historico = list(Lectura.objects.filter(suscriptor=f.suscriptor, periodo__in=f.periodo.anteriores() |
                                            Periodo.objects.filter(pk=f.periodo_id))
                     .order_by("-periodo__anio", "-periodo__mes").select_related("periodo")[:6])
    historico.reverse()
    maximo = max([h.consumo_facturado for h in historico] + [1])
    Notificacion.objects.filter(usuario=request.user, url=request.path, leida=False).update(leida=True)
    return render(request, "recoleccion/portal/factura.html", _ctx(
        request, f=f, detalles=f.detalles.all(), historico=[(h, int(h.consumo_facturado * 100 / maximo))
                                                             for h in historico]))


@login_required(login_url=LOGIN)
def horarios(request):
    p = _perfil(request)
    hoy = timezone.localdate()
    mis_barrios = set(p.suscriptores.values_list("barrio_id", flat=True))
    rutas = RutaRecoleccion.objects.filter(activa=True).select_related("vehiculo").prefetch_related("barrios")
    filas = []
    for r in rutas:
        barrios = list(r.barrios.all())
        mia = (any(b.pk in mis_barrios for b in barrios)
               or (p.barrio and any(b.nombre.strip().lower() == p.barrio.strip().lower() for b in barrios)))
        filas.append({"r": r, "barrios": barrios, "mia": mia, "hoy": r.pasa(hoy)})
    filas.sort(key=lambda x: (not x["mia"], x["r"].nombre))
    return render(request, "recoleccion/portal/horarios.html", _ctx(request, filas=filas, hoy=hoy))


@login_required(login_url=LOGIN)
def pqrs(request):
    p = _perfil(request)
    from pqr.models import PQR
    inicial = {"telefono": p.telefono, "email": request.user.email, "direccion": p.direccion}
    if request.GET.get("factura", "").isdigit():
        from facturacion.models import Factura
        f = Factura.objects.filter(pk=int(request.GET["factura"]), suscriptor__in=p.suscriptores.all()).first()
        if f:
            inicial.update(factura=f.pk, suscriptor=f.suscriptor_id, tipo="RECLAMO")
    form = PQRAppForm(p, request.POST or None, request.FILES or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            q = PQR.objects.create(
                tipo=d["tipo"], causal=d["causal"], medio="WEB", suscriptor=d.get("suscriptor"),
                factura=d.get("factura"), nombre_solicitante=p.nombre, documento_solicitante=p.documento,
                telefono=d.get("telefono", ""), email=d.get("email", ""), direccion=d.get("direccion", ""),
                descripcion=d["descripcion"])
            SolicitudApp.objects.create(pqr=q, usuario=request.user, adjunto=d.get("adjunto") or "")
        messages.success(request, f"Su solicitud quedó radicada con el número {q.radicado}. "
                                  f"La respuesta llega a más tardar el {q.fecha_vencimiento:%d/%m/%Y}.")
        return redirect("recoleccion:pqr_detalle", q.pk)
    mias = _mis_pqr(request).order_by("-fecha_radicacion")[:50]
    return render(request, "recoleccion/portal/pqrs.html", _ctx(request, form=form, mias=mias))


@login_required(login_url=LOGIN)
def pqr_detalle(request, pk):
    q = get_object_or_404(_mis_pqr(request), pk=pk)
    Notificacion.objects.filter(usuario=request.user, url=request.path, leida=False).update(leida=True)
    sol = SolicitudApp.objects.filter(pqr=q).first()
    return render(request, "recoleccion/portal/pqr.html", _ctx(request, q=q, sol=sol))


def _mis_pqr(request):
    from pqr.models import PQR
    p = _perfil(request)
    return (PQR.objects.filter(solicitud_app__usuario=request.user) |
            PQR.objects.filter(suscriptor__in=p.suscriptores.all())).distinct()


@login_required(login_url=LOGIN)
def pqr_adjunto(request, pk):
    """El adjunto solo lo ve quien radicó la PQR o el titular de la cuenta (no queda en una dirección pública)."""
    from django.core.files.storage import default_storage
    from django.http import FileResponse
    q = get_object_or_404(_mis_pqr(request), pk=pk)
    sol = SolicitudApp.objects.filter(pqr=q).exclude(adjunto="").first()
    if not sol:
        raise Http404
    if hasattr(default_storage, "traer_de_remoto"):
        default_storage.traer_de_remoto(sol.adjunto.name)
    return FileResponse(sol.adjunto.open("rb"))


@login_required(login_url=LOGIN)
def publicaciones(request):
    return render(request, "recoleccion/portal/publicaciones.html", _ctx(
        request, novedades=Novedad.objects.filter(activo=True)[:50]))


@login_required(login_url=LOGIN)
def bandeja(request):
    avisos = list(Notificacion.objects.filter(usuario=request.user)[:100])
    respuesta = render(request, "recoleccion/portal/bandeja.html", _ctx(request, avisos=avisos))
    Notificacion.objects.filter(usuario=request.user, leida=False, tipo__in=("NOVEDAD", "AVISO")).update(leida=True)
    return respuesta


def ayuda(request):
    """Preguntas frecuentes de la app (no requiere sesión)."""
    from .views import APK
    return render(request, "recoleccion/portal/ayuda.html", {"app_android": APK.exists()})
