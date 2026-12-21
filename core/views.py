from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import redirect, render

from .forms import BaseModelForm
from .models import Empresa


class EmpresaForm(BaseModelForm):
    class Meta:
        model = Empresa
        fields = "__all__"


@login_required
@permission_required("core.change_empresa", raise_exception=True)
def empresa(request):
    obj = Empresa.get()
    form = EmpresaForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Parámetros actualizados.")
        return redirect("core:empresa")
    return render(request, "core/formulario.html", {
        "form": form, "titulo": "Empresa y parámetros del sistema",
        "ayuda": "Estos parámetros controlan la facturación, la crítica de lecturas, la mora, "
                 "la suspensión y los plazos de PQR."})


@login_required
def archivo(request, ruta):
    """Sirve un archivo subido: desde la carpeta local del Escritorio o, si falta, desde Supabase."""
    from django.core.files.storage import default_storage
    from django.http import FileResponse, Http404

    if hasattr(default_storage, "traer_de_remoto"):
        default_storage.traer_de_remoto(ruta)
    if not default_storage.exists(ruta):
        raise Http404("Archivo no encontrado")
    return FileResponse(default_storage.open(ruta, "rb"))
