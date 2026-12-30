/* Transporte y autorización comunes para los componentes diseñados de listas. */
(() => {
    'use strict';
    const dialogo = document.querySelector('[data-lista-acceso]');
    if (!dialogo) return;
    const formulario = dialogo.querySelector('form');
    const entrada = formulario.querySelector('input:not([type=hidden])');
    const mensaje = dialogo.querySelector('[data-lista-error]');
    const textoMensaje = mensaje.querySelector('[data-lista-error-text]');
    const aceptar = formulario.querySelector('[type=submit]');
    const metodos = dialogo.querySelectorAll('[data-lista-modo]');
    const visibilidad = dialogo.querySelector('[data-lista-visibilidad]');
    const csrf = formulario.querySelector('[name=csrfmiddlewaretoken]').value;
    const ruta = (plantilla, id) => plantilla.replace('/0/', '/' + encodeURIComponent(id) + '/');
    let resolver, clase, administrativo = false, peticion;
    function mostrarMensaje(texto = '') {
        textoMensaje.textContent = texto;
        mensaje.hidden = !texto;
        entrada.setAttribute('aria-invalid', String(Boolean(texto)));
    }
    async function json(url, opciones = {}) {
        const respuesta = await fetch(url, {credentials: 'same-origin', cache: 'no-store', ...opciones});
        const datos = await respuesta.json().catch(() => null);
        if (!respuesta.ok || !datos) {
            const error = new Error(datos?.error || 'No se pudo confirmar la operación. Se conserva el borrador.');
            error.codigo = datos?.codigo; throw error;
        }
        return datos;
    }
    const post = valores => ({method: 'POST', headers: {'X-CSRFToken': csrf}, body: new URLSearchParams(valores)});
    function modo(valor) {
        administrativo = valor; entrada.value = ''; entrada.setCustomValidity('');
        // Mantener el control como texto evita que el navegador trate la
        // cuenta docente como credencial guardable al cambiar de modo.
        entrada.type = 'text';
        entrada.inputMode = valor ? 'text' : 'numeric';
        entrada.setAttribute('data-cuenta-oculta', '');
        entrada.maxLength = valor ? 150 : 5;
        entrada.minLength = valor ? 0 : 5;
        entrada.pattern = valor ? '' : '[0-9]{5}';
        dialogo.querySelector('[data-lista-etiqueta]').textContent = valor ? 'Contraseña' : 'Número de cuenta del docente';
        dialogo.querySelector('[data-lista-identidad]').textContent = valor ? 'Operador autorizado de Sala' : 'Docente responsable';
        entrada.placeholder = valor ? 'Ingresa tu contraseña' : 'Ingresa el número de cuenta';
        aceptar.innerHTML = '<i class="fa-solid fa-lock" aria-hidden="true"></i>Autorizar';
        visibilidad.hidden = false;
        visibilidad.setAttribute('aria-label', valor ? 'Mostrar contraseña' : 'Mostrar número de cuenta');
        visibilidad.setAttribute('aria-pressed', 'false');
        visibilidad.querySelector('i').className = 'fa-regular fa-eye';
        metodos.forEach(boton => {
            const seleccionado = boton.dataset.listaModo === (valor ? 'operador' : 'docente');
            boton.classList.toggle('is-selected', seleccionado);
            boton.setAttribute('aria-pressed', String(seleccionado));
        });
        mostrarMensaje(); entrada.focus();
    }
    entrada.addEventListener('input', () => {
        if (administrativo) return;
        const valorOriginal = entrada.value;
        const conteniaNoNumeros = /[^0-9]/.test(valorOriginal);
        const cuenta = valorOriginal.replace(/[^0-9]/g, '').slice(0, 5);
        if (entrada.value !== cuenta) entrada.value = cuenta;
        const errorLongitud = cuenta && cuenta.length !== 5
            ? 'El número de cuenta debe tener exactamente 5 dígitos.' : '';
        entrada.setCustomValidity(errorLongitud || (!cuenta ? 'Ingresa el número de cuenta del docente.' : ''));
        mostrarMensaje(conteniaNoNumeros
            ? 'El número de cuenta solo debe contener números.'
            : errorLongitud);
    });
    entrada.addEventListener('blur', () => {
        if (administrativo || !entrada.value) return;
        const error = entrada.value.length === 5 ? '' : 'El número de cuenta debe tener exactamente 5 dígitos.';
        entrada.setCustomValidity(error);
        mostrarMensaje(error);
    });
    dialogo.querySelector('[data-lista-cerrar]').addEventListener('click', () => dialogo.close());
    dialogo.querySelector('[data-lista-cancelar]').addEventListener('click', () => dialogo.close());
    metodos.forEach(boton => boton.addEventListener('click', () => modo(boton.dataset.listaModo === 'operador')));
    visibilidad.addEventListener('click', () => {
        const mostrar = entrada.hasAttribute('data-cuenta-oculta');
        entrada.toggleAttribute('data-cuenta-oculta', !mostrar);
        visibilidad.setAttribute('aria-pressed', String(mostrar));
        visibilidad.setAttribute('aria-label', mostrar
            ? (administrativo ? 'Ocultar contraseña' : 'Ocultar número de cuenta')
            : (administrativo ? 'Mostrar contraseña' : 'Mostrar número de cuenta'));
        visibilidad.querySelector('i').className = mostrar ? 'fa-regular fa-eye-slash' : 'fa-regular fa-eye';
        entrada.focus();
    });
    dialogo.addEventListener('close', () => {
        peticion?.abort(); entrada.value = ''; aceptar.disabled = false;
        const terminar = resolver; resolver = null; terminar?.(null);
    });
    formulario.addEventListener('submit', async evento => {
        evento.preventDefault();
        if (aceptar.disabled) return;
        if (!administrativo && !/^[0-9]{5}$/.test(entrada.value)) {
            mostrarMensaje(entrada.value
                ? 'El número de cuenta debe tener exactamente 5 dígitos.'
                : 'Ingresa el número de cuenta del docente.');
            entrada.focus();
            return;
        }
        if (administrativo && !entrada.value) return;
        aceptar.disabled = true; mostrarMensaje();
        const valores = {clase_id: clase};
        valores[administrativo ? 'password' : 'cuenta'] = entrada.value;
        entrada.value = '';
        peticion = new AbortController();
        try {
            const datos = await json(dialogo.dataset.autorizarUrl, {...post(valores), signal: peticion.signal});
            if (!dialogo.open) return;
            const terminar = resolver; resolver = null;
            dialogo.close(); terminar?.(datos);
        } catch (error) {
            if (dialogo.open) mostrarMensaje(error.message);
        } finally { aceptar.disabled = false; }
    });
    async function autorizar(id) {
        if (dialogo.open) throw new Error('Cierra la confirmación abierta antes de continuar.');
        clase = id; modo(false);
        const respuesta = new Promise(resolve => {resolver = resolve;});
        dialogo.showModal(); entrada.focus();
        const datos = await respuesta;
        if (!datos) throw new Error('Autorización cancelada. Se conserva la selección.');
        return datos;
    }
    async function datos(id) { return json(ruta(dialogo.dataset.datosUrl, id)); }
    async function guardar(id, alumnos, revision, alcance = 'sesion', operadorAgenda = false) {
        const enviar = () => json(ruta(dialogo.dataset.guardarUrl, id), post({
            alumnos: JSON.stringify(alumnos), revision, alcance,
            ...(operadorAgenda ? {operador_agenda: '1'} : {}),
        }));
        try { return await enviar(); }
        catch (error) {
            if (error.codigo !== 'autorizacion_requerida') throw error;
            await autorizar(id);
            return enviar();
        }
    }
    async function buscar(parametros) {
        const url = new URL(dialogo.dataset.buscarUrl, location.origin);
        Object.entries(parametros).forEach(([clave, valor]) => {if (valor != null) url.searchParams.set(clave, valor);});
        const datos = await json(url);
        const alumno = datos.alumnos[0];
        if (!alumno) throw new Error('No se encontró un alumno de carrera compatible.');
        return alumno;
    }
    async function acceso(id, alGuardar, operadorAgenda = false) {
        const estado = operadorAgenda ? await datos(id) : await autorizar(id);
        return {
            ...estado,
            buscarAlumno: cuenta => buscar({clase_id: id, cuenta}),
            guardar: (ids, revision, alcance) => guardar(id, ids, revision, alcance, operadorAgenda),
            alGuardar,
        };
    }
    window.ListasClase = {json, post, datos, guardar, buscar, autorizar, acceso, ruta};
})();
