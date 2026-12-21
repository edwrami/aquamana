from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

CERO = Decimal("0")


def redondear(valor):
    """Redondea al peso (sin decimales)."""
    return Decimal(valor or 0).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def moneda(valor):
    if valor is None or valor == "":
        return "—"
    valor = Decimal(valor)
    signo = "-" if valor < 0 else ""
    return f"{signo}$ {abs(valor):,.0f}".replace(",", ".")


def numero(valor, decimales=0):
    if valor is None or valor == "":
        return "—"
    texto = f"{Decimal(valor):,.{decimales}f}"
    return texto.replace(",", "#").replace(".", ",").replace("#", ".")


def sumar_dias_habiles(fecha, dias):
    """Suma días hábiles (lunes a viernes). No descuenta festivos."""
    actual = fecha
    restantes = dias
    while restantes > 0:
        actual += timedelta(days=1)
        if actual.weekday() < 5:
            restantes -= 1
    return actual


def periodo_anterior(anio, mes):
    return (anio - 1, 12) if mes == 1 else (anio, mes - 1)


MESES = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
         "Septiembre", "Octubre", "Noviembre", "Diciembre"]
