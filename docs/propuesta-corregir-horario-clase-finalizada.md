# Propuesta: corregir una clase agendada y administrar su lista

## Situación actual

Cuando una clase se agenda con una hora equivocada, el operador puede corregirla mientras la sesión no haya finalizado y se cumplan las validaciones actuales. Al pasar la hora de fin registrada, el sistema bloquea la edición, aunque la fecha siga siendo hoy y el docente informe que se equivocó.

Además, en **Clases agendadas → Consultar lista**, el botón **Administrar lista** ya tiene una acción conectada, pero puede aparecer deshabilitado. No falta una ventana de edición: el botón abre el editor existente cuando el sistema informa que la sesión se puede editar. La condición actual lo deshabilita si la sesión finalizó o tiene actividad registrada.

Esto puede impedir corregir, por ejemplo, una clase capturada a las 9:00 cuyo horario real empezaba a las 11:00, o administrar su lista cuando todavía no se registró ningún alumno.

## Regla propuesta para editar clase y horario

El operador debe poder corregir la clase cuando todavía no hay asistencias ni registros de entrada. La regla debe considerar estos momentos:

- **Antes de la hora de inicio:** conservar el flujo actual de edición y sus validaciones.
- **Después de la hora de inicio, pero antes de la hora de fin:** permitir corregir la clase si no hay asistencias ni registros de entrada. La hora corregida puede ser anterior a la hora actual cuando representa el horario real informado por el docente.
- **Después de la hora de fin registrada, durante el mismo día:** permitir la misma corrección si no hay asistencias ni registros de entrada. Esto cubre el caso en que el horario original se capturó mal y el error se reporta tarde.
- **Con una asistencia o un registro de entrada asociado:** bloquear los cambios de fecha u horario para proteger la información generada.

En todos los casos, la hora de fin debe ser posterior a la hora de inicio, se deben conservar las validaciones de docente, carrera, materia y grupo, y el cambio debe quedar en el historial existente.

La excepción para una sesión que ya inició o terminó se limita a corregirla en la misma fecha. No debe permitir mover una sesión finalizada a otro día ni alterar asistencias, entradas, equipos o listas como consecuencia automática del cambio.

## Botón y vista que requieren revisión

La pantalla es **Clases agendadas**, específicamente la ventana **Alumnos incluidos** que se abre con **Consultar lista**. Dentro de esa ventana se encuentra **Administrar lista**.

El botón ya abre el cuadro existente **Administrar lista** después de la autorización requerida. El ajuste necesario es revisar la condición que lo deja deshabilitado para que un operador pueda abrir la administración cuando la sesión no tenga asistencias ni registros de entrada, aunque la hora registrada ya haya pasado. Si sí existen esos registros, debe continuar deshabilitado para proteger la información.

La autorización de operador para administrar la lista se conserva. Esta propuesta no traslada permisos administrativos al botón **Consultar lista** ni elimina la autorización de **Administrar lista**.

## Casos esperados

| Caso | Resultado esperado |
| --- | --- |
| Clase antes de iniciar, sin asistencias ni entradas | Se puede editar conforme a las validaciones actuales. |
| Clase ya iniciada, sin asistencias ni entradas | El operador puede corregir su horario, incluso a una hora de inicio que ya pasó. |
| Hora de fin registrada ya pasó, mismo día y sin asistencias ni entradas | El operador puede corregir el horario real. |
| Clase con una asistencia o registro de entrada | Se bloquea la edición de fecha y horario; se conserva lo registrado. |
| Hora de fin igual o anterior a la hora de inicio | Se rechaza el cambio y se explica el motivo. |
| Usuario sin permiso de operador | Se conserva el bloqueo actual. |
| Operador abre **Consultar lista** en una sesión editable | **Administrar lista** abre la ventana de administración existente y solicita la autorización actual. |
| Operador consulta una sesión con asistencias o entradas | **Administrar lista** permanece deshabilitado y la sesión conserva sus datos. |

## Archivos que probablemente requieren cambios

- `inicio/templates/inicio/Sala_Computo/agenda_programada.html`: vista donde aparecen las clases agendadas y el botón **Consultar lista**.
- `inicio/templates/inicio/Sala_Computo/dialogo_lista_clase.html`: ventana **Alumnos incluidos** y su botón **Administrar lista**.
- `inicio/static/inicio/js/sala_class_roster.js`: habilitación del botón y apertura del editor existente.
- `inicio/views_listas.py`: condición enviada a la vista para indicar si se puede administrar la lista.
- `inicio/templates/inicio/Sala_Computo/editar_agenda.html`: formulario que usa el operador para editar la clase.
- `inicio/forms.py`: validaciones que hoy pueden rechazar una hora ya pasada.
- `inicio/models.py`: validación al guardar la clase, que debe reconocer la corrección permitida sin afectar otros flujos.
- `inicio/views.py`: control del guardado y comprobación de que no existan asistencias ni registros de entrada.
- `inicio/tests.py`: pruebas de los casos permitidos y bloqueados.

## Límites

El cambio debe aplicarse solo a la edición de clases agendadas por un operador. La captura manual y los demás módulos deben conservar su comportamiento. No se propone cambiar la estructura de la base de datos, agregar campos, crear migraciones ni alterar registros de asistencia, entrada, equipo o lista.

## Decisiones que debe confirmar el equipo

Esta propuesta permite corregir en la misma fecha una sesión cuya hora de inicio o fin ya pasó, siempre que no existan asistencias ni registros de entrada. Si se requiere corregir fechas pasadas o sesiones que ya tienen actividad registrada, debe definirse por separado porque puede cambiar la interpretación del historial.
