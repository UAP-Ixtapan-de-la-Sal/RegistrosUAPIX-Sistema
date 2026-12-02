# Estructura de datos para listas personalizadas

Esta entrega prepara únicamente modelos y migraciones para que backend conecte después sus flujos. No cambia páginas, rutas, formularios, estilos, captura de asistencias ni el registro de entradas y salidas.

## Modelos y relaciones

- `ProgramacionClase` asigna un UUID persistente a una programación recurrente. Cada `Clase` puede apuntar a ella mediante `Clase.programacion`; las sesiones de la misma serie se consultan por `programacion.sesiones`. El campo admite nulo para sesiones individuales o cuyo origen histórico no se puede determinar. No se deducen series por materia, grupo, docente, horario o proximidad de fechas. La restricción `inicio_programacion_fecha_unica` evita dos sesiones de una misma programación en la misma fecha.
- `ListaPersonalizadaClase` guarda una lista por sesión: su relación uno a uno con `Clase` y la M2M `alumnos` identifican la lista y sus integrantes. La tabla intermedia impide duplicar el mismo alumno en la misma lista. La pertenencia académica original (`Persona.grupo`) no se modifica. `clean()` de `ResultadoUsoEquipoClase` admite alumnos de la lista personalizada si existe; en su ausencia valida contra el grupo de la clase.
- `EventoTallerConferencia` agrega `grupo_inicial`, `alumnos_internos` y `lista_interna_configurada`. El grupo sirve como selección inicial y la M2M conserva los integrantes que backend guarde después; `Persona.grupo` permanece intacto. La bandera permite distinguir una lista vacía ya configurada de una lista que aún no se prepara. No se agrega recurrencia a eventos.
- `ResultadoUsoEquipoClase` conserva un resultado por alumno y sesión (`inicio_uso_equipo_clase_alumno_unico`). `estado` distingue `utilizo_equipo` de `sin_equipo`; la restricción `inicio_uso_equipo_estado_coherente` exige equipo en el primer caso y lo prohíbe en el segundo. `registro` es opcional para que guardar “No utilizó equipo” no obligue a crear una entrada. Si se asocia un `Registro`, `clean()` comprueba que corresponda al mismo alumno, sesión y equipo. Este modelo no crea registros ni cambia el estado/disponibilidad del equipo.

Las claves foráneas usan las reglas de borrado declaradas en los modelos: las listas y resultados dependen de la sesión; los resultados protegen al alumno y al registro asociado; el equipo y el grupo inicial pueden quedar nulos al borrarse; las sesiones no se eliminan si se borra una programación.

## Integración pendiente de backend

Las páginas y vistas de `origin/dev` se conservan sin cambios y todavía no leen ni escriben estas relaciones. Backend debe conectar, según corresponda:

- `sala_computo_view` debe crear una `ProgramacionClase` y asignar la misma FK a las sesiones recurrentes; `_serie_futura_de_clase`, `_clases_serie_desde_ids`, `editar_serie_clase_agendada_view` y `eliminar_serie_clase_agendada_view` todavía calculan/administran series con su lógica remota actual, no con la nueva FK.
- `agenda_programada_sala_view` y `alumnos_clase_registro_view` necesitan habilitar la consulta/preparación de listas futuras y usar `ListaPersonalizadaClase`, sin crear entradas. La búsqueda y los permisos de esa interfaz siguen siendo trabajo de backend/frontend.
- La gestión de integrantes de talleres/eventos debe guardar `grupo_inicial`, `alumnos_internos` y `lista_interna_configurada`, preservando el flujo remoto de asistentes externos.
- El registro separado de uso/no uso debe guardar `ResultadoUsoEquipoClase`. `registrar_entrada_view` y `registrar_salida_view` conservan sus validaciones actuales para las operaciones reales de entrada, salida y disponibilidad. `registrar_asistencia_view` sigue usando `Asistencia` y sus reglas remotas; no debe usarse para representar “No utilizó equipo”.

Compatibilidad concreta: `Asistencia.clean()` en `origin/dev` exige que el alumno pertenezca al grupo original de la clase (salvo la excepción explícita que ya usa la sala). Una lista personalizada puede incluir alumnos de otro grupo, así que una asistencia para ese alumno será rechazada por esa validación. Esta entrega no altera tal contrato: backend debe persistir el resultado operativo en `ResultadoUsoEquipoClase`, sin convertirlo en falta ni relajar `Asistencia`.

## Administración, historial y limpieza

- Los modelos nuevos no se agregan al administrador porque su configuración remota se conserva intacta.
- `EventoTallerConferencia` ya tiene `HistoricalRecords`: la migración incorpora `grupo_inicial` y `lista_interna_configurada` al historial. La M2M `alumnos_internos` no queda auditada por `simple_history` con la configuración actual. `ListaPersonalizadaClase`, `ProgramacionClase` y `ResultadoUsoEquipoClase` tampoco tienen historial propio.
- El comando remoto de limpieza y sus pruebas no se modificaron. Si se usa para preparar datos, backend debe revisar explícitamente las nuevas tablas y el orden de borrado; no ejecutar la limpieza sin esa revisión.

## Migraciones y esquema heredado

Se conservan sin reescribir `0012_listapersonalizadaclase`, `0013_programacionclase_and_more` y `0014_migrar_programaciones_legacy`, que dependen en ese orden de `0011_migrar_categorias_insumo`, `0012` y `0013`. `0014` importa únicamente las relaciones de programación heredadas que encuentra de forma explícita; no agrupa sesiones sin origen identificable.

`0015_alter_resultadousoequipoclase_registro` hace nullable el FK a `Registro`. Es una migración adicional y no se aplicó a ninguna base en esta tarea. Es necesaria porque `0013` lo creó obligatorio, lo que impediría guardar “No utilizó equipo” sin crear una entrada.

Se conserva el soporte local existente en `inicio/apps.py`, `inicio/migration_preparation.py` y los comandos de migración relacionados para el esquema legado MariaDB/MySQL. La preparación se limita al plan real que incluye `0013`; no se ejecutó en esta entrega. No se ejecutaron migraciones ni se modificaron datos en `sistema_universidad`.
