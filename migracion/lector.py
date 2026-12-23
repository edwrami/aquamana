"""Lectura de los archivos exportados de SIGAM u otro sistema.

Acepta Excel (.xlsx, .xlsm), Excel antiguo (.xls), CSV / TXT (separado por ; , tabulador o |) y ZIP con varios de
ellos. En cada hoja encuentra sola la fila de títulos (aunque arriba haya encabezados de informe), descarta filas de
totales, de pie de página y títulos repetidos entre páginas, y deja cada fila como {columna: texto}.
"""
import csv
import datetime
import io
import re
import unicodedata
import zipfile
from decimal import Decimal, InvalidOperation

MAX_FILAS_TITULO = 40
EXTENSIONES = (".xlsx", ".xlsm", ".xls", ".csv", ".txt", ".zip")


def normalizar(texto):
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", t)


def _texto_csv(contenido):
    for cod in ("utf-8-sig", "cp1252", "latin-1"):  # SIGAM y Excel en Windows suelen exportar en cp1252
        try:
            return contenido.decode(cod)
        except UnicodeDecodeError:
            continue
    return contenido.decode("utf-8", errors="replace")


def _filas_crudas(nombre, contenido):
    """[(hoja, [[celdas]])] del archivo."""
    n = nombre.lower()
    if n.endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        return [(ws.title, [list(r) for r in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]
    if n.endswith(".xls"):
        import xlrd
        wb = xlrd.open_workbook(file_contents=contenido)
        resultado = []
        for sh in wb.sheets():
            filas = []
            for i in range(sh.nrows):
                fila = []
                for c in sh.row(i):
                    if c.ctype == xlrd.XL_CELL_DATE:
                        try:
                            fila.append(xlrd.xldate.xldate_as_datetime(c.value, wb.datemode))
                        except Exception:  # noqa: BLE001
                            fila.append(c.value)
                    else:
                        fila.append(c.value)
                filas.append(fila)
            resultado.append((sh.name, filas))
        return resultado
    texto = _texto_csv(contenido)
    muestra = "\n".join(texto.splitlines()[:50])
    delim = max([";", ",", "\t", "|"], key=muestra.count)
    return [("", list(csv.reader(io.StringIO(texto), delimiter=delim)))]


def _limpio(v):
    if isinstance(v, datetime.datetime):
        return v.date().isoformat() if not (v.hour or v.minute) else v.isoformat(sep=" ", timespec="minutes")
    if isinstance(v, datetime.date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return "" if v is None else re.sub(r"\s+", " ", str(v)).strip()


PIE = re.compile(r"^(sub)?total|^grantotal|^pagina\d|^pag\d|^generado|^impreso|^fechadeimpresion|^firma|"
                 r"^elaboro|^reviso|^registros?\d*$")


def _puntaje_titulos(fila, sinonimos):
    textos = [normalizar(c) for c in fila if _limpio(c)]
    if len(textos) < 2:
        return -1
    conocidos = sum(1 for t in textos if t in sinonimos or any(len(s) > 4 and s in t for s in sinonimos))
    no_numericos = sum(1 for t in textos if t and not t.isdigit())
    return conocidos * 3 + no_numericos - (len(textos) - no_numericos) * 2


def _es_pie(celdas):
    llenas = [c for c in celdas if c]
    if not llenas:
        return True
    return bool(PIE.match(normalizar(llenas[0]))) and len(llenas) <= max(3, len(celdas) // 2)


def hojas(nombre, contenido, sinonimos=frozenset()):
    """Lee todas las hojas. Devuelve [{"archivo", "hoja", "columnas", "filas", "descartadas", "fila_titulos"}]."""
    if nombre.lower().endswith(".zip"):
        salida = []
        with zipfile.ZipFile(io.BytesIO(contenido)) as z:
            for info in z.infolist():
                interno = info.filename.rsplit("/", 1)[-1]
                if info.is_dir() or interno.startswith((".", "~$")) or not interno.lower().endswith(EXTENSIONES[:-1]):
                    continue
                salida += hojas(interno, z.read(info), sinonimos)
        return salida
    salida = []
    for nombre_hoja, crudas in _filas_crudas(nombre, contenido):
        if not any(any(_limpio(c) for c in r) for r in crudas):
            continue
        candidatas = [(i, _puntaje_titulos(r, sinonimos)) for i, r in enumerate(crudas[:MAX_FILAS_TITULO])]
        inicio = max(candidatas, key=lambda x: (x[1], -x[0]))[0] if candidatas else 0
        columnas, vistos = [], {}
        for i, c in enumerate(crudas[inicio]):
            col = _limpio(c) or f"Columna {i + 1}"
            if col in vistos:
                vistos[col] += 1
                col = f"{col} ({vistos[col]})"
            vistos.setdefault(col, 1)
            columnas.append(col)
        while columnas and columnas[-1].startswith("Columna ") and not any(
                len(r) >= len(columnas) and _limpio(r[len(columnas) - 1]) for r in crudas[inicio + 1:]):
            columnas.pop()  # columnas vacías al final
        titulos = [normalizar(c) for c in columnas]
        filas, descartadas = [], 0
        for r in crudas[inicio + 1:]:
            celdas = [_limpio(r[i]) if i < len(r) else "" for i in range(len(columnas))]
            if not any(celdas):
                continue
            if [normalizar(c) for c in celdas] == titulos or _es_pie(celdas):
                descartadas += 1  # título repetido entre páginas, totales o pie de página
                continue
            filas.append(dict(zip(columnas, celdas)))
        if filas:
            salida.append({"archivo": nombre, "hoja": nombre_hoja, "columnas": columnas, "filas": filas,
                           "descartadas": descartadas, "fila_titulos": inicio + 1})
    return salida


def leer(nombre, contenido, hoja=None, sinonimos=frozenset()):
    """Compatibilidad: (nombres_de_hojas, columnas, filas) de una hoja."""
    todas = hojas(nombre, contenido, sinonimos)
    if not todas:
        return [], [], []
    h = next((x for x in todas if x["hoja"] == hoja), todas[0])
    return [x["hoja"] for x in todas if x["hoja"]], h["columnas"], h["filas"]


# ------------------------------------------------------------------------------- conversión de valores
def numero(v, defecto=None):
    t = str(v or "").strip().replace("$", "").replace(" ", "").replace(" ", "")
    if not t or t in ("-", "--"):
        return defecto
    negativo = (t.startswith("(") and t.endswith(")")) or t.endswith("-")
    t = t.strip("()").rstrip("-")
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".") if len(t.split(",")[-1]) != 3 else t.replace(",", "")
    elif t.count(".") > 1 or (len(t.split(".")[-1]) == 3 and len(t) > 4 and not t.startswith("0.")):
        t = t.replace(".", "")  # 1.500.000 → miles con punto
    try:
        d = Decimal(t)
    except InvalidOperation:
        raise ValueError(f"«{v}» no es un número")
    return -d if negativo else d


MESES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "set": 9,
         "oct": 10, "nov": 11, "dic": 12}


def fecha(v, defecto=None):
    t = str(v or "").strip()
    if not t:
        return defecto
    t = t.split("T")[0]
    base = t.split(" ")[0]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d.%m.%Y", "%m/%d/%Y", "%d/%m/%y", "%Y%m%d"):
        try:
            return datetime.datetime.strptime(base, fmt).date()
        except ValueError:
            pass
    m = re.match(r"^(\d{1,2})[\s/-]+([^\d\s/-]{3,})[\s/-]+(\d{4})$", t)  # 15 enero 2026, 15-ENE-2026
    if m and normalizar(m.group(2))[:3] in MESES:
        return datetime.date(int(m.group(3)), MESES[normalizar(m.group(2))[:3]], int(m.group(1)))
    limpio = base[:-2] if base.endswith(".0") else base
    if limpio.isdigit() and 20000 < int(limpio) < 80000:  # número de serie de Excel
        return datetime.date(1899, 12, 30) + datetime.timedelta(days=int(limpio))
    raise ValueError(f"«{v}» no es una fecha (use día/mes/año)")


def periodo(v):
    """(año, mes) de «2026-01», «01/2026», «202601», «Enero 2026», «ENE-26»."""
    t = str(v or "").strip()
    n = normalizar(t)
    m = re.match(r"^([a-z]{3,})(\d{2,4})$", n)
    if m and m.group(1)[:3] in MESES:
        anio = int(m.group(2))
        return (anio + 2000 if anio < 100 else anio), MESES[m.group(1)[:3]]
    digitos = re.sub(r"\D", " ", t).split()
    if len(digitos) == 1 and len(digitos[0]) == 6:
        a, b = int(digitos[0][:4]), int(digitos[0][4:])
        if 1 <= b <= 12:
            return a, b
    if len(digitos) >= 2:
        x, y = digitos[0], digitos[1]
        if len(x) == 4 and 1 <= int(y) <= 12:
            return int(x), int(y)
        if len(y) == 4 and 1 <= int(x) <= 12:
            return int(y), int(x)
    try:
        f = fecha(t)
        return f.year, f.month
    except ValueError:
        raise ValueError(f"«{v}» no es un periodo (use AAAA-MM, por ejemplo 2026-01)")


def si(v, defecto=True):
    t = normalizar(v)
    if not t:
        return defecto
    return t in ("si", "s", "1", "x", "true", "verdadero", "activo", "yes", "y")


def documento(v):
    """Número de documento sin puntos, espacios ni dígito de verificación (900.123.456-7 → 900123456)."""
    t = str(v or "").strip()
    if re.match(r"^\d[\d.\s]*-\s*\d$", t):
        t = t.rsplit("-", 1)[0]
    if t.endswith(".0") and t[:-2].isdigit():  # números que Excel guardó como 12345.0
        t = t[:-2]
    return "".join(c for c in t if c.isalnum()).upper()


ROMANOS = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6}


def estrato(v):
    t = normalizar(v).replace("estrato", "").replace("est", "")
    t = t[1:] if t[:1] == "e" and t[1:].isdigit() else t
    if not t:
        return None
    if t in ROMANOS:
        return ROMANOS[t]
    if t.isdigit() and 1 <= int(t) <= 6:
        return int(t)
    raise ValueError(f"«{v}» no es un estrato (1 a 6)")
