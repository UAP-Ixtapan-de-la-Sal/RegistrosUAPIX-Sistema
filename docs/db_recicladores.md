# Listas de clase y alumnos que recursan

Estado de integración: 18 de diciembre de 2026. Código conectado; comprobación funcional pendiente de aplicar 0018 y 0019. No se han ejecutado migraciones ni pruebas automatizadas durante esta integración.

Un alumno que recursa toma una materia con otro grupo de su misma carrera sin cambiar Persona.grupo ni Persona.carrera. La carrera debe poder comprobarse en Persona y ser consistente con su grupo cuando lo tenga. Se admiten semestres diferentes y alumnos sin grupo con carrera compatible; se rechazan carreras desconocidas o incompatibles.

## Datos y servicios

ProgramacionClase identifica explícitamente una programación mediante UUID. Las clases sin UUID siguen siendo individuales; las coincidencias de horario no identifican una programación.

ListaPersonalizadaClase conserva la composición completa de una sesión. Si no existe, las clases heredadas consultan el grupo; si existe, nunca se sustituye por el grupo, aunque esté vacía o sea inválida. Una nueva lista guardada requiere al menos un Alumno válido. Las nuevas clases se preparan con una instantánea, incluso si incluye al grupo completo.

ReglaListaProgramacion define los integrantes para fechas nuevas. Solo esta sesión conserva las reglas; Esta y las siguientes pendientes reemplaza las listas pendientes alcanzadas y las reglas desde la fecha seleccionada, dentro del mismo UUID. Se conservan sesiones anteriores, realizadas y de otras programaciones. Cada nueva fecha hereda la última regla aplicable, sin sobrescribir una lista existente; una regla sin alumnos compatibles detiene y revierte la operación que crea las fechas.

El procesamiento reside en inicio/services/listas_clase.py. Las vistas consumen sus validaciones, revisiones y bloqueos. Los registros de entrada y asistencia se mantienen separados de preparar o editar integrantes.

## Páginas conectadas

- Agendar: grupo inicial editable, búsqueda por cuenta y validación de carrera; creación atómica de programación, fechas, listas y regla inicial.
- Captura manual: prepara una Clase persistente independiente y su lista; devuelve su identificador real. Una operación repetida con la misma clave y composición recupera la preparación, sin duplicarla.
- Clase agendada o manual guardada: recupera la lista y las entradas confirmadas desde la base, sin depender de datos de presentación del navegador.
- Agenda: Consultar lista permite abrir el mismo editor mediante confirmación del responsable.
- Editar clase: conserva UUID, selección y alcance de integrantes; las nuevas fechas heredan dentro de la transacción que las inserta. Una programación con una sola sesión puede ampliarse.

Los diálogos y controles del diseño se conservan. El enlace del editor anterior redirige a la agenda; su plantilla independiente fue sustituida.

## Autorización e integridad

La cuenta institucional confirma al Docente responsable, con autorización limitada a su clase y programación. El Alumno confirma su propia cuenta para registrar su entrada durante el horario activo. No se crean cuentas, PIN ni contraseñas institucionales. El número de cuenta es el mecanismo acordado y no demuestra posesión de un secreto.

El operador autorizado de Sala o superusuario confirma su contraseña de UsuarioSistema; la sesión del operador en el kiosco no concede por sí misma acceso al editor. El visualizador no recibe permisos de modificación.

Una sesión está activa cuando fecha local es hoy e inicio <= hora actual < fin. Puede editarse su lista, pero no retirarse personas con Registro o Asistencia. Las incorporaciones activas afectan solo esa sesión y no la regla futura. La lista finalizada queda protegida. Se comprueban revisiones y se bloquean programación y clase para coordinar edición y entrada concurrentes.

## Entrada individual y cierre

POST validar-entrada-clase/ comprueba cuenta, pertenencia, carrera, perfil y horario. POST registrar-asistencia/ vuelve a comprobarlos y registra solamente al alumno seleccionado, con equipo opcional bloqueado y validado. Los reintentos de la misma entrada no duplican filas. No se envía una asistencia colectiva ni se generan faltas al preparar una lista.

inicio/services/asistencias_clase.py genera faltas al terminar, de forma idempotente, únicamente para clases con cierre_asistencia_habilitado y lista preparada. Conserva asistencias y entradas existentes; una falta no tiene Registro ni equipo. El indicador vale False para clases anteriores, evitando convertir automáticamente todo el histórico.

cerrar_sesiones_sala conserva el cierre de entradas y liberación de equipos y añade la finalización de listas, incluidas clases sin entradas. Requiere ejecución periódica externa: por ejemplo, cada minuto con el Python del entorno, -B manage.py cerrar_sesiones_sala --settings=config.settings y el directorio del proyecto. No se ha instalado ninguna tarea.

## Migraciones y conservación

0017 permanece intacta y aplicada en la base local. 0018_perfil_administrativo convierte solamente el perfil institucional Administrador a Administrativo, preserva asociaciones e historial y cambia la restricción después de retirar la anterior. 0019_clase_cierre_asistencia_habilitado añade el criterio de cierre y la procedencia manual. Ambas siguen sin aplicar.

Se conservan migraciones históricas, soporte de actualización de esquemas heredados, configuraciones personales, bases y respaldo externo. No se restaura ResultadoUsoEquipoClase ni se modifica limpiar_historial. La gestión de participantes internos de eventos queda fuera del flujo de recicladores.
