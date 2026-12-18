> Actualización del 18/12/2026: el editor diseñado ya envía integrantes, revisión y alcance a los servicios compartidos. La edición conserva UUID, protege registros y hereda listas únicamente para fechas nuevas en la misma transacción. La confirmación del docente responsable o del operador precede al guardado; los errores conservan la selección enviada. Los pendientes de listas del documento siguiente son antecedentes, no una segunda implementación por desarrollar. Falta comprobación funcional tras 0018/0019. Véase [contrato vigente](db_recicladores.md).

# Pendientes de integración en Editar clase

- **Horario para la fecha actual.** La regla del margen de cinco minutos para una clase de hoy se sigue evaluando en el servidor. No hay una validación frontend equivalente para clases que pueda reutilizarse sin precisar cómo se obtiene la hora institucional.
- **Docente tras un error de guardado.** El contexto actual contiene el nombre del docente originalmente registrado. Para mostrar el nombre de un docente nuevo en un formulario rechazado, hace falta devolver el nombre correspondiente a la cuenta enviada.
- **Lista de alumnos.** La recuperación y persistencia por sesión o serie siguen pendientes. La vista conserva el estado de información no disponible y el botón Revisar lista deshabilitado.
