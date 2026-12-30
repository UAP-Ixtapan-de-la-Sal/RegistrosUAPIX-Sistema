(() => {
    const view = document.getElementById('incidenciasView');
    const menu = [...view.querySelectorAll('[data-incident-section]')];
    const panes = [...view.querySelectorAll('[data-incident-pane]')];
    const historyForm = document.getElementById('incidentHistoryFilters');
    const rangeDisplay = historyForm.querySelector('[data-range-display]');
    const rangeStart = historyForm.querySelector('[data-range-start]');
    const rangeEnd = historyForm.querySelector('[data-range-end]');
    const rangePanel = document.getElementById(rangeDisplay.getAttribute('aria-controls'));
    const exportForm = document.getElementById('incidentExportForm');
    const table = view.querySelector('[data-report-table]');
    const pagination = view.querySelector('.sala-incident-pagination');
    const actions = document.getElementById('incidentActions');
    const dialog = document.getElementById('incidentDialog');
    const pageSize = 25;

    let activePane = panes[0];
    let records;
    let loading;
    let page = 1;
    let actionButton;
    let selectedReport;
    let editingReport;
    let renderId = 0;

    function endpoint(params) {
        const url = new URL(view.dataset.historyUrl, window.location.href);
        url.search = params.toString();
        return url;
    }

    async function request(url, options) {
        const response = await fetch(url, options);
        if (response.ok && !response.redirected) return response;
        const isJson = response.headers.get('Content-Type')?.includes('application/json');
        const message = isJson ? (await response.json()).error : '';
        throw new Error(message || 'No fue posible consultar los reportes.');
    }

    function loadRecords() {
        if (records) return Promise.resolve(records);
        if (loading) return loading;
        loading = (async () => {
            const rows = [];
            let totalPages = 1;
            for (let number = 1; number <= totalPages; number += 1) {
                const response = await request(endpoint(new URLSearchParams({pagina: number})));
                const data = await response.json();
                rows.push(...data.incidencias.map(([date, equipment, description, user, impideUso], index) => ({
                    date, equipment, description, user, impideUso,
                    id: data.edicion?.[index]?.id,
                    editUrl: data.edicion?.[index]?.url,
                })));
                totalPages = data.paginas;
            }
            records = rows;
            const select = historyForm.elements.equipo;
            const selected = select.value;
            const equipment = [...new Set(rows.map(row => row.equipment))].sort((a, b) => a.localeCompare(b, 'es', {numeric: true}));
            select.replaceChildren(new Option('Todos los equipos', ''), ...equipment.map(value => new Option(value, value)));
            if (equipment.includes(selected)) select.value = selected;
            return rows;
        })().finally(() => { loading = null; });
        return loading;
    }

    function paramsFor(form) {
        const params = new URLSearchParams(new FormData(form));
        const from = rangeStart.value;
        const to = rangeEnd.value;
        if (from && to && from > to) {
            throw new Error('La fecha inicial debe ser anterior o igual a la fecha final.');
        }
        params.set('desde', from);
        params.set('hasta', to);
        return params;
    }

    function matching(rows, params) {
        const from = params.get('desde');
        const to = params.get('hasta');
        const equipment = params.get('equipo');
        const query = (params.get('q') || '').trim().toLocaleLowerCase('es');
        return rows.filter(report => {
            const date = report.date.slice(0, 10).split('/').reverse().join('-');
            const textMatches = [report.folio, assetFor(report), report.description].some(
                value => value?.toLocaleLowerCase('es').includes(query)
            );
            return (!from || date >= from) && (!to || date <= to)
                && (!equipment || report.equipment === equipment) && textMatches;
        });
    }

    function hideActions() {
        if (!actions.matches(':popover-open')) return;
        actions.hidePopover();
        actionButton?.setAttribute('aria-expanded', 'false');
    }

    function openActions(button, report) {
        if (actions.matches(':popover-open') && actionButton === button) {
            hideActions();
            return;
        }
        hideActions();
        actionButton = button;
        selectedReport = report;
        actions.showPopover();
        const anchor = button.getBoundingClientRect();
        actions.style.left = `${Math.max(8, anchor.right - actions.offsetWidth)}px`;
        actions.style.top = `${anchor.bottom + actions.offsetHeight + 8 <= innerHeight
            ? anchor.bottom : Math.max(8, anchor.top - actions.offsetHeight)}px`;
        button.setAttribute('aria-expanded', 'true');
        actions.firstElementChild.focus();
    }

    const equipmentCatalog = document.getElementById('incidentEquipment');
    const editFields = [...exportForm.querySelectorAll('[data-edit-value]')];
    const editToggles = [...exportForm.querySelectorAll('[data-edit-toggle]')];
    const editStatus = exportForm.querySelector('[data-edit-status]');
    const demo = {
        folio: 'DEMO-001', date: '02/12/2026 10:30', equipment: 'PC 05',
        asset: 'BP-DEMO-05', description: 'El monitor no muestra señal.',
        user: 'Operador de ejemplo', demo: true,
    };
    function assetFor(report) {
        return report.asset || [...equipmentCatalog.options].find(option =>
            option.value && option.textContent.trim() === report.equipment
        )?.dataset.asset;
    }

    function showDialog(title, icon, details, options = {}) {
        exportForm.reset();
        editingReport = options.edit || null;
        editToggles.forEach(toggle => { toggle.checked = false; });
        editFields.forEach(field => {
            field.disabled = true;
            field.setCustomValidity('');
        });
        dialog.returnValue = '';
        dialog.querySelector('h2').textContent = title;
        dialog.querySelector('[data-dialog-icon]').className = `fa-solid ${icon}`;
        const note = dialog.querySelector('[data-dialog-note]');
        note.hidden = !options.note;
        note.textContent = options.note || '';
        dialog.querySelector('[data-dialog-details]').replaceChildren(...details.map(([label, text]) => {
            const pair = document.createElement('div');
            const term = document.createElement('dt');
            const value = document.createElement('dd');
            term.textContent = label;
            value.textContent = text || '—';
            pair.append(term, value);
            return pair;
        }));

        const edit = dialog.querySelector('[data-dialog-edit]');
        edit.hidden = !options.edit;
        if (options.edit) {
            const report = options.edit;
            const teamSelect = exportForm.elements.equipo_id;
            const teamOptions = (report.equipos || []).map(team => {
                const label = team.bien_patrimonial
                    ? `${team.nombre} · ${team.bien_patrimonial}` : team.nombre;
                return new Option(label, team.id);
            });
            if (report.demo && report.equipo_id == null) {
                teamOptions.unshift(new Option(report.equipment, 'demo'));
            }
            teamSelect.replaceChildren(new Option('Selecciona el equipo', ''), ...teamOptions);
            teamSelect.value = report.equipo_id == null ? (report.demo ? 'demo' : '') : String(report.equipo_id);
            exportForm.elements.descripcion.value = report.description || '';
            exportForm.elements.impide_uso.value = report.impideUso == null
                ? '' : String(Boolean(report.impideUso));
            editStatus.textContent = report.impideUso == null
                ? 'Este reporte todavía no tiene una respuesta sobre la disponibilidad. Marca el campo para definirla.'
                : 'Los campos sin marcar conservarán sus datos actuales.';
        }
        const confirm = exportForm.querySelector('[value="preview"]');
        confirm.hidden = !options.confirm;
        confirm.textContent = options.confirm || '';
        exportForm.querySelector('[value="cancel"]').textContent = options.confirm ? 'Cancelar' : 'Cerrar';
        dialog.showModal();
    }

    async function showReport(action, report) {
        const summary = [['Folio', report.folio], ['Fecha y hora', report.date], ['Equipo afectado', report.equipment]];
        const demoNote = report.demo ? 'Datos de demostración.' : '';
        if (action === 'detail') {
            summary[0][0] = 'Folio del reporte';
            summary[1][1] = report.date?.replace(/^(\d{2}\/\d{2}\/\d{4})\s+(\d{2}:\d{2})$/, '$1 · $2 h');
            if (/^\d+$/.test(report.equipment)) {
                summary[2][1] = `Equipo ${report.equipment.padStart(2, '0')}`;
            }
            const status = report.impideUso == null ? 'Sin decisión registrada'
                : report.impideUso ? 'Sí, esta incidencia lo retira temporalmente de los selectores'
                    : 'No, esta incidencia no genera un bloqueo temporal';
            const details = [...summary, ['Bien patrimonial', assetFor(report)], ['Descripción de la falla', report.description],
                ['¿Impide usar el equipo?', status],
                ['Responsable', report.user]];
            showDialog('Detalle del reporte', 'fa-eye', details, {note: demoNote});
        } else if (action === 'edit') {
            if (report.demo) {
                showDialog('Editar reporte', 'fa-pen', summary, {
                    note: demoNote, edit: report, confirm: 'Guardar cambios',
                });
                return;
            }
            try {
                if (!report.editUrl) throw new Error('Recarga el historial para poder editar este reporte.');
                const response = await request(report.editUrl, {cache: 'no-store'});
                const current = await response.json();
                Object.assign(report, {
                    equipment: current.equipo,
                    equipment_id: current.equipo_id,
                    asset: current.bien_patrimonial,
                    description: current.descripcion,
                    impideUso: current.impide_uso,
                    date: current.fecha_reporte,
                    user: current.usuario,
                    equipos: current.equipos,
                });
                const details = [['Folio', report.folio], ['Fecha y hora', report.date], ['Equipo afectado', report.equipment]];
                showDialog('Editar reporte', 'fa-pen', details, {
                    edit: report, confirm: 'Guardar cambios',
                });
            } catch (error) {
                window.salaToast?.('error', error.message || 'No fue posible cargar el reporte.');
            }
        } else if (action === 'delete') {
            const trigger = actionButton;
            try {
                const accepted = await window.confirmarAccion('Esta acción solo es una vista previa.', {
                    title: '¿Eliminar reporte?',
                    acceptText: 'Eliminar reporte',
                    danger: true,
                    details: summary.map(([label, value]) => [label, value || '—']),
                    reasonLabel: 'Motivo de eliminación',
                });
                if (accepted) showPreviewNotice();
            } catch {
                window.salaToast?.('error', 'No fue posible mostrar la confirmación.');
            } finally {
                trigger?.focus();
            }
        }
    }

    function showPreviewNotice() {
        window.salaToast?.('info', 'Esta acción está disponible como vista previa.', 'Bitácora de fallas');
    }

    actions.addEventListener('click', event => {
        const button = event.target.closest('[data-report-action]');
        if (!button) return;
        hideActions();
        showReport(button.dataset.reportAction, selectedReport);
    });
    editToggles.forEach(toggle => toggle.addEventListener('change', () => {
        const field = editFields.find(item => item.dataset.editValue === toggle.dataset.editToggle);
        if (!field) return;
        field.disabled = !toggle.checked;
        field.setCustomValidity('');
        if (toggle.checked) field.focus();
    }));
    editFields.forEach(field => field.addEventListener('input', () => field.setCustomValidity('')));
    exportForm.addEventListener('submit', async event => {
        if (event.submitter?.value !== 'preview' || dialog.querySelector('[data-dialog-edit]').hidden) return;
        event.preventDefault();
        const submitter = event.submitter;
        if (submitter.disabled) return;
        const report = editingReport;
        const selectedFields = editToggles.filter(toggle => toggle.checked).map(toggle => toggle.dataset.editToggle);
        if (!selectedFields.length) {
            window.salaToast?.('info', 'Selecciona al menos un campo para editar.');
            return;
        }
        const description = exportForm.elements.descripcion.value.trim();
        if (selectedFields.includes('descripcion')) {
            exportForm.elements.descripcion.setCustomValidity(description ? '' : 'Escribe la descripción de la falla.');
        }
        if (selectedFields.includes('equipo')) {
            exportForm.elements.equipo_id.setCustomValidity(exportForm.elements.equipo_id.value ? '' : 'Selecciona el equipo afectado.');
        }
        if (selectedFields.includes('impide_uso')) {
            exportForm.elements.impide_uso.setCustomValidity(exportForm.elements.impide_uso.value ? '' : 'Indica si la falla impide usar el equipo.');
        }
        if (!exportForm.reportValidity()) return;
        submitter.disabled = true;
        try {
            const accepted = await window.confirmarAccion('¿Deseas aplicar las modificaciones al reporte?', {
                title: 'Confirmar actualización',
                cancelText: 'Volver',
                acceptText: 'Confirmar',
            });
            if (!accepted || !dialog.open || editingReport !== report) return;
            if (report?.demo) {
                dialog.close('preview');
                return;
            }
            if (!report?.id || !report.editUrl) {
                throw new Error('Recarga el historial para poder editar este reporte.');
            }
            const response = await request(report.editUrl, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': view.querySelector('input[name="csrfmiddlewaretoken"]').value,
                },
                body: JSON.stringify({
                    campos: selectedFields,
                    ...(selectedFields.includes('equipo') ? {equipo_id: exportForm.elements.equipo_id.value} : {}),
                    ...(selectedFields.includes('descripcion') ? {descripcion: description} : {}),
                    ...(selectedFields.includes('impide_uso') ? {impide_uso: exportForm.elements.impide_uso.value === 'true'} : {}),
                }),
            });
            const resultado = await response.json();
            if (resultado.guardado !== true) {
                throw new Error(resultado.error || 'No fue posible guardar los cambios.');
            }
            report.description = resultado.descripcion;
            report.equipment = resultado.equipo;
            report.equipment_id = resultado.equipo_id;
            report.impideUso = resultado.impide_uso;
            if (dialog.open && editingReport === report) dialog.close('saved');
            records = null;
            await render(page);
            window.salaToast?.('success', 'Se actualizaron los campos seleccionados.', 'Reporte actualizado');
        } catch (error) {
            window.salaToast?.('error', error.message || 'No fue posible guardar los cambios.');
        } finally {
            submitter.disabled = false;
        }
    });

    dialog.addEventListener('close', () => {
        actionButton?.focus();
        if (dialog.returnValue === 'preview' && editingReport?.demo) {
            showPreviewNotice();
        }
    });
    document.addEventListener('click', event => {
        if (!actions.contains(event.target) && !actionButton?.contains(event.target)) hideActions();
    });
    document.addEventListener('keydown', event => {
        if (event.key !== 'Escape' || !actions.matches(':popover-open')) return;
        hideActions();
        actionButton?.focus();
    });
    view.querySelector('.sala-incident-content').addEventListener('scroll', hideActions, true);
    window.addEventListener('resize', hideActions);

    function renderRow(report) {
        const row = document.createElement('tr');
        const values = [report.date, report.equipment, assetFor(report), report.description];
        values.forEach((value, index) => {
            const cell = row.insertCell();
            cell.textContent = value || '—';
            if (index === 3) cell.className = 'sala-incident-description';
        });
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'sala-incident-more';
        button.setAttribute('aria-label', `Acciones del reporte de ${report.equipment} del ${report.date}`);
        button.setAttribute('aria-controls', actions.id);
        button.setAttribute('aria-expanded', 'false');
        const icon = document.createElement('i');
        icon.className = 'fa-solid fa-ellipsis-vertical';
        icon.setAttribute('aria-hidden', 'true');
        button.append(icon);
        button.addEventListener('click', () => openActions(button, report));
        row.insertCell().append(button);
        return row;
    }

    async function render(number = 1) {
        const id = ++renderId;
        const status = activePane.querySelector('[data-report-status]');
        if (!status) return;
        const empty = activePane.querySelector('[data-report-empty]');
        const example = activePane.querySelector('[data-history-demo]');
        status.textContent = 'Consultando reportes…';
        hideActions();
        table.hidden = pagination.hidden = empty.hidden = example.hidden = true;

        try {
            const params = paramsFor(historyForm);
            const reports = await loadRecords();
            if (id !== renderId) return;
            const rows = matching(reports, params);
            const pages = Math.max(1, Math.ceil(rows.length / pageSize));
            page = Math.min(number, pages);
            const start = (page - 1) * pageSize;
            table.querySelector('tbody').replaceChildren(...rows.slice(start, start + pageSize).map(renderRow));
            table.hidden = !rows.length;
            empty.hidden = Boolean(rows.length);
            example.hidden = Boolean(reports.length);
            empty.querySelector('[data-empty-message]').textContent = reports.length
                ? 'Prueba con otros filtros.' : 'Los reportes registrados aparecerán aquí.';
            pagination.hidden = pages <= 1;
            pagination.querySelector('span').textContent = `Página ${page} de ${pages}`;
            pagination.firstElementChild.disabled = page <= 1;
            pagination.lastElementChild.disabled = page >= pages;
            status.textContent = rows.length === 1 ? '1 reporte encontrado' : `${rows.length} reportes encontrados`;
        } catch (error) {
            if (id === renderId) {
                status.textContent = error.message;
                example.hidden = false;
            }
        }
    }

    menu.forEach(button => button.addEventListener('click', () => {
        if (button.classList.contains('is-active')) return;
        if (activePane.id === 'incidentCapture') records = null;
        hideActions();
        menu.forEach(item => {
            item.classList.toggle('is-active', item === button);
            item.setAttribute('aria-pressed', String(item === button));
        });
        activePane = document.getElementById(button.dataset.incidentSection);
        panes.forEach(pane => { pane.hidden = pane !== activePane; });
        view.querySelector('.sala-incident-content').scrollTop = 0;
        render();
    }));

    window.loadIncidentReports = function loadIncidentReports() {
        records = null;
        return render();
    };
    pagination.querySelectorAll('[data-page-step]').forEach(button => {
        button.addEventListener('click', () => render(page + Number(button.dataset.pageStep)));
    });
    historyForm.addEventListener('reset', () => {
        const focused = document.activeElement;
        setTimeout(() => {
            if (rangeStart.value || rangeEnd.value) {
                rangePanel.querySelector('[data-range-preset="clear"]').click();
                focused?.focus();
            } else {
                render();
            }
        }, 0);
    });

    rangeStart.addEventListener('change', () => render());
    historyForm.addEventListener('input', event => {
        if (event.target !== rangeDisplay) render();
    });
    historyForm.addEventListener('submit', event => event.preventDefault());

    document.getElementById('incidentExport').addEventListener('click', async event => {
        const trigger = event.currentTarget;
        trigger.disabled = true;
        try {
            const params = paramsFor(historyForm);
            const rows = matching(await loadRecords(), params);
            if (!rows.length) {
                window.salaToast?.('info', 'No hay reportes para exportar.');
                return;
            }
            const filas = rows.map(report => [
                report.date, report.equipment, assetFor(report), report.description,
            ].map(value => value || '—'));
            const response = await request(endpoint(new URLSearchParams()), {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': view.querySelector('input[name="csrfmiddlewaretoken"]').value,
                },
                body: JSON.stringify({ filas }),
            });
            const url = URL.createObjectURL(await response.blob());
            const link = document.createElement('a');
            link.href = url;
            link.download = 'incidencias-sala.xlsx';
            document.body.append(link);
            link.click();
            link.remove();
            window.setTimeout(() => URL.revokeObjectURL(url), 1000);
        } catch (error) {
            window.salaToast?.('error', error.message);
        } finally {
            trigger.disabled = false;
        }
    });

    view.querySelector('[data-demo-history-row]').append(renderRow(demo));
    new MutationObserver(() => {
        if (activePane.id === 'incidentReports') render();
    }).observe(equipmentCatalog, {childList: true});
})();
