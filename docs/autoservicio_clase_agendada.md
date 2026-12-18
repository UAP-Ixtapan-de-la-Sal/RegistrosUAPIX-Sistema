> Estado al 18/12/2026: los adaptadores de cuenta, entrada individual, recuperación desde la base y administración de listas están conectados al backend. La preparación de integrantes no registra asistencias. Las incorporaciones activas se guardan solo en esa sesión, con autorización del responsable u operador, protegiendo personas registradas. La descripción anterior que sigue abajo es el antecedente de diseño; los contratos vigentes se detallan en [listas y recicladores](db_recicladores.md). Aplicación de 0018/0019 y comprobación funcional pendientes.

# Integración pendiente de Autoservicio para Registro de clase

## Navegación y conservación de entradas

Inicio, Cambiar motivo de entrada y Volver a clases permiten salir directamente durante la consulta. Buscar por nombre, cambiar filtros y consultar alumnos registrados no generan borradores. Si quedan datos por guardar, Cancelar conserva la captura y Descartar cambios permite salir. Ninguna de estas acciones elimina entradas guardadas.

La vista conserva en memoria las entradas confirmadas de cada clase activa durante la navegación en la misma pestaña. Si la consulta devuelve el estado de entrada de un alumno, se muestra el dato del servidor. Las clases manuales son temporales.

**Pendiente de Backend.** Falta integrar el guardado individual y la recuperación por sesión y alumno, incluida la hora de entrada y el equipo asignado. La consulta actual de la lista no devuelve esos estados. Las clases manuales requieren un identificador persistente de sesión. Verificar la recuperación tras recargar la página o abrir otra pestaña cuando estén disponibles estos servicios.

## Administrar lista en ambas modalidades

El acceso está bloqueado hasta integrar la verificación del servidor. El candado y el aviso son indicaciones visuales. La sesión abierta del equipo de Autoservicio no acredita la identidad de quien lo utiliza.

- **Autenticación.** Pedir al responsable que se identifique en cada apertura. Limitar la autorización a esa clase y a una duración breve. Invalidarla al cerrar, cambiar de clase o expirar por inactividad. Retirar los datos privados al terminar.
- **Autorización.** El servidor debe verificar que sea el docente asignado o personal autorizado de Sala de Cómputo para cada lectura, búsqueda y modificación. Denegar cualquier otro acceso, incluso con identificadores manipulados. Registrar responsable, sesión, fecha y cambios.
- **Lista inicial.** Asignar un identificador persistente a la sesión manual. La primera vez, incluir al grupo original completo. El responsable puede excluir a los recicladores e incorporar a otros alumnos solo para esa sesión. En aperturas posteriores recuperar la selección guardada. En clases agendadas respetar la lista personalizada y el alcance de la sesión.
- **Vista privada.** El adaptador pendiente `servicios.autorizarLista` debe verificar la sesión y entregar al editor la autorización explícita, el identificador coincidente, materia, grupo, grupo original e incluidos con identificadores consistentes. La búsqueda privada requiere un adaptador autorizado `buscarAlumno`. Estos adaptadores de presentación no definen rutas nuevas. No alimentar la vista pública con matrículas privadas.
- **Persistencia.** Aplicar cambios queda deshabilitado. Integrar el guardado por sesión, controlar duplicados y ediciones simultáneas, conservar el borrador ante errores y refrescar la lista y los contadores solo tras confirmación. Preservar las entradas, equipos, historial y grupo académico original. No propagar cambios a otras sesiones automáticamente.
- **Identidad del alumno.** Verificar en el servidor que el solicitante sea titular de la cuenta y vincular la prueba a la persona, la sesión y la acción. El nombre y el número de cuenta por sí solos no prueban identidad. Permitir únicamente la entrada propia y la solicitud propia desde «No encuentro mi nombre». Impedir cambios sobre terceros. Una solicitud pendiente no concede acceso a la lista ni registra asistencia. Resolver exclusiones previas con el responsable y mostrar únicamente incorporaciones confirmadas.
