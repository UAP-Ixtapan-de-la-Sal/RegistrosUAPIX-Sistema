> Actualización de clases al 18/12/2026: una captura manual guardada tiene identificador real y origen persistente; ya no depende de una clase temporal del navegador. La lista y las entradas confirmadas se consultan de nuevo en el servidor en ambos modos. Los borradores sin guardar siguen usando los controles de descarte del diseño. El registro colectivo o las simulaciones de clases mencionados como antecedentes abajo han sido sustituidos. Los apartados de visitas, eventos y salidas no se amplían en este bloque. Comprobación funcional de clases pendiente de 0018/0019; [contrato vigente](db_recicladores.md).

# Sala de Cómputo · Recarga y navegación del autoservicio

Revisión del 23 de diciembre de 2026. Alcance acordado para el frontend de la pestaña actual.

**Una vez abierto Registros, el único camino previsto al panel administrativo es pulsar Salir y validar la contraseña.** Regresar, cambiar de formulario, terminar un registro o aceptar que se pierda un borrador mantienen al usuario dentro del autoservicio.

## 1. Qué ocurre al navegar

| Acción | Comportamiento esperado |
| --- | --- |
| Abrir Registros | Activar el bloqueo de la pestaña y mostrar las opciones Entrada y Salida. Si el almacenamiento está bloqueado, avisar al operador y evitar iniciar el autoservicio sin protección. |
| Regresar o cambiar de formulario | Si hay datos pendientes, preguntar antes de borrarlos. Seguir editando conserva la vista, los datos y las selecciones. Descartar cambios limpia la captura que se abandona. |
| Recargar con F5 o Ctrl+R | Si hay cambios, solicitar el aviso nativo del navegador. Cancelar mantiene la captura. Al continuar se vuelve a la vista indicada en la tabla siguiente con un formulario limpio. |
| Usar Atrás | Mantener el autoservicio y orientar al usuario hacia Salir. Si se recupera una página del portal que incluye la protección, redirigir a Sala de Cómputo. |
| Volver a la sala sin información de la vista | Si la pestaña conserva el bloqueo, abrir el menú de Entrada y Salida. Nunca usar el panel administrativo como alternativa mientras siga activo el bloqueo. |
| Terminar un registro | Mostrar el resultado, limpiar los datos de la persona y volver al menú de autoservicio. Si quedan salidas activas tras un cierre parcial, conservarlas para continuar. |
| Pulsar Salir | Si hay cambios, pedir confirmación antes de abrir el diálogo de contraseña. Conservar la captura hasta que el servidor autorice la salida. |
| Cancelar la contraseña, recibir un rechazo o perder la conexión | Continuar en autoservicio. Mantener el formulario anterior, borrar la contraseña y permitir reintentar. |
| Recibir autorización de salida | Quitar el bloqueo, limpiar la captura y el estado de navegación, y mostrar el panel administrativo. La siguiente recarga debe permanecer fuera del autoservicio. |

**Regresar** permite moverse dentro de Registros. **Registrar salida** cierra una actividad de la persona. **Salir** permite al operador abandonar el autoservicio. Solo esta última acción requiere la contraseña del operador.

## 2. Qué recuperar en cada vista

La tabla describe el destino tras aceptar una recarga. Recordar la pantalla no equivale a guardar los datos capturados. La aplicación no debe repetir envíos al reconstruir una vista.

| Vista antes de recargar | Vista que se recupera | Qué se necesita al abrirla |
| --- | --- | --- |
| Menú de Registros | Entrada y Salida | Mantener ocultas las herramientas administrativas. |
| Entrada sin motivo elegido | Selector de clase, evento o visita | Esperar la elección del usuario. |
| Entrada de visita | Formulario de visita | Actualizar equipos. Solicitar de nuevo la cuenta y consultar al alumno antes de registrar. |
| Entrada de evento o taller | Formulario de evento | Consultar eventos y equipos disponibles. Dejar vacíos nombre, apellidos e institución y limpiar las selecciones. |
| Clase agendada | Buscar clase, en Clases activas o Próximas clases según la última pestaña | Consultar nuevamente la agenda. Si había una lista abierta, volver al listado de clases y pedir que se seleccione la clase. |
| Captura manual de clase | Captura manual | Descartar los campos que todavía no se guardaron. Si la clase ya se guardó, volver a consultarla desde el servidor con su identificador persistente; no reconstruirla desde datos temporales del navegador. |
| Revisar lista o editar asistencia | Vista de clase correspondiente | Cerrar el diálogo temporal. Consultar otra vez la lista al elegir la clase. Recuperar exclusivamente lo que el servidor devuelva como guardado. |
| Salida de alumno | Alumno del plantel | Limpiar cuenta, resultados y selección. Requerir una cuenta válida de siete dígitos para buscar. |
| Salida de visitante | Visitante externo | Limpiar nombre y apellidos. Mantener Buscar registros deshabilitado hasta que ambos campos sean válidos. |
| Diálogo de contraseña | Pantalla de autoservicio que había detrás | Cerrar el diálogo, mantener el bloqueo y pedir de nuevo la contraseña si se pulsa Salir. |

## 3. Validaciones y mensajes

- **Nombres y apellidos en talleres, eventos y salida de visitantes.** Al escribir o pegar, convertir a mayúsculas sin acentos ni diéresis. Conservar la Ñ y los espacios. Aplicar la misma regla al enviar el registro del taller. Un campo vacío o con solo espacios no cuenta como completo.
- **Salida de visitante externo.** Si hay números o símbolos en cualquiera de los dos campos, mantener la búsqueda bloqueada y explicar qué corregir. Validar ambos campos otra vez antes de buscar.
- **Búsqueda por nombre.** La salida de visitantes consulta nombre y apellidos completos contra las entradas activas del día. La coincidencia normaliza mayúsculas, acentos y espacios; si hay titulares distintos con el mismo nombre, no devuelve sus datos y orienta a solicitar apoyo al encargado. Una coincidencia puede devolver varias actividades activas del mismo visitante para que seleccione cuáles cerrar.
- **Cambios pendientes.** Contar los datos de identificación, equipo elegido, eventos marcados, datos manuales de clase y cambios de asistencia. Consultar una lista o cambiar un filtro por sí solo no debe pedir confirmación. Si se borran todos los cambios, dejar de advertir.
- **Cambio de formulario.** Usar «¿Descartar cambios?» con «Seguir editando» y «Descartar cambios». Si se cancela el cambio entre alumno y visitante, restaurar también la opción marcada.
- **Recarga o cierre de pestaña.** El navegador decide el texto y la disponibilidad del aviso de `beforeunload`. No se puede garantizar un diálogo personalizado ni impedir que se cierre la pestaña.
- **Fallo al consultar.** Mostrar el error en la vista afectada y no presentar resultados anteriores como actuales. La agenda de clases, los eventos y los equipos descartan sus opciones anteriores al iniciar una nueva consulta; si falla la carga de eventos o equipos, la vista ofrece un control para reintentar.

## 4. Dónde se controla y qué falta

| Componente actual | Responsabilidad |
| --- | --- |
| [Sala de Cómputo](../inicio/templates/inicio/Sala_Computo/sala_computo.html) | Activa `sessionStorage['sala.autoservicio']`, gestiona Atrás y da prioridad al autoservicio sobre la agenda administrativa al cargar. |
| [Panel de registros](../inicio/templates/inicio/Sala_Computo/registro_panel.html) | Guarda en `history.state.salaRegistros` la operación, el tipo de entrada, la modalidad y la pestaña de clases. Valida cambios pendientes y retira el bloqueo tras recibir autorización. |
| [Protección compartida](../inicio/templates/inicio/partials/bloqueo_autoservicio.html) | Comprueba el bloqueo al cargar y al recuperar páginas del historial mediante `pageshow`. La incluye `base.html`, por lo que cubre las vistas que extienden esa base; una página independiente que no la incluya queda fuera de esa protección. |

**Datos que no deben persistir en el navegador.** No añadir nombres, cuentas, contraseñas, listas, resultados ni selecciones de equipo al almacenamiento de navegación. El bloqueo es de interfaz en esta pestaña. No protege otras pestañas, accesos directos al servidor ni la manipulación del almacenamiento.

**Actualización de datos.** Al cargar el panel, `loadInitialOptions()` consulta eventos y equipos. Al abrir Buscar clase, `loadClassOptions()` consulta la agenda. El temporizador de clases manuales recalcula su estado con datos locales cada minuto mientras la agenda está visible. Ese cálculo no descarga cambios del servidor.

**Pendientes de integración y experiencia.** Las clases manuales guardadas, sus listas y las entradas confirmadas ya tienen identificador y estado persistentes en el servidor; los borradores no guardados se descartan al recargar. Si se interrumpe un envío, se debe consultar su resultado antes de repetirlo para evitar duplicados. Ver [registro de clases](autoservicio_clase_agendada.md) y [servicios de entradas y salidas](sala-registros.md).

## 5. Pruebas pendientes en navegador

1. Abrir Registros y recargar cada vista de la tabla, primero vacía y luego con datos. Probar cancelar y aceptar. Verificar que el navegador no reponga información de la persona anterior.
2. En la entrada de taller y la salida de visitante, escribir «José» y «Muñoz Pérez». Comprobar «JOSE» y «MUÑOZ PEREZ». En la salida, pegar «MUÑOZ2» y después «MUÑOZ!». Verificar que el botón se bloquee hasta corregir el apellido.
3. Registrar a un visitante en dos actividades activas y buscarlo por nombre completo. Verificar que aparezcan ambas, que se pueda cerrar solo una y que la otra siga activa. Crear dos titulares distintos con el mismo nombre y comprobar que la consulta pide apoyo sin mostrar sus registros.
4. Cambiar de visitante a alumno y viceversa. Cancelar primero y confirmar después. Repetir con Regresar y con el cambio de motivo de entrada.
5. Desde una lista con cambios, probar Atrás, Adelante y F5. Comprobar que nunca aparezca el panel del operador. Repetir desde una lista donde solo se aplicó un filtro.
6. Pulsar Salir con un borrador. Probar cancelar, contraseña incorrecta, desconexión y recarga del diálogo. Confirmar que ninguna de estas acciones quite el bloqueo.
7. Ingresar la contraseña correcta. Recargar y recorrer el historial. Verificar que el bloqueo no se reactive por una vista antigua y que no queden datos personales.
8. Registrar una entrada y una salida. Recargar después de cada confirmación y comprobar que no se repita la operación.
