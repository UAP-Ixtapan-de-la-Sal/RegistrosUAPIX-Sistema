function estadoFormularioClase(campos, leerValor = campo => campo.type === 'checkbox' ? campo.checked : campo.value.trim()) {
    return JSON.stringify(campos.map(leerValor));
}

function prepararProteccionSalidaClase(formulario, {
    tieneCambios, mensaje, alDescartar, alEnviar, alVolver, alRecargar, warningIcon = false,
}) {
    let salidaPendiente = false;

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
        salir();
        return true;
    }

    window.addEventListener('keydown', async evento => {
        const recarga = evento.key === 'F5' || ((evento.ctrlKey || evento.metaKey) && evento.key.toLowerCase() === 'r');
        const vistaClase = formulario.closest('#agendarClaseView');
        if (!recarga || evento.altKey || (vistaClase && vistaClase.classList.contains('sala-view-hidden'))) return;
        evento.preventDefault();
        if (salidaPendiente) return;
        salidaPendiente = true;
        const confirmar = await window.confirmarAccion(
            tieneCambios()
                ? 'Se guardará un borrador de la clase y después se recargará esta misma vista. Podrás decidir si recuperarlo.'
                : 'Se recargará esta misma vista de agendar clase.',
            { title: '¿Recargar el formulario?', acceptText: 'Guardar y recargar', cancelText: 'Seguir aquí' },
        ).catch(() => false);
        salidaPendiente = false;
        if (!confirmar) return;
        alRecargar?.();
        window.location.reload();
    });
    formulario.addEventListener('submit', evento => {
        if (evento.defaultPrevented) return;
        alEnviar?.();
    });
    window.addEventListener('pageshow', evento => {
        if (!evento.persisted) return;
        alVolver?.();
    });
    return protegerSalida;
}
