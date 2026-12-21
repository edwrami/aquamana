from django.db import connection
from django.test import TransactionTestCase

from suscriptores.models import Barrio

from . import motor
from .models import Cambio


class DisparadoresTests(TransactionTestCase):
    def test_disparadores_registran_cambios(self):
        n = motor.instalar_disparadores()
        self.assertGreater(n, 100)
        Cambio.objects.all().delete()
        b = Barrio.objects.create(nombre="Norte")
        Barrio.objects.filter(pk=b.pk).update(nombre="Norte 2")  # UPDATE masivo: también queda registrado
        b.delete()
        acciones = list(Cambio.objects.filter(tabla="suscriptores_barrio").values_list("accion", flat=True))
        self.assertEqual(acciones, ["U", "U", "D"])
        self.assertFalse(Cambio.objects.filter(tabla="sincronizacion_cambio").exists())
        motor.quitar_disparadores()
        with connection.cursor() as c:
            c.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'sync_%'")
            self.assertEqual(c.fetchone()[0], 0)
