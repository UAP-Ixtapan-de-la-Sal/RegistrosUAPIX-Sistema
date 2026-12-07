function inicializarListaClase(grupoSelect) {
    const dialogo = document.getElementById('revisarListaClase');
    const revisar = document.querySelector('[data-review-roster]');
    const resumen = document.querySelector('[data-roster-summary]');
    const nombreGrupo = document.querySelector('[data-roster-group]');
    const campo = grupoSelect.form.elements.lista_alumnos;
    const buscador = dialogo.querySelector('input[type="search"]');
    const filas = dialogo.querySelector('[data-roster-rows]');
    const estado = dialogo.querySelector('[data-roster-status]');
    const incluidosIndicador = dialogo.querySelector('[data-roster-included]');
    const excluidosIndicador = dialogo.querySelector('[data-roster-excluded]');
    const agregadosIndicador = dialogo.querySelector('[data-roster-added]');
    const aplicar = dialogo.querySelector('[data-apply-roster]');
    const formularioAgregar = dialogo.querySelector('[data-add-student]');
    const retroalimentacion = dialogo.querySelector('[data-add-feedback]');
    const buscarAlumno = formularioAgregar.querySelector('button[type="submit"]');
    const cuenta = formularioAgregar.querySelector('input');
    const limpiarLista = dialogo.querySelector('[data-clear-roster-search]');
    const limpiarCuenta = dialogo.querySelector('[data-clear-student-search]');
    const limpiarFiltros = dialogo.querySelector('[data-reset-roster-filters]');
    const estadoInicial = dialogo.querySelector('[data-student-empty]');
    const espacio = dialogo.querySelector('.sala-roster-workspace');
    const panelAlumno = dialogo.querySelector('#panelAgregarAlumno');
    const alternarPanel = dialogo.querySelector('[data-toggle-student-panel]');
    const iconoPanel = alternarPanel.querySelector('i');
    const textoPanel = alternarPanel.querySelector('span');
    const materiaContexto = dialogo.querySelector('[data-roster-subject]');
    const grupoContexto = dialogo.querySelector('[data-roster-group-context]');
    const filtros = Array.from(dialogo.querySelectorAll('[data-roster-filter]'));
    const resultado = dialogo.querySelector('[data-student-result]');
    const incorporar = resultado.querySelector('[data-include-student]');
    const materiaSelect = grupoSelect.form.elements.materia;
    let filtro = 'todos';
    let alumnoEncontrado;
    let solicitudAlumno = 0;
    let grupo;
    let alumnosBase;
    let alumnosAplicados;
    let borrador;
    let carga;
    let solicitud = 0;
    let apertura = 0;
    let idsAplicados = null;
    const guardados = JSON.parse(document.getElementById('alumnosListaAgenda').textContent);
    let listaInicial = null;
    try {
        const valor = JSON.parse(campo.value || 'null');
        if (valor?.grupo && Array.isArray(valor.alumnos) && valor.alumnos.length === guardados.length) {
            const ids = new Set(valor.alumnos);
            if (guardados.every(alumno => ids.has(alumno.id))) listaInicial = valor;
        }
    } catch {
        // Un valor inválido del formulario no representa una lista aplicada.
    }

    function esPersonalizada(ids) {
        return ids !== null && (!alumnosBase ||
            ids.size !== alumnosBase.length || alumnosBase.some(alumno => !ids.has(alumno.id)));
    }

    function actualizarContador() {
        const incluidos = Array.from(borrador.values()).filter(alumno => alumno.incluido).length;
        const idsBase = new Set(alumnosBase.map(alumno => alumno.id));
        const agregados = Array.from(borrador.values()).filter(alumno => alumno.incluido && !idsBase.has(alumno.id)).length;
        incluidosIndicador.textContent = incluidos;
        excluidosIndicador.textContent = borrador.size - incluidos;
        agregadosIndicador.textContent = agregados;
    }

    function mostrarMensaje(elemento, mensaje) {
        elemento.textContent = mensaje;
        elemento.hidden = !mensaje;
    }

    function actualizarResultado() {
        if (!alumnoEncontrado) return;
        const existente = borrador.get(alumnoEncontrado.id);
        incorporar.disabled = Boolean(existente?.incluido);
        incorporar.textContent = existente?.incluido ? 'Ya incluido' : existente ? 'Reincorporar' : 'Agregar a la lista';
    }

    function seleccionarFiltro(valor) {
        filtro = valor;
        filtros.forEach(boton => boton.setAttribute('aria-pressed', String(boton.dataset.rosterFilter === valor)));
    }

    function actualizarBusquedaLista() {
        limpiarLista.hidden = !buscador.value;
        if (borrador) mostrarFilas();
    }

    function invalidarBusquedaAlumno() {
        ++solicitudAlumno;
        alumnoEncontrado = null;
        resultado.hidden = true;
        estadoInicial.hidden = false;
        limpiarCuenta.hidden = !cuenta.value;
        buscarAlumno.disabled = !borrador || !cuenta.value.trim();
        mostrarMensaje(retroalimentacion, '');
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
        filas.replaceChildren();
        for (const alumno of borrador.values()) {
            if (filtro === 'incluidos' && !alumno.incluido || filtro === 'excluidos' && alumno.incluido) continue;
            const texto = `${alumno.nombre} · ${alumno.matricula || 'Sin número de cuenta'}`;
            if (!normalizar(texto).includes(consulta)) continue;
            const fila = document.createElement('li');
            const datos = document.createElement('div');
            const nombre = document.createElement('strong');
            const cuentaAlumno = document.createElement('span');
            const distintivo = document.createElement('span');
            const iconoEstado = document.createElement('i');
            const accion = document.createElement('button');
            const iconoAccion = document.createElement('i');
            nombre.textContent = alumno.nombre;
            cuentaAlumno.className = 'sala-roster-row-account';
            cuentaAlumno.textContent = alumno.matricula || 'Sin número de cuenta';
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
                    mostrarMensaje(estado, filas.children.length ? '' : 'No se encontraron alumnos.');
                    filtros.find(boton => boton.dataset.rosterFilter === filtro).focus({ preventScroll: true });
                }
                actualizarContador();
                actualizarResultado();
            });
            datos.append(nombre, cuentaAlumno);
            fila.append(distintivo, datos, accion);
            filas.append(fila);
        }
        mostrarMensaje(estado, filas.children.length ? '' : 'No se encontraron alumnos.');
        actualizarContador();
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
                if (!esPersonalizada(idsAplicados)) {
                    idsAplicados = null;
                    campo.value = '';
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
        revisar.disabled = !seleccionado;
        nombreGrupo.textContent = seleccionado ? grupoSelect.selectedOptions[0].textContent : 'Sin grupo seleccionado';
        if (!seleccionado) {
            resumen.textContent = 'Selecciona un grupo';
        } else if (esPersonalizada(idsAplicados)) {
            resumen.textContent = 'Lista personalizada aplicada';
        } else if (alumnosBase) {
            resumen.textContent = `${alumnosBase.length} alumnos del grupo`;
        } else {
            resumen.textContent = carga ? 'Cargando alumnos…' : 'Abre la lista para reintentar la consulta';
        }
    }

    function cargarGrupo() {
        if (!grupoSelect.value || grupo === grupoSelect.value) {
            actualizarResumen();
            return;
        }
        grupo = grupoSelect.value;
        idsAplicados = listaInicial?.grupo === grupo ? new Set(listaInicial.alumnos) : null;
        if (idsAplicados === null) campo.value = '';
        listaInicial = null;
        ++solicitud;
        alumnosBase = null;
        alumnosAplicados = null;
        carga = null;
        consultarGrupo();
        actualizarResumen();
    }

    revisar.addEventListener('click', async () => {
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
        [incluidosIndicador, excluidosIndicador, agregadosIndicador].forEach(indicador => {
            indicador.textContent = '0';
        });
        filas.replaceChildren();
        mostrarMensaje(estado, 'Cargando alumnos…');
        aplicar.disabled = true;
        dialogo.showModal();
        await (carga || consultarGrupo());
        if (turno !== apertura || !dialogo.open) return;
        if (!alumnosBase) {
            mostrarMensaje(estado, 'No se pudo cargar la lista. Cierra la ventana y vuelve a intentarlo.');
            return;
        }
        if (alumnosAplicados === null) {
            alumnosAplicados = new Map(alumnosBase.map(alumno => [
                alumno.id, { ...alumno, incluido: idsAplicados === null || idsAplicados.has(alumno.id) },
            ]));
            for (const alumno of guardados) {
                if (idsAplicados?.has(alumno.id) && !alumnosAplicados.has(alumno.id)) {
                    alumnosAplicados.set(alumno.id, { ...alumno, incluido: true });
                }
            }
        }
        borrador = new Map(Array.from(alumnosAplicados, ([id, alumno]) => [id, { ...alumno }]));
        aplicar.disabled = false;
        buscarAlumno.disabled = !cuenta.value.trim();
        mostrarFilas();
    });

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
    cuenta.addEventListener('input', invalidarBusquedaAlumno);
    limpiarCuenta.addEventListener('click', () => {
        cuenta.value = '';
        invalidarBusquedaAlumno();
        cuenta.focus();
    });
    filtros.forEach(boton => boton.addEventListener('click', () => {
        seleccionarFiltro(boton.dataset.rosterFilter);
        if (borrador) mostrarFilas();
    }));
    dialogo.addEventListener('close', () => {
        borrador = null;
    });
    dialogo.querySelector('[data-cancel-roster]').addEventListener('click', () => dialogo.close());
    aplicar.addEventListener('click', () => {
        const alumnos = Array.from(borrador.values()).filter(alumno => alumno.incluido).map(alumno => alumno.id);
        const ids = new Set(alumnos);
        const personalizada = esPersonalizada(ids);
        idsAplicados = personalizada ? ids : null;
        // Si se restauró la lista del grupo, descarta también las filas agregadas y luego excluidas.
        alumnosAplicados = personalizada ? borrador : null;
        campo.value = personalizada ? JSON.stringify({ grupo, alumnos }) : '';
        actualizarResumen();
        dialogo.close();
    });

    formularioAgregar.addEventListener('submit', async evento => {
        evento.preventDefault();
        const matricula = cuenta.value.trim();
        if (!borrador || !matricula) return;
        invalidarBusquedaAlumno();
        const vigente = solicitudAlumno;
        const url = new URL(dialogo.dataset.studentUrl, window.location.origin);
        url.searchParams.set('cuenta', matricula);
        buscarAlumno.disabled = true;
        estadoInicial.hidden = true;
        mostrarMensaje(retroalimentacion, 'Buscando alumno…');
        try {
            const respuesta = await fetch(url);
            const alumno = await respuesta.json();
            if (vigente !== solicitudAlumno || !dialogo.open) return;
            if (!respuesta.ok) {
                mostrarMensaje(retroalimentacion, alumno.error || 'No se pudo buscar al alumno.');
                return;
            }
            alumnoEncontrado = {
                id: alumno.persona_id, nombre: alumno.nombre, matricula, incluido: true,
            };
            resultado.querySelector('[data-student-name]').textContent = alumnoEncontrado.nombre;
            resultado.querySelector('[data-student-account]').textContent = matricula;
            actualizarResultado();
            resultado.hidden = false;
            mostrarMensaje(retroalimentacion, '');
        } catch {
            if (vigente === solicitudAlumno && dialogo.open) mostrarMensaje(retroalimentacion, 'No se pudo buscar al alumno.');
        } finally {
            if (vigente === solicitudAlumno && dialogo.open) buscarAlumno.disabled = false;
        }
    });
    incorporar.addEventListener('click', () => {
        const alumno = alumnoEncontrado;
        borrador.set(alumno.id, { ...alumno, incluido: true });
        cuenta.value = '';
        invalidarBusquedaAlumno();
        buscador.value = '';
        seleccionarFiltro('todos');
        actualizarBusquedaLista();
        const fila = filas.querySelector(`[data-student-action="${alumno.id}"]`);
        fila?.scrollIntoView({ block: 'nearest' });
        fila?.focus({ preventScroll: true });
    });

    async function confirmarCambio(nuevoGrupo) {
        if (!grupo || nuevoGrupo === grupo || idsAplicados === null) return true;
        if (carga) await carga;
        if (!esPersonalizada(idsAplicados)) return true;
        return window.confirmarAccion(
            'Se descartarán los cambios realizados en la lista actual y se recuperarán los alumnos del nuevo grupo.',
            { title: '¿Cambiar de grupo?', acceptText: 'Cambiar grupo' },
        ).catch(() => false);
    }

    grupoSelect.addEventListener('change', cargarGrupo);
    cargarGrupo();
    return { cargarGrupo, confirmarCambio };
}
