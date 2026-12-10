function estadoFormularioClase(campos, leerValor = campo => campo.type === 'checkbox' ? campo.checked : campo.value.trim()) {
    return JSON.stringify(campos.map(leerValor));
}

function prepararProteccionSalidaClase(formulario, {
    tieneCambios, mensaje, alDescartar, alEnviar, alVolver, eventosAdicionales = [], warningIcon = false,
}) {
    let enviando = false;
    let salidaPendiente = false;

    function advertirSalida(evento) {
        evento.preventDefault();
        evento.returnValue = '';
    }

    function actualizarProteccion() {
        if (!enviando && tieneCambios()) window.addEventListener('beforeunload', advertirSalida);
        else window.removeEventListener('beforeunload', advertirSalida);
    }

    async function protegerSalida(salir) {
        if (salidaPendiente) return false;
        if (tieneCambios()) {
            salidaPendiente = true;
            const descartar = await window.confirmarAccion(mensaje, {
                title: '¿Descartar los cambios?',
                cancelText: 'Seguir editando',
                acceptText: 'Descartar y salir',
                danger: true,
                warningIcon,
            }).catch(() => false);
            salidaPendiente = false;
            if (!descartar) return false;
            alDescartar?.();
        }
        window.removeEventListener('beforeunload', advertirSalida);
        salir();
        return true;
    }

    for (const evento of ['input', 'change', ...eventosAdicionales]) {
        formulario.addEventListener(evento, actualizarProteccion);
    }
    formulario.addEventListener('submit', evento => {
        if (evento.defaultPrevented) return;
        enviando = true;
        actualizarProteccion();
        alEnviar?.();
    });
    window.addEventListener('pageshow', evento => {
        if (!evento.persisted) return;
        enviando = false;
        alVolver?.();
        actualizarProteccion();
    });
    actualizarProteccion();
    return protegerSalida;
}
