"""Revisión del sistema: SIAA se anticipa a los problemas y avisa qué falta o qué está vencido, con el enlace para
corregirlo. Cada revisión es independiente: si una falla, no afecta a las demás ni a la pantalla.

Niveles: «danger» (impide trabajar o hay un plazo legal vencido), «warning» (conviene corregir pronto),
«info» (para tener en cuenta). Solo se revisan los módulos que el usuario puede ver.
"""
import datetime
import logging

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

log = logging.getLogger("siaa.diagnostico")
REVISIONES = {}  # módulo -> [(app que debe poder ver el usuario, función)]


def revision(modulo, app=None):
    def registrar(funcion):
        REVISIONES.setdefault(modulo, []).append((app or modulo, funcion))
        return funcion
    return registrar


def aviso(nivel, texto, url=""):
    return {"nivel": nivel, "texto": texto, "url": url}


def _hoy():
    return timezone.localdate()


# ------------------------------------------------------------------------------------------- sistema
@revision("sistema", "core")
def _empresa():
    from core.models import Empresa
    e = Empresa.get()
    if not e.nit or e.nit.startswith("900.000.000"):
        yield aviso("warning", "El NIT de la empresa es el de ejemplo: cámbielo antes de facturar o reportar.",
                    "/configuracion/empresa/")


@revision("sistema", "core")
def _licencia():
    from core.licencia import estado
    e = estado()
    if e["estado"] == "POR_VENCER":
        yield aviso("warning", f"La licencia de SIAA vence en {e['dias']} días: comuníquese con ERAsoft.", "/licencia/")


@revision("sistema", "core")
def _sincronizacion():
    if getattr(settings, "SIAA_MODO", "") != "servidor":
        return
    from sincronizacion.models import Estado
    ultimo = Estado.leer("ultimo_ok", "")
    if not ultimo:
        yield aviso("danger", "El servidor nunca se ha sincronizado con la nube: lo de la versión web y de las apps no "
                              "llega a la oficina. Revise la conexión (dirección «Session pooler» de Supabase).",
                    "/sincronizacion/")
        return
    try:
        horas = (datetime.datetime.now() - datetime.datetime.fromisoformat(ultimo)).total_seconds() / 3600
    except ValueError:
        return
    if horas > 24:
        yield aviso("danger", f"Hace {int(horas // 24)} día(s) que el servidor no se sincroniza con la nube.",
                    "/sincronizacion/")


@revision("sistema", "core")
def _respaldos():
    from core.models import RespaldoCompleto
    ultimo = RespaldoCompleto.objects.filter(estado="OK").order_by("-fecha").first()
    if not ultimo:
        yield aviso("warning", "No hay ningún respaldo completo de la información. Programe uno diario.",
                    "/sistema/respaldos/")
    elif (timezone.now() - ultimo.fecha).days >= 3:
        yield aviso("warning", f"El último respaldo completo es de hace {(timezone.now() - ultimo.fecha).days} días.",
                    "/sistema/respaldos/")


# ------------------------------------------------------------------------------------------- roles y usuarios
@revision("roles", "auth")
def _usuarios_sin_rol():
    from django.contrib.auth.models import User
    sin = (User.objects.filter(is_active=True, is_superuser=False, groups=None, user_permissions=None)
           .exclude(recoleccion__isnull=False).count())
    if sin:
        yield aviso("warning", f"{sin} usuario(s) activos no tienen dependencia ni rol: no ven ningún módulo.",
                    "/configuracion/usuarios/")


@revision("roles", "auth")
def _dependencias_sin_permisos():
    from core.models import Dependencia
    for d in Dependencia.objects.filter(activa=True).select_related("grupo")[:200]:
        if d.grupo_id and not d.grupo.permissions.exists():
            yield aviso("info", f"La dependencia «{d.nombre}» no tiene permisos: sus funcionarios no verán nada.",
                        f"/configuracion/dependencias/{d.pk}/")


# ------------------------------------------------------------------------------------------- comercial
@revision("comercial", "suscriptores")
def _residenciales_sin_estrato():
    from suscriptores.models import Suscriptor
    n = Suscriptor.objects.filter(uso="RESIDENCIAL", estrato__isnull=True,
                                  estado__in=Suscriptor.ESTADOS_FACTURABLES).count()
    if n:
        yield aviso("danger", f"{n} suscriptor(es) residenciales sin estrato: no se pueden facturar.",
                    "/suscriptores/suscriptor/?uso=RESIDENCIAL")


@revision("tarifas")
def _tarifas_faltantes():
    from suscriptores.models import Suscriptor
    from tarifas.models import Tarifa
    hoy = _hoy()
    con_tarifa = set(Tarifa.objects.filter(activa=True, vigente_desde__lte=hoy).values_list("uso", "estrato"))
    usados = set(Suscriptor.objects.filter(estado__in=Suscriptor.ESTADOS_FACTURABLES)
                 .values_list("uso", "estrato").distinct())
    faltan = sorted(f"{u.lower()}{f' estrato {e}' if e else ''}" for u, e in usados
                    if (u, e) not in con_tarifa and (u, None) not in con_tarifa)
    if faltan:
        yield aviso("danger", "Falta la tarifa vigente de: " + ", ".join(faltan[:8]) +
                    (" y otros" if len(faltan) > 8 else "") + ". Esos suscriptores no se facturan.", "/tarifas/tarifa/")


@revision("lecturas")
def _lecturas():
    from lecturas.models import Lectura, Periodo
    abiertos = Periodo.objects.filter(estado=Periodo.ABIERTO)
    if not abiertos.exists():
        yield aviso("info", "No hay un periodo de lecturas abierto. Ábralo para empezar a leer.", "/lecturas/periodo/")
        return
    n = Lectura.objects.filter(periodo__in=abiertos, requiere_critica=True, critica_revisada=False).count()
    if n:
        yield aviso("warning", f"{n} lectura(s) en crítica sin revisar: revíselas antes de facturar.",
                    "/lecturas/critica/")


@revision("facturacion")
def _facturacion():
    from lecturas.models import Periodo
    from suscriptores.models import Suscriptor
    p = Periodo.objects.filter(estado=Periodo.FACTURADO).order_by("-anio", "-mes").first()
    if not p:
        return
    activos = Suscriptor.objects.filter(estado__in=Suscriptor.ESTADOS_FACTURABLES).count()
    facturas = p.facturas.exclude(estado="ANULADA").values("suscriptor").distinct().count()
    if activos and facturas < activos:
        yield aviso("warning", f"En {p.nombre} se facturaron {facturas} de {activos} suscriptores activos: revise "
                               "los que faltaron (sin tarifa, sin lectura o con error).", f"/facturacion/resumen/{p.pk}/")


@revision("recaudo")
def _puntos_recaudo():
    from recaudo.models import PuntoRecaudo
    if not PuntoRecaudo.objects.filter(activo=True).exists():
        yield aviso("danger", "No hay puntos de recaudo activos: no se pueden registrar pagos.", "/recaudo/puntorecaudo/")


@revision("cartera")
def _cartera():
    from facturacion.models import Factura
    n = Factura.objects.filter(estado__in=["PENDIENTE", "PARCIAL"], fecha_vencimiento__lt=_hoy()).values(
        "suscriptor").distinct().count()
    if n:
        yield aviso("info", f"{n} suscriptor(es) con facturas vencidas.", "/cartera/morosos/")


# ------------------------------------------------------------------------------------------- PQR y documental
@revision("pqr")
def _pqr():
    from pqr.models import PQR
    hoy = _hoy()
    abiertas = PQR.objects.filter(estado__in=("RADICADA", "EN_TRAMITE"))
    vencidas = abiertas.filter(fecha_vencimiento__lt=hoy).count()
    pronto = abiertas.filter(fecha_vencimiento__gte=hoy, fecha_vencimiento__lte=hoy + datetime.timedelta(days=2)).count()
    if vencidas:
        yield aviso("danger", f"{vencidas} PQR con el plazo vencido: riesgo de silencio administrativo positivo.",
                    "/pqr/pqr/?estado=RADICADA")
    if pronto:
        yield aviso("warning", f"{pronto} PQR vencen en los próximos 2 días.", "/pqr/pqr/")
    sin = abiertas.filter(responsable__isnull=True).count()
    if sin:
        yield aviso("info", f"{sin} PQR sin responsable asignado.", "/pqr/pqr/")


@revision("documental")
def _documental():
    from documental.models import Radicado
    n = Radicado.objects.filter(estado__in=("RADICADO", "ASIGNADO", "EN_TRAMITE"), vencimiento__lt=_hoy()).count()
    if n:
        yield aviso("danger", f"{n} comunicación(es) con el término de respuesta vencido.", "/documental/bandeja/")


# ------------------------------------------------------------------------------------------- operaciones y almacén
@revision("almacen", "operaciones")
def _stock():
    from operaciones.models import Material
    bajos = [m for m in Material.objects.filter(stock_minimo__gt=0)[:500] if m.bajo_minimo]
    if bajos:
        yield aviso("warning", f"{len(bajos)} elemento(s) en el stock mínimo o por debajo: "
                    + ", ".join(m.nombre for m in bajos[:5]) + ("…" if len(bajos) > 5 else ""), "/almacen/existencias/")


# ------------------------------------------------------------------------------------------- financiero
@revision("tesoreria")
def _bancos():
    from tesoreria.models import CuentaBancaria
    if not CuentaBancaria.objects.exists():
        yield aviso("warning", "No hay cuentas bancarias ni cajas: configúrelas antes de pagar o recibir dinero.",
                    "/tesoreria/cuentabancaria/")


@revision("presupuesto")
def _presupuesto():
    from core.models import Empresa
    from presupuesto.models import Rubro
    if Empresa.get().maneja_presupuesto and not Rubro.objects.filter(anio=_hoy().year).exists():
        yield aviso("danger", f"No se ha cargado el presupuesto de {_hoy().year}: no se pueden expedir CDP.",
                    "/presupuesto/importar/")


@revision("contabilidad")
def _vigencia_contable():
    from contabilidad.models import VigenciaFiscal
    if not VigenciaFiscal.objects.filter(anio=_hoy().year).exists():
        yield aviso("danger", f"Falta la vigencia fiscal {_hoy().year} (UVT, salario mínimo y auxilio de transporte): "
                              "no se pueden calcular retenciones ni liquidar nómina.", "/contabilidad/vigenciafiscal/")


@revision("dian")
def _numeracion():
    from dian.models import Numeracion
    hoy = _hoy()
    for n in Numeracion.objects.filter(activa=True):
        if n.vigente_hasta < hoy:
            yield aviso("danger", f"La numeración {n.prefijo} ({n.resolucion}) está vencida desde {n.vigente_hasta:%d/%m/%Y}.",
                        "/dian/numeracion/")
        elif (n.vigente_hasta - hoy).days <= 30:
            yield aviso("warning", f"La numeración {n.prefijo} vence el {n.vigente_hasta:%d/%m/%Y}: solicite una nueva.",
                        "/dian/numeracion/")
        disponibles = n.hasta - max(n.actual, n.desde - 1)
        if disponibles <= 200:
            yield aviso("warning" if disponibles else "danger",
                        f"A la numeración {n.prefijo} le quedan {disponibles} números.", "/dian/numeracion/")


# ------------------------------------------------------------------------------------------- personas
@revision("nomina")
def _nomina():
    from contabilidad.models import VigenciaFiscal
    from nomina.models import Empleado
    v = VigenciaFiscal.objects.filter(anio=_hoy().year).first()
    if not v or not v.smmlv:
        yield aviso("danger", f"Registre el salario mínimo y el auxilio de transporte de {_hoy().year}: sin ellos no se "
                              "puede liquidar la nómina.", "/contabilidad/vigenciafiscal/")
    sin = Empleado.objects.filter(activo=True).filter(eps="").count() + Empleado.objects.filter(
        activo=True, pensionado=False, afp="").count()
    if sin:
        yield aviso("warning", "Hay empleados activos sin EPS o sin fondo de pensiones: la PILA saldría incompleta.",
                    "/nomina/empleado/")


@revision("talento")
def _talento():
    from talento import services
    al = services.alertas()
    if al["sst_reporte"]:
        yield aviso("danger", f"{len(al['sst_reporte'])} accidente(s) de trabajo sin reporte a la ARL (plazo 2 días "
                              "hábiles).", "/talento/")
    vencidos = [c for c in al["contratos"] if c.dias_para_vencer is not None and c.dias_para_vencer < 0]
    if vencidos:
        yield aviso("danger", f"{len(vencidos)} contrato(s) a término fijo vencidos sin terminar ni prorrogar.",
                    "/talento/contrato/")
    if al["por_aprobar"]:
        yield aviso("warning", f"{len(al['por_aprobar'])} solicitud(es) de vacaciones o licencias por aprobar.",
                    "/talento/ausencia/?estado=SOLICITADA")
    if al["sin_nomina"]:
        yield aviso("warning", f"{len(al['sin_nomina'])} ausencia(s) aprobadas sin enviar a la nómina.", "/talento/")


# ------------------------------------------------------------------------------------------- recolección y migración
@revision("recoleccion")
def _recoleccion():
    from recoleccion import push
    from recoleccion.models import PerfilRecoleccion, Vehiculo
    if not push.habilitado():
        yield aviso("warning", "Faltan las claves de avisos (VAPID): los ciudadanos no reciben avisos de camión cerca ni "
                               "de novedades.", "")
    sin = PerfilRecoleccion.objects.filter(tipo="CONDUCTOR", usuario__is_active=True).exclude(
        usuario__vehiculos_recoleccion__activo=True).count()
    if sin:
        yield aviso("warning", f"{sin} conductor(es) sin vehículo activo asignado: no pueden transmitir.",
                    "/recoleccion/vehiculo/")
    if not Vehiculo.objects.filter(activo=True).exists():
        yield aviso("info", "No hay vehículos de recolección activos.", "/recoleccion/vehiculo/nuevo/")


@revision("migracion")
def _migracion():
    from migracion.models import Migracion
    n = Migracion.objects.filter(estado="CON_ERRORES").count()
    if n:
        yield aviso("info", f"{n} carga(s) de migración con filas por corregir.", "/migracion/")


# ------------------------------------------------------------------------------------------- ejecución
SISTEMA = ["sistema", "roles"]


def _puede(usuario, app):
    if app in ("core", "auth"):
        return usuario.is_superuser or usuario.has_module_perms(app)
    return usuario.has_module_perms(app)


def revisar(usuario, modulos=None):
    """Avisos para este usuario (de los módulos que puede ver). Se guardan 5 minutos por usuario y módulo."""
    modulos = modulos or list(REVISIONES)
    salida = []
    for modulo in modulos:
        for app, funcion in REVISIONES.get(modulo, []):
            if not _puede(usuario, app):
                continue
            clave = f"diag:{funcion.__name__}"
            avisos = cache.get(clave)
            if avisos is None:
                try:
                    avisos = list(funcion() or [])
                except Exception as e:  # noqa: BLE001  una revisión nunca debe romper la pantalla
                    log.warning("Revisión %s falló: %s", funcion.__name__, e)
                    avisos = []
                cache.set(clave, avisos, 300)
            salida += avisos
    orden = {"danger": 0, "warning": 1, "info": 2}
    return sorted(salida, key=lambda a: orden.get(a["nivel"], 3))


POR_PANTALLA = {"general": SISTEMA, "configuracion": SISTEMA, "roles": ["roles"], "respaldos": ["sistema"],
                "sincronizacion": ["sistema"], "operaciones": ["almacen"], "aseo": ["tarifas"],
                "informes": ["facturacion", "contabilidad"]}


def para_modulo(usuario, modulo):
    """Avisos que corresponden a la pantalla en que está el usuario."""
    return revisar(usuario, POR_PANTALLA.get(modulo, [modulo]))
