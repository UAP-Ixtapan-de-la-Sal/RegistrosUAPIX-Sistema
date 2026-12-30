# Sala de Cómputo · Pendientes para el 24/12/2026

## Pendientes por hacer

1. **Conectar el celular al servidor local.** La laptop y el celular deben abrir la misma instancia de Django y la misma base MySQL. Confirmar que el servidor escuche en `0.0.0.0:8000`, que ambos dispositivos estén en la misma red, usar la IPv4 local de la laptop en el celular y revisar el firewall de Windows si sigue sin abrir.
2. **Probar el registro duplicado en dos dispositivos.** Cuando el celular pueda abrir la página, enviar casi al mismo tiempo el registro del mismo taller con el mismo nombre, apellidos e institución desde laptop y celular. Resultado esperado: una petición guarda y la otra recibe el aviso de duplicado. Registrar si ambas se guardan o si una falla de otra forma.
3. **Probar en navegador la salida parcial de talleres.** Con registros activos de una persona en más de una actividad, confirmar que:
   - Al elegir solo una, el aviso identifica esa actividad y explica que la otra seguirá activa.
   - La PC se transfiere al registro que permanece activo y la tarjeta se vuelve a consultar para mostrar el equipo actualizado.
   - Al elegir todas, se cierran juntas y la PC se libera cuando ya no queda otra sesión que la use.
4. **Probar visitas con alumno y personal en navegador.** Verificar la selección de perfil en una fila, búsqueda con botón y con Enter, regla de siete dígitos para alumno y hasta veinte dígitos para personal administrativo o docente. Comprobar que cuenta y perfil coincidan al guardar.
5. **Probar clases agendadas y manuales en navegador.** Revisar entrada individual, lista personalizada, incorporación autorizada y recuperación después de recargar o abrir otro kiosco.
6. **Verificar que el cierre automático sí se ejecute en el servidor.** Confirmar si `cerrar_sesiones_sala` está programado, con qué frecuencia, zona horaria, última ejecución y alertas. El código ya cierra visitas de días anteriores al último instante de su fecha cuando corre el comando, pero la programación real aún no está comprobada.
7. **Revisar duplicados de eventos y carreras de concurrencia en MySQL.** La prueba dirigida de duplicado ya valida que la misma persona no quede dos veces en el mismo taller. Falta observar dos envíos simultáneos en la base configurada y confirmar que la regla de nombre, apellidos e institución se comporte como se espera.
8. **Reejecutar la suite completa.** El último resultado completo conocido fue de 52 pruebas: 43 pasaron, 7 fallaron y 2 terminaron con error. Desde entonces se agregaron pruebas, se corrigieron fixtures de eventos y el estado actual de la suite completa no se conoce. Ejecutar:

   ```powershell
   .venv\Scripts\python.exe manage.py test inicio.tests.SalaComputoViewTests inicio.test_cierre_sesiones_sala --settings=config.settings_test
   ```

   Revisar solo los fallos que sigan presentes. Los pendientes del reporte anterior incluían expectativas antiguas de redirección o controles, una exportación con código de respuesta distinto, falta de autenticación en un test de edición y texto antiguo del selector de hora.
9. **Completar pruebas de equipo y auditoría.** Verificar en navegador y desde otra sesión que se conserve mantenimiento, no se libere una PC con otra entrada activa, el historial registre los cierres y no se alteren entradas de otros módulos.

## Ya está correcto o implementado

- La agenda rechaza talleres traslapados y permite horarios consecutivos, como 9:00–10:00 y 10:00–11:00. Un taller conjunto, como marketing y baile en el mismo bloque, se captura como una sola actividad.
- La prueba de duplicado usa un solo taller y comprueba que una persona con el mismo nombre, apellidos e institución normalizados no pueda registrarse otra vez.
- La salida por nombre y apellidos de visitante devuelve actividades de una identidad externa única y bloquea homónimos sin exponer sus registros.
- Cada cierre requiere un token firmado de corta duración. El cierre de varias actividades se envía en una sola operación y se rechaza el lote completo si un registro cambió.
- Si se cierra solo uno de varios talleres activos, el equipo se conserva en la actividad restante y se actualiza la vista. Si se cierran todos, se libera cuando no queda otra sesión activa que lo use.
- El selector de visita distingue alumno y personal administrativo o docente. El servidor vuelve a validar perfil y cuenta. En la interfaz, Enter y el botón inician la búsqueda; se quitó la leyenda redundante de longitud.
- El comando cierra visitas abiertas de días anteriores con hora `23:59:59` de la fecha del registro. Respeta la salida manual, deja abiertas las visitas del día actual y conserva equipos en mantenimiento.
- Las descripciones de clases agendadas y manuales en `docs/sala-registros.md` ya reflejan listas persistentes y entrada individual; las pruebas en navegador siguen pendientes.

## Resultados dirigidos recientes

- Cierre automático: 7 pruebas pasaron.
- Reglas de cuenta y registro de visita: 8 pruebas pasaron.
- Cierre de lote, salida parcial y confirmación: 5 pruebas pasaron.
- Taller combinado, duplicado y traslape/consecutividad: 3 pruebas pasaron.
- `git diff --check` pasó en las revisiones más recientes.

Las pruebas dirigidas usan SQLite en memoria salvo las comprobaciones manuales contra la configuración de desarrollo. Aún no se hizo una prueba interactiva en navegador ni se ejecutó de nuevo la suite completa después de los cambios.
