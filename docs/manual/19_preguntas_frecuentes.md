# Preguntas frecuentes y solución de problemas

## No puedo entrar a SIAA desde mi computador
Revise que el servidor esté encendido y con la ventana de SIAA abierta, y que su computador esté conectado a la red de la oficina. Si la dirección del servidor cambió, vuelva a ejecutar el instalador en su computador, escoja la opción 2 y escriba la dirección nueva.

## Dice «Sin conexión» abajo en el menú
No hay internet en el servidor. Puede seguir trabajando; los cambios se suben solos cuando vuelva.

## Olvidé mi contraseña
Pida al administrador que la cambie en Sistema → Usuarios.

## No veo una opción del menú
Primero baje con la rueda del ratón sobre el menú de la izquierda: las últimas opciones (Reportes y Sistema) quedan abajo. Si aun así no la ve, su dependencia no tiene ese permiso o el módulo está apagado. El administrador asigna los permisos en Sistema → Dependencias y permisos y activa los módulos en Sistema → Empresa y parámetros. El administrador ve todos los módulos, también los apagados.

## ¿Los informes de la DIAN y entes de control hay que llenarlos?
No: se arman solos con lo registrado en SIAA al pulsar Descargar. Sí hay que registrar todos los pagos por Tesorería → Cuentas por pagar y tener los terceros completos, y revisar a mano algunos datos antes de presentar. Vea el capítulo «Informes y asistente».

## El instalador pregunta si se puede instalar y no pasa nada
Use el instalador más reciente y cierre las ventanas escondidas del anterior reiniciando el computador. Vea el capítulo «Instalar SIAA en la empresa».

## Un documento electrónico quedó «Rechazado»
Ábralo en Facturación electrónica DIAN, lea el motivo, corrija el dato (en el suscriptor o tercero), pulse Regenerar y luego Enviar ahora.

## La factura se imprime corrida en el preimpreso
Use la corrección horizontal o vertical del formato y verifique que imprime en «Tamaño real» (100 %).

## El servidor se dañó
Instale SIAA en otro computador siguiendo el capítulo de instalación: la información se descarga sola desde la nube. También puede restaurar la última copia de `SIAA_Archivos\respaldos`.

## Un celular no envía las lecturas
Revise que tenga internet; las lecturas quedan guardadas en el celular hasta que haya señal. El contador de la app dice cuántas faltan por enviar.

## El asistente no responde
Si dice que no hay motor, configure Claude (Sistema → Conectar asistente) o inicie Ollama en el servidor. Si Claude responde «sin saldo», recargue en la consola de Anthropic.
