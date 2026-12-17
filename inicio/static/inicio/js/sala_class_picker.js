// Los paneles se montan en body para evitar recortes en la cuadrícula.
function posicionarDebajoAgenda(trigger, panel) {
    panel.classList.add('sala-agenda-desplegable');
    const rect = trigger.getBoundingClientRect();
    const limite = document.documentElement.clientWidth - panel.offsetWidth - 12;
    panel.style.left = Math.max(12, Math.min(rect.left, limite)) + window.scrollX + 'px';
    panel.style.top = rect.bottom + window.scrollY + 8 + 'px';
}

// El select conserva el valor confirmado. El texto escrito solo filtra el catálogo.
function prepararSelectorClase(select, input, {
    antesDeCambiar, alCambiar, actualizarTooltip, materia = false
} = {}) {
    const panel = input.closest('.sala-search-select');
    const lista = panel.querySelector('[role="listbox"]');
    const etiqueta = panel.querySelector('.registros-selected-subject');
    const normalizar = texto => texto.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase('es-MX');
    const seleccion = () => select.value ? select.selectedOptions[0].textContent : '';
    const mensaje = materia ? 'Selecciona una materia de la lista.' : 'Selecciona una opción de la lista.';
    let revision = 0;

    function cerrar(restaurar = false) {
        lista.hidden = true;
        input.setAttribute('aria-expanded', 'false');
        if (restaurar || select.value) {
            input.value = seleccion();
            input.setCustomValidity('');
        }
        if (etiqueta) {
            etiqueta.textContent = seleccion();
            etiqueta.hidden = !select.value;
        }
        actualizarTooltip?.();
    }

    async function elegir(opcion) {
        const cambio = select.value !== opcion.value;
        const turno = revision;
        input.focus({ preventScroll: true });
        cerrar(true);
        if (cambio && antesDeCambiar && !await antesDeCambiar()) return;
        if (turno !== revision || !select.contains(opcion)) return;
        select.value = opcion.value;
        cerrar(true);
        if (cambio) alCambiar();
    }

    function mostrar() {
        if (input.disabled) return;
        const consulta = normalizar(input.value.trim());
        const opciones = Array.from(select.options).filter(opcion =>
            opcion.value && normalizar(opcion.textContent).includes(consulta));
        lista.replaceChildren(...opciones.map(opcion => {
            const boton = document.createElement('button');
            boton.type = 'button';
            boton.className = 'sala-search-select-option';
            boton.tabIndex = -1;
            boton.setAttribute('role', 'option');
            boton.setAttribute('aria-selected', String(select.value === opcion.value));
            boton.dataset.value = opcion.value;
            boton.textContent = opcion.textContent;
            boton.disabled = opcion.disabled;
            boton.addEventListener('mousedown', evento => evento.preventDefault());
            boton.addEventListener('click', () => elegir(opcion));
            return boton;
        }));
        if (!opciones.length) {
            const aviso = document.createElement('div');
            aviso.className = 'sala-search-select-empty';
            aviso.textContent = materia ? 'No se encontraron materias.' : 'No se encontraron opciones.';
            lista.append(aviso);
        }
        lista.hidden = false;
        lista.scrollTop = 0;
        if (etiqueta) etiqueta.hidden = true;
        input.setAttribute('aria-expanded', 'true');
    }

    function abrir() {
        if (!lista.hidden || input.disabled) return;
        if (select.value) input.value = '';
        mostrar();
        if (panel.closest('.sala-form-panel--schedule')) lista.scrollIntoView({ block: 'nearest' });
    }

    input.addEventListener('focus', abrir);
    input.addEventListener('click', abrir);
    input.addEventListener('input', () => {
        input.setCustomValidity(input.value && input.value !== seleccion() ? mensaje : '');
        mostrar();
    });
    panel.addEventListener('focusout', evento => {
        if (!panel.contains(evento.relatedTarget)) cerrar();
    }, true);
    document.addEventListener('click', evento => {
        if (!lista.hidden && !panel.contains(evento.target)) cerrar();
    });
    panel.addEventListener('keydown', evento => {
        if (evento.isComposing) return;
        if (evento.key === 'Escape' && !lista.hidden) {
            evento.preventDefault();
            input.focus({ preventScroll: true });
            cerrar();
        } else if (evento.key === 'ArrowDown' || evento.key === 'ArrowUp') {
            evento.preventDefault();
            abrir();
            const botones = Array.from(lista.querySelectorAll('button:enabled'));
            const indice = botones.indexOf(evento.target);
            if (evento.key === 'ArrowDown') botones[indice + 1]?.focus();
            else if (indice > 0) botones[indice - 1].focus();
            else input.focus({ preventScroll: true });
        } else if (evento.key === 'Enter' && evento.target === input && !lista.hidden) {
            evento.preventDefault();
            lista.querySelector('button:enabled')?.click();
        }
    });

    function sincronizar() {
        ++revision;
        cerrar(true);
    }
    return { cerrar, sincronizar };
}
