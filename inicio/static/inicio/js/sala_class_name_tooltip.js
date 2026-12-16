function inicializarTooltipsNombresClase(camposNombre) {
    const tooltipNombre = document.createElement('div');
    tooltipNombre.id = 'salaClaseNombreCompleto';
    tooltipNombre.className = 'sala-class-name-tooltip';
    tooltipNombre.setAttribute('role', 'tooltip');
    tooltipNombre.hidden = true;
    document.body.appendChild(tooltipNombre);
    const medidorNombre = document.createElement('canvas').getContext('2d');
    let campoConCursor = null;
    let campoDescrito = null;
    let descripcionOriginal = null;
    let esperaTooltip;

    function ocultarTooltipNombre() {
        tooltipNombre.hidden = true;
        if (!campoDescrito) return;
        if (descripcionOriginal === null) campoDescrito.removeAttribute('aria-describedby');
        else campoDescrito.setAttribute('aria-describedby', descripcionOriginal);
        campoDescrito = null;
    }

    function actualizarTooltipNombre() {
        const campo = campoConCursor || document.activeElement;
        if (!medidorNombre || !camposNombre.includes(campo) || !campo.value || campo.disabled) {
            ocultarTooltipNombre();
            return;
        }
        const estilo = getComputedStyle(campo);
        medidorNombre.font = [estilo.fontStyle, estilo.fontWeight, estilo.fontSize, estilo.fontFamily].join(' ');
        const anchoTexto = medidorNombre.measureText(campo.value).width;
        const anchoContenido = campo.clientWidth - parseFloat(estilo.paddingLeft) - parseFloat(estilo.paddingRight);
        const espacioBorrar = campo.type === 'search' ? parseFloat(estilo.fontSize) : 0;
        const borde = campo.getBoundingClientRect();
        const anchoVentana = document.documentElement.clientWidth;
        const altoVentana = document.documentElement.clientHeight;
        if (!borde.width || borde.bottom <= 0 || borde.top >= altoVentana || anchoTexto + espacioBorrar <= anchoContenido) {
            ocultarTooltipNombre();
            return;
        }
        if (campoDescrito !== campo) {
            ocultarTooltipNombre();
            campoDescrito = campo;
            descripcionOriginal = campo.getAttribute('aria-describedby');
            campo.setAttribute('aria-describedby', [descripcionOriginal, tooltipNombre.id].filter(Boolean).join(' '));
        }
        tooltipNombre.textContent = campo.value;
        tooltipNombre.hidden = false;
        const margen = 8;
        const sobreCampo = borde.top - tooltipNombre.offsetHeight - margen;
        tooltipNombre.style.left = Math.max(margen, Math.min(borde.left, anchoVentana - tooltipNombre.offsetWidth - margen)) + 'px';
        tooltipNombre.style.top = (sobreCampo >= margen ? sobreCampo : Math.max(margen,
            Math.min(borde.bottom + margen, altoVentana - tooltipNombre.offsetHeight - margen))) + 'px';
    }

    function programarTooltipNombre() {
        clearTimeout(esperaTooltip);
        esperaTooltip = setTimeout(actualizarTooltipNombre, 160);
    }

    for (const campo of camposNombre) {
        campo.addEventListener('pointerenter', (event) => {
            if (event.pointerType === 'touch') return;
            clearTimeout(esperaTooltip);
            campoConCursor = campo;
            actualizarTooltipNombre();
        });
        campo.addEventListener('pointerleave', () => {
            campoConCursor = null;
            programarTooltipNombre();
        });
        campo.addEventListener('focus', () => {
            campoConCursor = null;
            actualizarTooltipNombre();
        });
        campo.addEventListener('blur', programarTooltipNombre);
        campo.addEventListener('input', actualizarTooltipNombre);
    }
    tooltipNombre.addEventListener('pointerenter', () => clearTimeout(esperaTooltip));
    tooltipNombre.addEventListener('pointerleave', programarTooltipNombre);
    document.addEventListener('keydown', (event) => {
        if (event.key !== 'Escape' || tooltipNombre.hidden) return;
        clearTimeout(esperaTooltip);
        ocultarTooltipNombre();
    });
    for (const evento of ['resize', 'scroll']) {
        window.addEventListener(evento, () => {
            if (!tooltipNombre.hidden) actualizarTooltipNombre();
        }, { passive: true });
    }

    return actualizarTooltipNombre;
}
