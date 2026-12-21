"""Cobro persuasivo y coactivo (Ley 1066 de 2006; procedimiento de los arts. 823 a 843 del Estatuto Tributario;
prescripción de 5 años, art. 817 E.T.) y otras carteras (préstamos, convenios, multas, arrendamientos)."""
import datetime
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Sum
from django.utils import timezone

from core.models import Consecutivo

CERO = Decimal("0")


class Proceso(models.Model):
    ORIGENES = [("SERVICIOS", "Servicios públicos"), ("PREDIAL", "Impuesto predial"), ("ICA", "Industria y comercio"),
                ("OTRA_CARTERA", "Otra cartera"), ("MULTA", "Multa / sanción")]
    ETAPAS = [("PERSUASIVO", "Cobro persuasivo"), ("MANDAMIENTO", "Mandamiento de pago"),
              ("NOTIFICACION", "Notificación"), ("EXCEPCIONES", "Excepciones"),
              ("SEGUIR_ADELANTE", "Orden de seguir adelante la ejecución"), ("LIQUIDACION", "Liquidación del crédito"),
              ("MEDIDAS", "Medidas cautelares (embargo / secuestro)"), ("REMATE", "Avalúo y remate"),
              ("ACUERDO", "Acuerdo de pago"), ("TERMINADO", "Terminado")]
    numero = models.CharField(max_length=30, unique=True, editable=False)
    origen = models.CharField(max_length=15, choices=ORIGENES, default="SERVICIOS")
    deudor = models.CharField(max_length=200)
    documento = models.CharField("Documento / NIT del deudor", max_length=30)
    direccion = models.CharField("Dirección de notificación", max_length=200, blank=True)
    email = models.EmailField("Correo de notificación", blank=True)
    suscriptor = models.ForeignKey("suscriptores.Suscriptor", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="procesos_cobro")
    titulo = models.TextField("Título ejecutivo", help_text="Facturas, liquidación oficial, resolución...")
    fecha_titulo = models.DateField("Fecha de exigibilidad del título")
    capital = models.DecimalField(max_digits=16, decimal_places=2)
    intereses = models.DecimalField(max_digits=16, decimal_places=2, default=CERO)
    costas = models.DecimalField(max_digits=16, decimal_places=2, default=CERO)
    etapa = models.CharField(max_length=16, choices=ETAPAS, default="PERSUASIVO")
    funcionario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    verbose_name="Funcionario ejecutor")
    expediente = models.ForeignKey("documental.Expediente", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    observacion = models.TextField(blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado"]
        verbose_name = "proceso de cobro"
        verbose_name_plural = "procesos de cobro persuasivo y coactivo"

    def __str__(self):
        return f"{self.numero} {self.deudor}"

    def save(self, *args, **kwargs):
        if not self.numero:
            self.numero = Consecutivo.siguiente(f"COACTIVO_{timezone.localdate().year}",
                                                f"PC{timezone.localdate().year}", 5)
        super().save(*args, **kwargs)

    @property
    def total(self):
        return self.capital + self.intereses + self.costas

    @property
    def abonos(self):
        return self.actuaciones.filter(tipo="PAGO").aggregate(t=Sum("valor"))["t"] or CERO

    @property
    def saldo(self):
        return self.total - self.abonos

    @property
    def prescribe(self):
        """5 años desde la exigibilidad; la notificación del mandamiento de pago interrumpe el término (art. 818)."""
        notif = self.actuaciones.filter(tipo__in=["NOTIFICACION_PERSONAL", "NOTIFICACION_CORREO",
                                                  "NOTIFICACION_AVISO"]).order_by("fecha").first()
        base = notif.fecha if notif else self.fecha_titulo
        try:
            return base.replace(year=base.year + 5)
        except ValueError:
            return base + datetime.timedelta(days=365 * 5 + 1)


class Actuacion(models.Model):
    TIPOS = [("PERSUASIVO", "Comunicación de cobro persuasivo"), ("MANDAMIENTO", "Mandamiento de pago"),
             ("CITACION", "Citación para notificación"), ("NOTIFICACION_PERSONAL", "Notificación personal"),
             ("NOTIFICACION_CORREO", "Notificación por correo"), ("NOTIFICACION_AVISO", "Notificación por aviso / web"),
             ("EXCEPCIONES", "Escrito de excepciones"), ("RESOLUCION_EXCEPCIONES", "Resolución de excepciones"),
             ("SEGUIR_ADELANTE", "Orden de seguir adelante"), ("LIQUIDACION", "Liquidación del crédito y costas"),
             ("EMBARGO", "Embargo"), ("SECUESTRO", "Secuestro"), ("AVALUO", "Avalúo"), ("REMATE", "Remate"),
             ("ACUERDO", "Acuerdo de pago"), ("PAGO", "Pago / abono"), ("TERMINACION", "Terminación y archivo"),
             ("OTRA", "Otra actuación")]
    PLAZOS = {"MANDAMIENTO": 15, "PERSUASIVO": 10}  # días hábiles para pagar o proponer excepciones (art. 830)
    proceso = models.ForeignKey(Proceso, on_delete=models.CASCADE, related_name="actuaciones")
    tipo = models.CharField(max_length=24, choices=TIPOS)
    fecha = models.DateField(default=timezone.localdate)
    numero_acto = models.CharField("Número del acto", max_length=40, blank=True)
    descripcion = models.TextField(blank=True)
    valor = models.DecimalField("Valor (pagos, embargos)", max_digits=16, decimal_places=2, default=CERO)
    bien = models.CharField("Bien embargado / medida", max_length=200, blank=True)
    vence = models.DateField(null=True, blank=True, editable=False)
    archivo = models.FileField(upload_to="coactivo/%Y/", blank=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)

    class Meta:
        ordering = ["fecha", "id"]
        verbose_name = "actuación"
        verbose_name_plural = "actuaciones"

    def save(self, *args, **kwargs):
        from core.utils import sumar_dias_habiles
        if self.tipo in self.PLAZOS and not self.vence:
            self.vence = sumar_dias_habiles(self.fecha, self.PLAZOS[self.tipo])
        super().save(*args, **kwargs)
        etapa = {"MANDAMIENTO": "MANDAMIENTO", "NOTIFICACION_PERSONAL": "NOTIFICACION", "NOTIFICACION_CORREO":
                 "NOTIFICACION", "NOTIFICACION_AVISO": "NOTIFICACION", "EXCEPCIONES": "EXCEPCIONES",
                 "SEGUIR_ADELANTE": "SEGUIR_ADELANTE", "LIQUIDACION": "LIQUIDACION", "EMBARGO": "MEDIDAS",
                 "SECUESTRO": "MEDIDAS", "AVALUO": "REMATE", "REMATE": "REMATE", "ACUERDO": "ACUERDO",
                 "TERMINACION": "TERMINADO"}.get(self.tipo)
        if etapa:
            Proceso.objects.filter(pk=self.proceso_id).update(etapa=etapa)


class ObligacionEspecial(models.Model):
    """Otras carteras: préstamos a empleados, convenios, multas, arrendamientos, venta de bienes..."""

    TIPOS = [("PRESTAMO", "Préstamo a empleados"), ("CONVENIO", "Convenio"), ("MULTA", "Multa / sanción"),
             ("ARRENDAMIENTO", "Arrendamiento"), ("VENTA", "Venta de bienes o servicios"), ("OTRA", "Otra")]
    ESTADOS = [("VIGENTE", "Vigente"), ("PAGADA", "Pagada"), ("COBRO", "En cobro coactivo"), ("ANULADA", "Anulada")]
    numero = models.CharField(max_length=30, unique=True, editable=False)
    tipo = models.CharField(max_length=15, choices=TIPOS)
    tercero = models.ForeignKey("contabilidad.Tercero", on_delete=models.PROTECT, related_name="obligaciones")
    concepto = models.CharField(max_length=255)
    fecha = models.DateField(default=timezone.localdate)
    vencimiento = models.DateField()
    valor = models.DecimalField(max_digits=16, decimal_places=2)
    cuotas = models.PositiveSmallIntegerField(default=1)
    cuenta_ingreso = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT, related_name="+",
                                       verbose_name="Cuenta de ingreso o contrapartida",
                                       help_text="Préstamos: la cuenta de bancos de donde salió el dinero.")
    estado = models.CharField(max_length=10, choices=ESTADOS, default="VIGENTE", editable=False)
    comprobante = models.ForeignKey("contabilidad.Comprobante", on_delete=models.SET_NULL, null=True, blank=True,
                                    editable=False, related_name="+")

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "obligación de otra cartera"
        verbose_name_plural = "otras carteras"

    def __str__(self):
        return f"{self.numero} {self.tercero.nombre} {self.concepto}"

    @property
    def abonado(self):
        return self.abonos.aggregate(t=Sum("valor"))["t"] or CERO

    @property
    def saldo(self):
        return self.valor - self.abonado

    @property
    def dias_mora(self):
        return max((timezone.localdate() - self.vencimiento).days, 0) if self.saldo > 0 else 0


class Abono(models.Model):
    obligacion = models.ForeignKey(ObligacionEspecial, on_delete=models.PROTECT, related_name="abonos")
    fecha = models.DateField(default=timezone.localdate)
    valor = models.DecimalField(max_digits=16, decimal_places=2)
    recibo = models.ForeignKey("tesoreria.ReciboCaja", on_delete=models.PROTECT, null=True, blank=True,
                               related_name="+")

    class Meta:
        ordering = ["fecha"]
