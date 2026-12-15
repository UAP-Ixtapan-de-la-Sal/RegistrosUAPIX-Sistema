function leerDatosListaClase(id) {
    const datos = document.getElementById(id);
    return datos ? JSON.parse(datos.textContent) : null;
}

function crearDatosAlumnoListaClase(alumno) {
    const datos = document.createElement('div');
    const nombre = document.createElement('strong');
    const cuenta = document.createElement('span');
    nombre.textContent = alumno.nombre;
    cuenta.className = 'sala-roster-row-account';
    cuenta.textContent = alumno.matricula || 'Sin número de cuenta';
    datos.append(nombre, cuenta);
    return datos;
}

function inicializarConsultaListaClase(agenda) {
    // El contexto de agenda identifica la lista efectiva de cada sesión por ID de clase.
    const listas = leerDatosListaClase('listasAlumnosAgenda') || {};
    const dialogo = document.getElementById('revisarListaClase');
    for (const tarjeta of agenda.querySelectorAll('[data-class-schedule-item]')) {
        const alumnos = listas[tarjeta.dataset.classId]?.incluidos;
        const disponible = Array.isArray(alumnos);
        if (disponible) tarjeta.querySelector('[data-agenda-roster-count]').textContent = alumnos.length;
        tarjeta.querySelector('[data-agenda-roster-open]').addEventListener('click', () => {
            dialogo.querySelector('[data-roster-subject]').textContent = tarjeta.querySelector('h3').textContent;
            dialogo.querySelector('[data-roster-group-context]').textContent = tarjeta.querySelector('.sala-agenda-datetime').textContent.trim();
            dialogo.showModal();
        });
    }
}

function inicializarListaClase(grupoSelect, alcanceEdicion = null, sesion = null) {
    const grupoInicial = grupoSelect?.value;
    // La lista efectiva debe corresponder al grupo y al alcance de la edición actual.
    const datosGuardados = alcanceEdicion ? leerDatosListaClase('listaAlumnosEdicion') : null;
    const listaGuardada = datosGuardados?.alcance === alcanceEdicion &&
        String(datosGuardados?.grupo_id) === grupoInicial && Array.isArray(datosGuardados?.incluidos)
        ? datosGuardados.incluidos : null;
    const listaNoDisponible = 'La lista guardada para este alcance aún no está disponible.';
    const dialogo = sesion
        ? document.getElementById('editorListaAutoservicio').content.querySelector('dialog').cloneNode(true)
        : document.getElementById('revisarListaClase');
    const revisar = sesion ? null : document.querySelector('[data-review-roster]');
    const resumen = document.querySelector('[data-roster-summary]');
    const grupoCompleto = document.querySelector('[data-roster-full-group]');
    const contadoresResumen = document.querySelector('[data-roster-card-counts]');
    const excluidosResumen = contadoresResumen?.querySelector('[data-roster-card-excluded]');
    const agregadosResumen = contadoresResumen?.querySelector('[data-roster-card-added]');
    const avisoResumen = document.querySelector('[data-roster-card-warning]');
    const cantidadTotal = contadoresResumen?.querySelector('[data-roster-card-total-count]');
    const diasClase = grupoSelect?.form.querySelector('.sala-weekday-field');
    const diasResumen = document.querySelector('[data-roster-class-days]');
    const cambios = document.querySelector('[data-roster-changes]');
    const controlResumen = cambios?.querySelector('summary');
    const cambiosAgregados = cambios?.querySelector('[data-roster-changes-added]');
    const cambiosExcluidos = cambios?.querySelector('[data-roster-changes-excluded]');
    const nombreGrupo = document.querySelector('[data-roster-group]');
    const buscador = dialogo.querySelector('input[type="search"]');
    const filas = dialogo.querySelector('[data-roster-rows]');
    const estado = dialogo.querySelector('[data-roster-status]');
    const vistaGeneral = dialogo.querySelector('.sala-roster-overview');
    const contadoresDialogo = vistaGeneral.querySelector('.sala-roster-counts');
    const incluidosIndicador = dialogo.querySelector('[data-roster-included]');
    const excluidosIndicador = dialogo.querySelector('[data-roster-excluded]');
    const agregadosIndicador = dialogo.querySelector('[data-roster-added]');
    const aplicar = dialogo.querySelector('[data-apply-roster]');
    const pendientes = dialogo.querySelector('[data-roster-pending]');
    const formularioAgregar = dialogo.querySelector('[data-add-student]');
    const retroalimentacion = dialogo.querySelector('[data-add-feedback]');
    const buscarAlumno = formularioAgregar.querySelector('button[type="submit"]');
    const cuenta = formularioAgregar.querySelector('input');
    const limpiarLista = dialogo.querySelector('[data-clear-roster-search]');
    const limpiarCuenta = dialogo.querySelector('[data-clear-student-search]');
    const limpiarFiltros = dialogo.querySelector('[data-reset-roster-filters]');
    const estadoInicial = dialogo.querySelector('[data-student-empty]');
    const espacio = dialogo.querySelector('.sala-roster-workspace');
    const panelAlumno = dialogo.querySelector('.sala-roster-add');
    const alternarPanel = dialogo.querySelector('[data-toggle-student-panel]');
    const iconoPanel = alternarPanel.querySelector('i');
    const textoPanel = alternarPanel.querySelector('span');
    const materiaContexto = dialogo.querySelector('[data-roster-subject]');
    const grupoContexto = dialogo.querySelector('[data-roster-group-context]');
    const filtros = Array.from(dialogo.querySelectorAll('[data-roster-filter]'));
    const resultado = dialogo.querySelector('[data-student-result]');
    const incorporar = resultado.querySelector('[data-include-student]');
    const materiaSelect = grupoSelect?.form.elements.materia;
    let filtro = 'todos';
    let alumnoEncontrado;
    let solicitudAlumno = 0;
    let avisoIncorporacion;
    let grupo;
    let alumnosBase;
    let alumnosAplicados;
    let borrador;
    let carga;
    let solicitud = 0;
    let apertura = 0;
    let idsAplicados = null;
    let idsIniciales = null;

    function requiereListaGuardada() {
        return Boolean(alcanceEdicion) && grupo === grupoInicial && listaGuardada === null;
    }

    function esPersonalizada(ids) {
        return ids !== null && (!alumnosBase ||
            ids.size !== alumnosBase.length || alumnosBase.some(alumno => !ids.has(alumno.id)));
    }

    function hayCambiosPendientes() {
        if (!borrador) return false;
        return Array.from(borrador.values()).some(alumno =>
            alumno.incluido !== (alumnosAplicados.get(alumno.id)?.incluido ?? false));
    }

    function tieneCambios() {
        if (!alcanceEdicion) return esPersonalizada(idsAplicados) || hayCambiosPendientes();
        if (hayCambiosPendientes()) return true;
        if (!alumnosBase || !idsIniciales) return false;
        const incluidos = idsAplicados ?? new Set(alumnosBase.map(alumno => alumno.id));
        return incluidos.size !== idsIniciales.size || [...idsIniciales].some(id => !incluidos.has(id));
    }

    function actualizarPie() {
        const hayCambios = hayCambiosPendientes();
        aplicar.disabled = Boolean(sesion) || !hayCambios;
        pendientes.classList.toggle('has-changes', hayCambios);
        pendientes.textContent = hayCambios ? 'Cambios pendientes' : 'Sin cambios pendientes';
        if (sesion) pendientes.textContent = hayCambios
            ? 'Borrador sin guardar · Guardado no disponible'
            : 'Solo esta sesión · Guardado no disponible';
        grupoSelect?.form.dispatchEvent(new Event('sala-roster-change'));
    }

    function actualizarContador() {
        const incluidos = Array.from(borrador.values()).filter(alumno => alumno.incluido).length;
        const idsBase = new Set(alumnosBase.map(alumno => alumno.id));
        const agregados = Array.from(borrador.values()).filter(alumno => alumno.incluido && !idsBase.has(alumno.id)).length;
        incluidosIndicador.textContent = incluidos;
        excluidosIndicador.textContent = borrador.size - incluidos;
        agregadosIndicador.textContent = agregados;
        contadoresDialogo.hidden = false;
        vistaGeneral.classList.toggle('has-no-included-students', incluidos === 0);
        actualizarPie();
    }

    function mostrarAviso(elemento, mensaje, nivel) {
        mostrarAvisoListaClase(elemento, mensaje, nivel, elemento === retroalimentacion);
    }

    function mostrarErrorCuenta(mensaje) {
        cuenta.setAttribute('aria-invalid', 'true');
        estadoInicial.hidden = true;
        mostrarAviso(retroalimentacion, mensaje, 'error');
    }

    function actualizarResultado() {
        if (!alumnoEncontrado) return;
        const existente = borrador.get(alumnoEncontrado.id);
        incorporar.disabled = Boolean(existente?.incluido);
        incorporar.textContent = existente?.incluido ? 'Ya incluido' : existente ? 'Reincorporar' : 'Incorporar alumno';
        const aviso = existente?.incluido ? 'El alumno ya está incluido en la lista.'
            : existente ? 'El alumno se excluyó previamente.' : '';
        mostrarAviso(retroalimentacion, aviso, 'warning');
    }

    function seleccionarFiltro(valor) {
        filtro = valor;
        filtros.forEach(boton => boton.setAttribute('aria-pressed', String(boton.dataset.rosterFilter === valor)));
    }

    function actualizarBusquedaLista() {
        limpiarLista.hidden = !buscador.value;
        if (borrador) mostrarFilas();
    }

    const validarCuentaAlumno = prepararBusquedaCuentaClase(
        cuenta, limpiarCuenta, buscarAlumno, invalidarBusquedaAlumno, mostrarErrorCuenta, retroalimentacion
    );

    function invalidarBusquedaAlumno() {
        clearTimeout(avisoIncorporacion);
        ++solicitudAlumno;
        alumnoEncontrado = null;
        resultado.hidden = true;
        estadoInicial.hidden = false;
        mostrarAviso(retroalimentacion, '');
        return validarCuentaAlumno(Boolean(borrador));
    }

    function mostrarPanelAlumno(abierto) {
        alternarPanel.setAttribute('aria-expanded', String(abierto));
        textoPanel.textContent = abierto ? 'Ver lista completa' : 'Agregar alumno';
        iconoPanel.classList.toggle('fa-plus', !abierto);
        iconoPanel.classList.toggle('fa-users', abierto);
        panelAlumno.inert = !abierto;
        espacio.classList.toggle('is-student-panel-open', abierto);
    }

    function normalizar(texto) {
        return texto.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase().trim();
    }

    function mostrarFilas() {
        const consulta = normalizar(buscador.value);
        const idsBase = new Set(alumnosBase.map(alumno => alumno.id));
        filas.replaceChildren();
        for (const alumno of borrador.values()) {
            if (filtro === 'incluidos' && !alumno.incluido || filtro === 'excluidos' && alumno.incluido) continue;
            const texto = `${alumno.nombre} · ${alumno.matricula || 'Sin número de cuenta'}`;
            if (!normalizar(texto).includes(consulta)) continue;
            const fila = document.createElement('li');
            const datos = crearDatosAlumnoListaClase(alumno);
            const distintivo = document.createElement('span');
            const iconoEstado = document.createElement('i');
            const accion = document.createElement('button');
            const iconoAccion = document.createElement('i');
            distintivo.className = 'sala-roster-row-avatar';
            distintivo.setAttribute('role', 'img');
            iconoEstado.setAttribute('aria-hidden', 'true');
            distintivo.append(iconoEstado);
            accion.type = 'button';
            accion.className = 'sala-back-btn';
            accion.dataset.studentAction = alumno.id;
            iconoAccion.setAttribute('aria-hidden', 'true');

            function actualizarFila() {
                fila.dataset.included = String(alumno.incluido);
                iconoEstado.className = alumno.incluido ? 'fa-solid fa-user-check' : 'fa-solid fa-user-minus';
                distintivo.setAttribute('aria-label', alumno.incluido ? 'Incluido' : 'Excluido');
                const textoAccion = alumno.incluido ? 'Excluir' : 'Reincorporar';
                iconoAccion.className = alumno.incluido ? 'fa-solid fa-user-minus' : 'fa-solid fa-arrow-rotate-left';
                accion.replaceChildren(iconoAccion, textoAccion);
                accion.setAttribute('aria-label', `${textoAccion} a ${alumno.nombre}`);
            }

            actualizarFila();
            accion.addEventListener('click', () => {
                alumno.incluido = !alumno.incluido;
                if (filtro === 'todos') {
                    actualizarFila();
                    if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
                        iconoAccion.animate([{ opacity: .5, transform: 'scale(.85)' }, { opacity: 1, transform: 'scale(1)' }],
                            { duration: 200, easing: 'ease-out' });
                    }
                } else {
                    fila.remove();
                    actualizarEstadoFilas();
                    filtros.find(boton => boton.dataset.rosterFilter === filtro).focus({ preventScroll: true });
                }
                actualizarContador();
                actualizarResultado();
            });
            if (!idsBase.has(alumno.id)) {
                const etiqueta = document.createElement('span');
                etiqueta.className = 'sala-roster-added-label';
                etiqueta.textContent = 'Agregado a la lista';
                datos.append(etiqueta);
            }
            fila.append(distintivo, datos, accion);
            filas.append(fila);
        }
        actualizarEstadoFilas();
        actualizarContador();
    }

    function actualizarEstadoFilas() {
        const sinCoincidencias = !filas.children.length && borrador.size &&
            (filtro !== 'incluidos' || Array.from(borrador.values()).some(alumno => alumno.incluido));
        mostrarAviso(estado, sinCoincidencias ? 'No se encontraron alumnos con estos filtros.' : '');
    }

    function consultarGrupo() {
        const vigente = ++solicitud;
        const url = new URL(dialogo.dataset.groupUrl, window.location.origin);
        url.searchParams.set('grupo', grupo);
        carga = fetch(url).then(async respuesta => {
            if (!respuesta.ok) throw new Error('No se pudo consultar el grupo.');
            const datos = await respuesta.json();
            if (vigente === solicitud) {
                alumnosBase = datos.alumnos;
                if (alcanceEdicion && grupo === grupoInicial && listaGuardada !== null) {
                    idsIniciales = new Set(listaGuardada.map(alumno => alumno.id));
                    const seleccion = new Map(alumnosBase.map(alumno => [
                        alumno.id, { ...alumno, incluido: idsIniciales.has(alumno.id) },
                    ]));
                    for (const alumno of listaGuardada) {
                        if (!seleccion.has(alumno.id)) seleccion.set(alumno.id, { ...alumno, incluido: true });
                    }
                    aplicarSeleccion(seleccion);
                    return;
                }
                if (alcanceEdicion) idsIniciales = new Set(alumnosBase.map(alumno => alumno.id));
                if (!esPersonalizada(idsAplicados)) {
                    idsAplicados = null;
                }
                actualizarResumen();
            }
        }).catch(() => {
            if (vigente === solicitud) {
                carga = null;
                actualizarResumen();
            }
        });
        return carga;
    }

    function actualizarResumen() {
        const seleccionado = grupoSelect.value;
        const hayModificaciones = Boolean(alumnosBase) && esPersonalizada(idsAplicados);
        const incluidos = seleccionado ? (idsAplicados?.size ?? alumnosBase?.length) : undefined;
        const sinAlumnos = incluidos === 0;
        grupoSelect.form.toggleAttribute('data-class-roster-empty', sinAlumnos);
        revisar.disabled = !seleccionado;
        nombreGrupo.textContent = seleccionado ? grupoSelect.selectedOptions[0].textContent : 'Sin grupo seleccionado';
        grupoCompleto.hidden = !alumnosBase || hayModificaciones || sinAlumnos;
        contadoresResumen.hidden = !hayModificaciones && !(alcanceEdicion && alumnosBase);
        cambios.hidden = !hayModificaciones;
        if (cambios.hidden) cambios.open = false;
        avisoResumen.hidden = !sinAlumnos;
        if (!seleccionado) {
            resumen.textContent = 'Selecciona un grupo para consultar su lista de alumnos.';
        } else if (alumnosBase) {
            const aplicados = alumnosAplicados ? Array.from(alumnosAplicados.values()) : [];
            const idsBase = new Set(alumnosBase.map(alumno => alumno.id));
            const agregados = aplicados.filter(alumno => alumno.incluido && !idsBase.has(alumno.id));
            const excluidos = aplicados.filter(alumno => !alumno.incluido);
            resumen.textContent = `Grupo original: ${alumnosBase.length} ${alumnosBase.length === 1 ? 'alumno' : 'alumnos'}`;
            cantidadTotal.textContent = incluidos;
            excluidosResumen.textContent = excluidos.length;
            agregadosResumen.textContent = agregados.length;
            mostrarCambiosLista(cambiosAgregados, agregados);
            mostrarCambiosLista(cambiosExcluidos, excluidos);
        } else if (requiereListaGuardada()) {
            resumen.textContent = listaNoDisponible;
        } else {
            resumen.textContent = carga ? 'Cargando alumnos…' : 'Abre la lista para reintentar la consulta';
        }
        grupoSelect?.form.dispatchEvent(new Event('sala-roster-change'));
    }

    function actualizarDiasResumen() {
        const dias = Array.from(diasClase.querySelectorAll('input:checked'), opcion =>
            opcion.closest('label').textContent.trim().toLocaleLowerCase('es'));
        diasResumen.textContent = `Días de clase: ${dias.join(', ') || 'sin seleccionar'}`;
    }

    function mostrarCambiosLista(seccion, alumnos) {
        const lista = seccion.querySelector('ul');
        const esAgregado = seccion === cambiosAgregados;
        const etiqueta = esAgregado ? 'Deshacer agregado' : 'Reincorporar';
        lista.replaceChildren();
        for (const [indice, alumno] of alumnos.entries()) {
            const fila = document.createElement('li');
            const datos = document.createElement('div');
            const nombre = document.createElement('strong');
            const numeroCuenta = document.createElement('span');
            const accion = document.createElement('button');
            const icono = document.createElement('i');
            nombre.textContent = alumno.nombre;
            numeroCuenta.textContent = alumno.matricula || 'Sin número de cuenta';
            datos.append(nombre, numeroCuenta);
            accion.type = 'button';
            accion.className = 'sala-roster-quick-action';
            accion.setAttribute('aria-label', `${etiqueta}: ${alumno.nombre}`);
            icono.className = esAgregado ? 'fa-solid fa-rotate-left' : 'fa-solid fa-user-plus';
            icono.setAttribute('aria-hidden', 'true');
            accion.append(icono, etiqueta);
            accion.addEventListener('click', () => {
                const seleccion = new Map(alumnosAplicados);
                if (esAgregado) {
                    seleccion.delete(alumno.id);
                } else {
                    seleccion.set(alumno.id, { ...alumno, incluido: true });
                }
                aplicarSeleccion(seleccion);
                const acciones = lista.querySelectorAll('button');
                const siguiente = acciones[Math.min(indice, acciones.length - 1)] ||
                    (cambios.hidden ? revisar : controlResumen);
                siguiente.focus({ preventScroll: true });
                const mensaje = esAgregado ? 'Se deshizo el agregado' : 'Se reincorporó al alumno';
                window.salaToast('success', mensaje, 'Lista actualizada');
            });
            fila.append(datos, accion);
            lista.append(fila);
        }
        seccion.hidden = alumnos.length === 0;
    }

    function descartarSeleccion() {
        idsIniciales = null;
        idsAplicados = null;
        alumnosAplicados = null;
        filas.replaceChildren();
        formularioAgregar.reset();
        invalidarBusquedaAlumno();
        mostrarCambiosLista(cambiosAgregados, []);
        mostrarCambiosLista(cambiosExcluidos, []);
        actualizarResumen();
    }

    function cargarGrupo() {
        if (grupo === grupoSelect.value) {
            actualizarResumen();
            return;
        }
        grupo = grupoSelect.value;
        ++solicitud;
        alumnosBase = null;
        carga = null;
        descartarSeleccion();
        if (grupo && !requiereListaGuardada()) consultarGrupo();
        actualizarResumen();
    }

    revisar?.addEventListener('click', async () => {
        const turno = ++apertura;
        materiaContexto.textContent = materiaSelect.value ? materiaSelect.selectedOptions[0].textContent : '';
        const nombreGrupoSeleccionado = grupoSelect.selectedOptions[0].textContent;
        grupoContexto.textContent = materiaSelect.value ? ` · ${nombreGrupoSeleccionado}` : nombreGrupoSeleccionado;
        buscador.value = '';
        mostrarPanelAlumno(false);
        limpiarLista.hidden = true;
        seleccionarFiltro('todos');
        formularioAgregar.reset();
        borrador = null;
        invalidarBusquedaAlumno();
        contadoresDialogo.hidden = Boolean(alcanceEdicion);
        [incluidosIndicador, excluidosIndicador, agregadosIndicador].forEach(indicador => {
            indicador.textContent = '0';
        });
        filas.replaceChildren();
        vistaGeneral.classList.remove('has-no-included-students');
        mostrarAviso(estado, 'Cargando alumnos…');
        actualizarPie();
        dialogo.showModal();
        if (requiereListaGuardada()) {
            mostrarAviso(estado, listaNoDisponible, 'info');
            return;
        }
        await (carga || consultarGrupo());
        if (turno !== apertura || !dialogo.open) return;
        if (!alumnosBase) {
            mostrarAviso(estado, 'No se pudo cargar la lista. Cierra la ventana y vuelve a intentarlo.', 'error');
            return;
        }
        if (alumnosAplicados === null) {
            alumnosAplicados = new Map(alumnosBase.map(alumno => [
                alumno.id, { ...alumno, incluido: true },
            ]));
        }
        iniciarBorrador();
    });

    function iniciarBorrador() {
        borrador = new Map(Array.from(alumnosAplicados, ([id, alumno]) => [id, { ...alumno }]));
        invalidarBusquedaAlumno();
        mostrarFilas();
    }

    buscador.addEventListener('input', actualizarBusquedaLista);
    alternarPanel.addEventListener('click', () => {
        const abrir = alternarPanel.getAttribute('aria-expanded') !== 'true';
        mostrarPanelAlumno(abrir);
        if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

        iconoPanel.getAnimations().forEach(animacion => animacion.cancel());
        textoPanel.getAnimations().forEach(animacion => animacion.cancel());
        iconoPanel.animate([
            { opacity: .4, transform: `rotate(${abrir ? -24 : 24}deg) scale(.8)` },
            { opacity: 1, transform: 'rotate(0) scale(1)' },
        ], { duration: 230, easing: 'ease-out' });
        textoPanel.animate([
            { opacity: .45, transform: 'translateY(2px)' },
            { opacity: 1, transform: 'translateY(0)' },
        ], { duration: 180, easing: 'ease-out' });
    });
    limpiarLista.addEventListener('click', () => {
        buscador.value = '';
        actualizarBusquedaLista();
        buscador.focus();
    });
    limpiarFiltros.addEventListener('click', () => {
        buscador.value = '';
        seleccionarFiltro('todos');
        actualizarBusquedaLista();
    });
    filtros.forEach(boton => boton.addEventListener('click', () => {
        seleccionarFiltro(boton.dataset.rosterFilter);
        if (borrador) mostrarFilas();
    }));
    dialogo.addEventListener('close', () => {
        borrador = null;
        grupoSelect?.form.dispatchEvent(new Event('sala-roster-change'));
        ++solicitudAlumno;
        clearTimeout(avisoIncorporacion);
    });
    async function cancelarRevision() {
        if (hayCambiosPendientes()) {
            const descartar = await window.confirmarAccion(
                'Se descartarán los cambios pendientes de la lista.',
                {
                    title: '¿Descartar cambios?',
                    acceptText: 'Descartar cambios',
                    cancelText: 'Seguir revisando',
                    danger: true,
                    warningIcon: true,
                },
            ).catch(() => false);
            if (!descartar) return;
        }
        dialogo.close();
    }

    dialogo.querySelector('[data-cancel-roster]').addEventListener('click', cancelarRevision);
    dialogo.addEventListener('cancel', evento => {
        evento.preventDefault();
        cancelarRevision();
    });
    function aplicarSeleccion(seleccion) {
        const alumnos = Array.from(seleccion.values()).filter(alumno => alumno.incluido).map(alumno => alumno.id);
        const ids = new Set(alumnos);
        const personalizada = esPersonalizada(ids);
        idsAplicados = personalizada ? ids : null;
        // Si se restauró la lista del grupo, descarta también las filas agregadas y luego excluidas.
        alumnosAplicados = personalizada ? seleccion : null;
        actualizarResumen();
    }

    aplicar.addEventListener('click', () => {
        if (sesion) return;
        aplicarSeleccion(borrador);
        dialogo.close();
        window.salaToast('success', 'Los cambios se aplicaron al formulario', 'Lista actualizada');
    });

    formularioAgregar.addEventListener('submit', async evento => {
        evento.preventDefault();
        cuenta.value = cuenta.value.trim();
        const matricula = invalidarBusquedaAlumno();
        if (!borrador || !matricula) return;
        const vigente = solicitudAlumno;
        if (sesion && !sesion.buscarAlumno) {
            mostrarAviso(retroalimentacion, 'La búsqueda autorizada aún no está disponible.', 'warning');
            return;
        }
        buscarAlumno.disabled = true;
        estadoInicial.hidden = true;
        mostrarAviso(retroalimentacion, 'Buscando alumno…');
        try {
            const url = new URL(dialogo.dataset.studentUrl, window.location.origin);
            url.searchParams.set('cuenta', matricula);
            const respuesta = sesion ? await sesion.buscarAlumno(matricula) : await fetch(url);
            const alumno = await respuesta.json();
            if (vigente !== solicitudAlumno || !dialogo.open) return;
            if (respuesta.status === 404) {
                mostrarAviso(retroalimentacion, 'No se encontró un alumno con ese número de cuenta.');
                return;
            }
            if (respuesta.status === 400) {
                mostrarErrorCuenta(alumno.error || 'Revisa el número de cuenta.');
                return;
            }
            if (!respuesta.ok || alumno.encontrado !== true || !alumno.persona_id) {
                mostrarAviso(retroalimentacion, 'No se pudo buscar al alumno. Intenta nuevamente.', 'error');
                return;
            }
            alumnoEncontrado = {
                id: alumno.persona_id, nombre: alumno.nombre, matricula, incluido: true,
            };
            resultado.querySelector('[data-student-name]').textContent = alumnoEncontrado.nombre;
            resultado.querySelector('[data-student-account]').textContent = matricula;
            actualizarResultado();
            resultado.hidden = false;
        } catch {
            if (vigente === solicitudAlumno && dialogo.open) {
                mostrarAviso(retroalimentacion, 'No se pudo buscar al alumno. Intenta nuevamente.', 'error');
            }
        } finally {
            if (vigente === solicitudAlumno && dialogo.open) buscarAlumno.disabled = false;
        }
    });
    incorporar.addEventListener('click', () => {
        const alumno = alumnoEncontrado;
        if (!borrador || !alumno) return;
        const existente = borrador.get(alumno.id);
        if (existente?.incluido) return;
        borrador.set(alumno.id, { ...(existente || alumno), incluido: true });
        cuenta.value = '';
        invalidarBusquedaAlumno();
        buscador.value = '';
        seleccionarFiltro('todos');
        actualizarBusquedaLista();
        const fila = filas.querySelector(`[data-student-action="${alumno.id}"]`)?.closest('li');
        fila?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
        cuenta.focus({ preventScroll: true });
        if (!existente) {
            fila?.classList.add('sala-roster-row-added');
            mostrarAviso(retroalimentacion, sesion ? 'Alumno agregado al borrador' : 'Alumno incorporado a la lista', 'success');
            avisoIncorporacion = setTimeout(() => mostrarAviso(retroalimentacion, ''), 4500);
        }
    });

    async function confirmarCambio(campo) {
        if (!tieneCambios()) return true;
        return window.confirmarAccion(
            'Se descartarán las modificaciones de la lista actual.',
            { title: `¿Cambiar de ${campo}?`, acceptText: `Cambiar ${campo}`, cancelText: 'Conservar lista' },
        ).catch(() => false);
    }

    if (sesion) {
        // Copias separadas del formulario de Agenda y de las entradas registradas.
        alumnosBase = sesion.grupoOriginal;
        alumnosAplicados = new Map(alumnosBase.map(alumno => [alumno.id, { ...alumno, incluido: false }]));
        for (const alumno of sesion.incluidos) {
            alumnosAplicados.set(alumno.id, { ...alumno, incluido: true });
        }
        materiaContexto.textContent = sesion.materia || '';
        grupoContexto.textContent = sesion.grupo || '';
        mostrarPanelAlumno(false);
        seleccionarFiltro('todos');
        iniciarBorrador();
        dialogo.addEventListener('close', () => dialogo.remove(), { once: true });
        document.body.append(dialogo);
        dialogo.showModal();
        return dialogo;
    }

    grupoSelect.addEventListener('change', cargarGrupo);
    cambios.addEventListener('toggle', () => {
        controlResumen.textContent = cambios.open ? 'Ocultar resumen de cambios' : 'Ver resumen de cambios';
    });
    if (diasResumen) {
        diasClase.addEventListener('change', actualizarDiasResumen);
        grupoSelect.form.addEventListener('reset', () => requestAnimationFrame(actualizarDiasResumen));
        actualizarDiasResumen();
    }
    cargarGrupo();
    return { cargarGrupo, confirmarCambio, descartarSeleccion, tieneCambios };
}
