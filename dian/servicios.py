"""Armado y envío de documentos electrónicos.

Flujo: SIAA crea el documento (PENDIENTE) al generar la factura, anularla, causar una compra a un no obligado a
facturar o liquidar la nómina. El ciclo de sincronización (cada 30 s, solo con internet) los entrega al conector
configurado. Sin internet quedan en cola y salen al volver la conexión (operación en contingencia: verifique con su
proveedor el plazo máximo de transmisión que exige la DIAN).

Conectores:
- API: envía el JSON a la dirección del proveedor con el token del archivo .env y guarda CUFE/CUDE, QR y XML de
  la respuesta. Cada proveedor publica su propia especificación: la función `adaptar_al_proveedor` es el único
  punto que hay que ajustar con la documentación del proveedor contratado.
- ARCHIVO: deja cada documento en Escritorio/SIAA_Archivos/dian/pendientes para cargarlo en el portal del
  proveedor; las respuestas (JSON con numero, cufe, qr, estado) se dejan en dian/respuestas y SIAA las lee.
"""
import base64
import datetime
import json
import logging
import os
from decimal import Decimal

import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from .models import ConfiguracionDIAN, DocumentoElectronico, Numeracion

log = logging.getLogger("siaa.dian")


class ErrorDIAN(Exception):
    pass


def _d(v):
    return str(Decimal(v or 0).quantize(Decimal("0.01")))


@transaction.atomic
def numerar(tipo, fecha=None):
    fecha = fecha or timezone.localdate()
    n = (Numeracion.objects.select_for_update().filter(tipo=tipo, activa=True, vigente_desde__lte=fecha,
                                                       vigente_hasta__gte=fecha).order_by("vigente_desde").first())
    if not n:
        raise ErrorDIAN(f"No hay numeración vigente para {tipo}. Regístrela en Facturación electrónica → Numeraciones.")
    siguiente = max(n.actual + 1, n.desde)
    if siguiente > n.hasta:
        raise ErrorDIAN(f"Se agotó la numeración {n}. Solicite una nueva resolución a la DIAN.")
    n.actual = siguiente
    n.save(update_fields=["actual"])
    return n, f"{n.prefijo}{siguiente}"


def _emisor():
    from core.models import Empresa
    e = Empresa.get()
    cfg = ConfiguracionDIAN.get()
    nit = "".join(c for c in e.nit.split("-")[0] if c.isdigit())
    dv = e.nit.split("-")[1] if "-" in e.nit else ""
    return {"nit": nit, "dv": dv, "razon_social": e.nombre, "nombre_comercial": e.sigla, "direccion": e.direccion,
            "municipio": e.municipio, "departamento": e.departamento, "telefono": e.telefono, "correo": e.email,
            "responsabilidades": cfg.responsabilidades.split(","), "responsable_iva": e.responsable_iva,
            "codigo_sui": e.codigo_sui}


def construir_servicios(factura):
    """Datos del documento equivalente electrónico SPD (o factura) de un periodo de servicios públicos."""
    s = factura.suscriptor
    lec = factura.lectura
    conceptos = []
    for d in factura.detalles.all():
        servicio = ("ACUEDUCTO" if d.tipo.endswith("_ACU") else "ALCANTARILLADO" if d.tipo.endswith("_ALC")
                    else "ASEO" if "ASE" in d.tipo else "OTROS")
        conceptos.append({"codigo": d.tipo, "descripcion": d.concepto, "servicio": servicio,
                          "cantidad": _d(d.cantidad), "valor_unitario": _d(d.valor_unitario), "valor": _d(d.valor),
                          "impuestos": []})  # los servicios públicos domiciliarios están excluidos de IVA
    return {
        "emisor": _emisor(),
        "adquirente": {"tipo_documento": getattr(s, "tipo_documento", "CC"), "documento": s.numero_documento,
                       "nombre": s.nombre, "direccion": s.direccion, "correo": getattr(s, "email", ""),
                       "telefono": getattr(s, "telefono", "")},
        "suscriptor": {"niu": s.codigo, "uso": s.uso, "estrato": s.estrato, "ruta": s.ruta.codigo if s.ruta_id else "",
                       "direccion_servicio": s.direccion},
        "periodo": {"anio": factura.periodo.anio, "mes": factura.periodo.mes,
                    "desde": str(factura.periodo.fecha_inicio) if hasattr(factura.periodo, "fecha_inicio") else "",
                    "hasta": str(factura.periodo.fecha_fin)},
        "medicion": {"medidor": lec.medidor.serial if lec and lec.medidor_id else "",
                     "lectura_anterior": lec.lectura_anterior if lec else None,
                     "lectura_actual": lec.lectura_actual if lec else None, "consumo_m3": factura.consumo_m3,
                     "tipo_consumo": factura.tipo_consumo},
        "fecha_emision": str(factura.fecha_emision), "fecha_vencimiento": str(factura.fecha_vencimiento),
        "numero_interno": factura.numero, "conceptos": conceptos,
        "totales": {"valor_mes": _d(factura.total_mes), "deuda_anterior": _d(factura.deuda_anterior),
                    "total_pagar": _d(factura.total_pagar), "impuestos": "0.00"},
        "moneda": "COP", "medio_pago": "Contado",
    }


def construir_doc_soporte(cxp):
    t = cxp.tercero
    return {"emisor": _emisor(), "vendedor": {"tipo_documento": t.tipo_documento, "documento": t.documento,
                                              "dv": t.dv, "nombre": t.nombre, "direccion": t.direccion,
                                              "municipio": t.municipio},
            "fecha": str(cxp.fecha), "numero_interno": cxp.numero, "concepto": cxp.descripcion,
            "subtotal": _d(cxp.subtotal), "iva": _d(cxp.iva),
            "retenciones": [{"concepto": r.concepto.nombre, "base": _d(r.base), "tarifa": str(r.tarifa),
                             "valor": _d(r.valor)} for r in cxp.retenciones.select_related("concepto")],
            "total": _d(cxp.total)}


def construir_nomina(liq):
    e, p = liq.empleado, liq.periodo
    return {"empleador": _emisor(),
            "trabajador": {"tipo_documento": e.tercero.tipo_documento, "documento": e.tercero.documento,
                           "nombre": e.tercero.nombre, "cargo": e.cargo, "tipo_contrato": e.tipo_contrato,
                           "salario": _d(e.salario), "fecha_ingreso": str(e.fecha_ingreso)},
            "periodo": {"anio": p.anio, "mes": p.mes, "fecha_pago": str(p.fecha_pago), "dias": str(liq.dias)},
            "devengados": [{"concepto": l.concepto.codigo, "nombre": l.concepto.nombre, "cantidad": str(l.cantidad),
                            "valor": _d(l.valor)} for l in liq.lineas.filter(concepto__tipo="DEVENGO")],
            "deducciones": [{"concepto": l.concepto.codigo, "nombre": l.concepto.nombre, "valor": _d(l.valor)}
                            for l in liq.lineas.filter(concepto__tipo="DEDUCCION")],
            "totales": {"devengado": _d(liq.devengado), "deducido": _d(liq.deducido), "neto": _d(liq.neto)}}


def crear(tipo, contenido, usuario=None, **origen):
    cfg = ConfiguracionDIAN.get()
    if not cfg.activa:
        return None
    numeracion, numero = (None, "")
    if tipo != "NOMINA":
        numeracion, numero = numerar(tipo)
    contenido = {"tipo": tipo, "numero": numero, "ambiente": cfg.ambiente,
                 "resolucion": {"numero": numeracion.resolucion, "fecha": str(numeracion.fecha_resolucion),
                                "prefijo": numeracion.prefijo, "desde": numeracion.desde, "hasta": numeracion.hasta}
                 if numeracion else None, **contenido}
    return DocumentoElectronico.objects.create(tipo=tipo, numero=numero, numeracion=numeracion, contenido=contenido,
                                               creado_por=usuario, **origen)


# --------------------------------------------------------------------------------------------- conectores
def adaptar_al_proveedor(doc):
    """Convierte el documento SIAA al formato del proveedor contratado. Ajuste esta función con la especificación
    del proveedor (cada uno define sus nombres de campos). Por defecto se envía el documento SIAA tal cual."""
    return doc.contenido


def _enviar_api(cfg, doc):
    token = os.environ.get(cfg.variable_token, "")
    if not cfg.url_api or not token:
        raise ErrorDIAN("Falta la dirección del API o el token del proveedor (.env).")
    cab = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    if cfg.usuario_api:
        cab["X-Usuario"] = cfg.usuario_api
    if cfg.test_set_id and cfg.ambiente == "HABILITACION":
        cab["X-TestSetId"] = cfg.test_set_id
    r = requests.post(cfg.url_api.rstrip("/") + "/documentos", json=adaptar_al_proveedor(doc), headers=cab, timeout=60)
    datos = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"texto": r.text[:2000]}
    if r.status_code >= 500:
        raise ConnectionError(f"Proveedor no disponible ({r.status_code})")
    return r.status_code < 300, datos


def _enviar_archivo(doc):
    carpeta = settings.CARPETA_LOCAL / "dian" / "pendientes"
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / f"{doc.tipo}_{doc.numero or doc.pk}.json").write_text(
        json.dumps(adaptar_al_proveedor(doc), ensure_ascii=False, indent=1), encoding="utf-8")
    return True, {"estado": "ENVIADO", "mensaje": f"Archivo dejado en {carpeta}"}


def _aplicar_respuesta(doc, ok, datos):
    doc.respuesta = datos
    doc.intentos += 1
    estado = str(datos.get("estado", "")).upper()
    doc.cufe = datos.get("cufe") or datos.get("cude") or datos.get("cune") or doc.cufe
    doc.qr = datos.get("qr") or datos.get("qr_url") or doc.qr
    if datos.get("xml_base64"):
        doc.xml.save(f"{doc.tipo}_{doc.numero}.xml", ContentFile(base64.b64decode(datos["xml_base64"])), save=False)
    doc.mensajes = "\n".join(str(m) for m in (datos.get("mensajes") or datos.get("errores") or [])) or \
        datos.get("mensaje", "")
    if not ok or estado in ("RECHAZADO", "ERROR"):
        doc.estado = "RECHAZADO" if estado == "RECHAZADO" or ok is False else "ERROR"
    elif estado in ("ACEPTADO", "VALIDADO", "APROBADO") or doc.cufe and estado != "ENVIADO":
        doc.estado, doc.validado = "ACEPTADO", timezone.now()
    else:
        doc.estado = "ENVIADO"
    doc.enviado = doc.enviado or timezone.now()
    doc.save()


def enviar(doc):
    cfg = ConfiguracionDIAN.get()
    if cfg.modo == "API":
        ok, datos = _enviar_api(cfg, doc)
    elif cfg.modo == "ARCHIVO":
        ok, datos = _enviar_archivo(doc)
    else:
        return doc
    _aplicar_respuesta(doc, ok, datos)
    return doc


def leer_respuestas():
    """Modo ARCHIVO: lee las respuestas que el proveedor devolvió (JSON) en dian/respuestas."""
    carpeta = settings.CARPETA_LOCAL / "dian" / "respuestas"
    if not carpeta.exists():
        return 0
    n = 0
    for f in carpeta.glob("*.json"):
        try:
            datos = json.loads(f.read_text(encoding="utf-8"))
            doc = DocumentoElectronico.objects.filter(numero=datos.get("numero")).first()
            if doc:
                _aplicar_respuesta(doc, True, datos)
                f.rename(f.with_suffix(".procesado"))
                n += 1
        except Exception as e:  # noqa: BLE001
            log.warning("Respuesta DIAN ilegible %s: %s", f, e)
    return n


def enviar_pendientes(alias="nube"):
    """Lo llama el ciclo de sincronización cuando hay internet."""
    cfg = ConfiguracionDIAN.get()
    if not cfg.activa:
        return 0
    n = 0
    for doc in DocumentoElectronico.objects.filter(estado__in=["PENDIENTE", "ERROR"], intentos__lt=10).order_by("id")[:100]:
        try:
            if not doc.contenido:
                continue  # sin datos: debe regenerarse desde la bandeja
            if not doc.numero and doc.tipo != "NOMINA":
                doc.numeracion, doc.numero = numerar(doc.tipo)
                doc.contenido["numero"] = doc.numero
                doc.save()
            enviar(doc)
            n += 1
        except ConnectionError:
            break  # sin conexión con el proveedor: se reintenta en el siguiente ciclo
        except Exception as e:  # noqa: BLE001
            doc.intentos += 1
            doc.estado, doc.mensajes = "ERROR", str(e)[:2000]
            doc.save(update_fields=["intentos", "estado", "mensajes"])
    if cfg.modo == "ARCHIVO":
        n += leer_respuestas()
    return n
