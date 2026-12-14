function prepararVistaPreviaAsistencia(panel, buscarAlumno, registrarAsistencia) {
    const vista = panel.querySelector('[data-scheduled-preview]');
    const tabla = vista.querySelector('[data-preview-roster]');
    const plantilla = vista.querySelector('[data-preview-student-row]');
    const filtro = vista.querySelector('[data-preview-filter]');
    const estadoFiltro = vista.querySelector('[data-preview-filter-status]');
    const total = vista.querySelector('[data-preview-total]');
    const seleccionados = vista.querySelector('[data-preview-selected]');
    const asignados = vista.querySelector('[data-preview-equipment]');
    const revisar = vista.querySelector('[data-preview-review]');
    const filtros = [...vista.querySelectorAll('[data-preview-list-filter]')];
    const dialogo = vista.querySelector('[data-preview-review-dialog]');
    const verificar = dialogo.querySelector('[data-preview-reviewed]');
    const confirmarRegistro = dialogo.querySelector('[data-preview-register]');
    const avisoRevision = dialogo.querySelector('[data-preview-review-status]');
    const agregar = vista.querySelector('[data-preview-add]');
    const botonAgregar = vista.querySelector('[data-preview-toggle-add]');
    const formulario = vista.querySelector('[data-preview-search]');
    const cuenta = formulario.querySelector('input');
    const botonBuscar = formulario.querySelector('button[type="submit"]');
    const estadoBusqueda = vista.querySelector('[data-preview-search-status]');
    const resultado = vista.querySelector('[data-preview-result]');
    const incorporar = resultado.querySelector('[data-preview-include-student]');
    let equipos = [];
    let candidato = null;
    let versionBusqueda = 0;
    let versionClase = 0;
    let filtroActual = 'todos';
    let disponible = false;
    let versionAccion = 0;
    let botonDeshacer;
    let enviando = false;

    const normalizar = texto => texto.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase().trim();
    const estaEnLista = id => [...tabla.rows].some(fila => fila.dataset.alumnoId === String(id));

    function mostrarAgregar(activo) {
        agregar.hidden = !activo;
        botonAgregar.setAttribute('aria-expanded', String(activo));
    }

    function notificarAccion(mensaje, deshacer) {
        const accion = ++versionAccion;
        botonDeshacer?.remove();
        window.salaToast('info', mensaje, 'Selección de asistencia');
        if (!deshacer) return;
        const toast = document.querySelector('.sala-toast-stack')?.lastElementChild;
        if (!toast?.matches('.sala-toast')) return;
        const boton = document.createElement('button');
        boton.type = 'button';
        boton.className = 'registros-view-back registros-attendance-undo';
        boton.textContent = 'Deshacer';
        botonDeshacer = boton;
        toast.querySelector('.sala-toast-text').append(boton);
        boton.addEventListener('click', () => {
            if (accion !== versionAccion || !disponible || enviando) return;
            boton.remove();
            if (deshacer() === false) return;
            actualizarContadores();
            actualizarFiltro();
            notificarAccion('Acción deshecha.');
        });
    }

    function mostrarEstadoBusqueda(mensaje, nivel = 'info') {
        estadoBusqueda.textContent = mensaje;
        estadoBusqueda.dataset.level = nivel;
        estadoBusqueda.hidden = !mensaje;
        if (nivel === 'error') cuenta.setAttribute('aria-invalid', 'true');
        else cuenta.removeAttribute('aria-invalid');
    }

    function limpiarBusqueda(restablecerCuenta = true) {
        ++versionBusqueda;
        candidato = null;
        resultado.hidden = true;
        formulario.hidden = false;
        if (restablecerCuenta) formulario.reset();
        mostrarEstadoBusqueda('');
        const matricula = cuenta.value.trim();
        const error = matricula ? errorCuentaAlumnoClase(matricula) : '';
        if (error) mostrarEstadoBusqueda(error, 'error');
        botonBuscar.disabled = !matricula || Boolean(error);
    }

    function actualizarFiltro() {
        const consulta = normalizar(filtro.value);
        let visibles = 0;
        for (const fila of tabla.rows) {
            const marcada = fila.querySelector('[data-preview-attendance]').checked;
            const coincideFiltro = filtroActual === 'todos' || marcada === (filtroActual === 'seleccionados');
            fila.hidden = !coincideFiltro || !fila.dataset.busqueda.includes(consulta);
            if (!fila.hidden) visibles++;
        }
        estadoFiltro.hidden = visibles > 0;
        estadoFiltro.textContent = !disponible ? 'Información de alumnos no disponible.'
            : !tabla.rows.length ? 'La clase no tiene alumnos en la lista.'
            : consulta ? 'No se encontraron alumnos con esa búsqueda.'
            : 'No hay alumnos en este filtro.';
    }

    function actualizarContadores() {
        const asistentes = tabla.querySelectorAll('[data-preview-attendance]:checked');
        const selectores = Array.from(tabla.querySelectorAll('[data-preview-row-equipment]'));
        const valores = new Set(selectores.map(selector => selector.value).filter(Boolean));
        for (const selector of selectores) {
            for (const opcion of selector.options) {
                opcion.disabled = Boolean(opcion.value && valores.has(opcion.value) && opcion.value !== selector.value);
            }
        }
        total.textContent = disponible ? tabla.rows.length : '—';
        seleccionados.textContent = disponible ? asistentes.length : '—';
        asignados.textContent = disponible ? valores.size : '—';
        const hayIncorporaciones = Boolean(tabla.querySelector('[data-preview-temporary]'));
        vista.querySelector('[data-preview-recurrence-note]').hidden = !hayIncorporaciones;
        revisar.disabled = asistentes.length === 0 && !hayIncorporaciones;
    }

    function agregarFila(alumno, temporal = false) {
        const fila = plantilla.content.firstElementChild.cloneNode(true);
        const asistencia = fila.querySelector('[data-preview-attendance]');
        const equipo = fila.querySelector('[data-preview-row-equipment]');
        const quitar = fila.querySelector('[data-preview-remove]');
        fila.dataset.alumnoId = alumno.id;
        fila.toggleAttribute('data-preview-temporary', temporal);
        fila.dataset.busqueda = normalizar(alumno.nombre + ' ' + (alumno.matricula || ''));
        fila.querySelector('[data-preview-row-account]').textContent = alumno.matricula || '—';
        fila.querySelector('[data-preview-row-name]').textContent = alumno.nombre;
        fila.querySelector('[data-preview-added]').hidden = !temporal;
        asistencia.setAttribute('aria-label', 'Seleccionar asistencia de ' + alumno.nombre);
        equipo.setAttribute('aria-label', 'Equipo opcional de ' + alumno.nombre);
        equipo.add(new Option('Sin equipo', ''));
        for (const item of equipos) equipo.add(new Option(item.nombre, item.id));
        if (temporal) {
            quitar.hidden = false;
            quitar.setAttribute('aria-label', 'Deshacer incorporación de ' + alumno.nombre);
            quitar.addEventListener('click', async () => {
                const clase = versionClase;
                const confirmado = await window.confirmarAccion('¿Deseas retirar a ' + alumno.nombre + ' de la selección temporal?', {
                    title: 'Deshacer incorporación', acceptText: 'Retirar', danger: true, warningIcon: true,
                }).catch(() => false);
                if (!confirmado || clase !== versionClase || !fila.isConnected) return;
                fila.remove();
                actualizarContadores();
                actualizarFiltro();
                filtro.focus();
                window.salaToast('info', 'Incorporación deshecha.', 'Selección de asistencia');
            });
        }
        asistencia.addEventListener('change', () => {
            const marcada = asistencia.checked;
            const teniaEquipo = Boolean(equipo.value);
            equipo.disabled = !marcada;
            if (!marcada) equipo.value = '';
            actualizarContadores();
            if ((marcada && filtroActual === 'sin-seleccionar') || (!marcada && filtroActual === 'seleccionados')) {
                filtros.find(boton => boton.dataset.previewListFilter === filtroActual).focus();
            }
            actualizarFiltro();
            window.salaToast('info', marcada ? 'Asistencia seleccionada.' : teniaEquipo ? 'Selección retirada y equipo liberado.' : 'Selección retirada.', 'Selección de asistencia');
        });
        equipo.addEventListener('change', () => {
            actualizarContadores();
            window.salaToast('info', equipo.value ? 'Equipo seleccionado.' : 'Equipo liberado.', 'Selección de asistencia');
        });
        tabla.append(fila);
        return fila;
    }

    for (const boton of filtros) {
        boton.addEventListener('click', () => {
            filtroActual = boton.dataset.previewListFilter;
            filtros.forEach(item => item.setAttribute('aria-pressed', String(item === boton)));
            actualizarFiltro();
        });
    }
    botonAgregar.addEventListener('click', () => {
        limpiarBusqueda();
        mostrarAgregar(agregar.hidden);
        if (!agregar.hidden) cuenta.focus();
    });
    filtro.addEventListener('input', actualizarFiltro);
    cuenta.addEventListener('input', () => limpiarBusqueda(false));
    cuenta.addEventListener('blur', () => { cuenta.value = cuenta.value.trim(); });

    formulario.addEventListener('submit', async evento => {
        evento.preventDefault();
        if (!disponible || agregar.hidden || botonBuscar.disabled) return;
        limpiarBusqueda(false);
        const matricula = cuenta.value.trim();
        cuenta.value = matricula;
        const errorCuenta = matricula ? errorCuentaAlumnoClase(matricula) : 'Ingresa el número de cuenta del alumno.';
        if (errorCuenta) {
            mostrarEstadoBusqueda(errorCuenta, 'error');
            cuenta.focus();
            return;
        }
        const version = versionBusqueda;
        botonBuscar.disabled = true;
        mostrarEstadoBusqueda('Buscando alumno…');
        try {
            const alumno = await buscarAlumno(matricula);
            if (version !== versionBusqueda) return;
            if (alumno.encontrado !== true || !alumno.persona_id || !alumno.nombre) {
                mostrarEstadoBusqueda('No se pudo verificar al alumno. Intenta nuevamente.', 'error');
                return;
            }
            if (estaEnLista(alumno.persona_id)) {
                mostrarEstadoBusqueda('El alumno ya está en la lista.', 'warning');
                return;
            }
            candidato = { id: alumno.persona_id, nombre: alumno.nombre, matricula: alumno.matricula || matricula };
            resultado.querySelector('[data-preview-student-account]').textContent = candidato.matricula;
            resultado.querySelector('[data-preview-student-name]').textContent = candidato.nombre;
            resultado.querySelector('[data-preview-student-career]').textContent = alumno.carrera || 'No disponible';
            resultado.querySelector('[data-preview-student-group]').textContent = alumno.grupo || 'No disponible';
            mostrarEstadoBusqueda('');
            formulario.hidden = true;
            resultado.hidden = false;
            incorporar.focus();
        } catch (error) {
            if (version === versionBusqueda) mostrarEstadoBusqueda(error.message, 'error');
        } finally {
            if (version === versionBusqueda) botonBuscar.disabled = false;
        }
    });

    vista.querySelector('[data-preview-cancel-student]').addEventListener('click', () => {
        limpiarBusqueda();
        mostrarAgregar(false);
        botonAgregar.focus();
    });

    vista.querySelector('[data-preview-other-student]').addEventListener('click', () => {
        limpiarBusqueda();
        cuenta.focus();
    });

    incorporar.addEventListener('click', async () => {
        const alumno = candidato;
        if (!alumno) return;
        const version = versionBusqueda;
        const confirmado = await window.confirmarAccion('¿Confirmas que deseas incorporar a este alumno a la lista temporal?', {
            title: 'Confirmar incorporación',
            acceptText: 'Incorporar alumno',
            cancelText: 'Seguir revisando',
            details: [['Nombre', alumno.nombre], ['Número de cuenta', alumno.matricula]],
        }).catch(() => false);
        if (!confirmado || version !== versionBusqueda || estaEnLista(alumno.id)) return;
        const fila = agregarFila(alumno, true);
        actualizarContadores();
        actualizarFiltro();
        limpiarBusqueda();
        mostrarAgregar(false);
        botonAgregar.focus();
        notificarAccion('Alumno incorporado temporalmente.', () => {
            if (!fila.isConnected) return false;
            fila.remove();
        });
    });

    function asistentes() {
        return [...tabla.rows].filter(fila => fila.querySelector('[data-preview-attendance]').checked);
    }

    function puedeRegistrar(filas) {
        return disponible && filas.length > 0 && filas.length === tabla.rows.length &&
            !tabla.querySelector('[data-preview-temporary]');
    }

    function actualizarRevision() {
        const filas = asistentes();
        const incorporaciones = [...tabla.querySelectorAll('[data-preview-temporary]')];
        const lista = dialogo.querySelector('[data-preview-review-rows]');
        const conEquipo = filas.filter(fila => fila.querySelector('select').value).length;
        dialogo.querySelector('[data-preview-review-totals]').textContent =
            `${filas.length} asistentes · ${conEquipo} equipos asignados · ${incorporaciones.length} nuevas incorporaciones`;
        lista.replaceChildren();
        for (const fila of filas) {
            const entrada = document.createElement('li');
            const nombre = fila.querySelector('[data-preview-row-name]').textContent;
            const cuenta = fila.querySelector('[data-preview-row-account]').textContent;
            const equipo = fila.querySelector('select').selectedOptions[0].textContent;
            const retirar = document.createElement('button');
            retirar.type = 'button';
            retirar.className = 'registros-view-back';
            retirar.textContent = 'Quitar selección';
            retirar.setAttribute('aria-label', 'Quitar selección de ' + nombre);
            retirar.addEventListener('click', () => {
                fila.querySelector('[data-preview-attendance]').click();
                verificar.checked = false;
                actualizarRevision();
                dialogo.querySelector('[data-preview-review-back]').focus();
            });
            const texto = document.createElement('span');
            texto.textContent = `${nombre} · ${cuenta} · ${equipo}${fila.hasAttribute('data-preview-temporary') ? ' · Incorporado' : ''}`;
            entrada.append(texto, retirar);
            lista.append(entrada);
        }
        const resumenIncorporaciones = dialogo.querySelector('[data-preview-review-additions]');
        resumenIncorporaciones.hidden = incorporaciones.length === 0;
        const listaIncorporaciones = resumenIncorporaciones.querySelector('[data-preview-review-added-rows]');
        listaIncorporaciones.replaceChildren(...incorporaciones.map(fila => {
            const entrada = document.createElement('li');
            const nombre = fila.querySelector('[data-preview-row-name]').textContent;
            const cuenta = fila.querySelector('[data-preview-row-account]').textContent;
            entrada.textContent = `${nombre} · ${cuenta}`;
            return entrada;
        }));
        avisoRevision.textContent = incorporaciones.length
            ? 'El guardado de las incorporaciones de esta captura está pendiente.'
            : !filas.length ? 'Selecciona al menos un asistente para continuar.'
            : 'El guardado con una selección parcial está pendiente.';
        avisoRevision.hidden = puedeRegistrar(filas);
        confirmarRegistro.disabled = enviando || !verificar.checked || !puedeRegistrar(filas);
    }

    revisar.addEventListener('click', () => {
        verificar.checked = false;
        actualizarRevision();
        dialogo.showModal();
    });
    verificar.addEventListener('change', () => {
        confirmarRegistro.disabled = enviando || !verificar.checked || !puedeRegistrar(asistentes());
    });
    dialogo.querySelector('[data-preview-review-back]').addEventListener('click', () => dialogo.close());
    confirmarRegistro.addEventListener('click', async () => {
        const filas = asistentes();
        if (confirmarRegistro.disabled || !puedeRegistrar(filas)) return;
        const clase = versionClase;
        enviando = true;
        vista.inert = true;
        confirmarRegistro.disabled = true;
        dialogo.close();
        try {
            await registrarAsistencia(filas.map(fila => ({
                alumnoId: fila.dataset.alumnoId,
                equipoId: fila.querySelector('select').value,
            })));
        } finally {
            if (clase === versionClase) {
                enviando = false;
                vista.inert = false;
                revisar.focus();
            }
        }
    });

    function limpiar(visible = false, cargando = false) {
        ++versionClase;
        ++versionAccion;
        botonDeshacer?.remove();
        disponible = false;
        enviando = false;
        vista.inert = false;
        limpiarBusqueda();
        mostrarAgregar(false);
        botonAgregar.disabled = true;
        if (dialogo.open) dialogo.close();
        filtro.value = '';
        filtroActual = 'todos';
        filtros.forEach(boton => boton.setAttribute('aria-pressed', String(boton.dataset.previewListFilter === filtroActual)));
        tabla.replaceChildren();
        equipos = [];
        vista.hidden = !visible;
        actualizarContadores();
        actualizarFiltro();
        if (cargando) estadoFiltro.textContent = 'Cargando alumnos y equipos…';
    }

    function cargar(alumnos, equiposDisponibles) {
        disponible = true;
        equipos = equiposDisponibles;
        alumnos.forEach(alumno => agregarFila(alumno));
        actualizarContadores();
        actualizarFiltro();
        botonAgregar.disabled = false;
        vista.hidden = false;
    }

    return { cargar, limpiar };
}
