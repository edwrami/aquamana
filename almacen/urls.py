from django.urls import path

from core.crud import Crud
from operaciones.models import Material

from . import views
from .forms import ActivoForm
from .models import Activo, Bodega, Depreciacion, DocumentoAlmacen, GrupoActivo, OrdenCompra, TomaFisica

app_name = "almacen"
TIPOS_MENU = [(f"Nueva: {n}", "almacen:nuevo_" + t.lower(), "plus-circle") for t, n in DocumentoAlmacen.TIPOS]

bodegas = Crud(Bodega, columnas=["codigo", "nombre", "ubicacion", "responsable", "activa"],
               busqueda=["codigo", "nombre"], filtros=["activa"])
elementos = Crud(Material, columnas=["codigo", "nombre", "tipo_bien", "grupo", "unidad", "stock", "stock_minimo",
                                     "costo_unitario", ("valor_inventario", "Valor"), ("bajo_minimo", "Bajo mínimo")],
                 busqueda=["codigo", "nombre", "grupo"], filtros=["tipo_bien", "unidad", "activo"],
                 detalle="almacen:kardex", titulo="Elementos de almacén",
                 acciones=[("Existencias por bodega", "almacen:existencias", "boxes")])
documentos = Crud(DocumentoAlmacen, columnas=["numero", "fecha", "tipo", "bodega", "tercero", "dependencia",
                                              "factura_proveedor", "estado"],
                  busqueda=["numero", "factura_proveedor", "tercero__nombre", "dependencia", "observacion"],
                  filtros=["tipo", "estado", "bodega"], crear=False, editar=False, eliminar=False,
                  detalle="almacen:documento", relacionados=["bodega", "tercero"],
                  acciones=[("Nuevo documento", "almacen:tipos", "plus-lg")],
                  descripcion="Toda entrada o salida de almacén queda en un documento numerado que mueve el kardex "
                              "(promedio ponderado) y genera su comprobante contable al aprobarse.")
tomas = Crud(TomaFisica, columnas=["fecha", "bodega", "responsables", "estado"], filtros=["estado", "bodega"],
             crear=False, editar=False, eliminar=False, detalle="almacen:toma",
             acciones=[("Iniciar toma física", "almacen:nueva_toma", "clipboard-check")])
grupos = Crud(GrupoActivo, columnas=["nombre", "vida_util_meses", "depreciable", "cuenta_activo"],
              busqueda=["nombre"], relacionados=["cuenta_activo"])
activos = Crud(Activo, form_class=ActivoForm,
               columnas=["placa", "nombre", "grupo", "dependencia", "responsable", "costo", "depreciacion_acumulada",
                         ("valor_en_libros", "Valor en libros"), "estado"],
               busqueda=["placa", "nombre", "serial", "dependencia", "responsable__nombre"],
               filtros=["estado", "grupo"], eliminar=False, detalle="almacen:activo",
               relacionados=["grupo", "responsable"],
               acciones=[("Calcular depreciación", "almacen:depreciar", "calculator"),
                         ("Grupos de activos", "almacen:grupoactivo_lista", "collection")])
depreciaciones = Crud(Depreciacion, columnas=["anio", "mes", "total", "comprobante", "creado"],
                      crear=False, editar=False, eliminar=False,
                      acciones=[("Calcular depreciación", "almacen:depreciar", "calculator")])

ordenes = Crud(OrdenCompra, columnas=["numero", "fecha", "proveedor", "bodega", ("total", "Total"), "estado"],
               busqueda=["numero", "proveedor__nombre"], filtros=["estado"], editar=False, eliminar=False,
               detalle="almacen:orden_compra", relacionados=["proveedor", "bodega"],
               campos=["fecha", "proveedor", "contrato", "registro_presupuestal", "bodega", "lugar_entrega",
                       "plazo_entrega", "observacion"])

urlpatterns = [
    path("orden-compra/<int:pk>/", views.orden_compra, name="orden_compra"),
    path("documento/<int:pk>/", views.documento, name="documento"),
    path("documento/nuevo/", views.tipos, name="tipos"),
    path("kardex/<int:pk>/", views.kardex, name="kardex"),
    path("existencias/", views.existencias, name="existencias"),
    path("toma/nueva/", views.nueva_toma, name="nueva_toma"),
    path("toma/<int:pk>/", views.toma, name="toma"),
    path("activo/<int:pk>/", views.activo, name="activo"),
    path("depreciar/", views.depreciar, name="depreciar"),
] + [path(f"nuevo/{t.lower()}/", views.nuevo_documento, {"tipo": t}, name="nuevo_" + t.lower())
     for t, _ in DocumentoAlmacen.TIPOS] + bodegas.urls(app_name) + elementos.urls(app_name) + \
    documentos.urls(app_name) + tomas.urls(app_name) + grupos.urls(app_name) + activos.urls(app_name) + \
    depreciaciones.urls(app_name) + ordenes.urls(app_name)
