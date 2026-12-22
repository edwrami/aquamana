"""Respaldo personal: cada usuario descarga en SU computador un ZIP con la información que puede ver (según sus
módulos y su alcance). Opcionalmente el computador lo descarga solo todos los días."""
import base64
import csv
import datetime
import io
import secrets
import zipfile

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from .alcance import aplicar
from .models import PerfilUsuario

OCULTOS = {"password", "token", "token_respaldo"}


def _zip(usuario):
    from asistente.herramientas import tablas_permitidas
    buf = io.BytesIO()
    hoy = datetime.datetime.now()
    resumen = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for clave, m in sorted(tablas_permitidas(usuario).items()):
            qs = aplicar(m._default_manager.all(), usuario)
            if clave in ("documental.radicado", "documental.expediente"):
                from documental.views import filtrar_dependencia
                qs = filtrar_dependencia(qs, usuario)
            campos = [f for f in m._meta.concrete_fields if not any(o in f.name for o in OCULTOS)]
            texto = io.StringIO()
            w = csv.writer(texto, delimiter=";")
            w.writerow([str(f.verbose_name) for f in campos])
            n = 0
            for fila in qs.values_list(*[f.attname for f in campos]).iterator(chunk_size=2000):
                w.writerow(["" if v is None else v for v in fila])
                n += 1
            if n:
                z.writestr(f"{clave.replace('.', '_')}.csv", "\ufeff" + texto.getvalue())
                resumen.append(f"{m._meta.verbose_name_plural}: {n} registros")
        z.writestr("LEAME.txt", f"Respaldo personal de SIAA\nUsuario: {usuario.get_username()}\n"
                                f"Fecha: {hoy:%d/%m/%Y %H:%M}\nContiene solo la información que este usuario puede ver.\n"
                                "Los archivos .csv se abren con Excel.\n\n" + "\n".join(resumen))
    return buf.getvalue(), hoy


def _respuesta(usuario):
    datos, hoy = _zip(usuario)
    r = HttpResponse(datos, content_type="application/zip")
    r["Content-Disposition"] = f'attachment; filename="SIAA_respaldo_{usuario.get_username()}_{hoy:%Y-%m-%d_%H%M}.zip"'
    return r


@login_required
def mi_respaldo(request):
    perfil, _ = PerfilUsuario.objects.get_or_create(usuario=request.user)
    if request.GET.get("descargar"):
        return _respuesta(request.user)
    if request.GET.get("automatico"):
        if not perfil.token_respaldo:
            perfil.token_respaldo = secrets.token_urlsafe(32)
            perfil.save(update_fields=["token_respaldo"])
        url = request.build_absolute_uri(f"/respaldo/automatico/?token={perfil.token_respaldo}")
        bat = _bat(url, request.user.get_username())
        r = HttpResponse(bat.encode("utf-8"), content_type="application/octet-stream")
        r["Content-Disposition"] = 'attachment; filename="Activar_respaldo_SIAA.bat"'
        return r
    if request.GET.get("desactivar"):
        perfil.token_respaldo = ""
        perfil.save(update_fields=["token_respaldo"])
    return render(request, "core/mi_respaldo.html", {"activo": bool(perfil.token_respaldo)})


@require_GET
def automatico(request):
    """Descarga programada desde el computador del usuario (con su código personal, sin contraseña)."""
    token = request.GET.get("token", "")
    perfil = PerfilUsuario.objects.filter(token_respaldo=token).select_related("usuario").first() if token else None
    if not perfil or not perfil.usuario.is_active:
        raise Http404
    return _respuesta(perfil.usuario)


def _bat(url, usuario):
    destino = "%USERPROFILE%\\Desktop\\SIAA_Mis_Respaldos"
    ps = (f"$d=[Environment]::GetFolderPath('Desktop')+'\\SIAA_Mis_Respaldos'; New-Item -ItemType Directory -Force $d|Out-Null; "
          f"$f=$d+'\\SIAA_{usuario}_'+(Get-Date -Format 'yyyy-MM-dd_HHmm')+'.zip'; "
          f"try {{ Invoke-WebRequest -UseBasicParsing -Uri '{url}' -OutFile $f }} catch {{}}; "
          "Get-ChildItem $d -Filter *.zip | Sort-Object LastWriteTime -Descending | Select-Object -Skip 15 | Remove-Item")
    script = destino + "\\descargar.ps1"
    return f"""@echo off
chcp 65001 >nul
title Activar respaldo automático de SIAA
echo Este computador descargará cada día, a las 12:30 y a las 17:30, una copia de la
echo información de SIAA del usuario {usuario} en la carpeta SIAA_Mis_Respaldos del Escritorio.
mkdir "{destino}" 2>nul
powershell -NoProfile -Command "[IO.File]::WriteAllText('{script}', [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{base64.b64encode(ps.encode('utf-8')).decode()}')))"
schtasks /create /f /tn "SIAA respaldo {usuario} mediodia" /sc daily /st 12:30 /tr "powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File \\"{script}\\"" >nul
schtasks /create /f /tn "SIAA respaldo {usuario} tarde" /sc daily /st 17:30 /tr "powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File \\"{script}\\"" >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "{script}"
echo.
echo Listo. La primera copia ya quedó en la carpeta SIAA_Mis_Respaldos del Escritorio.
pause
""".replace("\n", "\r\n")
