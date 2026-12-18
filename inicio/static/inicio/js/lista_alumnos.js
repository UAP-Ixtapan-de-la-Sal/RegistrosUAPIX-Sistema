/* Transporte y autorización comunes para los componentes diseñados de listas. */
(() => {
    'use strict';
    const dialogo = document.querySelector('[data-lista-acceso]');
    if (!dialogo) return;
    const formulario = dialogo.querySelector('form');
    const entrada = formulario.querySelector('input:not([type=hidden])');
    const mensaje = dialogo.querySelector('[data-lista-error]');
    const aceptar = formulario.querySelector('[type=submit]');
    const csrf = formulario.querySelector('[name=csrfmiddlewaretoken]').value;
    const ruta = (plantilla, id) => plantilla.replace('/0/', '/' + encodeURIComponent(id) + '/');
    let resolver, clase, administrativo = false, peticion;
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
        administrativo = valor; entrada.value = '';
        entrada.type = valor ? 'password' : 'text';
        entrada.inputMode = valor ? 'text' : 'numeric';
        entrada.toggleAttribute('data-cuenta-oculta', !valor);
        entrada.maxLength = valor ? 150 : 20;
        dialogo.querySelector('[data-lista-etiqueta]').textContent = valor ? 'Contraseña del operador actual' : 'Número de cuenta del docente';
        dialogo.querySelector('[data-lista-identidad]').textContent = valor ? 'Operador autorizado de Sala' : 'Docente responsable';
        const cambiar = dialogo.querySelector('[data-lista-modo]');
        if (cambiar) cambiar.textContent = valor ? 'Confirmar como docente' : 'Usar autorización del operador';
        mensaje.textContent = ''; entrada.focus();
    }
    dialogo.querySelector('[data-lista-cerrar]').addEventListener('click', () => dialogo.close());
    dialogo.querySelector('[data-lista-modo]')?.addEventListener('click', () => modo(!administrativo));
    dialogo.addEventListener('close', () => {
        peticion?.abort(); entrada.value = ''; aceptar.disabled = false;
        const terminar = resolver; resolver = null; terminar?.(null);
    });
    formulario.addEventListener('submit', async evento => {
        evento.preventDefault();
        if (aceptar.disabled || !entrada.value.trim()) return;
        aceptar.disabled = true; mensaje.textContent = '';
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
            if (dialogo.open) mensaje.textContent = error.message;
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
    async function guardar(id, alumnos, revision, alcance = 'sesion') {
        const enviar = () => json(ruta(dialogo.dataset.guardarUrl, id), post({
            alumnos: JSON.stringify(alumnos), revision, alcance,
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
    async function acceso(id, alGuardar) {
        const estado = await autorizar(id);
        return {
            ...estado,
            buscarAlumno: cuenta => buscar({clase_id: id, cuenta}),
            guardar: (ids, revision, alcance) => guardar(id, ids, revision, alcance),
            alGuardar,
        };
    }
    window.ListasClase = {json, post, datos, guardar, buscar, autorizar, acceso, ruta};
})();
