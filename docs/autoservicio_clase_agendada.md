# Integración pendiente de Autoservicio para clases agendadas

La vista previa usa la lista y los equipos que ya carga la pantalla de asistencia. Permite seleccionar alumnos, asignar equipo, buscar e incorporar alumnos temporalmente. El botón **Revisar selección** muestra lo capturado sin guardar. **Usar registro actual** mantiene disponible el flujo operativo.

- **Asistencia por selección.** El servicio actual de registro exige un estado para cada alumno de la lista. El contrato pendiente debe admitir únicamente los seleccionados, mantener a los demás en la lista y omitir sus registros de entrada. Se debe conservar la asignación opcional de equipo.
- **Verificación de identidad.** El buscador actual devuelve el identificador y el nombre. Para verificar el número de cuenta, la carrera y el grupo de procedencia con datos del servidor, se requiere que el servicio devuelva esos datos. La vista previa muestra la cuenta consultada y marca como no disponibles los datos faltantes.
- **Incorporación a clases recurrentes.** Persistir las incorporaciones confirmadas al guardar y definir su alcance sobre las sesiones futuras. La misma lista debe estar disponible después en **Alumnos incluidos** y **Editar clase**. Se deben conservar el grupo académico original y los registros históricos de asistencia.
- **Correcciones antes del guardado.** El borrador conserva la selección y los equipos de los demás alumnos al buscar, cancelar o quitar una incorporación. La integración debe mantener ese borrador ante errores de guardado.
