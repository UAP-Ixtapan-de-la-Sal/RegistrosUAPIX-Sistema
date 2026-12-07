(function () {
    'use strict';
    const root = document.querySelector('[data-lista-editor]');
    if (!root) return;
    const find = (name) => root.querySelector('[data-lista-' + name + ']');
    const csrf = root.querySelector('[name=csrfmiddlewaretoken]').value;
    let roster = new Map(), results = new Map(), revision = '';
    let personal = false, canEdit = false, authorized = false, allowed = true;
    let loaded = false, loading = false, authBusy = false, dirty = false;
    let recurrent = false, searchVersion = 0;

    function editable() {
        return allowed && loaded && canEdit && authorized && !loading && !authBusy;
    }
    function message(text, error = false) {
        find('mensaje').textContent = text;
        find('mensaje').classList.toggle('is-error', error);
    }
    async function json(url, options = {}) {
        const response = await fetch(url, {
            credentials: 'same-origin', cache: 'no-store', ...options
        });
        const data = await response.json().catch(() => null);
        if (data?.codigo === 'autorizacion_requerida') authorized = false;
        if (data?.codigo === 'sin_permiso') { allowed = false; authorized = false; }
        if (!response.ok || !data) {
            render();
            throw new Error(data?.error || 'No se pudo confirmar la operación. Comprueba tu sesión y recarga cuando corresponda.');
        }
        return data;
    }
    function table(body, values, search) {
        body.replaceChildren();
        values.forEach((alumno) => {
            const row = document.createElement('tr');
            const cell = document.createElement('td');
            const check = document.createElement('input');
            check.type = 'checkbox'; check.value = alumno.id;
            check.setAttribute('aria-label', 'Seleccionar ' + alumno.nombre);
            check.disabled = !editable() || (search && roster.has(alumno.id));
            cell.append(check); row.append(cell);
            [alumno.matricula || '—', alumno.nombre, alumno.grupo].forEach((text) => {
                const td = document.createElement('td');
                td.textContent = text; row.append(td);
            });
            body.append(row);
        });
    }
    function render() {
        table(find('actual'), [...roster.values()], false);
        table(find('resultados'), [...results.values()], true);
        find('estado').textContent = loaded
            ? roster.size + ' alumnos · ' + (personal ? 'Lista guardada' : 'Lista inicial del grupo, sin guardar')
                + (dirty ? ' · Cambios pendientes de guardar' : '')
            : 'Cargando lista…';
        find('form').querySelectorAll('button, select, input[type=search]').forEach((control) => {
            control.disabled = !editable();
        });
        find('guardar').disabled = !editable() || roster.size === 0;
        find('validacion').hidden = !loaded || roster.size > 0;
        find('alcance').querySelector('[value=siguientes]').hidden = !recurrent;
        find('alcance').querySelector('[value=siguientes]').disabled = !recurrent;
        if (!recurrent) find('alcance').value = 'sesion';
        find('autorizacion').hidden = !allowed || !loaded || !canEdit || authorized;
        find('autorizacion').querySelectorAll('button, input[type=password]').forEach((control) => {
            control.disabled = loading || authBusy || !allowed;
        });
    }
    function apply(data) {
        roster = new Map(data.alumnos.map((alumno) => [alumno.id, alumno]));
        revision = data.revision;
        personal = data.personalizada;
        canEdit = data.puede_editar;
        recurrent = data.recurrente;
        authorized = data.autorizada;
        loaded = true;
        dirty = false;
    }
    async function load() {
        loading = true; render();
        try {
            apply(await json(root.dataset.datosUrl));
            if (!canEdit) message('Sesión realizada o con registros: su lista se conserva para consulta.');
            else message('Confirma la contraseña del operador para habilitar los cambios.');
        } catch (error) {
            canEdit = false; message(error.message, true);
        } finally { loading = false; render(); }
    }
    async function search() {
        if (!editable()) return;
        const currentVersion = ++searchVersion;
        const url = new URL(root.dataset.buscarUrl, location.origin);
        url.searchParams.set('q', find('busqueda').value.trim());
        try {
            const data = await json(url);
            if (currentVersion !== searchVersion || !editable()) return;
            results = new Map(data.alumnos.map((alumno) => [alumno.id, alumno]));
            render();
            message(data.hay_mas ? 'Se muestran los primeros 30 resultados. Precisa la búsqueda.'
                : data.alumnos.length + ' alumnos encontrados.');
        } catch (error) { message(error.message, true); }
    }
    find('buscar').addEventListener('click', search);
    find('busqueda').addEventListener('keydown', (event) => {
        if (event.key === 'Enter') { event.preventDefault(); search(); }
    });
    find('autorizacion').addEventListener('submit', async (event) => {
        event.preventDefault();
        if (loading || authBusy || !loaded || !canEdit || !allowed) return;
        authBusy = true; render();
        try {
            await json(root.dataset.autorizarUrl, {
                method: 'POST',
                body: new URLSearchParams({password: find('password').value}),
                headers: {'X-CSRFToken': csrf}
            });
            authorized = true;
            find('autorizacion-mensaje').textContent = '';
            message('Edición autorizada durante 10 minutos. Se conserva la selección actual.');
        } catch (error) {
            authorized = false;
            find('autorizacion-mensaje').textContent = error.message;
        } finally {
            find('password').value = '';
            authBusy = false; render();
        }
    });
    find('agregar').addEventListener('click', () => {
        if (!editable()) return;
        find('resultados').querySelectorAll('input:checked').forEach((check) => {
            const id = Number(check.value);
            roster.set(id, results.get(id));
        });
        dirty = true; render();
    });
    find('quitar').addEventListener('click', () => {
        if (!editable()) return;
        find('actual').querySelectorAll('input:checked').forEach((check) => {
            roster.delete(Number(check.value));
        });
        dirty = true; render();
    });
    find('form').addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!editable()) return;
        if (roster.size === 0) {
            message('Agrega al menos un alumno con perfil Alumno para guardar la lista.', true);
            return;
        }
        const values = new URLSearchParams({
            alumnos: JSON.stringify([...roster.keys()]),
            revision, alcance: find('alcance').value
        });
        ++searchVersion;
        loading = true; render();
        try {
            const data = await json(root.dataset.guardarUrl, {
                method: 'POST', body: values, headers: {'X-CSRFToken': csrf}
            });
            apply(data);
            message('Lista guardada en ' + data.sesiones_actualizadas + ' sesión(es).');
        } catch (error) { message(error.message, true); }
        finally { loading = false; render(); }
    });
    window.addEventListener('beforeunload', (event) => {
        if (dirty) { event.preventDefault(); event.returnValue = ''; }
    });
    load();
})();
