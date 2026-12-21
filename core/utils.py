from datetime import date, timedelta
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


def _pascua(anio):
    """Domingo de Pascua (algoritmo de Meeus/Jones/Butcher)."""
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = ((h + l - 7 * m + 114) % 31) + 1
    return date(anio, mes, dia)


def _lunes(d):
    return d + timedelta(days=(7 - d.weekday()) % 7)


_FESTIVOS = {}


def festivos(anio):
    """Festivos de Colombia (Ley 51 de 1983 'Ley Emiliani' y festivos religiosos según la Pascua)."""
    if anio not in _FESTIVOS:
        p = _pascua(anio)
        fijos = [date(anio, 1, 1), date(anio, 5, 1), date(anio, 7, 20), date(anio, 8, 7), date(anio, 12, 8),
                 date(anio, 12, 25)]
        trasladables = [date(anio, 1, 6), date(anio, 3, 19), date(anio, 6, 29), date(anio, 8, 15),
                        date(anio, 10, 12), date(anio, 11, 1), date(anio, 11, 11)]
        pascuales = [p - timedelta(days=3), p - timedelta(days=2)]  # Jueves y Viernes Santo
        pascuales_lunes = [p + timedelta(days=39), p + timedelta(days=60), p + timedelta(days=68)]  # Ascensión, Corpus, S. Corazón
        _FESTIVOS[anio] = set(fijos + pascuales + [_lunes(d) for d in trasladables + pascuales_lunes])
    return _FESTIVOS[anio]


def es_habil(d):
    return d.weekday() < 5 and d not in festivos(d.year)


def sumar_dias_habiles(fecha, dias):
    """Suma días hábiles: excluye sábados, domingos y festivos de Colombia."""
    actual = fecha
    restantes = dias
    while restantes > 0:
        actual += timedelta(days=1)
        if es_habil(actual):
            restantes -= 1
    return actual


def dias_habiles_entre(desde, hasta):
    n, d = 0, desde
    while d < hasta:
        d += timedelta(days=1)
        if es_habil(d):
            n += 1
    return n


def periodo_anterior(anio, mes):
    return (anio - 1, 12) if mes == 1 else (anio, mes - 1)


MESES = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
         "Septiembre", "Octubre", "Noviembre", "Diciembre"]
