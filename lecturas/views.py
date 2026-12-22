from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from suscriptores.models import Suscriptor

from .forms import CriticaForm, DigitarForm
from .models import Lectura, Periodo
from .services import consumo_promedio, lectura_anterior


@login_required
@permission_required("lecturas.add_lectura", raise_exception=True)
def digitar(request):
    """Digitación masiva de lecturas por ruta (planilla de campo)."""
    form = DigitarForm(request.GET or None)
    from core.alcance import aplicar
    form.fields["ruta"].queryset = aplicar(form.fields["ruta"].queryset, request.user)
    filas = []
    if form.is_valid():
        periodo, ruta = form.cleaned_data["periodo"], form.cleaned_data["ruta"]
        suscriptores = (Suscriptor.objects.filter(ruta=ruta, estado__in=Suscriptor.ESTADOS_FACTURABLES)
                        .order_by("orden_ruta", "codigo"))
        existentes = {l.suscriptor_id: l for l in Lectura.objects.filter(periodo=periodo, suscriptor__ruta=ruta)}

        if request.method == "POST":
            guardadas = 0
            with transaction.atomic():
                for s in suscriptores:
                    valor = request.POST.get(f"lec_{s.pk}", "").strip()
                    novedad = request.POST.get(f"nov_{s.pk}", "NORMAL")
                    if valor == "" and novedad not in Lectura.NOVEDADES_SIN_LECTURA:
                        continue
                    lec = existentes.get(s.pk) or Lectura(periodo=periodo, suscriptor=s)
                    lec.lectura_actual = int(valor) if valor.isdigit() else None
                    lec.novedad = novedad
                    lec.lector = request.user
                    lec.save()
                    guardadas += 1
            messages.success(request, f"{guardadas} lecturas guardadas.")
            return redirect(request.get_full_path())

        for s in suscriptores:
            lec = existentes.get(s.pk)
            filas.append({
                "s": s, "lectura": lec,
                "anterior": lec.lectura_anterior if lec else lectura_anterior(s, periodo),
                "promedio": lec.promedio if lec else consumo_promedio(s, periodo),
            })
    return render(request, "lecturas/digitar.html",
                  {"form": form, "filas": filas, "novedades": Lectura.NOVEDADES})


@login_required
@permission_required("lecturas.change_lectura", raise_exception=True)
def critica(request):
    pendientes = (Lectura.objects.filter(requiere_critica=True, critica_revisada=False)
                  .select_related("suscriptor", "periodo").order_by("periodo__anio", "periodo__mes"))
    return render(request, "lecturas/critica.html", {"lecturas": pendientes})


@login_required
@permission_required("lecturas.change_lectura", raise_exception=True)
def revisar(request, pk):
    lectura = get_object_or_404(Lectura, pk=pk)
    form = CriticaForm(request.POST or None, instance=lectura)
    if request.method == "POST" and form.is_valid():
        lectura = form.save(commit=False)
        lectura.critica_revisada = True
        lectura.requiere_critica = False
        lectura.save()
        messages.success(request, "Crítica registrada; la lectura queda lista para facturar.")
        return redirect("lecturas:critica")
    return render(request, "lecturas/revisar.html", {"form": form, "l": lectura})


@login_required
@permission_required("lecturas.change_periodo", raise_exception=True)
def nuevo_periodo(request):
    from core.models import Empresa
    ultimo = Periodo.objects.order_by("-anio", "-mes").first()
    if ultimo:
        anio, mes = (ultimo.anio + 1, 1) if ultimo.mes == 12 else (ultimo.anio, ultimo.mes + 1)
    else:
        from django.utils import timezone
        hoy = timezone.localdate()
        anio, mes = hoy.year, hoy.month
    if request.method == "POST":
        p = Periodo.crear(anio, mes, Empresa.get().dias_para_pago)
        messages.success(request, f"Periodo {p} creado.")
    return redirect("lecturas:periodo_lista")
