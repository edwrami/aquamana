# Configuración y administración

## Escoger el tipo de empresa
Menú **Sistema → Empresa y parámetros**:
1. **Naturaleza jurídica**: oficial, mixta, privada o comunitaria.
2. **Marco contable**: CGN para empresas (oficiales y mixtas), NIIF plenas, NIIF Pymes, contabilidad simplificada (Grupo 3) o CGN para entidades de gobierno (alcaldías).
3. **Maneja presupuesto público**: activa CDP, registros, obligaciones y pagos presupuestales (obligatorio en oficiales).
4. **Servicios que presta**: acueducto, alcantarillado, aseo. Si marca aseo aparece el menú de aseo.
5. **Condición tributaria**: responsable de IVA, agente de retención, de ReteIVA, de ReteICA, exoneración del art. 114-1 E.T.
6. **Módulos de alcaldía**: predial e industria y comercio, y seguimiento al plan de desarrollo.
Después de cambiar el marco contable cargue el catálogo correspondiente (ver «Catálogo de cuentas»).

## Crear una dependencia y definir qué puede hacer
1. Menú **Sistema → Dependencias y permisos → Nueva dependencia**.
2. Escriba el código (el de la tabla de retención documental), el nombre, de quién depende y el jefe.
3. Marque «Solo ve los documentos de su dependencia» si sus funcionarios no deben ver correspondencia o expedientes de otras áreas.
4. En la matriz, abra cada módulo y marque **Ver, Crear, Modificar/aprobar o Anular**. El cuadro «Todo» marca la fila; «Todo el módulo» marca el módulo completo.
5. Guarde. Todos los funcionarios de la dependencia reciben esos permisos de inmediato.

## Crear un usuario y decidir qué puede trabajar
Solo el administrador crea usuarios, asigna contraseñas y decide qué puede hacer cada uno.
1. **Sistema → Usuarios → Nuevo usuario**.
2. **Datos y contraseña**: usuario, nombres, correo, contraseña, documento, cargo y su **dependencia**. «Administrador del sistema» solo para quien administra SIAA.
3. **Módulos que puede trabajar**: el usuario recibe los permisos de su dependencia (aparecen marcados en gris). Si necesita algo más solo él, márquelo en la matriz (Ver, Crear, Modificar/aprobar, Anular). También puede darle los permisos de otra dependencia completa (por ejemplo, un reemplazo).
4. **Información a la que tiene acceso**: limite lo que ve. Por ejemplo, a un lector márquele solo sus **rutas**; a un cajero, solo su **punto de recaudo**; a un almacenista, solo su **bodega**; a un funcionario de archivo, las **dependencias** cuya correspondencia maneja. Si no marca nada en un grupo, ve todo lo de ese grupo.
5. Si va a tomar lecturas con el celular, marque **Dar acceso a la app Android**.
6. Guarde. Al entrar, el usuario solo ve en el menú sus módulos y, dentro de ellos, solo la información permitida (también en el asistente y en sus respaldos).
7. Para retirar a alguien, desmarque «Activo» (no se borra para conservar la auditoría).

## Qué ve el administrador
El administrador del sistema (el usuario **admin**) y los usuarios del rol **Gerente / Administrador** tienen acceso a todo:
- Ven **todas las dependencias** y **toda la información**, aunque se les marquen rutas, puntos de recaudo, bodegas o dependencias en «Información a la que tiene acceso». Esos límites son solo para los demás funcionarios.
- En Gestión documental ven también la correspondencia de las dependencias marcadas como «solo sus registros».
- En el menú ven **todos los módulos**, también los que están apagados en **Sistema → Empresa y parámetros** (aseo, presupuesto, tributos municipales y planeación). Junto al nombre del módulo aparece la palabra **(apagado)**: solo el administrador lo ve, y los demás funcionarios no. Para que los funcionarios lo usen, actívelo en Empresa y parámetros.
- Cuando se actualiza SIAA y llega un módulo nuevo, el rol Gerente / Administrador recibe sus permisos solo, al arrancar el servidor.
El menú de la izquierda es largo: use la rueda del ratón sobre él, o la barra de la derecha del menú, para bajar hasta las últimas opciones (Reportes y Sistema).

## Auditoría
**Sistema → Auditoría** muestra quién creó, modificó o borró cada registro, con fecha, hora, IP y los datos guardados. Se puede filtrar por usuario, tabla, acción y fechas. También registra los ingresos y salidas del sistema.

## Catálogo de cuentas
**Contabilidad → Plan de cuentas → Cargar / importar catálogo**: escoja el marco y, si tiene el catálogo oficial completo en CSV (código;nombre;naturaleza), adjúntelo. Marque «Volver a apuntar la contabilización automática» si cambió de marco. El catálogo base debe ser revisado por el contador.

## Cuentas de la contabilización automática
**Contabilidad → Plan de cuentas → Cuentas parametrizadas**: cada proceso (caja, bancos, cartera, ingresos por servicio, retenciones, inventario, nómina…) usa una cuenta. Cámbiela aquí si su catálogo usa otra subcuenta.

## Vigencias fiscales: UVT, salario mínimo y auxilio de transporte
**Contabilidad → Vigencias (UVT)**: cada año registre la UVT (resolución DIAN de noviembre/diciembre), el salario mínimo, el auxilio de transporte y las horas laborales del mes. Las retenciones y la nómina usan estos valores.

## Administración (opción avanzada)
**Sistema → Administración** solo la ve el administrador del sistema. Es una pantalla técnica que muestra todas las tablas de SIAA tal como están guardadas. Úsela solo si ERAsoft se lo indica: los cambios que se hacen allí no pasan por las validaciones de las pantallas normales. Para el trabajo diario use siempre las opciones del menú.
