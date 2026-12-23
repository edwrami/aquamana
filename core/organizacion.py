"""Pantallas del administrador: dependencias con su matriz de permisos y usuarios."""
from collections import OrderedDict

from django import forms
from django.apps import apps
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.models import Permission, User
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from .forms import BaseModelForm
from .models import Auditoria, Dependencia, PerfilUsuario

MODULOS = OrderedDict([
    ("suscriptores", "Suscriptores y medidores"), ("tarifas", "Tarifas"), ("lecturas", "Lecturas"),
    ("facturacion", "Facturación"), ("recaudo", "Recaudo"), ("cartera", "Cartera"), ("pqr", "PQR"),
    ("aseo", "Aseo"), ("operaciones", "Operaciones y órdenes"), ("almacen", "Almacén y activos"),
    ("tesoreria", "Tesorería"), ("presupuesto", "Presupuesto"), ("contabilidad", "Contabilidad"),
    ("documental", "Gestión documental"), ("nomina", "Nómina"), ("talento", "Talento humano"), ("recoleccion", "Recolección y ciudadanos"), ("coactivo", "Cobro coactivo"),
    ("tributos", "Predial e industria y comercio"), ("planeacion", "Planeación"), ("asistente", "Asistente IA"), ("dian", "Facturación electrónica DIAN"),
    ("contratacion", "Contratación"), ("migracion", "Migración de datos"), ("sincronizacion", "Sincronización"),
    ("core", "Configuración"), ("auth", "Usuarios"),
])
ACCIONES = [("view", "Ver"), ("add", "Crear"), ("change", "Modificar / aprobar"), ("delete", "Anular / borrar")]


def matriz():
    """[(app, nombre, [(modelo_nombre, {accion: Permission})])] solo de las apps instaladas."""
    instaladas = {a.label for a in apps.get_app_configs()}
    perms = Permission.objects.select_related("content_type").filter(content_type__app_label__in=MODULOS)
    por_modelo = {}
    for p in perms:
        accion = p.codename.split("_", 1)[0]
        if accion not in dict(ACCIONES):
            continue
        clave = (p.content_type.app_label, p.content_type.model)
        por_modelo.setdefault(clave, {})[accion] = p
    resultado = []
    for app, nombre in MODULOS.items():
        if app not in instaladas:
            continue
        filas = []
        for (a, modelo), acciones in sorted(por_modelo.items()):
            if a != app:
                continue
            m = apps.get_model(a, modelo)
            filas.append((str(m._meta.verbose_name_plural).capitalize(), acciones))
        if filas:
            resultado.append((app, nombre, filas))
    return resultado


class DependenciaForm(BaseModelForm):
    class Meta:
        model = Dependencia
        fields = ["codigo", "nombre", "padre", "jefe", "descripcion", "solo_sus_registros", "activa"]


@login_required
@permission_required("core.change_dependencia", raise_exception=True)
def dependencia(request, pk=None):
    dep = get_object_or_404(Dependencia, pk=pk) if pk else None
    form = DependenciaForm(request.POST or None, instance=dep)
    actuales = set(dep.grupo.permissions.values_list("pk", flat=True)) if dep else set()
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            dep = form.save()
            ids = [int(i) for i in request.POST.getlist("perm") if i.isdigit()]
            dep.grupo.permissions.set(Permission.objects.filter(pk__in=ids))
        messages.success(request, f"Dependencia {dep.nombre} guardada con {len(ids)} permisos.")
        return redirect("core:dependencias")
    return render(request, "core/dependencia.html", {"form": form, "dep": dep, "matriz": matriz(),
                                                     "actuales": actuales, "acciones": ACCIONES})


@login_required
@permission_required("core.view_dependencia", raise_exception=True)
def dependencias(request):
    deps = Dependencia.objects.select_related("padre", "jefe", "grupo").prefetch_related("funcionarios__usuario")
    return render(request, "core/dependencias.html", {"deps": deps})


class UsuarioForm(forms.ModelForm):
    password = forms.CharField(label="Contraseña", required=False, widget=forms.PasswordInput,
                               help_text="Déjela vacía para no cambiarla.")
    dependencia = forms.ModelChoiceField(queryset=Dependencia.objects.filter(activa=True), required=False)
    cargo = forms.CharField(required=False)
    documento = forms.CharField(label="Documento de identidad", required=False)
    rutas = forms.ModelMultipleChoiceField(queryset=None, required=False, widget=forms.CheckboxSelectMultiple,
                                           label="Rutas (vacío = todas)")
    puntos = forms.ModelMultipleChoiceField(queryset=None, required=False, widget=forms.CheckboxSelectMultiple,
                                            label="Puntos de recaudo (vacío = todos)")
    bodegas = forms.ModelMultipleChoiceField(queryset=None, required=False, widget=forms.CheckboxSelectMultiple,
                                             label="Bodegas (vacío = todas)")
    dependencias_visibles = forms.ModelMultipleChoiceField(queryset=Dependencia.objects.filter(activa=True),
                                                           required=False, widget=forms.CheckboxSelectMultiple,
                                                           label="Dependencias cuya información ve (vacío = todas)")
    acceso_app = forms.BooleanField(required=False, label="Dar acceso a la app Android de lecturas",
                                    help_text="Usa el correo y la contraseña escritos aquí (contraseña obligatoria).")
    otras = forms.ModelMultipleChoiceField(queryset=Dependencia.objects.filter(activa=True), required=False,
                                           label="Permisos adicionales de otras dependencias",
                                           widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "is_active", "is_staff"]
        labels = {"is_staff": "Administrador del sistema", "is_active": "Activo"}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        from almacen.models import Bodega
        from recaudo.models import PuntoRecaudo
        from suscriptores.models import Ruta
        self.fields["rutas"].queryset = Ruta.objects.all()
        self.fields["puntos"].queryset = PuntoRecaudo.objects.filter(activo=True)
        self.fields["bodegas"].queryset = Bodega.objects.filter(activa=True)
        for n, f in self.fields.items():
            if isinstance(f.widget, forms.CheckboxInput):
                f.widget.attrs["class"] = "form-check-input"
            elif not isinstance(f.widget, forms.CheckboxSelectMultiple):
                f.widget.attrs["class"] = "form-select" if isinstance(f.widget, forms.Select) else "form-control"
        if self.instance.pk:
            perfil = getattr(self.instance, "perfil", None)
            if perfil:
                self.initial.update({"dependencia": perfil.dependencia, "cargo": perfil.cargo,
                                     "documento": perfil.documento, "rutas": perfil.rutas.all(),
                                     "puntos": perfil.puntos.all(), "bodegas": perfil.bodegas.all(),
                                     "dependencias_visibles": perfil.dependencias.all()})
            self.initial["otras"] = Dependencia.objects.filter(grupo__in=self.instance.groups.all())
        else:
            self.fields["password"].required = True


@login_required
@permission_required("auth.change_user", raise_exception=True)
def usuario(request, pk=None):
    u = get_object_or_404(User, pk=pk) if pk else None
    form = UsuarioForm(request.POST or None, instance=u)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            u = form.save(commit=False)
            if form.cleaned_data["password"]:
                u.set_password(form.cleaned_data["password"])
            if u.is_staff and not request.user.is_superuser:
                u.is_staff = False
            u.save()
            dep = form.cleaned_data["dependencia"]
            perfil, _ = PerfilUsuario.objects.update_or_create(usuario=u, defaults={
                "dependencia": dep, "cargo": form.cleaned_data["cargo"], "documento": form.cleaned_data["documento"]})
            perfil.rutas.set(form.cleaned_data["rutas"])
            perfil.puntos.set(form.cleaned_data["puntos"])
            perfil.bodegas.set(form.cleaned_data["bodegas"])
            perfil.dependencias.set(form.cleaned_data["dependencias_visibles"])
            ids = [int(i) for i in request.POST.getlist("perm") if i.isdigit()]
            u.user_permissions.set(Permission.objects.filter(pk__in=ids))
            grupos = {d.grupo for d in form.cleaned_data["otras"]}
            if dep:
                grupos.add(dep.grupo)
            u.groups.set(grupos)
        messages.success(request, f"Usuario {u.username} guardado.")
        if form.cleaned_data.get("acceso_app"):
            if not u.email or not form.cleaned_data["password"]:
                messages.error(request, "Para la app escriba el correo y una contraseña (mínimo 6 caracteres).")
            else:
                try:
                    from movil.servicios import acceso_app
                    estado = acceso_app(u.email, form.cleaned_data["password"])
                    messages.success(request, f"Acceso a la app {estado} para {u.email}.")
                except Exception as e:  # sin internet o clave inválida
                    messages.error(request, f"No se pudo crear el acceso a la app: {e}")
        return redirect("core:usuarios")
    heredados = set()
    if u:
        heredados = set(Permission.objects.filter(group__user=u).values_list("pk", flat=True))
    return render(request, "core/usuario.html", {
        "form": form, "u": u, "matriz": matriz(), "acciones": ACCIONES, "heredados": heredados,
        "propios": set(u.user_permissions.values_list("pk", flat=True)) if u else set()})


@login_required
@permission_required("auth.view_user", raise_exception=True)
def usuarios(request):
    us = User.objects.select_related("perfil__dependencia").order_by("username")
    return render(request, "core/usuarios.html", {"usuarios": us})


@login_required
@permission_required("core.view_auditoria", raise_exception=True)
def auditoria(request):
    qs = Auditoria.objects.all()
    for campo in ("usuario", "modelo", "accion"):
        if request.GET.get(campo):
            qs = qs.filter(**{f"{campo}__icontains" if campo != "accion" else campo: request.GET[campo]})
    if request.GET.get("q"):
        qs = qs.filter(descripcion__icontains=request.GET["q"])
    if request.GET.get("desde"):
        qs = qs.filter(fecha__date__gte=request.GET["desde"])
    if request.GET.get("hasta"):
        qs = qs.filter(fecha__date__lte=request.GET["hasta"])
    return render(request, "core/auditoria.html", {"registros": qs[:500], "g": request.GET})
