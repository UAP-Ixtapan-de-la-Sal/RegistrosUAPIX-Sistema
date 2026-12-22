> Actualización del 18/12/2026: la integración de clases ya prepara listas persistentes y utiliza entrada individual, tanto manual como agendada. Los contratos colectivos y las tareas pendientes sobre clases descritos abajo corresponden al antecedente del 16/12, no al código actualizado. Véase [listas y recicladores](db_recicladores.md) para el contrato vigente. Los pendientes de eventos, visitas y salidas conservan su alcance independiente. Falta aplicar 0018/0019 y comprobar funcionalmente el flujo; no se ejecutaron suites.

# Sala de Cómputo · Backend de entradas y salidas

Revisión del 16 de diciembre de 2026. Alcance del autoservicio de Sala de Cómputo. Este documento recoge el estado del código, los pendientes y las pruebas de aceptación. Las propuestas de integración aún no son servicios disponibles.

## 1. Qué funciona y qué bloquea cada flujo

| Flujo | Disponible hoy | Pendiente principal |
| --- | --- | --- |
| Visita | Consulta de alumno, entrada con equipo opcional y salida por cuenta | Alinear la validación de cuenta y resolver visitas abiertas de días anteriores |
| Clase agendada | Consulta de clase, lista y equipos. Guardado grupal de asistencia | Conectar la entrada individual, recuperar su estado y conciliarla con la lista grupal |
| Clase no agendada | Catálogos, consulta del grupo y vista previa temporal | Crear una sesión persistente y guardar lista, asistencias, entradas y equipos |
| Taller o evento | Entrada externa a una o varias actividades. Institución opcional | Corregir duplicados y habilitar la salida por nombre y apellidos |
| Salida | Consulta de una entrada de hoy por cuenta o folio. Cierre por identificador | Devolver actividades de una misma persona, distinguir homónimos y cerrar solo la selección |
| Cierre automático | Comando de Django para clases y eventos | Verificar programación y ejecución real en el servidor |

**Salida de visitante externo.** La interfaz ya no muestra ni solicita folios. Permite escribir nombre y apellidos y habilita la búsqueda cuando ambos son válidos. Mientras falte la consulta por nombre, el visitante debe acudir al encargado para una salida anticipada. Verificar qué herramienta tiene el encargado para localizar y cerrar la entrada. Ver [recarga, navegación y bloqueo del autoservicio](autoservicio_recarga_y_navegacion.md).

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
| POST `registrar-asistencia/` | Recibe `clase_id` y la lista completa de asistencias. Crea una entrada por presente y ninguna por falta |
| GET `buscar-salida/` | Acepta cuenta o folio. Filtra por Sala, fecha local de hoy y salida nula. Devuelve 404 sin resultados y 409 si hay más de uno |
| POST `registrar-salida/` | Recibe un `registro_id`, bloquea equipo y registro, comprueba vigencia y guarda la hora local de salida |

El folio visible anteriormente como `R-26` deriva de `Registro.id_registro`. Se debe conservar la clave, las relaciones, el historial y la compatibilidad de los consumidores internos. La salida actualiza esa misma fila. No crear una segunda entrada, borrar el registro ni usar el folio como prueba de identidad. La contraseña para abandonar el kiosco pertenece a otro flujo.

## 3. Prioridad inmediata · Recuperar y finalizar entradas

### Identificación y coincidencias

- [ ] Ampliar `buscar_salida_view` para admitir una búsqueda por `nombre` y `apellidos`, ambos obligatorios en la modalidad externa. No exigir institución, cuenta ni folio. Mantener la consulta por matrícula del plantel y la compatibilidad interna por folio. Rechazar parámetros contradictorios o incompletos.
- [ ] Compartir entre entrada y salida la normalización de espacios, mayúsculas, minúsculas y caracteres Unicode. Conservar los nombres originales. Probar nombres compuestos y acentos en SQLite y MySQL. Evitar búsquedas parciales que expongan listas de personas.
- [ ] Filtrar solo entradas activas de Sala de Cómputo y del día local correspondiente. No mezclar personas con externos ni registros de otros módulos. Diferenciar varios registros con el mismo `externo_id` o `persona_id` de varios titulares con nombres coincidentes.
- [ ] Si hay varios titulares posibles, devolver un conflicto sin exponer datos de terceros. Solicitar apoyo del encargado y definir su procedimiento autorizado de verificación. Un nombre coincidente no acredita identidad. No fusionar externos por texto ni escoger el primer resultado.
- [ ] Sustituir el límite de dos resultados y el rechazo general de múltiples filas por la recuperación de las entradas del titular identificado. No relajar las reglas actuales que impiden abrir otra visita o clase si el alumno ya tiene una sesión activa.

### Datos para las tarjetas

- [ ] Consultar las relaciones de persona, externo, equipo, clase, materia y evento. Devolver nombre completo, cuenta solo si corresponde y una colección de registros. Mantener el formato anterior para consumidores que esperan una sola fila o versionar la respuesta.
- [ ] Entregar tipo y motivo diferenciados. Un taller puede tener `tipo_registro=Evento` y `motivo_uso=Visita`. Usar la relación con el evento para identificarlo. Para clase usar `clase.materia.nombre_materia` y para taller `evento.nombre_evento`.
- [ ] Devolver hora de entrada, equipo cuando exista, estado activo y horario programado cuando aplique. Usar la fecha y hora de la sala. Evitar que el reloj local del kiosco determine por sí solo si la salida es anticipada. El aviso es informativo y no modifica la asistencia.
- [ ] Mantener mensajes diferenciados para captura inválida, entrada inexistente, identidad ambigua, sesión ya cerrada y fallo de servicio. No mostrar identificadores internos en notificaciones.

Ejemplo propuesto para una persona externa con dos actividades. Los valores son ficticios. El servidor actual todavía no devuelve esta colección.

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
      "estado": "activo",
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
      "estado": "activo",
      "salida_anticipada": true
    }
  ]
}
```

### Confirmación y cierre

- [ ] Vincular la acción de cierre al titular y a los registros autorizados durante la identificación. Hoy el POST recibe únicamente un identificador. Comprobar en servidor la pertenencia de cada fila, la vigencia, el módulo y la autorización. No confiar en las casillas del navegador.
- [ ] Mantener preseleccionada una entrada única. Para varias, cerrar solo las marcadas, conservar las restantes y volver a consultar su estado. Una selección vacía o una cancelación no escribe datos.
- [ ] Acordar si la selección se procesa completa en una transacción o por registro. Hoy el formulario envía una petición por fila y puede haber éxito parcial. Si se conserva, indicar qué se cerró, refrescar pendientes y reintentar solo lo restante. Si se exige todo o nada, implementar una operación agrupada con bloqueo ordenado y reversión ante conflicto.
- [ ] Probar envío doble, dos kioscos, respuesta perdida y carrera con el cierre automático. No reemplazar una hora de salida existente ni liberar dos veces un equipo. La salida anticipada de una clase conserva la asistencia.
- [ ] Conectar el formulario cuando el servicio esté disponible. Habilitar los campos externos y su validación, sustituir el envío exclusivo de `cuenta`, pasar la colección a `renderExitResults` y limpiar datos ante cambios de identidad. El código actual envuelve una sola respuesta en `[result]`. Reutilizar las confirmaciones y notificaciones existentes.

## 4. Pendientes por modalidad de entrada

### Visita

- [ ] Unificar el criterio de matrícula. El formulario pide siete dígitos y `_es_numero_cuenta` solo exige números. Revisar matrículas históricas y otros consumidores antes de endurecer la validación. Preservar ceros iniciales. No aplicar la longitud de alumnos a docentes.
- [ ] Verificar que la identidad confirmada corresponde a la cuenta consultada al guardar. Conservar la validación del perfil, el bloqueo de sesión duplicada y la comprobación del equipo. Probar sin equipo y con equipo ocupado después de la búsqueda.
- [ ] Definir cómo corrige el encargado una visita olvidada al cambiar el día. La búsqueda ordinaria solo encuentra entradas de hoy y el comando automático no cierra visitas. No inventar una hora de fin ni cerrar visitas anteriores sin una política aprobada.

### Clase agendada

- [ ] Integrar los servicios de validación y confirmación individual de [la vista de asistencia](../inicio/static/inicio/js/sala_scheduled_attendance_preview.js). Validar clase, fecha, horario, alumno, pertenencia, identidad y equipo. Asociar la comprobación a esa sesión y evitar reutilizarla para otra persona.
- [ ] Guardar asistencia, entrada y equipo de manera coherente. Recuperar por sesión y alumno si ya se registró, hora, equipo y estado de salida, incluso después de recargar, cambiar de pestaña o usar otro kiosco. Actualizar pendientes y contadores desde datos persistidos.
- [ ] Conciliar entrada individual con el guardado grupal. Hoy se exige la lista completa y se rechaza la clase si ya existe alguna asistencia. Definir cómo completar pendientes y faltas sin duplicar entradas, sobrescribir salidas o marcar como presente a quien no confirmó.
- [ ] Integrar «No encuentro mi nombre», autorización del responsable, búsqueda privada, incorporaciones, exclusiones y guardado de la lista por sesión. Una solicitud pendiente no concede asistencia. Respetar listas personalizadas y no alterar el grupo académico. Detalle en [autoservicio de clase agendada](autoservicio_clase_agendada.md).

### Clase no agendada

- [ ] Crear o recuperar una sesión persistente con docente autorizado, carrera, materia, grupo, fecha, inicio y fin. Validar coherencia de catálogos y horario en servidor. Evitar crear dos sesiones por reenvío. Definir si se reutiliza `Clase` y cómo identificar su origen sin duplicarla en agenda.
- [ ] Persistir lista inicial y ajustes de esa sesión, incluyendo alumnos adicionales autorizados. Conectar la vista previa al guardado real y compartir las comprobaciones individuales y grupales de clase agendada. Cancelar una vista previa no debe registrar asistencia.
- [ ] Asegurar que cada presente esté vinculado a su clase, asistencia, registro y equipo opcional. Comprobar recuperación posterior, salida anticipada y cierre al final programado. No mostrar éxito antes de confirmar el guardado.

### Talleres y eventos

- [ ] Resolver la prueba fallida de duplicados con distinta capitalización y acentos. Revisar `_registros_sala_por_externo`, la comparación de institución vacía o nula y el comportamiento por motor. Verificar intentos simultáneos y evitar confundir homónimos con duplicados.
- [ ] Conservar una fila por evento y el mismo externo para la selección conjunta. Hoy solo el evento que termina más tarde recibe el equipo. Definir qué debe ocurrir si se cierra primero esa fila y todavía quedan talleres activos. No transferir el equipo, liberar anticipadamente ni cerrar otros registros por suposición.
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

**Resultado al redactar el documento.** De 43 pruebas, 40 pasaron y 3 fallaron. Son resultados previos a cualquier implementación de los pendientes.

| Prueba | Resultado y seguimiento |
| --- | --- |
| `test_event_rejects_the_same_attendee_twice` | Obtuvo 200 en lugar de 409 al repetir un asistente con cambios de mayúsculas en «Gómez», después de su salida. Reproducir también en MySQL aislado antes de atribuir la causa al motor |
| `test_entry_type_must_be_selected_before_its_form_is_shown` | No encontró `list="registro-grupos"`. Contrastar la expectativa con el selector actual |
| `test_scheduling_forms_use_styled_time_picker_with_native_form_values` | No encontró «Selecciona la hora». Revisar el contrato de la interfaz de agenda por separado |

Casos que deben quedar cubiertos en pruebas de integración y en el kiosco antes de dar por terminada la integración:

- [ ] Visita con y sin equipo, cuenta inválida, doble envío, salida y reingreso el mismo día.
- [ ] Clase agendada y manual, presente, falta, alumno adicional, lista personalizada, recarga y conflicto entre guardado grupal e individual.
- [ ] Externo sin institución, nombres compuestos, acentos, homónimos y varias actividades del mismo titular. Ninguna búsqueda ambigua debe permitir cerrar registros.
- [ ] Selección parcial, cancelación, error intermedio, reintento y verificación de las filas que permanecen abiertas.
- [ ] Salida anticipada seguida del cierre programado, fin exacto del horario, ejecución tardía, cambio de día y equipo ocupado, reasignado o en mantenimiento.
- [ ] Confirmar persistencia, historial y disponibilidad desde otra sesión. Verificar que no se exponen folios en autoservicio ni se alteran registros de otros módulos.

Fuentes adicionales de comprobación: [pruebas de Sala](../inicio/tests.py), [pruebas de cierre](../inicio/test_cierre_sesiones_sala.py) y [editor de lista](../inicio/static/inicio/js/sala_class_roster.js).
