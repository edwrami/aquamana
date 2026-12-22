"""Respaldos completos de toda la información, programados por el administrador.

Cada respaldo es un .zip con la base de datos completa (copia exacta de SQLite en el servidor local, o volcado
JSON de toda la nube en modo «solo nube"), los archivos subidos (fotos, documentos) y una huella SHA-256. Se guarda en
la carpeta escogida y, si se activa, se sube a Supabase Storage (en partes de 45 MB para respetar el límite por
archivo). Desde SIAA se descarga cualquiera de ellos."""
import datetime
import hashlib
import io
import os
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.core.management import call_command
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.utils import timezone

from .forms import BaseModelForm
from .models import ConfiguracionRespaldo, RespaldoCompleto

PARTE = 45 * 1024 * 1024


def carpeta(cfg=None):
    cfg = cfg or ConfiguracionRespaldo.get()
    c = Path(cfg.carpeta) if cfg.carpeta else settings.CARPETA_LOCAL / "respaldos_completos"
    c.mkdir(parents=True, exist_ok=True)
    return c


def toca(cfg, ultimo, ahora):
    """¿Corresponde hacer el respaldo programado ahora?"""
    if cfg.frecuencia == "APAGADO":
        return False
    if cfg.frecuencia == "HORAS":
        return not ultimo or (ahora - ultimo) >= datetime.timedelta(hours=max(cfg.cada_horas, 1))
    hora = cfg.hora
    if isinstance(hora, str):  # recién creada con el valor por defecto, o leída como texto
        hora = datetime.time.fromisoformat(hora)
    hoy_hora = ahora.replace(hour=hora.hour, minute=hora.minute, second=0, microsecond=0)
    if ahora < hoy_hora:
        return False
    if cfg.frecuencia == "SEMANAL" and ahora.weekday() != cfg.dia_semana:
        return False
    if cfg.frecuencia == "MENSUAL" and ahora.day != min(cfg.dia_mes, 28):
        return False
    return not ultimo or ultimo < hoy_hora


def hacer(origen="PROGRAMADO", usuario=""):
    cfg = ConfiguracionRespaldo.get()
    ahora = timezone.localtime()
    destino = carpeta(cfg) / f"SIAA_completo_{ahora:%Y-%m-%d_%H%M}.zip"
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        db = settings.DATABASES["default"]
        if db["ENGINE"].endswith("sqlite3"):
            with tempfile.TemporaryDirectory() as tmp:
                copia = Path(tmp) / "siaa.sqlite3"
                o, c = sqlite3.connect(str(db["NAME"])), sqlite3.connect(str(copia))
                with c:
                    o.backup(c)
                o.close()
                c.close()
                z.write(copia, "base_de_datos/siaa.sqlite3")
        texto = io.StringIO()
        call_command("dumpdata", natural_foreign=True, stdout=texto, verbosity=0,
                     exclude=["contenttypes", "auth.permission", "sessions", "admin.logentry", "sincronizacion"])
        z.writestr("base_de_datos/datos.json", texto.getvalue())
        if cfg.incluir_archivos and Path(settings.MEDIA_ROOT).exists():
            for f in Path(settings.MEDIA_ROOT).rglob("*"):
                if f.is_file():
                    z.write(f, "archivos/" + str(f.relative_to(settings.MEDIA_ROOT)))
        z.writestr("LEAME.txt", f"Respaldo completo de SIAA\nFecha: {ahora:%d/%m/%Y %H:%M}\nModo: {settings.SIAA_MODO}\n"
                                "base_de_datos/siaa.sqlite3 = copia exacta del servidor local (si aplica)\n"
                                "base_de_datos/datos.json = toda la información en formato de intercambio\n"
                                "archivos/ = fotos y documentos\n")
    h = hashlib.sha256(destino.read_bytes()).hexdigest()
    r = RespaldoCompleto.objects.create(origen=origen, archivo=str(destino), tamano=destino.stat().st_size, huella=h,
                                        usuario=usuario)
    if cfg.subir_nube:
        try:
            from .storage import SupabaseStorage
            s = SupabaseStorage()
            if not s.configurado:
                raise RuntimeError("Supabase no está configurado")
            datos = destino.read_bytes()
            base = f"respaldos/{ahora:%Y/%m}/{destino.name}"
            partes = max((len(datos) + PARTE - 1) // PARTE, 1)
            for i in range(partes):
                s.subir(f"{base}.parte{i + 1:02d}", datos[i * PARTE:(i + 1) * PARTE], "application/octet-stream",
                        reemplazar=True)
            r.en_nube, r.partes_nube = base, partes
        except Exception as e:  # noqa: BLE001  (sin internet: queda la copia local)
            r.estado, r.mensaje = "SOLO_LOCAL", f"No se pudo subir a la nube: {e}"[:500]
        r.save()
    # conservar solo las últimas N copias locales
    for viejo in RespaldoCompleto.objects.all()[cfg.conservar:]:
        try:
            Path(viejo.archivo).unlink(missing_ok=True)
        except OSError:
            pass
        viejo.archivo = ""
        viejo.save(update_fields=["archivo"])
    return r


def programados():
    """Lo llama la ventana de sincronización cada 30 segundos (funciona con o sin internet)."""
    cfg = ConfiguracionRespaldo.get()
    ultimo = RespaldoCompleto.objects.filter(origen="PROGRAMADO").first()
    ahora = timezone.localtime()
    if toca(cfg, timezone.localtime(ultimo.fecha) if ultimo else None, ahora):
        return hacer("PROGRAMADO")
    return None


class ConfigRespaldoForm(BaseModelForm):
    class Meta:
        model = ConfiguracionRespaldo
        fields = "__all__"


@user_passes_test(lambda u: u.is_superuser)
def panel(request):
    cfg = ConfiguracionRespaldo.get()
    form = ConfigRespaldoForm(request.POST or None, instance=cfg)
    if request.method == "POST":
        if request.POST.get("accion") == "ahora":
            try:
                r = hacer("MANUAL", request.user.get_username())
                messages.success(request, f"Respaldo creado ({r.tamano / 1e6:.1f} MB)"
                                          + (" y copiado a la nube." if r.en_nube else ". " + r.mensaje))
            except Exception as e:  # noqa: BLE001
                messages.error(request, f"No se pudo crear el respaldo: {e}")
            return redirect("respaldos")
        if form.is_valid():
            form.save()
            carpeta()
            messages.success(request, "Programación de respaldos guardada.")
            return redirect("respaldos")
    return render(request, "core/respaldos.html", {"form": form, "respaldos": RespaldoCompleto.objects.all()[:60],
                                                   "carpeta": carpeta(cfg)})


@user_passes_test(lambda u: u.is_superuser)
def descargar(request, pk, desde="local"):
    r = RespaldoCompleto.objects.filter(pk=pk).first()
    if not r:
        raise Http404
    if desde == "local" and r.archivo and os.path.exists(r.archivo):
        return FileResponse(open(r.archivo, "rb"), as_attachment=True, filename=Path(r.archivo).name)
    if r.en_nube:
        from .storage import SupabaseStorage
        s = SupabaseStorage()
        datos = b"".join(s.descargar(f"{r.en_nube}.parte{i + 1:02d}") for i in range(r.partes_nube))
        return FileResponse(io.BytesIO(datos), as_attachment=True, filename=Path(r.en_nube).name)
    raise Http404("El archivo ya no existe")


# ------------------------------------------------------------------------------------------------ restaurar
def _modelos_de_dependencia(dep):
    """Modelos que la dependencia maneja (los que su grupo puede ver)."""
    from django.apps import apps
    perms = dep.grupo.permissions.filter(codename__startswith="view_").select_related("content_type")
    res = set()
    for p in perms:
        try:
            res.add(apps.get_model(p.content_type.app_label, p.content_type.model)._meta.label_lower)
        except LookupError:
            pass
    return res


def recuperar(zip_bytes, modelos=None):
    """Carga los registros del respaldo (datos.json): crea los que falten y devuelve los existentes a como estaban
    en el respaldo. No borra lo creado después del respaldo. modelos=None → todos."""
    import json

    from django.core import serializers
    from django.db import transaction
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        datos = json.loads(z.read("base_de_datos/datos.json").decode("utf-8"))
    if modelos is not None:
        datos = [o for o in datos if o["model"] in modelos]
    n = 0
    with transaction.atomic():
        for obj in serializers.deserialize("json", json.dumps(datos), ignorenonexistent=True):
            obj.save()
            n += 1
    return n


def preparar_restauracion_total(zip_bytes):
    """Deja la base del respaldo lista para reemplazar la actual al reiniciar SIAA."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        if "base_de_datos/siaa.sqlite3" not in z.namelist():
            raise ValueError("Este respaldo no tiene la copia exacta de la base (fue hecho en modo solo nube). "
                             "Use la recuperación de todos los módulos.")
        destino = Path(settings.BD_LOCAL).with_name("restaurar.sqlite3")
        destino.write_bytes(z.read("base_de_datos/siaa.sqlite3"))
    (Path(settings.BD_LOCAL).with_name("reconciliar_nube.marca")).write_text("1")


def _bytes_respaldo(request):
    if request.FILES.get("archivo"):
        return request.FILES["archivo"].read()
    r = RespaldoCompleto.objects.filter(pk=request.POST.get("respaldo")).first()
    if not r:
        raise ValueError("Escoja un respaldo.")
    if r.archivo and os.path.exists(r.archivo):
        return Path(r.archivo).read_bytes()
    from .storage import SupabaseStorage
    s = SupabaseStorage()
    return b"".join(s.descargar(f"{r.en_nube}.parte{i + 1:02d}") for i in range(r.partes_nube))


@user_passes_test(lambda u: u.is_superuser)
def restaurar(request):
    from .models import Dependencia
    if request.method == "POST":
        alcance = request.POST.get("alcance")
        try:
            datos = _bytes_respaldo(request)
            if alcance == "todo":
                if settings.SIAA_MODO == "nube":
                    n = recuperar(datos)
                    messages.success(request, f"{n} registros recuperados en la nube.")
                else:
                    hacer("ANTES_RESTAURAR", request.user.get_username())  # copia de seguridad de lo actual
                    preparar_restauracion_total(datos)
                    from .inicial import reiniciar_proceso
                    messages.success(request, "Restauración preparada. SIAA se reinicia y queda con la información "
                                              "del respaldo (la nube también se iguala). Espere un minuto.")
                    reiniciar_proceso()
                    return redirect("login")
            elif alcance == "modulos":
                n = recuperar(datos)
                messages.success(request, f"{n} registros recuperados de todos los módulos.")
            else:
                dep = Dependencia.objects.get(pk=alcance)
                n = recuperar(datos, _modelos_de_dependencia(dep))
                messages.success(request, f"{n} registros recuperados para la dependencia {dep.nombre}.")
        except Exception as e:  # noqa: BLE001
            messages.error(request, f"No se pudo restaurar: {e}")
        return redirect("respaldo_restaurar")
    return render(request, "core/restaurar.html", {"respaldos": RespaldoCompleto.objects.exclude(archivo="", en_nube="")[:60],
                                                   "dependencias": Dependencia.objects.filter(activa=True)})
