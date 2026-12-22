from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Sum
from django.utils import timezone


def digito_verificacion(nit):
    """Dígito de verificación DIAN para un NIT."""
    pesos = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71]
    digitos = [int(c) for c in str(nit) if c.isdigit()][::-1]
    if not digitos:
        return ""
    r = sum(d * p for d, p in zip(digitos, pesos)) % 11
    return str(r if r < 2 else 11 - r)


class CuentaContable(models.Model):
    NATURALEZAS = [("D", "Débito"), ("C", "Crédito")]
    codigo = models.CharField("Código", max_length=20, unique=True)
    nombre = models.CharField(max_length=200)
    naturaleza = models.CharField(max_length=1, choices=NATURALEZAS)
    activa = models.BooleanField(default=True)
    acepta_movimiento = models.BooleanField("Acepta movimiento (auxiliar)", default=True,
                                            help_text="Las cuentas de grupo (1, 11, 1105...) solo totalizan.")
    requiere_tercero = models.BooleanField(default=False)

    @property
    def nivel(self):
        return {1: 1, 2: 2, 4: 3, 6: 4}.get(len(self.codigo), 5)

    @property
    def clase(self):
        return self.codigo[:1]

    class Meta:
        ordering = ["codigo"]
        verbose_name = "cuenta contable (PUC)"
        verbose_name_plural = "cuentas contables (PUC)"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class Comprobante(models.Model):
    TIPOS = [("FACTURACION", "Facturación"), ("RECAUDO", "Recaudo"), ("FINANCIACION", "Acuerdo de pago"),
             ("AJUSTE", "Ajuste / nota"), ("EGRESO", "Egreso"), ("ANULACION", "Anulación"),
             ("CAUSACION", "Causación de cuentas por pagar"), ("INGRESO", "Recibo de caja / ingreso"),
             ("ALMACEN", "Almacén"), ("DEPRECIACION", "Depreciación"), ("DIARIO", "Nota de contabilidad"),
             ("APERTURA", "Saldos iniciales"), ("CIERRE", "Cierre del ejercicio"), ("NOMINA", "Nómina")]
    tipo = models.CharField(max_length=15, choices=TIPOS)
    numero = models.CharField("Número", max_length=30, unique=True)
    fecha = models.DateField(default=timezone.localdate)
    descripcion = models.CharField("Descripción", max_length=255)
    referencia = models.CharField("Documento soporte", max_length=60, blank=True)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name = "comprobante contable"
        verbose_name_plural = "comprobantes contables"

    def __str__(self):
        return f"{self.numero} - {self.descripcion}"

    @property
    def total_debito(self):
        return self.movimientos.aggregate(t=Sum("debito"))["t"] or Decimal("0")

    @property
    def total_credito(self):
        return self.movimientos.aggregate(t=Sum("credito"))["t"] or Decimal("0")

    @property
    def cuadrado(self):
        return self.total_debito == self.total_credito


class Movimiento(models.Model):
    comprobante = models.ForeignKey(Comprobante, on_delete=models.CASCADE, related_name="movimientos")
    cuenta = models.ForeignKey(CuentaContable, on_delete=models.PROTECT, related_name="movimientos")
    tercero = models.CharField(max_length=200, blank=True)
    tercero_ref = models.ForeignKey("Tercero", on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="movimientos", verbose_name="Tercero (NIT)")
    detalle = models.CharField(max_length=200, blank=True)
    base = models.DecimalField("Base (retenciones)", max_digits=16, decimal_places=2, default=Decimal("0"))
    centro_costo = models.ForeignKey("CentroCosto", on_delete=models.PROTECT, null=True, blank=True,
                                     related_name="movimientos")
    debito = models.DecimalField("Débito", max_digits=16, decimal_places=2, default=Decimal("0"))
    credito = models.DecimalField("Crédito", max_digits=16, decimal_places=2, default=Decimal("0"))

    class Meta:
        verbose_name = "movimiento contable"
        verbose_name_plural = "movimientos contables"

    def __str__(self):
        return f"{self.cuenta.codigo} D:{self.debito} C:{self.credito}"


class Tercero(models.Model):
    """Proveedores, contratistas, empleados, bancos, entidades: todo el que tenga NIT o cédula."""

    TIPOS_DOC = [("NIT", "NIT"), ("CC", "Cédula de ciudadanía"), ("CE", "Cédula de extranjería"),
                 ("PA", "Pasaporte"), ("TI", "Tarjeta de identidad"), ("PEP", "Permiso especial")]
    PERSONAS = [("NATURAL", "Persona natural"), ("JURIDICA", "Persona jurídica")]
    tipo_documento = models.CharField(max_length=4, choices=TIPOS_DOC, default="NIT")
    documento = models.CharField("Número de documento", max_length=20, unique=True)
    dv = models.CharField("DV", max_length=1, blank=True, editable=False)
    nombre = models.CharField("Nombre o razón social", max_length=200)
    tipo_persona = models.CharField(max_length=10, choices=PERSONAS, default="JURIDICA")
    responsable_iva = models.BooleanField("Responsable de IVA", default=False)
    declarante_renta = models.BooleanField("Declarante de renta", default=True)
    autorretenedor = models.BooleanField(default=False)
    gran_contribuyente = models.BooleanField(default=False)
    obligado_facturar = models.BooleanField(
        "Obligado a facturar", default=True,
        help_text="Desmárquelo para proveedores no obligados a expedir factura: SIAA genera el documento soporte "
                  "electrónico (Res. DIAN 000167 de 2021).")
    regimen_simple = models.BooleanField("Régimen simple de tributación", default=False,
                                         help_text="No se les practica retención en la fuente a título de renta.")
    direccion = models.CharField(max_length=200, blank=True)
    municipio = models.CharField(max_length=100, blank=True)
    telefono = models.CharField(max_length=50, blank=True)
    email = models.EmailField(blank=True)
    banco = models.CharField("Banco para pagos", max_length=80, blank=True)
    cuenta_bancaria = models.CharField("Cuenta para pagos", max_length=40, blank=True)
    es_proveedor = models.BooleanField("Proveedor / contratista", default=True)
    es_empleado = models.BooleanField("Empleado", default=False)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "tercero"
        verbose_name_plural = "terceros"

    def __str__(self):
        return f"{self.documento_completo} - {self.nombre}"

    @property
    def documento_completo(self):
        return f"{self.documento}-{self.dv}" if self.dv else self.documento

    def save(self, *args, **kwargs):
        self.dv = digito_verificacion(self.documento) if self.tipo_documento == "NIT" else ""
        super().save(*args, **kwargs)


class VigenciaFiscal(models.Model):
    """Valores que cambian cada año (UVT, salario mínimo). Los fija el administrador."""

    anio = models.PositiveIntegerField("Año", unique=True)
    uvt = models.DecimalField("Valor UVT", max_digits=12, decimal_places=2)
    smmlv = models.DecimalField("Salario mínimo mensual", max_digits=12, decimal_places=2, default=Decimal("0"))
    auxilio_transporte = models.DecimalField("Auxilio de transporte", max_digits=12, decimal_places=2,
                                             default=Decimal("0"))
    horas_mes = models.PositiveSmallIntegerField("Horas laborales al mes (divisor hora ordinaria)", default=220,
                                                 help_text="Ley 2101 de 2021: 44 h/semana = 220; 42 h/semana = 210.")
    norma_uvt = models.CharField("Norma que fija la UVT", max_length=120, blank=True)

    class Meta:
        ordering = ["-anio"]
        verbose_name = "vigencia fiscal (UVT)"
        verbose_name_plural = "vigencias fiscales (UVT)"

    def __str__(self):
        return f"{self.anio}: UVT {self.uvt}"

    @classmethod
    def de(cls, fecha):
        return cls.objects.filter(anio__lte=fecha.year).order_by("-anio").first()

    @classmethod
    def uvt_de(cls, fecha):
        v = cls.objects.filter(anio__lte=fecha.year).order_by("-anio").first()
        return v.uvt if v else Decimal("0")


class CuentaParametro(models.Model):
    """Cuenta que usa cada proceso automático (caja, bancos, ingresos, retenciones...). Editable por el administrador."""

    clave = models.CharField(max_length=40, unique=True)
    descripcion = models.CharField("Uso", max_length=200)
    cuenta = models.ForeignKey(CuentaContable, on_delete=models.PROTECT)

    class Meta:
        ordering = ["clave"]
        verbose_name = "cuenta parametrizada"
        verbose_name_plural = "cuentas parametrizadas (contabilización automática)"

    def __str__(self):
        return f"{self.clave} → {self.cuenta}"


class PeriodoContable(models.Model):
    anio = models.PositiveIntegerField("Año")
    mes = models.PositiveSmallIntegerField()
    cerrado = models.BooleanField(default=False)
    cerrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    fecha_cierre = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [("anio", "mes")]
        ordering = ["-anio", "-mes"]
        verbose_name = "periodo contable"
        verbose_name_plural = "periodos contables"

    def __str__(self):
        return f"{self.anio}-{self.mes:02d} ({'cerrado' if self.cerrado else 'abierto'})"

    @classmethod
    def esta_cerrado(cls, fecha):
        return cls.objects.filter(anio=fecha.year, mes=fecha.month, cerrado=True).exists()


class CentroCosto(models.Model):
    """Centros de costo y sedes para distribuir gastos y costos (acueducto, alcantarillado, aseo, administración...)."""

    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=120)
    sede = models.CharField(max_length=100, blank=True)
    servicio = models.CharField(max_length=20, blank=True,
                                choices=[("ACUEDUCTO", "Acueducto"), ("ALCANTARILLADO", "Alcantarillado"),
                                         ("ASEO", "Aseo"), ("ADMINISTRACION", "Administración común")])
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["codigo"]
        verbose_name = "centro de costo"
        verbose_name_plural = "centros de costo y sedes"

    def __str__(self):
        return f"{self.codigo} {self.nombre}"
