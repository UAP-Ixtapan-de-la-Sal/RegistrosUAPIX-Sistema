> Actualización del 23/12/2026: las clases agendadas y manuales preparan listas persistentes y usan validación y entrada individual. La consulta de salida acepta cuenta, folio o nombre y apellidos de visitante, devuelve las actividades activas de una identidad externa única y rechaza homónimos sin revelar sus registros. El estado de clases abajo se contrastó con las vistas y rutas vigentes; quedan pendientes las verificaciones de navegador indicadas al final. Véase [listas y recicladores](db_recicladores.md) para el contrato de listas.

# Sala de Cómputo · Backend de entradas y salidas

Revisión del 23 de diciembre de 2026. Alcance del autoservicio de Sala de Cómputo. Este documento recoge el estado del código, los pendientes y las pruebas de aceptación.

## 1. Qué funciona y qué bloquea cada flujo

| Flujo | Disponible hoy | Pendiente principal |
| --- | --- | --- |
| Visita | Consulta y entrada de alumnos o personal, con equipo opcional; 7 dígitos para alumnos y hasta 20 para cuentas numéricas de personal | Cerrar visitas vencidas de días anteriores |
| Clase agendada | Consulta de clase y lista efectiva persistente; validación, entrada individual, recuperación de estado y equipo | Verificar en navegador la persistencia y el recorrido completo de entrada individual |
| Clase manual | Crea una sesión `Clase` persistente, guarda su lista efectiva y utiliza la entrada individual | Verificar en navegador la preparación, recuperación y entrada de alumnos |
| Taller o evento | Entrada externa a una o varias actividades. Institución opcional | Verificar duplicados de manera concurrente y decidir la liberación del equipo si se cierran actividades parcialmente |
| Salida | Consulta de hoy por cuenta de alumno o personal, folio o nombre completo de visitante. Cierre por identificador | Validar pertenencia del titular y los registros en servidor al cerrar |
| Cierre automático | Comando de Django para clases y eventos | Verificar programación y ejecución real en el servidor |

**Salida de visitante externo.** La interfaz ya no muestra ni solicita folios. Permite escribir nombre y apellidos, consulta entradas activas exactas del día y muestra varias actividades de un único titular para seleccionar cuáles cerrar. Si el nombre corresponde a más de un titular, devuelve conflicto sin exponer los registros y orienta al visitante a solicitar apoyo. La coincidencia por nombre no acredita identidad. Ver [recarga, navegación y bloqueo del autoservicio](autoservicio_recarga_y_navegacion.md).

## 2. Servicios actuales que deben conservarse

Rutas relativas a `sala-computo/`. Véanse [rutas](../inicio/urls.py), [vistas](../inicio/views.py), [modelos](../inicio/models.py) y [formulario de autoservicio](../inicio/templates/inicio/Sala_Computo/registro_panel.html).

| Método y ruta | Comportamiento actual |
| --- | --- |
| GET `buscar-alumno/` | Busca la matrícula y el perfil de alumno. Devuelve identidad y nombre |
| GET `equipos-disponibles/` | Devuelve equipos disponibles. La disponibilidad se vuelve a comprobar al guardar |
| GET `clases-registro/`, `buscar-clases-registro/`, `alumnos-clase/` | Consulta clases y lista del grupo o lista personalizada de la sesión |
| GET `buscar-docente/`, `catalogos-clase/`, `alumnos-clase-manual/` | Alimenta la captura manual, sin crear una sesión por consultarla |
| GET `eventos-registro/` | Devuelve actividades de hoy dentro de su horario |
| POST `registrar-entrada/` | Acepta `tipo=visita` con `persona_id` o `tipo=evento` con nombre, apellidos y uno o más `evento_id`. Equipo opcional |
| POST `validar-entrada-clase/` | Valida clase activa, alumno, cuenta y pertenencia a la lista efectiva; devuelve el estado persistido si ya se registró |
| POST `registrar-asistencia/` | Confirma la entrada de un alumno para una clase, valida de nuevo identidad, pertenencia, sesión activa y equipo, y guarda asistencia y registro vinculados |
| POST `registrar-clase-manual/` | Prepara de forma idempotente una clase manual persistente y guarda su lista inicial; todavía no registra asistencias |
| GET `buscar-salida/` | Acepta cuenta de alumno (7 dígitos), cuenta de personal (hasta 20 dígitos), folio o nombre y apellidos completos de visitante. Filtra por Sala, fecha local de hoy y salida nula; devuelve todos los registros de un externo único y 409 si hay homónimos |
| POST `registrar-salida/` | Acepta una entrada individual o una lista `cierres`; valida tokens firmados, bloquea equipos y registros en orden, y cierra toda la selección dentro de una transacción |

El folio visible anteriormente como `R-26` deriva de `Registro.id_registro`. Se debe conservar la clave, las relaciones, el historial y la compatibilidad de los consumidores internos. La salida actualiza esa misma fila. No crear una segunda entrada, borrar el registro ni usar el folio como prueba de identidad. La contraseña para abandonar el kiosco pertenece a otro flujo.

## 3. Prioridad inmediata · Recuperar y finalizar entradas

### Identificación y coincidencias

- [x] `buscar_salida_view` admite `nombre` y `apellidos` completos para visitantes, sin exigir institución, cuenta ni folio. Mantiene matrícula y compatibilidad por folio; rechaza parámetros incompletos o contradictorios.
- [x] Entrada y salida comparten la normalización Unicode, mayúsculas y acentos; la búsqueda de salida también colapsa espacios. La coincidencia es exacta y no devuelve listados parciales.
- [x] La consulta solo usa entradas activas de Sala de Cómputo del día local. Distingue múltiples actividades de un mismo `externo_id` de distintos titulares con el mismo nombre. Para matrícula y folio conserva el conflicto si encuentra múltiples registros.
- [x] Si hay homónimos, devuelve conflicto genérico sin datos de terceros ni institución. El visitante debe solicitar verificación al encargado; un nombre coincidente no acredita identidad.
- [x] La búsqueda por nombre devuelve todas las actividades activas del externo único. No relaja las reglas que impiden abrir otra visita o clase si el alumno ya tiene una sesión activa.

### Datos para las tarjetas

- [x] Consulta las relaciones de persona, externo, equipo, clase, materia y evento. Devuelve nombre, cuenta solo cuando corresponde y colección de registros; conserva los campos de compatibilidad para respuesta única.
- [x] Devuelve tipo y motivo diferenciados, con materia/grupo o nombre del evento cuando corresponda.
- [x] Devuelve hora de entrada, equipo opcional, horario programado y el indicador de salida anticipada calculado con la hora del servidor. El aviso no modifica asistencia.
- [x] Distingue captura inválida, entrada inexistente e identidad ambigua sin mostrar identificadores internos en avisos.

Ejemplo de respuesta para una persona externa única con dos actividades. Los valores son ficticios.

```json
{
  "encontrado": true,
  "nombre": "Ana López",
  "cuenta": "",
  "registros": [
    {
      "registro_id": 26,
      "tipo": "Evento",
      "motivo_uso": "Visita",
      "actividad": "Taller de hojas de cálculo",
      "hora_inicio": "09:00",
      "hora_fin": "11:00",
      "entrada": "09:15",
      "equipo": "PC-05",
      "salida_anticipada": true
    },
    {
      "registro_id": 27,
      "tipo": "Evento",
      "motivo_uso": "Visita",
      "actividad": "Taller de presentaciones",
      "hora_inicio": "09:00",
      "hora_fin": "10:00",
      "entrada": "09:15",
      "equipo": "Sin equipo",
      "salida_anticipada": true
    }
  ]
}
```

### Confirmación y cierre

- [x] Vincular cada cierre al resultado de la búsqueda con un token firmado de corta duración, asociado al registro, titular, módulo y fecha. El servidor verifica el token y vuelve a comprobar que la entrada siga vigente antes de cerrarla; cambiar el `registro_id` en la petición se rechaza. El token confirma que el registro se devolvió en la búsqueda, pero el nombre por sí solo no acredita la identidad de quien lo presenta.
- [x] Mantener el cierre directo cuando hay una sola entrada y permitir seleccionar actividades cuando hay varias. La cancelación y una selección vacía no escriben datos.
- [x] Procesar las entradas seleccionadas en una sola transacción, bloquear equipos y registros en orden estable, validar todos los tokens y estados antes de escribir, y guardar el historial de cada cierre. Si una entrada ya cambió, se rechaza toda la selección y no se cierra ninguna.
- [ ] Probar envío doble, dos kioscos, respuesta perdida y carrera con el cierre automático. La operación por lote rechaza la selección completa si una entrada ya cambió. No reemplazar una hora de salida existente ni liberar dos veces un equipo. La salida anticipada de una clase conserva la asistencia.
- [x] Conectar la consulta de salida por nombre y apellidos de visitante. La interfaz envía esos campos, limpia resultados anteriores al cambiar la identidad y presenta las actividades devueltas por `buscar_salida_view`. Queda pendiente recorrer en navegador el cierre parcial de varias actividades y verificar el estado después de cada cierre.

## 4. Pendientes por modalidad de entrada

### Visita

- [x] Separar la regla de cuenta por perfil en la visita: alumno, exactamente siete dígitos; personal administrativo o docente, solo números y hasta 20 caracteres. Las cuentas se conservan como texto para no perder ceros iniciales.
- [x] En la búsqueda y al guardar, comprobar que la cuenta exacta y el perfil seleccionado corresponden a la persona. Mantener el bloqueo de sesión duplicada y la comprobación del equipo.
- [x] El comando cierra visitas abiertas de días anteriores a las 23:59:59 de la fecha del registro. Conserva salidas manuales y deja abierta la visita del día actual. Falta verificar que el comando se ejecute automáticamente en el servidor; ese pendiente está en Operación.

### Clase agendada

- [x] La vista de asistencia usa validación y confirmación individual. El servidor valida clase activa, alumno, cuenta, pertenencia a la lista efectiva y disponibilidad del equipo; no confía en la validación del navegador.
- [x] La consulta de clase recupera lista, asistencia, entrada y equipo persistidos. Las entradas confirmadas se reflejan en los contadores y estados de la vista.
- [x] La administración de lista usa autorización de responsable u operador y guarda inclusiones y exclusiones por sesión, sin modificar el grupo académico. Una solicitud pendiente no concede entrada.
- [ ] Probar en navegador la entrada y recuperación tras recargar o abrir otro kiosco; el estado actual se comprobó en código y pruebas locales, no en una prueba interactiva.

### Clase no agendada

- [x] `registrar-clase-manual/` valida docente, carrera, materia, grupo, fecha, horario e integrantes; crea una `Clase` persistente y evita repetir la preparación cuando se reenvían los mismos datos y operación.
- [x] La sesión guarda la lista efectiva y usa la misma validación y confirmación individual que una clase agendada. Preparar la clase no crea asistencias ni entradas.
- [ ] Probar en navegador la preparación, recuperación después de recargar y registro individual; confirmar también el cierre programado de una clase manual.

### Talleres y eventos

- [ ] Resolver la prueba fallida de duplicados con distinta capitalización y acentos. Revisar `_registros_sala_por_externo`, la comparación de institución vacía o nula y el comportamiento por motor. Verificar intentos simultáneos y evitar confundir homónimos con duplicados.
- [x] Conservar una fila por evento y el mismo externo. Si se cierra la actividad que tiene el equipo mientras otra de la misma persona sigue activa, transferir el equipo al registro restante y conservarlo ocupado. Si se cierran todas, liberarlo cuando no quede otra sesión que lo use. Esta compatibilidad cubre registros múltiples existentes; la validación de agenda actual no permite programar talleres traslapados nuevos.
- [ ] Mantener la institución opcional y la validación de vigencia al guardar. No implementar restricciones nuevas de superposición como parte de esta integración. La salida debe tolerar los registros múltiples ya existentes.

## 5. Equipos, operación y auditoría

- [ ] Revisar la coherencia entre `Registro.save()`, `_equipos_disponibles` y el cierre automático. El guardado manual marca el equipo disponible al cerrar. El comando comprueba otras sesiones y el estado del equipo. Probar reasignación, mantenimiento, sesiones anteriores y cierres simultáneos antes de unificar criterios.
- [ ] Verificar en el servidor si hay un programador que ejecute `python manage.py cerrar_sesiones_sala`, su frecuencia, zona horaria, última ejecución y alertas ante fallos. La existencia del [comando](../inicio/management/commands/cerrar_sesiones_sala.py) no acredita su ejecución. Debe respetar salidas manuales y registrar la hora de fin programada aunque se ejecute tarde.
- [ ] Definir permisos de kiosco, docente y encargado para consultas, correcciones y cierres. Limitar búsquedas reiteradas y exposición de datos personales. No registrar nombres, matrículas o comprobantes de identidad innecesarios en URL, trazas o mensajes. Revisar protección CSRF en operaciones de escritura.
- [ ] Conservar identificadores, relaciones, usuario responsable cuando exista e historial. Verificar que reportes y auditoría distingan cierre manual, automático y corrección autorizada sin perder los tiempos originales. No eliminar datos para resolver conflictos.

## 6. Pruebas y criterios de entrega

Ejecutar en el entorno aislado del proyecto desde la raíz. [La configuración de pruebas](../config/settings_test.py) usa SQLite en memoria.

```powershell
.venv\Scripts\python.exe manage.py test inicio.tests.SalaComputoViewTests inicio.test_cierre_sesiones_sala --settings=config.settings_test
```

**Resultado de la revisión del 23/12/2026.** Las 20 pruebas seleccionadas para consultas y entradas del autoservicio pasaron. En la revisión del cierre por lote pasaron seis pruebas dirigidas, incluidas las de éxito, rechazo atómico y conservación del equipo en una actividad restante; en la revisión de cuentas de visita pasaron ocho pruebas dirigidas para ambos perfiles, longitud y registro; en el cierre automático pasaron siete pruebas, incluidas las visitas vencidas, las salidas manuales y el estado de equipos; y en la revisión de talleres pasaron tres pruebas dirigidas de duplicados, taller combinado y horarios consecutivos o traslapados. No se volvió a ejecutar la suite completa. La ejecución completa anterior tuvo 52 pruebas: 43 pasaron, 7 fallaron y 2 terminaron con error; desde entonces se añadieron siete pruebas a esa clase, que ahora tiene 59. La suite completa sigue pendiente de ejecución para conocer su estado actual.

| Prueba | Resultado y seguimiento |
| --- | --- |
| `test_agenda_preparation_saves_effective_rosters_without_attendance`, `test_class_submission_saves_for_unassigned_teacher_and_selected_career`, `test_class_submission_validates_database_catalogs_and_saves` | Esperan redirección sin `?clase_registrada=1`; alinear la expectativa con el resultado actual |
| `test_entry_type_must_be_selected_before_its_form_is_shown` | Busca el selector antiguo `data-register-attendance`; actualizar la expectativa a los controles actuales de entrada individual |
| `test_incident_history_and_export_include_only_sala_reports` | Espera 400, pero la respuesta actual es 200; revisar si cambió el contrato de exportación |
| `test_scheduling_and_editing_an_event_normalizes_external_speaker_names` | La edición requiere autenticación de operador; el test sigue sin iniciar sesión |
| `test_scheduling_forms_use_styled_time_picker_with_native_form_values` | Busca el texto antiguo «Selecciona la hora»; actualizar la expectativa al selector vigente |

Casos que deben quedar cubiertos en pruebas de integración y en el kiosco antes de dar por terminada la integración:

- [ ] Visita con y sin equipo, cuenta inválida, doble envío, salida y reingreso el mismo día.
- [ ] En navegador, probar clase agendada y manual: entrada individual, lista personalizada, incorporación autorizada y recuperación después de recargar o cambiar de kiosco.
- [x] Consulta de externo sin institución, nombres compuestos, acentos/espacios normalizados, homónimos y varias actividades del mismo titular; la búsqueda ambigua no devuelve registros. Validado con pruebas unitarias.
- [ ] Recorrer la consulta y el cierre de visitante externo en navegador; probar cierre parcial y confirmación de homónimos con el encargado.
- [ ] Recorrer en navegador la selección parcial, la cancelación y el error de lote; verificar que, tras volver a buscar, solo aparezcan las entradas que siguen abiertas.
- [ ] Salida anticipada seguida del cierre programado, fin exacto del horario, ejecución tardía, cambio de día y equipo ocupado, reasignado o en mantenimiento.
- [ ] Confirmar persistencia, historial y disponibilidad desde otra sesión. Verificar que no se exponen folios en autoservicio ni se alteran registros de otros módulos.

Fuentes adicionales de comprobación: [pruebas de Sala](../inicio/tests.py), [pruebas de cierre](../inicio/test_cierre_sesiones_sala.py) y [editor de lista](../inicio/static/inicio/js/sala_class_roster.js).
