from django.db import migrations


def crear(apps, schema_editor):
    db = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    User = apps.get_model("auth", "User")
    Dependencia = apps.get_model("core", "Dependencia")
    Perfil = apps.get_model("core", "PerfilUsuario")
    for i, g in enumerate(Group.objects.using(db).order_by("id"), start=1):
        if not Dependencia.objects.using(db).filter(grupo=g).exists():
            Dependencia.objects.using(db).create(codigo=str(100 * i), nombre=g.name[:120], grupo=g)
    for u in User.objects.using(db).all():
        g = u.groups.order_by("id").first()
        if not Perfil.objects.using(db).filter(usuario=u).exists():
            Perfil.objects.using(db).create(usuario=u, dependencia=Dependencia.objects.using(db).filter(grupo=g).first() if g else None,
                                  cargo=g.name[:120] if g else "")


class Migration(migrations.Migration):
    dependencies = [("core", "0003_auditoria_dependencia_perfilusuario"), ("auth", "0012_alter_user_first_name_max_length")]
    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
