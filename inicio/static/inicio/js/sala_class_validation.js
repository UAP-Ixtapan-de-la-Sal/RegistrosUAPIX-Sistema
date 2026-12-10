function prepararCuentaDocenteClase(campo) {
    const longitudCuenta = 5;
    campo.maxLength = longitudCuenta;
    campo.minLength = longitudCuenta;
    campo.pattern = '[0-9]{' + longitudCuenta + '}';
    campo.title = 'Ingresa exactamente ' + longitudCuenta + ' dígitos.';
    const digitos = valor => valor.replace(/[^0-9]/g, '');
    const limitar = valor => valor.slice(0, campo.maxLength);

    campo.addEventListener('input', () => {
        const valor = limitar(digitos(campo.value));
        if (campo.value !== valor) {
            const cursor = limitar(digitos(campo.value.slice(0, campo.selectionStart))).length;
            campo.value = valor;
            campo.setSelectionRange(cursor, cursor);
        }
    });

    campo.addEventListener('paste', evento => {
        if (!evento.clipboardData) return;
        evento.preventDefault();
        const inicio = campo.selectionStart;
        const fin = campo.selectionEnd;
        const disponibles = Math.max(0, campo.maxLength - (campo.value.length - (fin - inicio)));
        const texto = digitos(evento.clipboardData.getData('text/plain')).slice(0, disponibles);
        if (!texto) return;
        campo.setRangeText(texto, inicio, fin, 'end');
        campo.dispatchEvent(new Event('input', { bubbles: true }));
    });
}

function errorCuentaDocenteClase(campo) {
    if (!campo.value.trim()) return 'Ingresa el número de cuenta del docente.';
    return campo.validity.patternMismatch ? campo.title : '';
}

function errorCuentaAlumnoClase(matricula) {
    if (/\s/.test(matricula)) return 'El número de cuenta no debe contener espacios intermedios';
    if (!/^[0-9]+$/.test(matricula)) return 'El número de cuenta solo debe contener números.';
    return matricula.length === 7 ? '' : 'El número de cuenta debe tener exactamente 7 dígitos.';
}

function fechaUtcClase(valor) {
    const fecha = new Date(valor + 'T00:00:00Z');
    return Number.isFinite(fecha.getTime()) && fecha.toISOString().slice(0, 10) === valor
        ? fecha.getTime() : NaN;
}

function diasEnPeriodoClase(inicio, fin, dias, limite) {
    if (!dias.size) return 0;
    let sesiones = 0;
    for (let fecha = inicio; fecha <= fin && sesiones < limite; fecha += 86400000) {
        // Django numera los días desde el lunes. UTC evita saltos por cambios de hora.
        if (dias.has((new Date(fecha).getUTCDay() + 6) % 7)) sesiones++;
    }
    return sesiones;
}

function fechaLocalClase(fecha) {
    return [
        fecha.getFullYear(),
        String(fecha.getMonth() + 1).padStart(2, '0'),
        String(fecha.getDate()).padStart(2, '0'),
    ].join('-');
}

function fechaMinimaClase(campo) {
    const hoy = fechaLocalClase(new Date());
    const inicio = campo.name === 'fecha_fin_repeticion' ? campo.form.elements.fecha.value : '';
    return Number.isFinite(fechaUtcClase(inicio)) && inicio > hoy ? inicio : hoy;
}

function erroresProgramacionClase(formulario, { recurrencia, revisarDias = recurrencia } = {}) {
    const campos = formulario.elements;
    const errores = new Map();
    const hoy = fechaUtcClase(fechaLocalClase(new Date()));
    const inicio = fechaUtcClase(campos.fecha.value);
    const fin = recurrencia ? fechaUtcClase(campos.fecha_fin_repeticion.value) : inicio;
    const fechaInicio = recurrencia ? 'de inicio' : 'de la sesión';

    if (!Number.isFinite(inicio)) errores.set('fecha', 'Selecciona una fecha ' + fechaInicio + ' válida.');
    else if (inicio < hoy) errores.set('fecha', 'La fecha ' + fechaInicio + ' no puede ser anterior a hoy.');

    if (recurrencia) {
        if (!Number.isFinite(fin)) errores.set('fecha_fin_repeticion', 'Selecciona una fecha final válida.');
        else if (fin < hoy) errores.set('fecha_fin_repeticion', 'La fecha final no puede ser anterior a hoy.');
        else if (fin < inicio) errores.set('fecha_fin_repeticion', 'La fecha final debe ser igual o posterior a la fecha inicial.');
    }

    const horaInicio = campos.hora_inicio.value.slice(0, 5);
    const horaFin = campos.hora_fin.value.slice(0, 5);
    if (!horaInicio) errores.set('hora_inicio', 'Selecciona la hora de inicio.');
    if (!horaFin) errores.set('hora_fin', 'Selecciona la hora de término.');
    else if (horaInicio && horaFin <= horaInicio) {
        errores.set('hora_fin', 'La hora de término debe ser posterior a la hora de inicio.');
    }

    if (revisarDias) {
        const dias = new Set(Array.from(formulario.querySelectorAll('[name="dias_repeticion"]:checked'), campo => Number(campo.value)));
        if (!dias.size) errores.set('dias_repeticion', 'Selecciona al menos un día de la semana.');
        else if (!errores.has('fecha') && !errores.has('fecha_fin_repeticion') && !diasEnPeriodoClase(inicio, fin, dias, 1)) {
            errores.set('dias_repeticion', 'No hay días seleccionados dentro del periodo indicado.');
        }
    }
    return errores;
}
