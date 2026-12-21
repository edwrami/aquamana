"""Pasa las existencias que ya tenía cada material a la bodega principal."""
from django.db import migrations


def pasar(apps, schema_editor):
    db = schema_editor.connection.alias
    Material = apps.get_model("operaciones", "Material")
    Bodega = apps.get_model("almacen", "Bodega")
    Existencia = apps.get_model("almacen", "Existencia")
    MovimientoInventario = apps.get_model("operaciones", "MovimientoInventario")
    materiales = list(Material.objects.using(db).filter(stock__gt=0))
    if not materiales and not MovimientoInventario.objects.using(db).exists():
        return
    bodega, _ = Bodega.objects.using(db).get_or_create(codigo="PRINCIPAL", defaults={"nombre": "Almacén principal"})
    MovimientoInventario.objects.using(db).filter(bodega__isnull=True).update(bodega=bodega)
    for m in materiales:
        if not Existencia.objects.using(db).filter(material=m).exists():
            Existencia.objects.using(db).create(material=m, bodega=bodega, cantidad=m.stock)


class Migration(migrations.Migration):
    dependencies = [("almacen", "0002_initial"), ("operaciones", "0002_alter_material_options_and_more")]
    operations = [migrations.RunPython(pasar, migrations.RunPython.noop)]
