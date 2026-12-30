function prepararRegistroIndividual(panel, buscarAlumno, servicios = {}) {
    const vista = panel.querySelector('[data-scheduled-preview]');
    const tarjetas = vista.querySelector('[data-preview-roster]');
    const indicacion = vista.querySelector('[data-preview-scroll-hint]');
    const plantilla = vista.querySelector('[data-preview-student-row]');
    const filtro = vista.querySelector('[data-preview-filter]');
    const estadoFiltro = vista.querySelector('[data-preview-filter-status]');
    const total = vista.querySelector('[data-preview-total]');
    const registrados = vista.querySelector('[data-preview-selected]');
    const progreso = vista.querySelector('[data-preview-progress]');
    const asignados = vista.querySelector('[data-preview-equipment]');
    const filtros = [...vista.querySelectorAll('[data-preview-list-filter]')];
    const dialogo = vista.querySelector('[data-entry-dialog]');
    const captura = dialogo.querySelector('[data-entry-identity]');
    const identidad = captura.querySelector('input');
    const asignacion = dialogo.querySelector('[data-entry-assignment]');
    const equipo = asignacion.querySelector('select');
    const estado = dialogo.querySelector('#estadoEntradaIndividual');
    const nombreActivo = dialogo.querySelector('#alumnoEntradaIndividual');
    const aceptar = dialogo.querySelector('.app-confirm-accept');
    let claseId;
    let activa = null;
    const agregar = vista.querySelector('[data-preview-add]');
    const administrar = vista.querySelector('[data-preview-manage]');
    let editor;
    let versionLista = 0;

    administrar.addEventListener('click', async () => {
        if (!disponible || administrar.disabled) return;
        if (!servicios.autorizarLista || !claseId) {
            window.salaToast('info', 'Solo el docente de la clase o personal autorizado de Sala de Cómputo puede administrar la lista. La verificación aún no está disponible.', 'Acceso restringido');
            return;
        }
        const version = versionLista;
        administrar.disabled = true;
        administrar.setAttribute('aria-busy', 'true');
        try {
            const acceso = await servicios.autorizarLista({ claseId });
            if (version !== versionLista) return;
            if (acceso?.autorizado !== true || String(acceso.claseId) !== String(claseId)) {
                window.salaToast('warning', 'No se autorizó la administración de esta clase.', 'Acceso restringido');
                return;
            }
            if (!Array.isArray(acceso.grupoOriginal) || !Array.isArray(acceso.incluidos)) {
                throw new Error('Lista incompleta');
            }
            editor = inicializarListaClase(null, null, acceso);
            editor.addEventListener('close', () => {
                if (version === versionLista) {
                    editor = null;
                    administrar.focus({ preventScroll: true });
                }
            }, { once: true });
        } catch {
            if (version === versionLista) window.salaToast('warning', 'No se pudo abrir la administración de la lista.');
        } finally {
            if (version === versionLista) {
                administrar.disabled = false;
                administrar.removeAttribute('aria-busy');
            }
        }
    });

    const botonAgregar = vista.querySelector('[data-preview-toggle-add]');
    const estadoInicialBusqueda = agregar.querySelector('[data-preview-search-state]');
    const formulario = vista.querySelector('[data-preview-search]');
    const cuenta = formulario.querySelector('input');
    const verCuenta = formulario.querySelector('[data-preview-visibility]');
    const botonBuscar = formulario.querySelector('button[type="submit"]');
    const estadoBusqueda = vista.querySelector('[data-preview-search-status]');
    const resultado = vista.querySelector('[data-preview-result]');
    const incorporar = resultado.querySelector('[data-preview-include-student]');
    const buscarOtro = resultado.querySelector('[data-preview-search-another]');
    let equipos = [];
    let lista = [];
    let candidato = null;
    let cuentaCandidata = '';
    let versionBusqueda = 0;

    let filtroActual = 'pendientes';
    let disponible = false;
    const normalizar = texto => texto.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase().trim();
    const estaEnLista = id => [...tarjetas.children].some(fila => fila.dataset.alumnoId === String(id));

    let cierrePanel;
    function cerrarPanel() {
        clearTimeout(cierrePanel);
        agregar.classList.remove('cerrando');
        agregar.inert = false;
        if (agregar.open) agregar.close();
        botonAgregar.setAttribute('aria-expanded', 'false');
        limpiarBusqueda();
    }

    function ocultarPanel(alCerrar) {
        if (!agregar.open || agregar.inert) return;
        ++versionBusqueda;
        agregar.inert = true;
        agregar.classList.add('cerrando');
        const finalizar = () => {
            cerrarPanel();
            botonAgregar.focus({ preventScroll: true });
            alCerrar?.();
        };
        if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) finalizar();
        else cierrePanel = setTimeout(finalizar, 180);
    }

    agregar.addEventListener('cancel', evento => {
        evento.preventDefault();
        ocultarPanel();
    });
    agregar.addEventListener('click', evento => {
        if (evento.target === agregar) ocultarPanel();
    });
    agregar.querySelectorAll('[data-preview-cancel-student]').forEach(boton => {
        boton.addEventListener('click', () => ocultarPanel());
    });
    buscarOtro.addEventListener('click', () => {
        limpiarBusqueda();
        cuenta.focus({ preventScroll: true });
    });

    function mostrarEstadoBusqueda(mensaje, nivel = 'info', titulo = '') {
        estadoBusqueda.dataset.level = nivel;
        estadoBusqueda.replaceChildren();
        estadoBusqueda.hidden = !mensaje;
        if (mensaje) {
            const icono = document.createElement('i');
            const iconos = {success: 'fa-circle-check', warning: 'fa-triangle-exclamation', error: 'fa-circle-exclamation', info: 'fa-circle-info'};
            icono.className = `fa-solid ${iconos[nivel] || iconos.info}`;
            icono.setAttribute('aria-hidden', 'true');
            const contenido = document.createElement('span');
            if (titulo) {
                const encabezado = document.createElement('strong');
                encabezado.textContent = titulo;
                contenido.append(encabezado);
            }
            const descripcion = document.createElement('span');
            descripcion.textContent = mensaje;
            contenido.append(descripcion);
            estadoBusqueda.append(icono, contenido);
        }
        if (nivel === 'error') cuenta.setAttribute('aria-invalid', 'true');
        else cuenta.removeAttribute('aria-invalid');
    }

    function cambiarVisibilidad(campo, visible) {
        campo.toggleAttribute('data-cuenta-oculta', !visible);
        if (!CSS.supports('-webkit-text-security', 'disc')) {
            campo.type = visible ? 'text' : 'password';
        }
    }

    cambiarVisibilidad(cuenta, false);
    cambiarVisibilidad(identidad, false);

    function alternarVisibilidadCuenta(visible) {
        cambiarVisibilidad(cuenta, visible);
        verCuenta.setAttribute('aria-label', visible ? 'Ocultar número de cuenta' : 'Mostrar número de cuenta');
    }

    verCuenta.addEventListener('click', () => {
        alternarVisibilidadCuenta(cuenta.hasAttribute('data-cuenta-oculta'));
        cuenta.focus({ preventScroll: true });
    });

    const validarBusqueda = prepararBusquedaCuentaClase(
        cuenta, formulario.querySelector('[data-clear-student-search]'), botonBuscar, () => limpiarBusqueda(false),
        mensaje => mostrarEstadoBusqueda(mensaje, 'error'), estadoBusqueda
    );

    function limpiarBusqueda(restablecerCuenta = true) {
        ++versionBusqueda;
        candidato = null;
        cuentaCandidata = '';
        incorporar.disabled = false;
        incorporar.hidden = false;
        resultado.querySelectorAll('[data-preview-student-name], [data-preview-student-account], [data-preview-student-career], [data-preview-student-group]')
            .forEach(campo => { campo.textContent = ''; });
        resultado.hidden = true;
        estadoInicialBusqueda.hidden = false;
        formulario.hidden = false;
        if (restablecerCuenta) {
            formulario.reset();
            alternarVisibilidadCuenta(false);
        }
        mostrarEstadoBusqueda('');
        return validarBusqueda(true);
    }

    function actualizarFiltro() {
        const texto = normalizar(filtro.value);
        let visibles = 0;
        for (const fila of tarjetas.children) {
            const coincide = filtroActual === 'todos' ||
                (filtroActual === 'registrados') === fila.hasAttribute('data-registrado');
            const resaltada = filtroActual === 'pendientes' && fila.classList.contains('registro-reciente');
            fila.hidden = !(coincide || resaltada) || !fila.dataset.busqueda.includes(texto);
            if (!fila.hidden) visibles++;
        }
        const todos = tarjetas.children.length;
        const confirmados = tarjetas.querySelectorAll('[data-registrado]').length;
        const cantidades = { todos, pendientes: todos - confirmados, registrados: confirmados };
        total.textContent = todos;
        registrados.textContent = confirmados;
        progreso.max = todos || 1;
        progreso.value = confirmados;
        for (const boton of filtros) {
            boton.querySelector('span').textContent = cantidades[boton.dataset.previewListFilter];
        }
        asignados.textContent = tarjetas.querySelectorAll('[data-con-equipo]').length;
        indicacion.hidden = visibles <= 4;
        tarjetas.tabIndex = visibles ? 0 : -1;
        estadoFiltro.hidden = visibles > 0;
        estadoFiltro.textContent = !disponible ? 'No fue posible cargar la lista.' :
            filtroActual === 'pendientes' && cantidades.pendientes === 0 ? 'No quedan alumnos por registrar' :
            !tarjetas.children.length ? 'La lista de la clase está vacía.' :
            texto ? 'No hay coincidencias en este filtro.' :
            'Aún no hay entradas registradas.';
    }

    function mostrarEntrada(fila, entrada) {
        fila.dataset.registrado = '';
        fila.toggleAttribute('data-con-equipo', Boolean(entrada.equipo || entrada.equipoId));
        fila.querySelector('[data-entry-start]').disabled = true;
        fila.querySelector('[data-entry-start]').hidden = true;
        const estado = fila.querySelector('[data-entry-status]');
        estado.hidden = false;
        estado.classList.toggle('has-exit', Boolean(entrada.salida));
        estado.querySelector('[data-entry-label]').textContent = entrada.salida
            ? 'Salida registrada' : 'Registrado';
        estado.querySelector('small').textContent = [
            entrada.hora && 'Entrada ' + entrada.hora,
            entrada.salida && 'Salida ' + entrada.salida,
            entrada.equipo && 'Equipo ' + entrada.equipo
        ].filter(Boolean).join(' · ');
    }

    function agregarFila(alumno) {
        const fila = plantilla.content.firstElementChild.cloneNode(true);
        fila.dataset.alumnoId = alumno.id;
        fila.dataset.busqueda = normalizar(alumno.nombre);
        const nombre = fila.querySelector('[data-preview-row-name]');
        nombre.textContent = alumno.nombre;
        fila.querySelector('[data-preview-origin]').hidden = !alumno.incorporado;
        const accion = fila.querySelector('[data-entry-start]');
        accion.setAttribute('aria-label', 'Registrar entrada de ' + alumno.nombre);
        accion.addEventListener('click', () => abrirEntrada(fila, alumno.nombre));
        if (alumno.entrada?.confirmada === true) mostrarEntrada(fila, alumno.entrada);
        tarjetas.append(fila);
        return fila;
    }

    // Integración pendiente de Backend: confirmar la incorporación solicitada y guardar
    // su origen en la lista personalizada. Recuperarlo en la sesión y en las futuras
    // que correspondan. Editar clase debe permitir consultar, excluir y reincorporar
    // sin cambiar el grupo académico ni eliminar entradas históricas.
    function mostrarIncorporacion(fila) {
        fila.querySelector('[data-preview-origin]').hidden = false;
        filtro.value = '';
        seleccionarFiltro('todos');
        const limite = tarjetas.getBoundingClientRect().top + tarjetas.clientTop + tarjetas.clientHeight;
        const distancia = fila.getBoundingClientRect().bottom - limite;
        if (distancia > 0) {
            tarjetas.scrollBy({
                top: distancia,
                behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'
            });
        }
        fila.classList.add('sala-roster-row-added');
        window.salaToast('success', 'Alumno agregado a la lista correctamente.');
    }

    function aviso(mensaje = '') {
        estado.textContent = mensaje;
        estado.hidden = !mensaje;
    }

    const contadorEntrada = captura.querySelector('[data-entry-count]');
    const textoAccion = aceptar.querySelector('span');
    function actualizarCuentaEntrada() {
        contadorEntrada.textContent = identidad.value.length + '/' + identidad.maxLength;
    }

    const visibilidad = captura.querySelector('[data-entry-visibility]');
    const iconoCuenta = visibilidad.querySelector('i');
    function mostrarCuenta(visible) {
        cambiarVisibilidad(identidad, visible);
        iconoCuenta.classList.toggle('fa-eye', !visible);
        iconoCuenta.classList.toggle('fa-eye-slash', visible);
        visibilidad.setAttribute('aria-label', visible ? 'Ocultar número de cuenta' : 'Mostrar número de cuenta');
    }

    visibilidad.addEventListener('click', () => {
        if (identidad.disabled) return;
        mostrarCuenta(identidad.hasAttribute('data-cuenta-oculta'));
        identidad.focus({ preventScroll: true });
    });

    function restablecerDialogo() {
        mostrarCuenta(false);
        identidad.value = '';
        actualizarCuentaEntrada();
        equipo.replaceChildren(new Option('Sin equipo', ''));
        equipo.dispatchEvent(new Event('change', { bubbles: true }));
        equipo.disabled = false;
        nombreActivo.textContent = '';
        aviso();
        captura.hidden = false;
        asignacion.hidden = true;
        aceptar.disabled = false;
        textoAccion.textContent = 'Validar';
        identidad.disabled = false;
        identidad.removeAttribute('aria-invalid');
    }

    function prepararAsignacionIndividual(intento, cuenta, opcionesEquipos = equipos) {
        intento.validacion = cuenta;
        captura.hidden = true;
        asignacion.hidden = false;
        equipo.replaceChildren(new Option('Sin equipo', ''));
        for (const item of opcionesEquipos) equipo.add(new Option(item.nombre, item.id));
        equipo.dispatchEvent(new Event('change', { bubbles: true }));
        textoAccion.textContent = 'Confirmar entrada';
        aviso();
        equipo.disabled = false;
    }

    function cerrarEntrada() {
        activa?.fila.classList.remove('alumno-seleccionado');
        activa = null;
        identidad.value = '';
        actualizarCuentaEntrada();
        mostrarCuenta(false);
        if (!dialogo.open) return;
        dialogo.close();
        // Conservar el contenido durante la salida sin retener el número de cuenta.
        Promise.allSettled(dialogo.getAnimations().map(animacion => animacion.finished)).then(() => {
            if (!dialogo.open) restablecerDialogo();
        });
    }

    function abrirEntrada(fila, nombre) {
        if (!disponible || fila.hasAttribute('data-registrado')) return;
        cerrarPanel();
        restablecerDialogo();
        activa = { claseId, alumnoId: fila.dataset.alumnoId, fila };
        fila.classList.add('alumno-seleccionado');
        nombreActivo.textContent = nombre;
        dialogo.showModal();
        identidad.focus();
    }

    dialogo.querySelector('[data-entry-close]').addEventListener('click', cerrarEntrada);
    dialogo.querySelector('.app-confirm-cancel').addEventListener('click', cerrarEntrada);
    dialogo.addEventListener('cancel', evento => {
        evento.preventDefault();
        cerrarEntrada();
    });
    function avisarCuentaEntrada(mensaje) {
        if (errorCuentaAlumnoClase(identidad.value)) identidad.setAttribute('aria-invalid', 'true');
        aviso(mensaje);
    }
    limitarCuentaAlumnoClase(identidad, avisarCuentaEntrada);
    identidad.addEventListener('input', () => {
        actualizarCuentaEntrada();
        identidad.removeAttribute('aria-invalid');
        const error = identidad.value && errorCuentaAlumnoClase(identidad.value);
        if (error) avisarCuentaEntrada(error);
        else aviso();
    });

    // Los adaptadores opcionales traducirán respuestas del servidor a estados visuales.
    // La consulta de alumnos y el envío grupal no validan la identidad individual.
    dialogo.querySelector('form').addEventListener('submit', async evento => {
        evento.preventDefault();
        const intento = activa;
        if (!intento || aceptar.disabled) return;
        const { claseId, alumnoId, fila } = intento;
        const validando = asignacion.hidden;
        if (validando) {
            const error = !identidad.value ? 'Ingresa tu número de cuenta.' : errorCuentaAlumnoClase(identidad.value);
            if (error) {
                identidad.setAttribute('aria-invalid', 'true');
                aviso(error);
                identidad.focus();
                return;
            }
        }
        aceptar.disabled = true;
        equipo.disabled = true;
        aviso(validando ? 'Validando cuenta…' : 'Registrando entrada…');
        try {
            if (validando) {
                const cuenta = identidad.value;
                identidad.value = '';
                actualizarCuentaEntrada();
                mostrarCuenta(false);
                identidad.disabled = true;
                if (!servicios.validar) return aviso('La validación de cuenta aún no está disponible. Consulta al personal de la sala.');
                const respuesta = await servicios.validar({ claseId, alumnoId, cuenta });
                if (intento !== activa) return;
                if (respuesta.yaRegistrado) {
                    const entrada = { ...respuesta.entrada, confirmada: true };
                    lista.find(alumno => String(alumno.id) === alumnoId).entrada = entrada;
                    mostrarEntrada(fila, entrada);
                    cerrarEntrada();
                    actualizarFiltro();
                    return window.salaToast('info', 'Este alumno ya registró su entrada.');
                }
                if (respuesta.validada !== true) return aviso('La cuenta no corresponde al alumno seleccionado.');
                prepararAsignacionIndividual(intento, respuesta.validacion, respuesta.equipos ?? equipos);
                equipo.focus();
                return;
            }
            if (!servicios.confirmar) return aviso('El registro individual aún no está disponible.');
            const entrada = await servicios.confirmar({
                claseId, alumnoId, validacion: intento.validacion, equipoId: equipo.value
            });
            if (intento !== activa) return;
            if (entrada.yaRegistrado) return aviso('Este alumno ya registró su entrada.');
            if (entrada.equipoDisponible === false) {
                aviso('El equipo seleccionado ya no está disponible. Elige otro o continúa sin computadora.');
                return;
            }
            if (entrada.confirmada !== true) return aviso('No se confirmó la entrada. Consulta al personal de la sala.');
            lista.find(alumno => String(alumno.id) === alumnoId).entrada = entrada;
            mostrarEntrada(fila, entrada);
            if (entrada.equiposDisponibles) equipos = entrada.equiposDisponibles;
            cerrarEntrada();
            fila.classList.add('registro-reciente');
            fila.classList.toggle('registro-saliendo', filtroActual === 'pendientes');
            actualizarFiltro();
            setTimeout(() => {
                if (!tarjetas.contains(fila) || !fila.classList.contains('registro-reciente')) return;
                fila.classList.remove('registro-reciente', 'registro-saliendo');
                actualizarFiltro();
            }, 1400);
            filtro.focus({ preventScroll: true });
            window.salaToast('success', 'Entrada registrada correctamente.');
        } catch (error) {
            if (intento === activa) aviso(error.message || 'No se pudo confirmar la entrada. Intenta de nuevo.');
        } finally {
            if (intento === activa) {
                aceptar.disabled = false;
                equipo.disabled = false;
                identidad.disabled = !asignacion.hidden;
                if (!identidad.disabled) identidad.focus();
            }
        }
    });

    function seleccionarFiltro(valor) {
        if (filtroActual !== valor) {
            tarjetas.querySelectorAll('.registro-reciente').forEach(fila => {
                fila.classList.remove('registro-reciente', 'registro-saliendo');
            });
            filtroActual = valor;
            filtros.forEach(item => item.setAttribute('aria-pressed', String(item.dataset.previewListFilter === valor)));
        }
        actualizarFiltro();
    }

    for (const boton of filtros) {
        boton.addEventListener('click', () => seleccionarFiltro(boton.dataset.previewListFilter));
    }
    botonAgregar.addEventListener('click', () => {
        limpiarBusqueda();
        agregar.showModal();
        botonAgregar.setAttribute('aria-expanded', 'true');
        cuenta.focus({ preventScroll: true });
    });
    filtro.addEventListener('input', actualizarFiltro);
    formulario.addEventListener('submit', async evento => {
        evento.preventDefault();
        if (!disponible || !agregar.open || agregar.inert || botonBuscar.disabled) return;
        cuenta.value = cuenta.value.trim();
        const matricula = limpiarBusqueda(false);
        if (!matricula) return;
        const version = versionBusqueda;
        botonBuscar.disabled = true;
        mostrarEstadoBusqueda('Buscando alumno…');
        try {
            const alumno = await buscarAlumno(matricula);
            if (version !== versionBusqueda) return;
            if (alumno.encontrado !== true || !alumno.persona_id || !alumno.nombre) {
                mostrarEstadoBusqueda('Verifica el número de cuenta e inténtalo nuevamente.', 'error', 'Alumno no encontrado');
                return;
            }
            if (estaEnLista(alumno.persona_id)) {
                mostrarEstadoBusqueda('No es necesario agregarte nuevamente.', 'warning', 'Ya perteneces a esta lista');
                return;
            }
            if (alumno.excluido === true) {
                mostrarEstadoBusqueda('Consulta al personal de la sala para revisar tu incorporación.', 'warning', 'No puedes agregarte a esta lista');
                return;
            }
            if (alumno.pendiente === true) {
                mostrarEstadoBusqueda('Tu incorporación aún no está confirmada. Consulta al personal de la sala.', 'warning', 'Solicitud pendiente');
                return;
            }
            candidato = alumno.persona_id;
            cuentaCandidata = matricula;
            formulario.hidden = true;
            resultado.querySelector('[data-preview-student-name]').textContent = alumno.nombre;
            resultado.querySelector('[data-preview-student-account]').textContent = matricula;
            resultado.querySelector('[data-preview-student-career]').textContent = alumno.carrera || 'Sin carrera registrada';
            resultado.querySelector('[data-preview-student-group]').textContent = alumno.grupo || 'Sin grupo registrado';
            mostrarEstadoBusqueda('');
            estadoInicialBusqueda.hidden = true;
            resultado.hidden = false;
            incorporar.focus();
        } catch (error) {
            if (version === versionBusqueda) {
                const noEncontrado = /no se encontr[oó]/i.test(error?.message || '');
                mostrarEstadoBusqueda(
                    noEncontrado ? 'Verifica el número de cuenta e inténtalo nuevamente.' : (error?.message || 'Revisa tu conexión e inténtalo nuevamente.'),
                    'error',
                    noEncontrado ? 'Alumno no encontrado' : 'No se pudo completar la búsqueda'
                );
            }
        } finally {
            if (version === versionBusqueda) botonBuscar.disabled = false;
        }
    });


    incorporar.addEventListener('click', async () => {
        if (!candidato || incorporar.disabled) return;
        if (!servicios.solicitar) {
            mostrarEstadoBusqueda('Consulta al personal de la sala para completar la incorporación.', 'warning', 'No se pudo agregar al alumno');
            return;
        }
        const version = versionBusqueda;
        incorporar.disabled = true;
        mostrarEstadoBusqueda('Estamos confirmando tu incorporación a la lista.', 'info', 'Enviando solicitud');
        try {
            const respuesta = await servicios.solicitar({ claseId, alumnoId: candidato, cuenta: cuentaCandidata });
            if (version !== versionBusqueda) return;
            // Mostrar solo una incorporación confirmada con la fila devuelta por el servicio.
            const alumno = respuesta.alumno;
            if (respuesta.confirmada === true && !respuesta.error && !respuesta.pendiente && !respuesta.excluido &&
                !respuesta.duplicado && alumno?.nombre && String(alumno.id) === String(candidato)) {
                const incluido = { id: alumno.id, nombre: alumno.nombre, entrada: alumno.entrada,
                    incorporado: true };
                if (!estaEnLista(incluido.id)) {
                    lista.push(incluido);
                    mostrarIncorporacion(agregarFila(incluido));
                }
                ocultarPanel();
                return;
            }
            incorporar.disabled = false;
            if (typeof respuesta.error === 'string' && respuesta.error) mostrarEstadoBusqueda(respuesta.error, 'error', 'No se pudo agregar al alumno');
            else if (respuesta.pendiente === true) mostrarEstadoBusqueda('Tu incorporación aún no está confirmada. Consulta al personal de la sala.', 'warning', 'Solicitud pendiente');
            else if (respuesta.excluido) mostrarEstadoBusqueda('Consulta al personal de la sala para revisar tu incorporación.', 'warning', 'No puedes agregarte a esta lista');
            else if (respuesta.duplicado) mostrarEstadoBusqueda('No es necesario agregarte nuevamente.', 'warning', 'Ya perteneces a esta lista');
            else mostrarEstadoBusqueda('Inténtalo nuevamente o consulta al personal de la sala.', 'error', 'No se pudo confirmar la incorporación');
        } catch (error) {
            if (version === versionBusqueda) {
                incorporar.disabled = false;
                mostrarEstadoBusqueda(error?.message || 'Revisa tu conexión e inténtalo nuevamente.', 'error', 'No se pudo completar la operación');
            }
        }
    });

    function limpiar(visible = false, cargando = false) {
        ++versionLista;
        editor?.close();
        editor = null;
        administrar.disabled = true;
        administrar.removeAttribute('aria-busy');
        cerrarEntrada();
        claseId = null;
        lista = [];
        disponible = false;
        cerrarPanel();
        botonAgregar.disabled = true;
        filtro.value = '';
        filtroActual = 'pendientes';
        filtros.forEach(boton => boton.setAttribute('aria-pressed', String(boton.dataset.previewListFilter === filtroActual)));
        tarjetas.replaceChildren();
        tarjetas.scrollTop = 0;
        equipos = [];
        vista.hidden = !visible;
        actualizarFiltro();
        if (cargando) estadoFiltro.textContent = 'Cargando alumnos y equipos…';
    }

    function cargar(alumnos, equiposDisponibles, id) {
        limpiar(true);
        claseId = id;
        disponible = true;
        administrar.disabled = false;
        equipos = equiposDisponibles;
        lista = alumnos;
        lista.forEach(agregarFila);
        seleccionarFiltro('pendientes');
        botonAgregar.disabled = false;
    }

    function hayCambios() {
        // La lista, el buscador por nombre y los filtros son solo de consulta.
        const entradaPendiente = activa && (identidad.value.trim() || !asignacion.hidden);
        const incorporacionPendiente = agregar.open && !agregar.inert && (cuenta.value.trim() || candidato);
        return Boolean(entradaPendiente || incorporacionPendiente);
    }

    return { cargar, limpiar, hayCambios };
}
