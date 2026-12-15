function prepararRegistroIndividual(panel, buscarAlumno, servicios = {}) {
    const vista = panel.querySelector('[data-scheduled-preview]');
    const tabla = vista.querySelector('[data-preview-roster]');
    const plantilla = vista.querySelector('[data-preview-student-row]');
    const filtro = vista.querySelector('[data-preview-filter]');
    const estadoFiltro = vista.querySelector('[data-preview-filter-status]');
    const total = vista.querySelector('[data-preview-total]');
    const registrados = vista.querySelector('[data-preview-selected]');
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
    const botonAgregar = vista.querySelector('[data-preview-toggle-add]');
    const formulario = vista.querySelector('[data-preview-search]');
    const cuenta = formulario.querySelector('input');
    const verCuenta = formulario.querySelector('[data-preview-visibility]');
    const botonBuscar = formulario.querySelector('button[type="submit"]');
    const estadoBusqueda = vista.querySelector('[data-preview-search-status]');
    const resultado = vista.querySelector('[data-preview-result]');
    const incorporar = resultado.querySelector('[data-preview-include-student]');
    let equipos = [];
    let lista = [];
    let candidato = null;
    let versionBusqueda = 0;

    let filtroActual = 'pendientes';
    let disponible = false;
    const normalizar = texto => texto.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase().trim();
    const estaEnLista = id => [...tabla.rows].some(fila => fila.dataset.alumnoId === String(id));

    // showModal coloca el diálogo en la capa superior, fuera del recorte del recuadro.
    const contenidoRegistro = vista.closest('.registros-kiosk-content');
    const lateral = agregar.querySelector('.sala-roster-add-content');
    function posicionarPanel() {
        const { left, top, width, height } = contenidoRegistro.getBoundingClientRect();
        Object.assign(agregar.style, {
            left: left + 'px', top: top + 'px', width: width + 'px', height: height + 'px'
        });
    }
    const dimensionesRegistro = new ResizeObserver(posicionarPanel);
    let cierrePanel;
    function cerrarPanel() {
        clearTimeout(cierrePanel);
        dimensionesRegistro.disconnect();
        window.removeEventListener('resize', posicionarPanel);
        window.removeEventListener('scroll', posicionarPanel, true);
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
        else cierrePanel = setTimeout(finalizar, 320);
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

    function mostrarEstadoBusqueda(mensaje, nivel = 'info') {
        estadoBusqueda.textContent = mensaje;
        estadoBusqueda.dataset.level = nivel;
        estadoBusqueda.hidden = !mensaje;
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

    function limpiarBusqueda(restablecerCuenta = true) {
        ++versionBusqueda;
        candidato = null;
        incorporar.disabled = false;
        resultado.querySelectorAll('dd').forEach(campo => { campo.textContent = ''; });
        resultado.hidden = true;
        formulario.hidden = false;
        if (restablecerCuenta) {
            formulario.reset();
            alternarVisibilidadCuenta(false);
        }
        mostrarEstadoBusqueda('');
        const matricula = cuenta.value.trim();
        const error = matricula ? errorCuentaAlumnoClase(matricula) : '';
        if (error) mostrarEstadoBusqueda(error, 'error');
        botonBuscar.disabled = !matricula || Boolean(error);
    }

    function actualizarFiltro() {
        const texto = normalizar(filtro.value);
        let visibles = 0;
        for (const fila of tabla.rows) {
            const coincide = filtroActual === 'todos' ||
                (filtroActual === 'registrados') === fila.hasAttribute('data-registrado');
            const resaltada = filtroActual === 'pendientes' && fila.classList.contains('registro-reciente');
            fila.hidden = !(coincide || resaltada) || !fila.dataset.busqueda.includes(texto);
            if (!fila.hidden) visibles++;
        }
        const todos = tabla.rows.length;
        const confirmados = tabla.querySelectorAll('[data-registrado]').length;
        const cantidades = { todos, pendientes: todos - confirmados, registrados: confirmados };
        total.textContent = todos;
        registrados.textContent = confirmados;
        for (const boton of filtros) {
            boton.querySelector('span').textContent = cantidades[boton.dataset.previewListFilter];
        }
        asignados.textContent = tabla.querySelectorAll('[data-con-equipo]').length;
        estadoFiltro.hidden = visibles > 0;
        estadoFiltro.textContent = !disponible ? 'No fue posible cargar la lista.' :
            filtroActual === 'pendientes' && cantidades.pendientes === 0 ? 'No quedan alumnos por registrar' :
            !tabla.rows.length ? 'La lista de la clase está vacía.' :
            texto ? 'No hay coincidencias en este filtro.' :
            'Aún no hay entradas registradas.';
    }

    function mostrarEntrada(fila, entrada) {
        fila.dataset.registrado = '';
        fila.toggleAttribute('data-con-equipo', Boolean(entrada.equipo || entrada.equipoId));
        fila.querySelector('[data-preview-row-name]').disabled = true;
        fila.querySelector('[data-entry-start]').disabled = true;
        fila.querySelector('[data-entry-start]').hidden = true;
        const estado = fila.querySelector('[data-entry-status]');
        estado.hidden = false;
        estado.querySelector('small').textContent = [
            entrada.hora, entrada.equipo && 'Equipo ' + entrada.equipo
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
        for (const boton of [nombre, accion]) {
            boton.addEventListener('click', () => abrirEntrada(fila, alumno.nombre));
        }
        if (alumno.entrada?.confirmada === true) mostrarEntrada(fila, alumno.entrada);
        tabla.append(fila);
        return fila;
    }

    // Integración pendiente de Backend: confirmar la incorporación directa y guardar
    // su origen en la lista personalizada. Recuperarlo en la sesión y en las futuras
    // que correspondan. Editar clase debe permitir consultar, excluir y reincorporar
    // sin cambiar el grupo académico ni eliminar entradas históricas.
    function mostrarIncorporacion(fila) {
        fila.querySelector('[data-preview-origin]').hidden = false;
        filtro.value = '';
        seleccionarFiltro('todos');
        const contenedor = tabla.closest('.registros-table-wrap');
        const limite = contenedor.getBoundingClientRect().top + contenedor.clientTop + contenedor.clientHeight;
        const distancia = fila.getBoundingClientRect().bottom - limite;
        if (distancia > 0) {
            contenedor.scrollBy({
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
        equipo.replaceChildren(new Option('No utilizaré computadora', ''));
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
    identidad.addEventListener('input', () => {
        actualizarCuentaEntrada();
        identidad.removeAttribute('aria-invalid');
        aviso();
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
                intento.validacion = respuesta.validacion;
                captura.hidden = true;
                asignacion.hidden = false;
                for (const item of respuesta.equipos ?? equipos) equipo.add(new Option(item.nombre, item.id));
                textoAccion.textContent = 'Confirmar entrada';
                aviso();
                equipo.disabled = false;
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
                if (!tabla.contains(fila) || !fila.classList.contains('registro-reciente')) return;
                fila.classList.remove('registro-reciente', 'registro-saliendo');
                actualizarFiltro();
            }, 1400);
            filtro.focus({ preventScroll: true });
            window.salaToast('success', 'Entrada registrada correctamente.');
        } catch {
            if (intento === activa) aviso('No se pudo conectar con el servidor. Verifica el estado de tu entrada con el personal.');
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
            tabla.querySelectorAll('.registro-reciente').forEach(fila => {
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
        posicionarPanel();
        dimensionesRegistro.observe(contenidoRegistro);
        window.addEventListener('resize', posicionarPanel);
        window.addEventListener('scroll', posicionarPanel, true);
        agregar.showModal();
        lateral.scrollTop = 0;
        botonAgregar.setAttribute('aria-expanded', 'true');
        cuenta.focus({ preventScroll: true });
    });
    filtro.addEventListener('input', actualizarFiltro);
    function revisarCuentaCapturada() {
        const original = cuenta.value;
        const digitos = original.replace(/\D/g, '');
        if (original !== digitos) {
            const cursor = original.slice(0, cuenta.selectionStart).replace(/\D/g, '').length;
            cuenta.value = digitos;
            cuenta.setSelectionRange(cursor, cursor);
        }
        limpiarBusqueda(false);
        if (original !== digitos) {
            const mensaje = /[^0-9\s]/.test(original)
                ? 'Solo se permiten números. Se quitaron los caracteres no válidos.'
                : 'Se quitaron los espacios.';
            mostrarEstadoBusqueda(mensaje, botonBuscar.disabled ? 'error' : 'info');
        } else if (!digitos) {
            mostrarEstadoBusqueda('Ingresa el número de cuenta de 7 dígitos.', 'error');
        }
    }

    cuenta.addEventListener('input', revisarCuentaCapturada);
    cuenta.addEventListener('paste', evento => {
        if (!evento.clipboardData) return;
        evento.preventDefault();
        // Limpiar antes de aplicar maxlength para conservar los siete dígitos al pegar.
        const texto = evento.clipboardData.getData('text/plain');
        const inicio = cuenta.selectionStart;
        const fin = cuenta.selectionEnd;
        const digitos = texto.replace(/\D/g, '');
        if (cuenta.value.length - (fin - inicio) + digitos.length > cuenta.maxLength) {
            mostrarEstadoBusqueda('La cuenta solo admite 7 dígitos. No se pegó el contenido.', 'warning');
            return;
        }
        cuenta.setRangeText(texto, inicio, fin, 'end');
        revisarCuentaCapturada();
    });
    cuenta.addEventListener('beforeinput', evento => {
        if (evento.inputType === 'insertText' && cuenta.value.length === cuenta.maxLength &&
            cuenta.selectionStart === cuenta.selectionEnd) {
            evento.preventDefault();
            mostrarEstadoBusqueda('La cuenta ya tiene los 7 dígitos permitidos.', 'warning');
        }
    });

    formulario.addEventListener('submit', async evento => {
        evento.preventDefault();
        if (!disponible || !agregar.open || agregar.inert || botonBuscar.disabled) return;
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
                mostrarEstadoBusqueda('No se encontró al alumno. Verifica el número de cuenta.', 'error');
                return;
            }
            if (estaEnLista(alumno.persona_id)) {
                mostrarEstadoBusqueda('El alumno ya está en la lista.', 'warning');
                return;
            }
            if (alumno.excluido === true) {
                mostrarEstadoBusqueda('Este alumno fue excluido previamente. Consulta al personal.', 'warning');
                return;
            }
            if (alumno.pendiente === true) {
                mostrarEstadoBusqueda('No se ha confirmado la incorporación de este alumno. Consulta al personal de la sala.', 'warning');
                return;
            }
            candidato = alumno.persona_id;
            cuenta.value = '';
            alternarVisibilidadCuenta(false);
            resultado.querySelector('[data-preview-student-name]').textContent = alumno.nombre;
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


    vista.querySelector('[data-preview-other-student]').addEventListener('click', () => {
        limpiarBusqueda();
        cuenta.focus();
    });
    incorporar.addEventListener('click', async () => {
        if (!candidato || incorporar.disabled) return;
        if (!servicios.solicitar) {
            mostrarEstadoBusqueda('La incorporación a la lista aún no está disponible. Consulta al personal de la sala.', 'warning');
            return;
        }
        const version = versionBusqueda;
        incorporar.disabled = true;
        mostrarEstadoBusqueda('Agregando al alumno a la lista…');
        try {
            const respuesta = await servicios.solicitar({ claseId, alumnoId: candidato });
            if (version !== versionBusqueda) return;
            // Mostrar solo una incorporación confirmada con la fila devuelta por el servicio.
            const alumno = respuesta.alumno;
            if (respuesta.confirmada === true && !respuesta.error && !respuesta.pendiente && !respuesta.excluido &&
                !respuesta.duplicado && alumno?.nombre && String(alumno.id) === String(candidato)) {
                const incluido = { id: alumno.id, nombre: alumno.nombre, entrada: alumno.entrada, incorporado: true };
                if (!estaEnLista(alumno.id)) lista.push(incluido);
                ocultarPanel(() => {
                    if (!estaEnLista(incluido.id)) mostrarIncorporacion(agregarFila(incluido));
                });
                return;
            }
            limpiarBusqueda();
            if (typeof respuesta.error === 'string' && respuesta.error) mostrarEstadoBusqueda(respuesta.error, 'warning');
            else if (respuesta.pendiente === true) mostrarEstadoBusqueda('La incorporación aún no se ha confirmado. Consulta al personal de la sala.', 'warning');
            else if (respuesta.excluido) mostrarEstadoBusqueda('Alumno excluido previamente. Consulta al personal.', 'warning');
            else if (respuesta.duplicado) mostrarEstadoBusqueda('El alumno ya está en la lista.', 'warning');
            else mostrarEstadoBusqueda('No se pudo confirmar la incorporación a la lista. Consulta al personal de la sala.', 'warning');
        } catch (error) {
            if (version === versionBusqueda) {
                incorporar.disabled = false;
                mostrarEstadoBusqueda(error?.message || 'Error de conexión. No se pudo verificar la incorporación.', 'warning');
            }
        }
    });

    function limpiar(visible = false, cargando = false) {
        cerrarEntrada();
        claseId = null;
        lista = [];
        disponible = false;
        cerrarPanel();
        botonAgregar.disabled = true;
        filtro.value = '';
        filtroActual = 'pendientes';
        filtros.forEach(boton => boton.setAttribute('aria-pressed', String(boton.dataset.previewListFilter === filtroActual)));
        tabla.replaceChildren();
        tabla.closest('.registros-table-wrap').scrollTop = 0;
        equipos = [];
        vista.hidden = !visible;
        actualizarFiltro();
        if (cargando) estadoFiltro.textContent = 'Cargando alumnos y equipos…';
    }

    function cargar(alumnos, equiposDisponibles, id) {
        limpiar(true);
        claseId = id;
        disponible = true;
        equipos = equiposDisponibles;
        lista = alumnos;
        lista.forEach(agregarFila);
        seleccionarFiltro(lista.some(alumno => alumno.entrada?.confirmada === true) ? 'todos' : 'pendientes');
        botonAgregar.disabled = false;
    }

    function hayCambios() {
        return Boolean(activa && (identidad.value || !asignacion.hidden) || agregar.open && candidato);
    }

    return { cargar, limpiar, hayCambios };
}
