"""CRUD genérico: genera listado, creación, edición y eliminación para un modelo."""
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.core.exceptions import FieldDoesNotExist
from django.db import models
from django.db.models import ProtectedError, Q
from django.forms import modelform_factory
from django.shortcuts import redirect
from django.urls import path, reverse
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from .forms import BaseModelForm


def permiso(modelo, accion):
    return f"{modelo._meta.app_label}.{accion}_{modelo._meta.model_name}"


class Crud:
    def __init__(self, modelo, *, form_class=None, campos=None, columnas=(), busqueda=(), filtros=(),
                 titulo=None, crear=True, editar=True, eliminar=True, detalle=None, orden=None,
                 relacionados=(), acciones=(), acciones_post=(), descripcion=""):
        self.modelo = modelo
        self.nombre = modelo._meta.model_name
        self.form_class = form_class
        self.campos = campos
        self.busqueda = busqueda
        self.filtros = filtros
        self.titulo = titulo or str(modelo._meta.verbose_name_plural).capitalize()
        self.titulo_singular = str(modelo._meta.verbose_name)
        self.crear, self.editar, self.eliminar = crear, editar, eliminar
        self.detalle = detalle
        self.orden = orden
        self.relacionados = relacionados
        self.acciones = acciones  # [(etiqueta, nombre_url, icono)] botones de cabecera
        self.acciones_post = acciones_post  # botones que envían POST
        self.descripcion = descripcion
        self.columnas = [self._columna(c) for c in columnas]
        self.ns = None

    def _columna(self, c):
        if isinstance(c, (tuple, list)):
            return c[0], c[1]
        try:
            etiqueta = self.modelo._meta.get_field(c.split(".")[0]).verbose_name
        except FieldDoesNotExist:
            etiqueta = c.replace("_", " ")
        return c, str(etiqueta).capitalize()

    def url(self, accion):
        return f"{self.ns}:{self.nombre}_{accion}"

    def get_form_class(self):
        if self.form_class:
            return self.form_class
        return modelform_factory(self.modelo, form=BaseModelForm, fields=self.campos or "__all__")

    def urls(self, ns):
        self.ns = ns
        n = self.nombre
        rutas = [path(f"{n}/", CrudLista.as_view(crud=self), name=f"{n}_lista")]
        if self.crear:
            rutas.append(path(f"{n}/nuevo/", CrudCrear.as_view(crud=self), name=f"{n}_crear"))
        if self.editar:
            rutas.append(path(f"{n}/<int:pk>/editar/", CrudEditar.as_view(crud=self), name=f"{n}_editar"))
        if self.eliminar:
            rutas.append(path(f"{n}/<int:pk>/eliminar/", CrudEliminar.as_view(crud=self), name=f"{n}_eliminar"))
        return rutas


class CrudMixin(LoginRequiredMixin, PermissionRequiredMixin):
    crud = None
    accion = "view"

    def get_permission_required(self):
        return [permiso(self.crud.modelo, self.accion)]

    def get_queryset(self):
        from .alcance import aplicar
        qs = aplicar(self.crud.modelo.objects.all(), self.request.user)
        if self.crud.relacionados:
            qs = qs.select_related(*self.crud.relacionados)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["crud"] = self.crud
        ctx["titulo"] = self.crud.titulo
        return ctx

    def get_success_url(self):
        siguiente = self.request.GET.get("next")
        if siguiente and siguiente.startswith("/"):
            return siguiente
        return reverse(self.crud.url("lista"))


class CrudLista(CrudMixin, ListView):
    template_name = "core/lista.html"
    paginate_by = 25

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get("q", "").strip()
        if q and self.crud.busqueda:
            cond = Q()
            for campo in self.crud.busqueda:
                cond |= Q(**{f"{campo}__icontains": q})
            qs = qs.filter(cond)
        for f in self.crud.filtros:
            valor = self.request.GET.get(f, "")
            if valor == "":
                continue
            campo = self.crud.modelo._meta.get_field(f)
            if isinstance(campo, models.BooleanField):
                valor = valor == "1"
            qs = qs.filter(**{f: valor})
        if self.crud.orden:
            qs = qs.order_by(*self.crud.orden)
        return qs

    def _filtros(self):
        resultado = []
        for f in self.crud.filtros:
            campo = self.crud.modelo._meta.get_field(f)
            if isinstance(campo, models.BooleanField):
                opciones = [("1", "Sí"), ("0", "No")]
            elif campo.choices:
                opciones = [(str(k), v) for k, v in campo.choices]
            elif campo.is_relation:
                opciones = [(str(o.pk), str(o)) for o in campo.related_model.objects.all()[:300]]
            else:
                continue
            resultado.append({"nombre": f, "etiqueta": str(campo.verbose_name).capitalize(),
                              "opciones": opciones, "valor": self.request.GET.get(f, "")})
        return resultado

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        u = self.request.user
        m = self.crud.modelo
        ctx["filtros"] = self._filtros()
        ctx["q"] = self.request.GET.get("q", "")
        ctx["puede_crear"] = self.crud.crear and u.has_perm(permiso(m, "add"))
        ctx["puede_editar"] = self.crud.editar and u.has_perm(permiso(m, "change"))
        ctx["puede_eliminar"] = self.crud.eliminar and u.has_perm(permiso(m, "delete"))
        params = self.request.GET.copy()
        params.pop("page", None)
        ctx["params"] = params.urlencode()
        return ctx


class CrudCrear(CrudMixin, CreateView):
    template_name = "core/formulario.html"
    accion = "add"

    def get_form_class(self):
        return self.crud.get_form_class()

    def get_initial(self):
        inicial = super().get_initial()
        for k, v in self.request.GET.items():
            if k != "next":
                inicial[k] = v
        return inicial

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        messages.success(self.request, f"{self.crud.titulo_singular.capitalize()} creado(a) correctamente.")
        return respuesta


class CrudEditar(CrudMixin, UpdateView):
    template_name = "core/formulario.html"
    accion = "change"

    def get_form_class(self):
        return self.crud.get_form_class()

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        messages.success(self.request, "Cambios guardados.")
        return respuesta


class CrudEliminar(CrudMixin, DeleteView):
    template_name = "core/confirmar_eliminar.html"
    accion = "delete"

    def form_valid(self, form):
        try:
            respuesta = super().form_valid(form)
            messages.success(self.request, "Registro eliminado.")
            return respuesta
        except ProtectedError:
            messages.error(self.request, "No se puede eliminar: tiene registros relacionados.")
            return redirect(self.crud.url("lista"))
