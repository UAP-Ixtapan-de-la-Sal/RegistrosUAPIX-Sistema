(function () {
    const endpoint = document.querySelector('[data-schedule-availability-url]')?.dataset.scheduleAvailabilityUrl;
    if (!endpoint) return;

    const pad = value => String(value).padStart(2, '0');
    const labelHora = value => {
        const [hour, minute] = value.split(':').map(Number);
        return `${pad(hour % 12 || 12)}:${pad(minute)} ${hour >= 12 ? 'p. m.' : 'a. m.'}`;
    };
    function montarDatas(form, fecha) {
        if (!fecha) return [];
        const start = new Date(`${fecha}T12:00:00`);
        const endInput = form.elements?.namedItem('fecha_fin_repeticion');
        const days = [...form.querySelectorAll('[name="dias_repeticion"]:checked')].map(item => Number(item.value));
        if (!endInput) return [fecha];
        if (!endInput.value || !days.length) return [];
        const end = new Date(`${endInput.value}T12:00:00`);
        if (Number.isNaN(end.valueOf()) || end < start || Number.isNaN(start.valueOf())) return [];
        const dates = [];
        for (let day = start; day <= end && dates.length < 120; day.setDate(day.getDate() + 1)) {
            if (days.includes((day.getDay() + 6) % 7)) {
                dates.push(`${day.getFullYear()}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}`);
            }
        }
        return dates;
    }

    function etiquetaFecha(iso, options = { weekday: 'short', day: '2-digit', month: 'short' }) {
        return new Date(`${iso}T12:00:00`).toLocaleDateString('es-MX', options);
    }

    function prepararPanel(mount, singleDate = false, showReservationDetails = true, eventView = false) {
        const panel = document.createElement('section');
        panel.className = `sala-availability-panel${eventView ? ' is-event-view' : ''}`;
        panel.setAttribute('aria-labelledby', `availability-title-${Math.random().toString(36).slice(2, 8)}`);
        const titleId = panel.getAttribute('aria-labelledby');
        const detailsMarkup = showReservationDetails ? `
            <details class="sala-availability-by-day${singleDate ? ' is-single-date' : ''}">
                <summary>${singleDate ? 'Consultar reservaciones del día' : 'Consultar disponibilidad por día'}</summary>
                <div class="sala-availability-day-content">
                    ${singleDate ? '' : `<label for="${titleId}-day">Selecciona un día</label>
                    <select class="sala-form-control" id="${titleId}-day" data-availability-day></select>`}
                    <div class="sala-availability-individual" data-availability-individual aria-live="polite"></div>
                </div>
            </details>` : '';
        panel.innerHTML = `
            <h3 class="sala-availability-heading" id="${titleId}"><i class="fa-regular fa-clock" aria-hidden="true"></i> Espacios disponibles</h3>
            <div class="sala-availability-common" data-availability-common aria-live="polite"></div>
            ${detailsMarkup}
            <p class="sala-availability-conflict" data-availability-conflict role="alert" hidden></p>`;
        mount.replaceChildren(panel);
        return {
            panel,
            common: panel.querySelector('[data-availability-common]'),
            daySelect: panel.querySelector('[data-availability-day]'),
            individual: panel.querySelector('[data-availability-individual]'),
            conflict: panel.querySelector('[data-availability-conflict]'),
            singleDate,
            showReservationDetails,
        };
    }

    function renderChips(target, intervals, kind = 'free') {
        target.replaceChildren();
        intervals.forEach(interval => {
            const chip = document.createElement('span');
            chip.className = `sala-availability-chip${kind === 'busy' ? ' is-occupied' : ''}`;
            chip.textContent = `${labelHora(interval.inicio)}–${labelHora(interval.fin)}`;
            target.append(chip);
        });
    }

    function renderReservationChips(target, blocks, start, end) {
        target.replaceChildren();
        blocks.forEach(block => {
            const conflict = Boolean(start && end && end > start && start < block.fin && end > block.inicio);
            const chip = document.createElement('span');
            chip.className = `sala-availability-chip is-occupied${conflict ? ' is-conflict' : ''}`;
            const activity = block.nombre ? ` · ${block.nombre}` : '';
            chip.textContent = `${conflict ? 'Conflicto · ' : ''}${labelHora(block.inicio)}–${labelHora(block.fin)} · ${block.tipo}${activity}`;
            target.append(chip);
        });
    }

    function preparar(raiz, config) {
        const form = config.form || raiz;
        const fecha = config.fecha || form.elements?.namedItem('fecha') || form.querySelector('[data-calendar-value]');
        const inicio = config.inicio || form.elements?.namedItem('hora_inicio');
        const fin = config.fin || form.elements?.namedItem('hora_fin');
        if (!fecha || !inicio || !fin) return;

        const mount = form.querySelector('[data-schedule-availability-mount]');
        const panel = mount ? prepararPanel(
            mount,
            config.singleDate === true,
            config.showReservationDetails !== false,
            config.eventView === true,
        ) : null;
        const slot = panel?.conflict || document.createElement('p');
        if (!panel) {
            slot.className = 'sala-schedule-availability';
            slot.dataset.scheduleAvailabilityMessage = '';
            slot.setAttribute('role', 'status');
            slot.setAttribute('aria-live', 'polite');
            slot.hidden = true;
            const field = fin.closest('.sala-form-field');
            if (config.statusTarget) config.statusTarget.after(slot);
            else (field || raiz).append(slot);
        }

        let currentRequest = 0;
        let latestData = {};
        let latestDates = [];
        let latestAvailabilityByDate = {};
        let latestAuthorizedHours = null;
        function clearErrors() {
            [fecha, inicio, fin].forEach(control => {
                const field = control.closest('.sala-form-field');
                const hadDynamicError = field?.hasAttribute('data-schedule-conflict');
                field?.removeAttribute('data-schedule-conflict');
                field?.querySelectorAll('[data-schedule-dynamic-error]').forEach(error => error.remove());
                if (hadDynamicError && ![...field.querySelectorAll('.sala-field-error')].some(error => !error.hidden)) {
                    field.classList.remove('has-error');
                }
            });
        }

        function addError(control, message, kind = 'limit') {
            const field = control.closest('.sala-form-field');
            if (!field) return;
            field.classList.add('has-error');
            field.dataset.scheduleConflict = 'true';
            let error = field.querySelector('[data-schedule-dynamic-error]');
            if (!error) {
                error = document.createElement('span');
                error.className = 'sala-field-error';
                error.dataset.scheduleDynamicError = '';
                field.append(error);
            }
            error.textContent = message;
            error.dataset.scheduleErrorKind = kind;
        }

        function mostrarDetalleDia() {
            if (!panel?.showReservationDetails) return;
            const date = panel.singleDate ? latestDates[0] : panel.daySelect?.value;
            if (!date) return;
            const bloques = latestData[date] || [];
            const bloquesVisibles = latestAuthorizedHours
                ? bloques.filter(block => block.fin > latestAuthorizedHours.inicio && block.inicio < latestAuthorizedHours.fin)
                : bloques;
            const libres = latestAvailabilityByDate[date] || [];
            panel.individual.replaceChildren();

            if (panel.singleDate) {
                if (!bloquesVisibles.length) {
                    const message = document.createElement('p');
                    message.className = 'sala-availability-note';
                    message.textContent = 'No hay reservaciones dentro del horario autorizado.';
                    panel.individual.append(message);
                    return;
                }
                const reservationsList = document.createElement('div');
                reservationsList.className = 'sala-availability-reservations-scroll';
                const chips = document.createElement('div');
                chips.className = 'sala-availability-chips';
                renderReservationChips(chips, bloquesVisibles, inicio.value, fin.value);
                reservationsList.append(chips);
                if (reservationsList.childElementCount) panel.individual.append(reservationsList);
                return;
            }

            if (libres.length) {
                const heading = document.createElement('strong');
                heading.textContent = 'Espacios libres de este día';
                panel.individual.append(heading);
                const chips = document.createElement('div');
                chips.className = 'sala-availability-chips';
                renderChips(chips, libres);
                panel.individual.append(chips);
            } else {
                const message = document.createElement('p');
                message.className = 'sala-availability-note';
                message.textContent = 'No hay intervalos disponibles en el horario autorizado para este día.';
                panel.individual.append(message);
            }
            if (bloquesVisibles.length) {
                const chips = document.createElement('div');
                chips.className = 'sala-availability-chips';
                renderReservationChips(chips, bloquesVisibles, inicio.value, fin.value);
                panel.individual.append(chips);
            } else {
                const message = document.createElement('p');
                message.className = 'sala-availability-note';
                message.textContent = 'No hay reservaciones dentro del horario autorizado para este día.';
                panel.individual.append(message);
            }
        }

        function mostrarResumenComun(dates, data) {
            if (!panel) return;
            const occupied = data.ocupados_por_fecha || {};
            latestData = occupied;
            latestDates = dates;
            latestAvailabilityByDate = data.espacios_por_fecha || {};
            latestAuthorizedHours = data.horario_autorizado || null;
            if (panel.daySelect) {
                const previousDay = panel.daySelect.value;
                panel.daySelect.replaceChildren();
                dates.forEach(date => {
                    const option = document.createElement('option');
                    option.value = date;
                    option.textContent = etiquetaFecha(date);
                    panel.daySelect.append(option);
                });
                if (dates.includes(previousDay)) panel.daySelect.value = previousDay;
            }

            panel.common.replaceChildren();
            if (data.horario_autorizado) {
                const scheduleNote = document.createElement('p');
                scheduleNote.className = 'sala-availability-hours';
                scheduleNote.textContent = `Horario autorizado: ${labelHora(data.horario_autorizado.inicio)}–${labelHora(data.horario_autorizado.fin)}`;
                panel.common.append(scheduleNote);
            }
            const libres = data.espacios_comunes || [];
            const note = document.createElement('p');
            note.className = 'sala-availability-note';
            if (libres.length) {
                const chips = document.createElement('div');
                chips.className = 'sala-availability-chips';
                renderChips(chips, libres);
                if (config.singleDate === true) panel.common.append(chips);
                else {
                    note.textContent = dates.length > 1
                        ? `Intervalos libres en común para las ${dates.length} fechas seleccionadas:`
                        : 'Intervalos libres en el horario autorizado:';
                    panel.common.append(note, chips);
                }
            } else {
                note.textContent = dates.length > 1
                    ? 'No hay horarios disponibles en común para todas las fechas seleccionadas.'
                    : 'No hay intervalos disponibles en el horario autorizado para esta fecha.';
                panel.common.append(note);
            }
            mostrarDetalleDia();
        }

        async function refresh() {
            if (!vistaActiva()) return;
            const request = ++currentRequest;
            clearErrors();
            if (panel) {
                panel.conflict.hidden = true;
                panel.common.textContent = 'Consultando disponibilidad…';
                delete panel.common.dataset.level;
            } else {
                slot.dataset.level = 'info';
                slot.textContent = 'Consultando disponibilidad…';
                slot.hidden = false;
            }
            const dates = montarDatas(form, fecha.value);
            if (!dates.length) {
                if (panel) {
                    panel.common.textContent = form.elements?.namedItem('fecha_fin_repeticion')
                        ? 'Selecciona el periodo y al menos un día de clase para consultar los espacios en común.'
                        : 'Selecciona una fecha para consultar los horarios.';
                    panel.daySelect?.replaceChildren();
                    panel.individual.replaceChildren();
                } else {
                    slot.textContent = 'Selecciona una fecha para consultar los horarios reservados.';
                    slot.hidden = false;
                }
                return;
            }
            const params = new URLSearchParams();
            dates.forEach(date => params.append('fecha', date));
            if (config.tipoActividad) params.set('tipo_actividad', config.tipoActividad);
            if (config.claseId) params.set('clase_id', config.claseId);
            if (config.eventoId) params.set('evento_id', config.eventoId);
            (config.claseIds || []).forEach(id => params.append('clase_ids', id));
            try {
                const response = await fetch(`${endpoint}?${params}`, { headers: { Accept: 'application/json' } });
                const data = await response.json();
                if (request !== currentRequest) return;
                if (!response.ok) throw new Error(data.error || 'No se pudo consultar la disponibilidad.');
                if (!panel) {
                    slot.hidden = true;
                    slot.textContent = '';
                    delete slot.dataset.level;
                }
                const occupied = data.ocupados_por_fecha || {};
                mostrarResumenComun(dates, data);
                const erroresLimite = [];
                if (config.validarEventoHoy && dates.length === 1 && data.horario_autorizado) {
                    const ahora = new Date();
                    const hoy = `${ahora.getFullYear()}-${pad(ahora.getMonth() + 1)}-${pad(ahora.getDate())}`;
                    if (dates[0] === hoy) {
                        const horaActual = `${pad(ahora.getHours())}:${pad(ahora.getMinutes())}`;
                        if (horaActual >= data.horario_autorizado.fin) {
                            const mensaje = 'La fecha de hoy ya no está disponible para agendar. Cambia de día.';
                            addError(fecha, mensaje, 'date-expired');
                        } else if (inicio.value) {
                            const inicioEvento = new Date(`${dates[0]}T${inicio.value}:00`);
                            const margen = new Date(ahora.getTime() - 5 * 60 * 1000);
                            if (inicioEvento < margen) {
                                const mensaje = 'La hora seleccionada ya pasó. Elige una hora posterior o cambia de día.';
                                erroresLimite.push(mensaje);
                                addError(inicio, mensaje, 'past-time');
                            }
                        }
                    }
                }
                if (config.tipoActividad && data.horario_autorizado) {
                    const allowedDays = new Set((form.closest('[data-schedule-weekdays]')?.dataset.scheduleWeekdays
                        || raiz.dataset.scheduleWeekdays || '').split(',').map(Number));
                    if (dates.some(date => {
                        const weekday = (new Date(`${date}T12:00:00`).getDay() + 6) % 7;
                        return !allowedDays.has(weekday);
                    })) {
                        erroresLimite.push(data.mensaje_dias);
                        addError(fecha, data.mensaje_dias);
                    }
                    if (inicio.value && inicio.value < data.horario_autorizado.inicio) {
                        erroresLimite.push(data.horario_autorizado.mensaje);
                        addError(inicio, data.horario_autorizado.mensaje);
                    }
                    if (inicio.value && inicio.value >= data.horario_autorizado.fin) {
                        const mensaje = data.horario_autorizado.mensaje;
                        if (!erroresLimite.includes(mensaje)) erroresLimite.push(mensaje);
                        addError(inicio, mensaje);
                    }
                    if (fin.value && fin.value > data.horario_autorizado.fin) {
                        const mensaje = data.horario_autorizado.mensaje;
                        if (!erroresLimite.includes(mensaje)) erroresLimite.push(mensaje);
                        addError(fin, mensaje);
                    }
                }
                const conflicts = [];
                for (const date of dates) {
                    for (const block of occupied[date] || []) {
                        const start = inicio.value;
                        const end = fin.value;
                        if (!start || !end || end <= start || start >= block.fin || end <= block.inicio) continue;
                        const fields = [];
                        if (start >= block.inicio && start < block.fin) fields.push(inicio);
                        if (end > block.inicio && end <= block.fin) fields.push(fin);
                        if (!fields.length) fields.push(inicio, fin);
                        conflicts.push({ date, block, fields });
                    }
                }
                let conflictMessage = '';
                if (conflicts.length) {
                    const first = conflicts[0];
                    const dateLabel = etiquetaFecha(first.date, { day: '2-digit', month: '2-digit', year: 'numeric' });
                    const who = `${first.block.tipo}${first.block.nombre ? ` (${first.block.nombre})` : ''}, ${labelHora(first.block.inicio)}–${labelHora(first.block.fin)}`;
                    const conflictDates = new Set(conflicts.map(conflict => conflict.date));
                    const eventConflictDetails = [...new Map(conflicts.map(({ block }) => [
                        `${block.inicio}|${block.fin}|${block.tipo}|${block.nombre || ''}`,
                        block,
                    ])).values()].map(block =>
                        `${labelHora(block.inicio)}–${labelHora(block.fin)} · ${block.tipo}${block.nombre ? ` · ${block.nombre}` : ''}`
                    );
                    conflictMessage = config.eventView
                        ? `El horario seleccionado presenta ${eventConflictDetails.length === 1 ? 'un conflicto' : 'conflictos'}: ${eventConflictDetails.join('; ')}.`
                        : panel
                            ? `El horario solicitado choca con ${conflicts.length} reservación(es) en ${conflictDates.size} fecha(s). Primer conflicto: ${dateLabel}, ${who}. Consulta por día para ver todos.`
                            : `Horario ocupado el ${dateLabel}: ${who}. Ajusta la hora señalada.`;
                    if (!config.eventView) erroresLimite.push(conflictMessage);
                    const datesByField = new Map();
                    for (const conflict of conflicts) {
                        conflict.fields.forEach(control => {
                            if (!datesByField.has(control)) datesByField.set(control, new Set());
                            datesByField.get(control).add(conflict.date);
                        });
                    }
                    datesByField.forEach((conflictDatesForField, control) => {
                        const fieldMessage = config.eventView
                            ? `Traslape con una reservación en ${conflictDatesForField.size} fecha(s).`
                            : `Traslapes en ${conflictDatesForField.size} fecha(s); consulta el detalle por día.`;
                        addError(control, fieldMessage, 'conflict');
                    });
                    if (panel && (panel.singleDate || panel.daySelect?.value)) {
                        mostrarDetalleDia();
                    }
                }
                if (config.eventView && (conflicts.length || erroresLimite.length)) {
                    slot.hidden = false;
                    slot.dataset.level = conflicts.length ? 'conflict' : 'error';
                    slot.textContent = [...erroresLimite, ...(conflicts.length ? [conflictMessage] : [])].join(' ');
                } else if (config.eventView) {
                    slot.hidden = true;
                    slot.textContent = '';
                    delete slot.dataset.level;
                } else if (erroresLimite.length) {
                    slot.hidden = false;
                    slot.dataset.level = 'error';
                    slot.textContent = erroresLimite.join(' ');
                } else {
                    slot.hidden = true;
                    slot.textContent = '';
                    delete slot.dataset.level;
                }
            } catch (error) {
                if (request !== currentRequest) return;
                if (panel) {
                    panel.common.textContent = error.message;
                    panel.common.dataset.level = 'error';
                } else {
                    slot.dataset.level = 'error';
                    slot.textContent = error.message;
                    slot.hidden = false;
                }
            }
        }

        panel?.daySelect?.addEventListener('change', mostrarDetalleDia);
        const scheduleView = form.closest('#agendarClaseView, #agendarEventoView');
        const scheduleType = scheduleView?.id === 'agendarClaseView' ? 'clase' : 'evento';
        const vistaActiva = () => !scheduleView || !scheduleView.classList.contains('sala-view-hidden');
        let refreshTimer;
        const solicitarRefresh = () => {
            if (!vistaActiva()) return;
            clearTimeout(refreshTimer);
            refreshTimer = setTimeout(refresh, 80);
        };
        [fecha, inicio, fin, ...form.querySelectorAll('[name="fecha_fin_repeticion"], [name="dias_repeticion"]')].forEach(control => {
            control.addEventListener('change', solicitarRefresh);
            control.addEventListener('input', solicitarRefresh);
        });
        if (scheduleView) {
            window.addEventListener('sala-schedule-view', event => {
                if (event.detail === scheduleType) refresh();
            });
        }
        if (vistaActiva()) refresh();
    }

    document.querySelectorAll('#agendarClaseView form.sala-registration-form, #agendarEventoView form.sala-registration-form').forEach(form => {
        const singleDate = Boolean(form.closest('#agendarEventoView'));
        preparar(form, {
            form,
            singleDate,
            tipoActividad: singleDate ? 'evento' : 'clase',
            validarEventoHoy: singleDate,
            eventView: singleDate,
            showReservationDetails: !singleDate,
        });
    });

    const editPage = document.querySelector('.sala-edit-booking-page');
    if (editPage) {
        const form = editPage.querySelector('form');
        const editType = editPage.dataset.editType;
        const claseIds = (editPage.dataset.seriesIds || '').split(',').filter(Boolean);
        preparar(editPage, {
            form,
            tipoActividad: editType === 'evento' ? 'evento' : 'clase',
            singleDate: editType === 'clase' || editType === 'evento',
            eventView: editType === 'evento',
            showReservationDetails: editType !== 'evento',
            claseId: editType === 'clase' ? editPage.dataset.sessionId : '',
            claseIds: editType === 'serie_clase' ? claseIds : [],
            eventoId: editType === 'evento' ? editPage.dataset.eventId : '',
        });
    }

    const manual = document.querySelector('[data-manual-class]');
    if (manual) {
        const date = manual.querySelector('#registroManualFecha');
        const times = manual.querySelectorAll('input[type="time"]');
        if (times.length === 2) preparar(manual, {
            form: manual,
            fecha: date,
            inicio: times[0],
            fin: times[1],
            statusTarget: manual.querySelector('.registros-manual-schedule'),
        });
    }
})();
