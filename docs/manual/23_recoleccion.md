# Recolección: camiones y ciudadanos

SIAA incluye la app **Recolectores Aquamaná**. Los ciudadanos ven en el mapa dónde va el camión de la basura y reciben un aviso en el celular cuando está a 120, 80, 40 y 20 metros. Los conductores transmiten la ubicación del camión y los empleados de campo, la suya.

Son dos partes separadas que comparten la misma base de datos:

| | Dónde | Quién entra |
|---|---|---|
| **App pública** | La dirección de siempre del Recolector en Railway | Ciudadanos, conductores y empleados de campo |
| **Gestión** | SIAA, menú **Recolección** | El administrador y quien él designe |

Los usuarios externos **nunca llegan a SIAA**. La app pública no tiene ninguna pantalla de SIAA, y si alguien intenta entrar a SIAA con una cuenta de ciudadano, conductor o empleado de campo, SIAA cierra la sesión y le muestra la dirección de la app. A la inversa, las cuentas de SIAA no entran a la app pública: la recolección se maneja desde SIAA.

## Designar a quien maneja la recolección
**Configuración → Usuarios**: asigne al funcionario el rol **«Recolección (camiones y ciudadanos)»**. Con él ve el menú Recolección y nada más de SIAA, salvo que tenga otros roles. Desde **Configuración → Dependencias y permisos** (sección «Recolección y ciudadanos») puede darle solo algunas pantallas, por ejemplo consultar sin poder borrar.

## Menú Recolección en SIAA
- **Mapa en vivo de camiones**: todos los camiones, actualizados cada 5 segundos, con el recorrido en rojo. Tiene filtros por vehículo, conductor y rango de fechas, un punto cercano a una hora exacta, «Buscar y trazar», exportación a Excel, la tabla de ubicaciones con «Ver» y «Ver recorrido» del día, y los comentarios de los ciudadanos.
- **Historial de ubicaciones**: búsqueda por vehículo, conductor, fechas o mes; exportación a Excel y eliminación de los puntos seleccionados.
- **Mapa de empleados**: dónde está cada empleado de campo, con su recorrido, filtros y exportación a Excel.
- **Vehículos**: placa, marca, modelo, capacidad, conductor y si está activo.
- **Usuarios, conductores y empleados**: los ciudadanos se registran solos en la app. Los **conductores** y **empleados de campo** se crean aquí con su número de documento y su contraseña inicial. Desmarque «Puede ingresar» para bloquear a alguien, o «Rastrear ubicación» para que un empleado deje de transmitir.
- **Novedades del servicio**: título, mensaje e imagen. Al crear una novedad publicada, SIAA envía un aviso a todos los celulares suscritos; desmarque «Enviar aviso» si no quiere avisar.
- **Comentarios y calificaciones**: lo que escriben los ciudadanos, de 1 a 5 estrellas; se pueden eliminar.

## Lo que ve cada usuario en la app pública
- **Ciudadano**: se registra con su documento, nombres, dirección, barrio, municipio, teléfono y contraseña. Ve los camiones en el mapa, las novedades, activa los avisos de cercanía, instala la app en el celular, la comparte por WhatsApp y deja comentarios.
- **Conductor**: el mismo mapa y el botón **Transmitir la ubicación de mi vehículo**, que envía la posición cada 7 segundos mientras la pantalla esté abierta.
- **Empleado de campo**: entra directo a **Mi mapa**; con **Iniciar ubicación** envía su posición cada 10 segundos y ve su recorrido.

**App Android**: la web de recolección muestra el botón **Descargar app para Android** en la portada, al iniciar sesión y en el mapa. El APK es un archivo de la propia web de recolección, no se sube ni se descarga desde SIAA. Para publicar una versión nueva, reemplace `static/recoleccion/app/recolectores-aquamana.apk` y vuelva a publicar el servicio. Si el archivo no está, el botón no aparece.

Las direcciones anteriores (`/vehiculos/mapa/`, `/usuarios/login/`, `/usuarios/registro/`, `/empleados/login/`) siguen funcionando. Las apps ya instaladas en los celulares y sus avisos continúan, siempre que se conserven la dirección y las claves de avisos del Recolector.

## Publicar la app en la dirección del Recolector (Railway)
En el servicio del Recolector en Railway:
1. **Settings → Source**: conecte el repositorio de SIAA en lugar del de Recolector.
2. **Variables**: deje las mismas de un servicio web de SIAA (ver «Publicar SIAA en Railway») y agregue:

| Variable | Valor |
|---|---|
| `SIAA_SOLO_RECOLECCION` | `1` |
| `DATABASE_URL` | La conexión **Session pooler** del Supabase **de SIAA** (no la del Recolector) |
| `SIAA_MODO` | `nube` |
| `DJANGO_SECRET_KEY` | Texto aleatorio largo, distinto del de SIAA |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_CLAIMS_SUB` | **Las mismas del Recolector**, para que los avisos ya activados sigan llegando |

3. En el servicio web de SIAA agregue `RECOLECCION_URL` con la dirección de la app (se le muestra a quien intente entrar a SIAA con una cuenta de ciudadano) y las mismas tres variables `VAPID_…`, para que las novedades creadas desde SIAA avisen a los celulares.

Si no tiene las claves del Recolector, genérelas con `python manage.py generar_claves_push`. En ese caso cada ciudadano deberá activar los avisos otra vez.

## Traer los datos del Recolector
Una sola vez, antes de cambiar el servicio de Railway:
1. `python manage.py importar_recolector --simular`: cuenta lo que hay y avisa qué documentos ya existen como usuarios de SIAA (esos no se importan).
2. `python manage.py importar_recolector`: copia usuarios (con su misma contraseña), conductores, empleados de campo, vehículos, el historial de recorridos, novedades, comentarios y suscripciones a avisos.

Por defecto lee la base del Recolector desde `Escritorio/Recolector/.env`; también acepta `--origen` con la dirección de la base. Se puede repetir sin duplicar. Los administradores del Recolector quedan con el rol «Recolección (camiones y ciudadanos)», no como administradores de SIAA. Las imágenes de novedades subidas como archivo no se copian; vuelva a subirlas si las necesita.

## Privacidad
La ubicación de cada ciudadano solo se usa para los avisos de cercanía: no se muestra en ninguna pantalla y no se copia al servidor de la oficina. El ciudadano solo ve la última posición de cada camión, no el historial.
