"""Carga roles, plan de cuentas, parámetros y (opcional) datos de demostración.

Uso:
    python manage.py cargar_demo              # parámetros + datos de demostración
    python manage.py cargar_demo --sin-demo   # solo parametrización (para producción)
"""
import datetime
import random
from decimal import Decimal

from django.contrib.auth.models import Group, Permission, User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from contabilidad.models import CuentaContable
from contabilidad.puc import PUC_BASICO
from core.models import Empresa

APPS = ["core", "suscriptores", "tarifas", "lecturas", "facturacion", "recaudo", "cartera", "pqr",
        "operaciones", "contabilidad", "almacen", "tesoreria", "presupuesto", "aseo", "documental", "nomina", "talento", "recoleccion", "coactivo", "tributos",
        "planeacion", "asistente", "dian", "migracion", "contratacion"]

ROLES = {
    "Gerente / Administrador": [f"{a}.*" for a in APPS],
    "Comercial y facturación": ["suscriptores.*", "aseo.*", "dian.view_*", "dian.change_documentoelectronico", "tarifas.view_*", "lecturas.*", "facturacion.*", "cartera.*",
                                "pqr.view_*", "pqr.add_pqr", "operaciones.view_*", "operaciones.add_ordentrabajo",
                                "recaudo.view_*"],
    "Lector de medidores": ["lecturas.view_*", "lecturas.add_lectura", "lecturas.change_lectura",
                            "suscriptores.view_*"],
    "Tesorería / Caja": ["recaudo.*", "facturacion.view_*", "cartera.*", "suscriptores.view_*", "tesoreria.*",
                         "contabilidad.view_*", "contabilidad.add_tercero", "contabilidad.change_tercero",
                         "presupuesto.view_*", "operaciones.add_ordentrabajo", "operaciones.view_ordentrabajo"],
    "Almacén e inventarios": ["almacen.*", "operaciones.view_material", "operaciones.add_material",
                              "operaciones.change_material", "operaciones.view_movimientoinventario",
                              "operaciones.view_ordentrabajo", "contabilidad.view_tercero", "contabilidad.add_tercero",
                              "tesoreria.view_conceptoretencion", "presupuesto.view_registropresupuestal"],
    "Gestión documental y archivo": ["documental.*", "suscriptores.view_suscriptor", "pqr.view_pqr"],
    "Talento humano y nómina": ["nomina.*", "talento.*", "contabilidad.view_tercero", "contabilidad.add_tercero",
                                "contabilidad.change_tercero", "core.view_dependencia"],
    "Jurídica y cobro coactivo": ["coactivo.*", "contratacion.*", "presupuesto.view_*", "suscriptores.view_*", "facturacion.view_*", "cartera.view_*",
                                  "documental.view_*", "documental.add_radicado", "contabilidad.view_tercero"],
    "Hacienda y tributos": ["tributos.*", "contabilidad.view_tercero", "contabilidad.add_tercero",
                            "tesoreria.view_cuentabancaria", "coactivo.view_proceso"],
    "Recolección (camiones y ciudadanos)": ["recoleccion.*", "core.view_dependencia"],
    "Planeación": ["planeacion.*", "presupuesto.view_*", "core.view_dependencia"],
    "Presupuesto": ["presupuesto.*", "contabilidad.view_tercero", "contabilidad.add_tercero",
                    "tesoreria.view_cuentaporpagar", "tesoreria.view_egreso"],
    "Atención al usuario (PQR)": ["pqr.*", "documental.view_radicado", "documental.add_radicado",
                                  "documental.change_radicado", "documental.view_expediente", "suscriptores.view_*", "suscriptores.change_suscriptor",
                                  "facturacion.view_*", "lecturas.view_*", "operaciones.view_ordentrabajo",
                                  "operaciones.add_ordentrabajo", "recaudo.view_*"],
    "Operaciones y mantenimiento": ["operaciones.*", "suscriptores.view_*", "suscriptores.add_medidor",
                                    "suscriptores.change_medidor", "pqr.view_*", "pqr.change_pqr"],
    "Contabilidad": ["contabilidad.*", "facturacion.view_*", "recaudo.view_*", "cartera.view_*",
                     "suscriptores.view_*", "tesoreria.view_*", "almacen.view_*", "almacen.add_depreciacion",
                     "presupuesto.view_*", "operaciones.view_material", "operaciones.view_movimientoinventario"],
}

USUARIOS_DEMO = [("comercial", "Comercial y facturación", "Laura", "Comercial"),
                 ("lector", "Lector de medidores", "Pedro", "Lector"),
                 ("cajero", "Tesorería / Caja", "Ana", "Cajera"),
                 ("atencion", "Atención al usuario (PQR)", "Carlos", "Atención"),
                 ("tecnico", "Operaciones y mantenimiento", "Jorge", "Técnico"),
                 ("contador", "Contabilidad", "Marta", "Contadora")]

NOMBRES = ["Juan", "María", "Luis", "Ana", "Carlos", "Diana", "Jorge", "Sandra", "Andrés", "Paola", "José",
           "Luz", "Miguel", "Claudia", "Fernando", "Gloria", "Ricardo", "Patricia", "Héctor", "Marta", "Óscar",
           "Adriana", "Julián", "Yolanda", "Camilo", "Rosa", "Diego", "Carmen"]
APELLIDOS = ["Pérez", "Gómez", "Rodríguez", "Martínez", "López", "García", "Hernández", "Ramírez", "Torres",
             "Díaz", "Moreno", "Vargas", "Rojas", "Castro", "Ortiz", "Silva", "Mejía", "Restrepo", "Ospina", "Cárdenas"]


def permisos(patrones):
    resultado = []
    for patron in patrones:
        app, codigo = patron.split(".")
        qs = Permission.objects.filter(content_type__app_label=app)
        if codigo == "*":
            pass
        elif codigo.endswith("*"):
            qs = qs.filter(codename__startswith=codigo[:-1])
        else:
            qs = qs.filter(codename=codigo)
        resultado.extend(qs)
    return resultado


class Command(BaseCommand):
    help = "Carga roles, PUC, parámetros y datos de demostración de SIAA."

    def add_arguments(self, parser):
        parser.add_argument("--sin-demo", action="store_true", help="No cargar datos de demostración.")

    def handle(self, *args, **opts):
        self.parametrizar()
        if opts["sin_demo"]:
            self.stdout.write(self.style.SUCCESS("Parametrización cargada."))
            return
        from suscriptores.models import Suscriptor
        if Suscriptor.objects.exists():
            self.stdout.write(self.style.WARNING("Ya existen suscriptores: no se cargan datos de demostración."))
            return
        random.seed(42)
        with transaction.atomic():
            self.datos_demo()
        self.stdout.write(self.style.SUCCESS("Datos de demostración cargados."))

    # ------------------------------------------------------------------ parametrización
    def parametrizar(self):
        from almacen.models import Bodega, GrupoActivo
        from contabilidad.management.commands.cargar_catalogo import cargar
        from contabilidad.models import VigenciaFiscal
        from contabilidad.services import cuenta
        from tesoreria.semillas import cargar_conceptos

        empresa = Empresa.get()
        for codigo, nombre, nat in PUC_BASICO:
            CuentaContable.objects.get_or_create(codigo=codigo, defaults={"nombre": nombre, "naturaleza": nat})
        cargar(empresa.marco_contable)
        VigenciaFiscal.objects.get_or_create(anio=2026, defaults={
            "uvt": Decimal("52374"), "norma_uvt": "Resolución DIAN 000238 de 2025", "smmlv": Decimal("1750905"),
            "auxilio_transporte": Decimal("249095")})
        cargar_conceptos()
        from documental.semillas import cargar as cargar_documental
        cargar_documental()
        from nomina.services import cargar_conceptos as cargar_conceptos_nomina
        cargar_conceptos_nomina()
        VigenciaFiscal.objects.filter(anio=2026, smmlv=0).update(smmlv=Decimal("1750905"),
                                                                  auxilio_transporte=Decimal("249095"))
        Bodega.principal()
        cgn = empresa.marco_contable == "CGN_EMPRESAS"
        for nombre, vida, dep, cgn_cod, niif_cod in [
                ("Terrenos", 0, False, "1605", "1504"), ("Edificaciones", 600, True, "1640", "1516"),
                ("Plantas, ductos y túneles", 480, True, "1645", "1556"),
                ("Redes de acueducto y alcantarillado", 600, True, "165001", "1556"),
                ("Maquinaria y equipo", 180, True, "1655", "1520"),
                ("Muebles, enseres y equipo de oficina", 120, True, "1665", "1524"),
                ("Equipo de cómputo y comunicación", 60, True, "1670", "1528"),
                ("Equipo de transporte", 120, True, "1675", "1540")]:
            GrupoActivo.objects.get_or_create(nombre=nombre, defaults={
                "vida_util_meses": vida, "depreciable": dep, "cuenta_activo": cuenta(cgn_cod if cgn else niif_cod)})
        from core.models import Dependencia
        for i, (nombre, patrones) in enumerate(ROLES.items(), start=1):
            g, _ = Group.objects.get_or_create(name=nombre)
            g.permissions.add(*permisos(patrones + ["asistente.add_consultaia"]))  # solo agrega permisos
            if not Dependencia.objects.filter(grupo=g).exists():
                codigo = 100 * i
                while Dependencia.objects.filter(codigo=str(codigo)).exists():
                    codigo += 100
                Dependencia.objects.create(codigo=str(codigo), nombre=nombre, grupo=g)
        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "", "admin123", first_name="Administrador")
            self.stdout.write("Usuario administrador: admin / admin123")

    # ------------------------------------------------------------------ demo
    def datos_demo(self):
        from cartera.services import crear_acuerdo
        from facturacion.models import CargoAdicional
        from facturacion.services import generar_periodo
        from lecturas.models import Lectura, Periodo
        from operaciones.models import Material, MovimientoInventario, OrdenTrabajo
        from operaciones.services import ejecutar_orden, generar_suspensiones
        from pqr.models import PQR
        from recaudo.models import PuntoRecaudo
        from recaudo.services import registrar_pago
        from suscriptores.models import Barrio, Medidor, Ruta, Suscriptor
        from tarifas.models import Tarifa
        from cartera.services import morosos

        hoy = timezone.localdate()
        admin = User.objects.get(username="admin")
        e = Empresa.get()
        e.nombre = "Empresa de Servicios Públicos de Acueducto y Alcantarillado de Demostración E.S.P."
        e.sigla, e.nit = "ESP DEMO", "900.123.456-7"
        e.direccion, e.telefono, e.linea_atencion = "Carrera 5 # 10-20, Palacio Municipal", "(601) 555 0101", "116"
        e.municipio, e.departamento = "Villa del Agua", "Cundinamarca"
        e.save()

        usuarios = {}
        for username, rol, nombre, apellido in USUARIOS_DEMO:
            u, creado = User.objects.get_or_create(username=username, defaults={"first_name": nombre, "last_name": apellido})
            if creado:
                u.set_password("demo12345")
                u.save()
            u.groups.add(Group.objects.get(name=rol))
            from core.models import Dependencia, PerfilUsuario
            PerfilUsuario.objects.get_or_create(usuario=u, defaults={
                "dependencia": Dependencia.objects.filter(nombre=rol).first(), "cargo": rol})
            usuarios[username] = u

        barrios = [Barrio.objects.create(nombre=n, sector=s, zona=z) for n, s, z in [
            ("Centro", "Sector 1", "URBANA"), ("San José", "Sector 1", "URBANA"), ("La Esperanza", "Sector 2", "URBANA"),
            ("El Prado", "Sector 2", "URBANA"), ("Villa Nueva", "Sector 3", "URBANA"), ("Los Pinos", "Sector 3", "URBANA"),
            ("Vereda El Salitre", "Rural", "RURAL"), ("Vereda La Palma", "Rural", "RURAL")]]
        rutas = [Ruta.objects.create(codigo=c, nombre=n, ciclo=1, lector=usuarios["lector"]) for c, n in [
            ("R01", "Centro - San José"), ("R02", "La Esperanza - El Prado"), ("R03", "Villa Nueva - Rural")]]

        desde = hoy.replace(year=hoy.year - 1, month=1, day=1)
        porcentajes = {1: -50, 2: -40, 3: -15, 4: 0, 5: 50, 6: 60}
        for estrato, pct in porcentajes.items():
            Tarifa.objects.create(nombre=f"Residencial estrato {estrato}", uso="RESIDENCIAL", estrato=estrato,
                                  vigente_desde=desde, cf_acueducto=Decimal("9850"), m3_acueducto=Decimal("2870"),
                                  cf_alcantarillado=Decimal("5420"), m3_alcantarillado=Decimal("2150"),
                                  porcentaje=Decimal(pct))
        for uso, pct in [("COMERCIAL", 50), ("INDUSTRIAL", 30), ("OFICIAL", 0), ("ESPECIAL", 0)]:
            Tarifa.objects.create(nombre=f"{uso.capitalize()}", uso=uso, vigente_desde=desde,
                                  cf_acueducto=Decimal("9850"), m3_acueducto=Decimal("2870"),
                                  cf_alcantarillado=Decimal("5420"), m3_alcantarillado=Decimal("2150"),
                                  porcentaje=Decimal(pct))

        caja = PuntoRecaudo.objects.create(nombre="Caja principal", tipo="CAJA")
        puntos = [caja,
                  PuntoRecaudo.objects.create(nombre="Banco Agrario", tipo="BANCO", numero_cuenta="4-0012-300456-7"),
                  PuntoRecaudo.objects.create(nombre="Corresponsal bancario", tipo="CORRESPONSAL"),
                  PuntoRecaudo.objects.create(nombre="Pago en línea PSE", tipo="ELECTRONICO")]

        for codigo, nombre, unidad, costo, minimo, cant in [
                ("TUB-PVC-12", "Tubo PVC presión 1/2\" x 6 m", "UND", 18500, 10, 40),
                ("TUB-PVC-3", "Tubo PVC presión 3\" x 6 m", "UND", 98000, 4, 12),
                ("COD-12", "Codo PVC 1/2\"", "UND", 1200, 30, 120), ("UNI-12", "Unión PVC 1/2\"", "UND", 1500, 30, 25),
                ("REG-12", "Registro de corte 1/2\"", "UND", 24000, 10, 18), ("TEF", "Cinta teflón", "UND", 1800, 20, 60),
                ("COL-3", "Collar de derivación 3\" x 1/2\"", "UND", 21000, 8, 15),
                ("CEM", "Cemento gris 50 kg", "BULTO", 32000, 5, 3), ("ARE", "Arena de río", "M3", 85000, 2, 6),
                ("SOL-PVC", "Soldadura líquida PVC 1/4 gal", "UND", 38000, 4, 8)]:
            m = Material.objects.create(codigo=codigo, nombre=nombre, unidad=unidad, costo_unitario=costo,
                                        stock_minimo=minimo)
            MovimientoInventario.objects.create(material=m, tipo="ENTRADA", cantidad=cant, costo_unitario=costo,
                                                documento="FC-PROV-1001", observacion="Inventario inicial")

        # Suscriptores y medidores
        suscriptores = []
        for i in range(1, 43):
            if i <= 34:
                uso, estrato = "RESIDENCIAL", random.choices([1, 2, 3, 4, 5], weights=[30, 35, 20, 10, 5])[0]
            else:
                uso, estrato = random.choice(["COMERCIAL", "COMERCIAL", "COMERCIAL", "INDUSTRIAL", "OFICIAL",
                                              "ESPECIAL"]), None
            ruta = rutas[(i - 1) % 3]
            barrio = random.choice(barrios[:6]) if ruta.codigo != "R03" else random.choice(barrios[4:])
            rural = barrio.zona == "RURAL"
            nombre = f"{random.choice(NOMBRES)} {random.choice(APELLIDOS)} {random.choice(APELLIDOS)}"
            if uso == "COMERCIAL":
                nombre = random.choice(["Tienda", "Panadería", "Restaurante", "Droguería", "Ferretería"]) + f" {random.choice(APELLIDOS)}"
            elif uso == "OFICIAL":
                nombre = "Alcaldía Municipal - Sede administrativa"
            elif uso == "INDUSTRIAL":
                nombre = "Lácteos del Valle S.A.S."
            elif uso == "ESPECIAL":
                nombre = "Institución Educativa Departamental"
            s = Suscriptor.objects.create(
                tipo_documento="NIT" if uso != "RESIDENCIAL" else "CC",
                numero_documento=str(random.randint(10_000_000, 1_100_000_000)), nombre=nombre,
                telefono=f"3{random.randint(100000000, 299999999)}", direccion=f"Calle {random.randint(1, 30)} # {random.randint(1, 40)}-{random.randint(1, 99)}"
                if not rural else f"Finca {random.choice(APELLIDOS)}, km {random.randint(1, 9)}",
                barrio=barrio, ruta=ruta, orden_ruta=i, uso=uso, estrato=estrato,
                servicio_alcantarillado=not rural, fecha_vinculacion=desde - datetime.timedelta(days=random.randint(30, 3000)),
                latitud=Decimal("4.6") + Decimal(random.randint(0, 9999)) / 100000,
                longitud=Decimal("-74.08") + Decimal(random.randint(0, 9999)) / 100000)
            s.base = {"COMERCIAL": 30, "INDUSTRIAL": 120, "OFICIAL": 45, "ESPECIAL": 70}.get(uso, random.randint(8, 24))
            Medidor.objects.create(serial=f"MED-{20000 + i}", marca=random.choice(["Elster", "Itron", "Sensus", "Zenner"]),
                                   suscriptor=s, estado="INSTALADO", lectura_inicial=random.randint(0, 900),
                                   fecha_instalacion=s.fecha_vinculacion,
                                   diametro="1" if uso in ("INDUSTRIAL", "ESPECIAL") else "1/2")
            suscriptores.append(s)
        for j in range(5):
            Medidor.objects.create(serial=f"MED-NUEVO-{j + 1}", marca="Itron", estado="BODEGA")
        malos_pagadores = set(random.sample([s.pk for s in suscriptores], 6))

        # Seis meses de lecturas, facturas y pagos
        meses = []
        a, m = hoy.year, hoy.month
        for _ in range(7):
            meses.append((a, m))
            a, m = (a - 1, 12) if m == 1 else (a, m - 1)
        meses.reverse()  # 6 periodos cerrados + el periodo actual abierto
        lect = {s.pk: s.medidores.first().lectura_inicial for s in suscriptores}
        for idx, (a, m) in enumerate(meses[:-1]):
            p = Periodo.crear(a, m, e.dias_para_pago)
            for s in suscriptores:
                consumo = max(0, int(random.gauss(s.base, s.base * 0.18)))
                novedad, valor = "NORMAL", lect[s.pk] + consumo
                if random.random() < 0.04:
                    novedad, valor = "SIN_ACCESO", None
                lec = Lectura(periodo=p, suscriptor=s, lectura_actual=valor, novedad=novedad, lector=usuarios["lector"],
                              fecha_lectura=timezone.make_aware(datetime.datetime.combine(p.fecha_fin, datetime.time(10))))
                if idx == 0:
                    lec.lectura_anterior = lect[s.pk]
                lec.save()
                if lec.requiere_critica:
                    lec.critica_revisada, lec.requiere_critica = True, False
                    lec.save()
                if valor is not None:
                    lect[s.pk] = valor
            generar_periodo(p, admin)
            if idx < len(meses) - 3:
                p.estado = Periodo.CERRADO
                p.save()
            # Pagos del periodo
            for f in p.facturas.select_related("suscriptor"):
                s = f.suscriptor
                if s.pk in malos_pagadores and random.random() < 0.85:
                    continue
                fecha = min(hoy, f.fecha_emision + datetime.timedelta(days=random.randint(2, 20)))
                if fecha > hoy or (f.fecha_emision > hoy):
                    continue
                if random.random() < 0.12 and idx >= len(meses) - 2:
                    continue  # algunos aún no pagan el último periodo
                valor = s.deuda_total if random.random() < 0.9 else (s.deuda_total * Decimal("0.5")).quantize(Decimal("1"))
                if valor > 0:
                    punto = random.choices(puntos, weights=[45, 25, 20, 10])[0]
                    medio = {"CAJA": "EFECTIVO", "BANCO": "CONSIGNACION", "CORRESPONSAL": "EFECTIVO",
                             "ELECTRONICO": "PSE"}[punto.tipo]
                    if punto.tipo == "CAJA" and random.random() < 0.2:
                        medio = "TARJETA"
                    registrar_pago(s, valor, punto, medio, fecha, f, usuario=usuarios["cajero"])

        # Periodo actual abierto con lecturas parciales (ruta R01) y casos de crítica
        actual = Periodo.crear(*meses[-1], e.dias_para_pago)
        for s in [x for x in suscriptores if x.ruta.codigo == "R01"]:
            consumo = max(0, int(random.gauss(s.base, s.base * 0.15)))
            Lectura.objects.create(periodo=actual, suscriptor=s, lectura_actual=lect[s.pk] + consumo,
                                   lector=usuarios["lector"])
        r2 = [x for x in suscriptores if x.ruta.codigo == "R02"]
        Lectura.objects.create(periodo=actual, suscriptor=r2[0], lectura_actual=lect[r2[0].pk] + r2[0].base * 4,
                               novedad="FUGA", observacion="Fuga visible en el andén", lector=usuarios["lector"])
        Lectura.objects.create(periodo=actual, suscriptor=r2[1], lectura_actual=max(lect[r2[1].pk] - 15, 0),
                               observacion="Posible error de digitación", lector=usuarios["lector"])

        # Suspensiones de morosos: se ejecutan la mitad
        candidatos = list(morosos())
        generar_suspensiones(candidatos, admin)
        for o in OrdenTrabajo.objects.filter(tipo="SUSPENSION")[: max(1, len(candidatos) // 2)]:
            o.tecnico = usuarios["tecnico"]
            o.save()
            ejecutar_orden(o, "Se instaló sello de suspensión en el registro.", usuario=usuarios["tecnico"])

        # Acuerdo de pago para uno de los morosos
        deudores = [s for s in Suscriptor.objects.all() if s.deuda_total > 50000]
        if deudores:
            crear_acuerdo(deudores[-1], 6, Decimal("1.0"), (deudores[-1].deuda_total * Decimal("0.2")).quantize(Decimal("1")), caja,
                          usuario=usuarios["cajero"], observaciones="Acuerdo firmado en ventanilla.")

        # PQR
        casos = [
            ("RECLAMO", "ALTO_CONSUMO", "Solicito revisión del consumo facturado; en el predio viven dos personas.", "RESPONDIDA"),
            ("PETICION", "CAMBIO_DATOS", "Solicito actualizar el nombre del suscriptor por compraventa del inmueble.", "RESPONDIDA"),
            ("QUEJA", "CONTINUIDAD", "Llevamos dos días sin servicio de agua en el sector.", "EN_TRAMITE"),
            ("DENUNCIA", "DANO_RED", "Fuga de agua en la vía frente a la casa.", "RADICADA"),
            ("RECLAMO", "ESTRATO", "El predio figura en estrato 3 y el certificado de planeación indica estrato 2.", "RADICADA"),
            ("PETICION", "ACOMETIDA", "Solicitud de nueva acometida para local comercial.", "EN_TRAMITE"),
            ("QUEJA", "ALCANTARILLADO", "Rebose del alcantarillado en la esquina del parque.", "RADICADA"),
            ("RECLAMO", "MEDIDOR", "El medidor está empañado y no se ve la lectura.", "RESPONDIDA"),
        ]
        for k, (tipo, causal, desc, estado) in enumerate(casos):
            s = random.choice(suscriptores)
            fecha = timezone.now() - datetime.timedelta(days=random.randint(1, 25))
            q = PQR.objects.create(tipo=tipo, causal=causal, medio=random.choice(["PRESENCIAL", "TELEFONICO", "WEB"]),
                                   suscriptor=s, nombre_solicitante=s.nombre, documento_solicitante=s.numero_documento,
                                   telefono=s.telefono, direccion=s.direccion, descripcion=desc,
                                   fecha_radicacion=fecha, estado=estado, responsable=usuarios["atencion"],
                                   radicado_por=usuarios["atencion"])
            if estado == "RESPONDIDA":
                q.respuesta = "Se realizó la visita técnica y se verificó la información. Se procede según lo solicitado."
                q.decision = random.choice(["FAVORABLE", "PARCIAL", "DESFAVORABLE"])
                q.fecha_respuesta = fecha + datetime.timedelta(days=random.randint(3, 12))
                q.save()
            if causal in ("DANO_RED", "ALCANTARILLADO", "CONTINUIDAD"):
                OrdenTrabajo.objects.create(
                    tipo={"DANO_RED": "DANO_ACUEDUCTO", "ALCANTARILLADO": "LIMPIEZA_ALCANTARILLADO",
                          "CONTINUIDAD": "DANO_ACUEDUCTO"}[causal],
                    prioridad="ALTA", suscriptor=s, pqr=q, descripcion=desc, tecnico=usuarios["tecnico"],
                    fecha_programada=hoy + datetime.timedelta(days=1), creada_por=usuarios["atencion"])

        # Orden ejecutada con materiales y cambio de medidor
        s = suscriptores[2]  # ruta R03: aún sin lectura en el periodo abierto
        o = OrdenTrabajo.objects.create(tipo="CAMBIO_MEDIDOR", suscriptor=s, prioridad="MEDIA", tecnico=usuarios["tecnico"],
                                        descripcion="Medidor frenado; se requiere cambio.", creada_por=admin)
        for codigo, cant in [("REG-12", 1), ("TEF", 2), ("UNI-12", 2)]:
            MovimientoInventario.objects.create(material=Material.objects.get(codigo=codigo), tipo="SALIDA",
                                                cantidad=cant, orden=o, documento=o.numero)
        ejecutar_orden(o, "Se retiró el medidor anterior y se instaló uno nuevo.", valor_cobro=Decimal("85000"),
                       medidor=Medidor.objects.get(serial="MED-NUEVO-1"), lectura_inicial=0, usuario=usuarios["tecnico"])
        # Para el periodo abierto la lectura anterior del nuevo medidor es 0
        OrdenTrabajo.objects.create(tipo="MANTENIMIENTO", prioridad="BAJA", direccion="Tanque de almacenamiento principal",
                                    descripcion="Lavado y desinfección semestral del tanque.", creada_por=admin,
                                    fecha_programada=hoy + datetime.timedelta(days=7))
        CargoAdicional.objects.create(suscriptor=suscriptores[5], concepto="Duplicado de factura", valor=Decimal("3500"),
                                      creado_por=admin)
