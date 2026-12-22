import csv
import datetime
import io
import re
import unicodedata
from decimal import Decimal, InvalidOperation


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


def leer(nombre, contenido, hoja=None):
    """Devuelve (hojas_disponibles, columnas, filas[dict]) de un Excel (.xlsx) o un CSV/TXT."""
    if nombre.lower().endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        hojas = wb.sheetnames
        ws = wb[hoja] if hoja in hojas else wb[hojas[0]]
        crudas = [list(r) for r in ws.iter_rows(values_only=True)]
    else:
        texto = _texto_csv(contenido)
        muestra = texto[:5000]
        delim = max([";", ",", "\t", "|"], key=muestra.count)
        crudas = list(csv.reader(io.StringIO(texto), delimiter=delim))
        hojas = []
    # la fila de encabezados es la primera con al menos dos celdas con texto
    inicio = next((i for i, r in enumerate(crudas) if sum(1 for c in r if str(c or "").strip()) >= 2), 0)
    columnas, vistos = [], {}
    for i, c in enumerate(crudas[inicio] if crudas else []):
        nombre_col = str(c or "").strip() or f"Columna {i + 1}"
        if nombre_col in vistos:
            vistos[nombre_col] += 1
            nombre_col = f"{nombre_col} ({vistos[nombre_col]})"
        vistos.setdefault(nombre_col, 1)
        columnas.append(nombre_col)
    filas = []
    for r in crudas[inicio + 1:]:
        if not any(str(c or "").strip() for c in r):
            continue
        filas.append({col: _limpio(r[i]) if i < len(r) else "" for i, col in enumerate(columnas)})
    return hojas, columnas, filas


def _limpio(v):
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.date().isoformat() if isinstance(v, datetime.datetime) else v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return "" if v is None else str(v).strip()


def numero(v, defecto=None):
    t = str(v or "").strip().replace("$", "").replace(" ", "")
    if not t:
        return defecto
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".") if len(t.split(",")[-1]) != 3 else t.replace(",", "")
    elif t.count(".") > 1 or (len(t.split(".")[-1]) == 3 and len(t) > 4):
        t = t.replace(".", "")  # 1.500.000 → miles con punto
    try:
        return Decimal(t)
    except InvalidOperation:
        raise ValueError(f"'{v}' no es un número")


def fecha(v, defecto=None):
    t = str(v or "").strip()
    if not t:
        return defecto
    t = t.split(" ")[0].split("T")[0]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%m/%d/%Y", "%d/%m/%y"):
        try:
            return datetime.datetime.strptime(t, fmt).date()
        except ValueError:
            pass
    if t.isdigit() and 20000 < int(t) < 80000:  # número de serie de Excel
        return datetime.date(1899, 12, 30) + datetime.timedelta(days=int(t))
    raise ValueError(f"'{v}' no es una fecha")


def si(v, defecto=True):
    t = normalizar(v)
    if not t:
        return defecto
    return t in ("si", "s", "1", "x", "true", "verdadero", "activo", "yes")
