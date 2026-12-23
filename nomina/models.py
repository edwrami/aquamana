"""Nómina: empleados, novedades, liquidación con aportes y provisiones, contabilización y pago por Tesorería."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

CERO = Decimal("0")


class Empleado(models.Model):
    CONTRATOS = [("INDEFINIDO", "Término indefinido"), ("FIJO", "Término fijo"), ("OBRA", "Obra o labor"),
                 ("APRENDIZ", "Aprendiz SENA"), ("OFICIAL", "Trabajador oficial"),
                 ("PUBLICO", "Empleado público")]
    AREAS = [("OPERATIVA", "Operativa (costo del servicio)"), ("ADMINISTRATIVA", "Administrativa (gasto)")]
    RIESGOS = [(1, "I - 0,522%"), (2, "II - 1,044%"), (3, "III - 2,436%"), (4, "IV - 4,350%"), (5, "V - 6,960%")]
    tercero = models.OneToOneField("contabilidad.Tercero", on_delete=models.PROTECT, related_name="empleado")
    cargo = models.CharField(max_length=120)
    cargo_planta = models.ForeignKey("talento.Cargo", on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="empleados", verbose_name="Cargo en la planta",
                                     help_text="Talento humano → Planta de cargos.")
    dependencia = models.ForeignKey("core.Dependencia", on_delete=models.SET_NULL, null=True, blank=True)
    centro_costo = models.ForeignKey("contabilidad.CentroCosto", on_delete=models.SET_NULL, null=True, blank=True)
    area = models.CharField(max_length=15, choices=AREAS, default="ADMINISTRATIVA")
    tipo_contrato = models.CharField(max_length=12, choices=CONTRATOS, default="INDEFINIDO")
    salario = models.DecimalField("Salario básico mensual", max_digits=14, decimal_places=2,
                                  help_text="Si se paga por horas, escriba el equivalente mensual.")
    pago_por_horas = models.BooleanField("Se paga por horas trabajadas", default=False,
                                         help_text="El salario del periodo sale de la novedad «Horas ordinarias».")
    valor_hora = models.DecimalField("Valor de la hora ordinaria", max_digits=12, decimal_places=2, default=CERO)
    dias_vacaciones_disfrutados = models.DecimalField("Días de vacaciones ya disfrutados (total)", max_digits=6,
                                                      decimal_places=1, default=CERO)
    salario_integral = models.BooleanField(default=False, help_text="IBC = 70% del salario; sin prestaciones.")
    fecha_ingreso = models.DateField()
    fecha_retiro = models.DateField(null=True, blank=True)
    eps = models.CharField("EPS", max_length=80, blank=True)
    afp = models.CharField("Fondo de pensiones", max_length=80, blank=True)
    fondo_cesantias = models.CharField(max_length=80, blank=True)
    caja = models.CharField("Caja de compensación", max_length=80, blank=True)
    riesgo_arl = models.PositiveSmallIntegerField("Clase de riesgo ARL", choices=RIESGOS, default=1)
    pensionado = models.BooleanField(default=False, help_text="No cotiza a pensión.")
    deducciones_retencion = models.DecimalField(
        "Deducciones mensuales para retención (dependientes, intereses vivienda, medicina prepagada)",
        max_digits=14, decimal_places=2, default=CERO)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["tercero__nombre"]
        verbose_name = "empleado"
        verbose_name_plural = "empleados"

    def __str__(self):
        return f"{self.tercero.nombre} - {self.cargo}"


class ConceptoNomina(models.Model):
    TIPOS = [("DEVENGO", "Devengo"), ("DEDUCCION", "Deducción"), ("EMPLEADOR", "Aporte del empleador"),
             ("PROVISION", "Provisión prestacional")]
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=120)
    tipo = models.CharField(max_length=10, choices=TIPOS)
    salarial = models.BooleanField("Constituye salario (IBC)", default=True)
    factor = models.DecimalField("Factor / porcentaje", max_digits=8, decimal_places=4, default=CERO,
                                 help_text="Horas extras: multiplicador de la hora ordinaria (1,25…). Aportes: %.")
    cuenta_debito = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT, null=True,
                                      blank=True, related_name="+")
    cuenta_credito = models.ForeignKey("contabilidad.CuentaContable", on_delete=models.PROTECT, null=True,
                                       blank=True, related_name="+")
    automatico = models.BooleanField(default=False, editable=False)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["tipo", "codigo"]
        verbose_name = "concepto de nómina"
        verbose_name_plural = "conceptos de nómina"

    def __str__(self):
        return f"{self.codigo} {self.nombre}"


class PeriodoNomina(models.Model):
    ESTADOS = [("ABIERTO", "Abierto"), ("LIQUIDADO", "Liquidado"), ("CONTABILIZADO", "Contabilizado"),
               ("PAGADO", "Enviado a pago")]
    anio = models.PositiveIntegerField("Año")
    mes = models.PositiveSmallIntegerField()
    quincena = models.PositiveSmallIntegerField("Quincena o semana", default=0,
                                                help_text="Mensual: 0. Quincenal: 1 o 2. Semanal: número de la semana.")
    periodicidad = models.CharField(max_length=10, default="MENSUAL",
                                    choices=[("MENSUAL", "Mensual"), ("QUINCENAL", "Quincenal"), ("SEMANAL", "Semanal")])
    fecha_pago = models.DateField()
    liquidar_prima = models.BooleanField("Liquidar prima de servicios", default=False,
                                         help_text="Junio y diciembre (art. 306 CST).")
    liquidar_cesantias = models.BooleanField("Liquidar cesantías e intereses", default=False,
                                             help_text="Corte anual (cesantías al fondo antes del 14 de febrero; "
                                                       "intereses al trabajador en enero).")
    estado = models.CharField(max_length=14, choices=ESTADOS, default="ABIERTO", editable=False)
    comprobante = models.ForeignKey("contabilidad.Comprobante", on_delete=models.SET_NULL, null=True, blank=True,
                                    editable=False, related_name="+")
    registro_presupuestal = models.ForeignKey("presupuesto.RegistroPresupuestal", on_delete=models.PROTECT,
                                              null=True, blank=True, related_name="+")

    class Meta:
        unique_together = [("anio", "mes", "quincena")]
        ordering = ["-anio", "-mes", "-quincena"]
        verbose_name = "periodo de nómina"
        verbose_name_plural = "periodos de nómina"

    def __str__(self):
        q = f" Q{self.quincena}" if self.quincena else ""
        return f"Nómina {self.anio}-{self.mes:02d}{q}"

    @property
    def dias(self):
        if self.periodicidad == "SEMANAL":
            return 7
        return 15 if self.quincena or self.periodicidad == "QUINCENAL" else 30


class Novedad(models.Model):
    periodo = models.ForeignKey(PeriodoNomina, on_delete=models.CASCADE, related_name="novedades")
    empleado = models.ForeignKey(Empleado, on_delete=models.PROTECT, related_name="novedades")
    concepto = models.ForeignKey(ConceptoNomina, on_delete=models.PROTECT, limit_choices_to={"automatico": False})
    cantidad = models.DecimalField("Cantidad (horas o días)", max_digits=8, decimal_places=2, default=CERO)
    valor = models.DecimalField("Valor (si es fijo)", max_digits=14, decimal_places=2, default=CERO)
    dias_no_laborados = models.DecimalField("Días que descuenta del salario", max_digits=5, decimal_places=2,
                                            default=CERO, help_text="Licencias no remuneradas, ausencias.")
    observacion = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "novedad de nómina"
        verbose_name_plural = "novedades de nómina"


class Liquidacion(models.Model):
    periodo = models.ForeignKey(PeriodoNomina, on_delete=models.CASCADE, related_name="liquidaciones")
    empleado = models.ForeignKey(Empleado, on_delete=models.PROTECT, related_name="liquidaciones")
    dias = models.DecimalField(max_digits=5, decimal_places=2)
    ibc = models.DecimalField("IBC seguridad social", max_digits=14, decimal_places=2, default=CERO)
    devengado = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    deducido = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    neto = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    aportes_empleador = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    provisiones = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    cuenta_por_pagar = models.ForeignKey("tesoreria.CuentaPorPagar", on_delete=models.SET_NULL, null=True,
                                         blank=True, related_name="+")

    class Meta:
        unique_together = [("periodo", "empleado")]
        ordering = ["empleado__tercero__nombre"]
        verbose_name = "liquidación de empleado"
        verbose_name_plural = "liquidaciones de nómina"


class LineaLiquidacion(models.Model):
    liquidacion = models.ForeignKey(Liquidacion, on_delete=models.CASCADE, related_name="lineas")
    concepto = models.ForeignKey(ConceptoNomina, on_delete=models.PROTECT)
    cantidad = models.DecimalField(max_digits=8, decimal_places=2, default=CERO)
    base = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    valor = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["concepto__tipo", "concepto__codigo"]


class LiquidacionDefinitiva(models.Model):
    """Liquidación del contrato al retiro del trabajador."""

    MOTIVOS = [("RENUNCIA", "Renuncia voluntaria"), ("TERMINACION_PLAZO", "Terminación del plazo / obra"),
               ("JUSTA_CAUSA", "Despido con justa causa"), ("SIN_JUSTA_CAUSA", "Despido sin justa causa"),
               ("MUTUO_ACUERDO", "Mutuo acuerdo"), ("PENSION", "Reconocimiento de pensión"), ("OTRO", "Otro")]
    empleado = models.ForeignKey(Empleado, on_delete=models.PROTECT, related_name="liquidaciones_definitivas")
    fecha_retiro = models.DateField()
    motivo = models.CharField(max_length=20, choices=MOTIVOS)
    fecha_fin_pactada = models.DateField("Fin pactado del contrato (término fijo)", null=True, blank=True)
    lineas = models.JSONField(default=list)
    total = models.DecimalField(max_digits=16, decimal_places=2, default=CERO)
    comprobante = models.ForeignKey("contabilidad.Comprobante", on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    cuenta_por_pagar = models.ForeignKey("tesoreria.CuentaPorPagar", on_delete=models.SET_NULL, null=True, blank=True,
                                         related_name="+")
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_retiro"]
        verbose_name = "liquidación definitiva"
        verbose_name_plural = "liquidaciones definitivas (retiro)"

    def __str__(self):
        return f"Liquidación {self.empleado.tercero.nombre} {self.fecha_retiro:%d/%m/%Y}"
