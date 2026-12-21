TRAMITES = [
    ("Derecho de petición en interés general o particular", 15, "Ley 1755 de 2015, art. 14", True),
    ("Petición de documentos e información", 10, "Ley 1755 de 2015, art. 14 num. 1", True),
    ("Consulta", 30, "Ley 1755 de 2015, art. 14 num. 2", True),
    ("Petición entre autoridades", 10, "Ley 1755 de 2015, art. 30", True),
    ("Petición, queja o recurso de servicios públicos", 15, "Ley 142 de 1994, art. 158", True),
    ("Comunicación informativa (no requiere respuesta)", 0, "", False),
]
SERIES = [
    ("100", "Actas", [("01", "Actas de junta directiva"), ("02", "Actas del comité de archivo")]),
    ("200", "Comunicaciones oficiales", [("01", "Comunicaciones recibidas y enviadas")]),
    ("300", "Contratos", [("01", "Contratos de prestación de servicios"), ("02", "Contratos de obra"),
                          ("03", "Contratos de suministro")]),
    ("400", "Historias laborales", [("01", "Historias laborales")]),
    ("500", "Peticiones, quejas y reclamos", [("01", "PQR de usuarios")]),
    ("600", "Comprobantes contables", [("01", "Comprobantes de egreso"), ("02", "Comprobantes de ingreso"),
                                       ("03", "Notas de contabilidad")]),
    ("700", "Historias de usuarios del servicio", [("01", "Expedientes de suscriptores")]),
]


def cargar():
    from .models import Serie, Subserie, TipoTramite

    for nombre, dias, norma, resp in TRAMITES:
        TipoTramite.objects.get_or_create(nombre=nombre, defaults={"dias_habiles": dias, "norma": norma,
                                                                   "requiere_respuesta": resp})
    for cod, nombre, subs in SERIES:
        s, _ = Serie.objects.get_or_create(codigo=cod, defaults={"nombre": nombre})
        for scod, snombre in subs:
            Subserie.objects.get_or_create(serie=s, codigo=scod, defaults={"nombre": snombre})
