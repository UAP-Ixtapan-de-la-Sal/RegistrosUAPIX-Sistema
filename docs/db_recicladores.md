# Estructura de datos para listas personalizadas

Esta entrega prepara únicamente la estructura de datos. No conecta ni modifica páginas, vistas, rutas, formularios, estilos o flujos de entrada y salida.

## Modelos y relaciones

- `ProgramacionClase` asigna un UUID persistente a una programación recurrente. `Clase.programacion` relaciona sus sesiones; las sesiones sin origen conocido permanecen sin programación y no se agrupan por similitud.
- `ListaPersonalizadaClase` guarda los participantes de una sesión mediante una relación uno a uno con `Clase` y una relación M2M `alumnos`. La relación impide duplicar un alumno dentro de la misma lista. No modifica la pertenencia académica original de `Persona.grupo`.
- `EventoTallerConferencia` conserva `grupo_inicial`, `alumnos_internos` y `lista_interna_configurada` para la futura gestión de participantes internos, sin cambiar el flujo de asistentes externos.
- `Registro` conserva las entradas, salidas y equipos asociados conforme al flujo existente. `Asistencia` y sus validaciones permanecen intactas; esta entrega no agrega un resultado de uso/no uso de equipo ni traslada esa lógica a esos modelos.

## Integración pendiente de backend

Las páginas y vistas remotas permanecen sin cambios y todavía no leen ni escriben las relaciones nuevas. Backend deberá:

- Crear una `ProgramacionClase` al agendar una serie recurrente y asignarla explícitamente a sus `Clase`; las funciones actuales de administración de series aún usan su lógica remota anterior.
- Usar `ListaPersonalizadaClase` para consultar, guardar y recuperar participantes en la agenda y en el registro de sesiones, sin generar entradas por consultar o preparar una lista.
- Guardar los participantes internos de eventos en `EventoTallerConferencia`, manteniendo los asistentes externos.
- Seguir usando `Registro` para las operaciones existentes de entrada, salida y equipo, y `Asistencia` solo según su flujo actual.

Compatibilidad: `Asistencia.clean()` conserva la validación remota que exige que el alumno pertenezca al grupo original de la clase, salvo la excepción existente de la sala. Por ello, un alumno de otro grupo agregado a una lista no pasa automáticamente a ser válido para `Asistencia`. Esta entrega no modifica esa regla.

## Administración, historial y limpieza

- La configuración remota del administrador y el comando de limpieza no se modificaron; backend deberá revisar las listas y tablas relacionadas antes de usarlos en una limpieza.
- `EventoTallerConferencia` mantiene su historial existente: los campos de grupo inicial y configuración se incluyen en la migración; la relación M2M de alumnos internos no tiene historial propio con la configuración actual. `ListaPersonalizadaClase` y `ProgramacionClase` tampoco tienen historial propio.

## Migraciones y esquema heredado

Se conservan sin reescribir las migraciones `0012_listapersonalizadaclase`, `0013_programacionclase_and_more`, `0014_migrar_programaciones_legacy` y `0015_alter_resultadousoequipoclase_registro`. La nueva `0016_eliminar_resultadousoequipoclase` depende de `0015`, comprueba mediante el modelo histórico y el alias de conexión que la tabla no contenga filas, y elimina únicamente ese modelo. Si encuentra datos, detiene la migración antes de eliminar la tabla.

También se conserva el soporte previo de preparación del esquema heredado MariaDB/MySQL para migrar programaciones. En la base local `sistema_universidad`, `0016` figura aplicada después de confirmar que la tabla tenía cero filas; no se modificaron `Registro`, `Asistencia` ni otros datos.
