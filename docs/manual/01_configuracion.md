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

## Crear un usuario
1. **Sistema → Usuarios → Nuevo usuario**.
2. Escriba usuario, nombres, correo y contraseña; escoja su dependencia y cargo.
3. Si necesita permisos de otra dependencia (por ejemplo un reemplazo), márquela en «Permisos adicionales».
4. «Administrador del sistema» solo para quien administra SIAA.
5. Para retirar a alguien, desmarque «Activo» (no se borra para conservar la auditoría).

## Auditoría
**Sistema → Auditoría** muestra quién creó, modificó o borró cada registro, con fecha, hora, IP y los datos guardados. Se puede filtrar por usuario, tabla, acción y fechas. También registra los ingresos y salidas del sistema.

## Catálogo de cuentas
**Contabilidad → Plan de cuentas → Cargar / importar catálogo**: escoja el marco y, si tiene el catálogo oficial completo en CSV (código;nombre;naturaleza), adjúntelo. Marque «Volver a apuntar la contabilización automática» si cambió de marco. El catálogo base debe ser revisado por el contador.

## Cuentas de la contabilización automática
**Contabilidad → Plan de cuentas → Cuentas parametrizadas**: cada proceso (caja, bancos, cartera, ingresos por servicio, retenciones, inventario, nómina…) usa una cuenta. Cámbiela aquí si su catálogo usa otra subcuenta.

## Vigencias fiscales: UVT, salario mínimo y auxilio de transporte
**Contabilidad → Vigencias (UVT)**: cada año registre la UVT (resolución DIAN de noviembre/diciembre), el salario mínimo, el auxilio de transporte y las horas laborales del mes. Las retenciones y la nómina usan estos valores.
