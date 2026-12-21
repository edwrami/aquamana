"""Carga el catálogo de cuentas base del marco contable de la empresa y la parametrización automática.

    python manage.py cargar_catalogo                  # catálogo base del marco escogido en Empresa
    python manage.py cargar_catalogo --marco NIIF_PYMES
    python manage.py cargar_catalogo --csv catalogo_oficial.csv   # código;nombre;naturaleza(D/C)
    python manage.py cargar_catalogo --reparametrizar  # vuelve a apuntar las claves al catálogo del marco
"""
import csv

from django.core.management.base import BaseCommand
from django.db import transaction

from contabilidad.catalogos import CLAVES, codigo_clave, cuentas_de
from contabilidad.models import CuentaContable, CuentaParametro
from core.models import Empresa


def cargar(marco=None, archivo_csv=None, reparametrizar=False):
    marco = marco or Empresa.get().marco_contable
    filas = []
    if archivo_csv:
        with open(archivo_csv, encoding="utf-8-sig", newline="") as f:
            muestra = f.read(2048)
            f.seek(0)
            delim = ";" if muestra.count(";") >= muestra.count(",") else ","
            for row in csv.reader(f, delimiter=delim):
                if len(row) < 2 or not row[0].strip().isdigit():
                    continue
                nat = (row[2].strip().upper()[:1] if len(row) > 2 and row[2].strip() else
                       ("D" if row[0].strip()[:1] in "15679" else "C"))
                filas.append((row[0].strip(), row[1].strip(), "C" if nat == "C" else "D"))
    else:
        filas = cuentas_de(marco)
    codigos = {c for c, _, _ in filas}
    creadas = 0
    with transaction.atomic():
        for codigo, nombre, nat in filas:
            # Es de grupo si existe alguna cuenta hija en el catálogo
            es_grupo = any(o != codigo and o.startswith(codigo) for o in codigos)
            obj, nuevo = CuentaContable.objects.get_or_create(
                codigo=codigo, defaults={"nombre": nombre, "naturaleza": nat, "acepta_movimiento": not es_grupo})
            creadas += nuevo
            if not nuevo and es_grupo and obj.acepta_movimiento and not obj.movimientos.exists():
                obj.acepta_movimiento = False
                obj.save(update_fields=["acepta_movimiento"])
        for clave, (desc, _, _) in CLAVES.items():
            codigo = codigo_clave(clave, marco)
            cta = CuentaContable.objects.filter(codigo=codigo).first()
            if not cta:
                continue
            param = CuentaParametro.objects.filter(clave=clave).first()
            if not param:
                CuentaParametro.objects.create(clave=clave, descripcion=desc, cuenta=cta)
            elif reparametrizar:
                param.cuenta = cta
                param.save(update_fields=["cuenta"])
    return creadas, len(filas)


class Command(BaseCommand):
    help = "Carga el catálogo de cuentas del marco contable y la parametrización de contabilización automática."

    def add_arguments(self, parser):
        parser.add_argument("--marco", choices=[m for m, _ in Empresa.MARCOS])
        parser.add_argument("--csv", dest="archivo")
        parser.add_argument("--reparametrizar", action="store_true")

    def handle(self, *args, **o):
        creadas, total = cargar(o["marco"], o["archivo"], o["reparametrizar"])
        self.stdout.write(self.style.SUCCESS(f"Catálogo: {creadas} cuentas nuevas de {total}."))
