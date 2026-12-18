(function () {
    function mayusculasSinAcentos(valor) {
        return valor.normalize('NFC')
            .replace(/[^Ññ]+/gu, (parte) => parte.normalize('NFD').replace(/\p{M}/gu, ''))
            .toUpperCase()
            .normalize('NFC')
            .replace(/\p{Zs}/gu, ' ');
    }

    function normalizarNombre(valor) {
        return mayusculasSinAcentos(valor).replace(/[^\p{L} ]/gu, '');
    }

    function actualizarNombre(evento) {
        if (evento.isComposing) return;

        const campo = evento.currentTarget;
        const valor = campo.value;
        const nuevoValor = normalizarNombre(valor);
        if (nuevoValor === valor) return;

        const inicio = normalizarNombre(valor.slice(0, campo.selectionStart)).length;
        const fin = normalizarNombre(valor.slice(0, campo.selectionEnd)).length;
        const direccion = campo.selectionDirection;
        campo.value = nuevoValor;
        campo.setSelectionRange(inicio, fin, direccion);
    }

    window.salaNombres = { mayusculasSinAcentos, normalizarNombre };

    const selector = 'input[data-event-first-name], input[data-event-last-name], ' +
        'input[name="nombre_ponente_externo"], input[name="apellidos_ponente_externo"]';
    document.querySelectorAll(selector).forEach((campo) => {
        campo.addEventListener('input', actualizarNombre);
        campo.addEventListener('compositionend', actualizarNombre);
    });
})();
