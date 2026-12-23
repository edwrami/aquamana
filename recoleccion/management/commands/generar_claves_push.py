from django.core.management.base import BaseCommand

from recoleccion.push import generar_claves


class Command(BaseCommand):
    help = "Genera un par de claves VAPID para los avisos push de recolección (cópielas al .env y a Railway)."

    def handle(self, *args, **o):
        pub, priv = generar_claves()
        self.stdout.write("Agregue estas líneas al archivo .env (y a las variables de Railway):\n")
        self.stdout.write(f"VAPID_PUBLIC_KEY={pub}\nVAPID_PRIVATE_KEY={priv}\nVAPID_CLAIMS_SUB=mailto:correo@empresa.com")
