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
    let renderId = 0;

    function endpoint(params) {
        const url = new URL(view.dataset.historyUrl, window.location.href);
        url.search = params.toString();
        return url;
    }

    async function request(url) {
        const response = await fetch(url);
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
                rows.push(...data.incidencias.map(([date, equipment, description, user]) => ({
                    date, equipment, description, user,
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
        actions.querySelector('[data-report-action="edit"]').hidden = Boolean(report.deleted);
        actions.querySelector('[data-report-action="delete"]').hidden = Boolean(report.deleted);
        actions.querySelector('[data-report-action="restore"]').hidden = !report.deleted;
        actions.showPopover();
        const anchor = button.getBoundingClientRect();
        actions.style.left = `${Math.max(8, anchor.right - actions.offsetWidth)}px`;
        actions.style.top = `${anchor.bottom + actions.offsetHeight + 8 <= innerHeight
            ? anchor.bottom : Math.max(8, anchor.top - actions.offsetHeight)}px`;
        button.setAttribute('aria-expanded', 'true');
        actions.firstElementChild.focus();
    }

    const equipmentCatalog = document.getElementById('incidentEquipment');
    const demo = {
        folio: 'DEMO-001', date: '02/12/2026 10:30', equipment: 'PC 05',
        asset: 'BP-DEMO-05', description: 'El monitor no muestra señal.',
        moment: 'Durante el uso', user: 'Operador de ejemplo', demo: true,
    };
    const trashExample = {
        ...demo, folio: 'DEMO-002', date: '01/12/2026 09:00',
        description: 'El equipo se reinició inesperadamente.',
        deleted: '02/12/2026 13:20', removedBy: 'Operador de ejemplo', reason: 'Posible duplicado.',
    };

    function assetFor(report) {
        return report.asset || [...equipmentCatalog.options].find(option =>
            option.value && option.textContent.trim() === report.equipment
        )?.dataset.asset;
    }

    function showDialog(title, icon, details, options = {}) {
        exportForm.reset();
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
            exportForm.elements.descripcion.value = options.edit.description;
            exportForm.elements.momento.value = options.edit.moment || '';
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
            const fromHistory = activePane.id === 'incidentReports';
            if (fromHistory) {
                summary[0][0] = 'Folio del reporte';
                summary[1][1] = report.date?.replace(/^(\d{2}\/\d{2}\/\d{4})\s+(\d{2}:\d{2})$/, '$1 · $2 h');
                if (/^\d+$/.test(report.equipment)) {
                    summary[2][1] = `Equipo ${report.equipment.padStart(2, '0')}`;
                }
            }
            const details = [...summary, ['Bien patrimonial', assetFor(report)], ['Descripción de la falla', report.description],
                ['Momento de detección', report.moment || (fromHistory ? 'Sin dato' : '')], ['Responsable', report.user]];
            if (report.deleted) details.push(
                ['Fecha de eliminación', report.deleted], ['Usuario responsable', report.removedBy], ['Motivo de eliminación', report.reason]
            );
            showDialog('Detalle del reporte', 'fa-eye', details, {note: demoNote});
        } else if (action === 'edit') {
            showDialog('Editar reporte', 'fa-pen', summary, {
                note: demoNote, edit: report, confirm: 'Guardar cambios',
            });
        } else {
            const deleting = action === 'delete';
            const trigger = actionButton;
            try {
                const accepted = await window.confirmarAccion(
                    deleting
                        ? 'El reporte se guardará en la papelera y podrás recuperarlo posteriormente'
                        : '',
                    {
                        title: deleting ? '¿Eliminar reporte?' : '¿Recuperar reporte?',
                        acceptText: deleting ? 'Eliminar reporte' : 'Recuperar reporte',
                        danger: deleting,
                        details: deleting ? summary.map(([label, value]) => [label, value || '—']) : [],
                        reasonLabel: deleting ? 'Motivo de eliminación' : '',
                    }
                );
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
    exportForm.addEventListener('submit', async event => {
        if (event.submitter?.value !== 'preview' || dialog.querySelector('[data-dialog-edit]').hidden) return;
        event.preventDefault();
        const submitter = event.submitter;
        if (submitter.disabled) return;
        submitter.disabled = true;
        try {
            const accepted = await window.confirmarAccion('¿Deseas aplicar las modificaciones al reporte?', {
                title: 'Confirmar actualización',
                cancelText: 'Volver',
                acceptText: 'Confirmar',
            });
            if (accepted && dialog.open) dialog.close(submitter.value);
        } catch {
            window.salaToast?.('error', 'No fue posible mostrar la confirmación.');
        } finally {
            submitter.disabled = false;
        }
    });

    dialog.addEventListener('close', () => {
        actionButton?.focus();
        if (dialog.returnValue === 'preview') {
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
        const values = report.deleted
            ? [report.folio, report.date, report.equipment, report.description, report.deleted, report.removedBy, report.reason]
            : [report.folio, report.date, report.equipment, assetFor(report), report.description, report.moment];
        values.forEach((value, index) => {
            const cell = row.insertCell();
            cell.textContent = value || '—';
            if (index === (report.deleted ? 3 : 4)) cell.className = 'sala-incident-description';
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
            let desde = params.get('desde');
            let hasta = params.get('hasta');
            if (!desde || !hasta) {
                const rows = await loadRecords();
                if (!rows.length) {
                    window.salaToast?.('info', 'No hay reportes para exportar.');
                    return;
                }
                const reportDate = row => row.date.slice(0, 10).split('/').reverse().join('-');
                desde ||= reportDate(rows.at(-1));
                hasta ||= reportDate(rows[0]);
            }

            const response = await request(endpoint(new URLSearchParams({formato: 'xlsx', desde, hasta})));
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
    view.querySelector('[data-demo-trash-row]').append(renderRow(trashExample));
    new MutationObserver(() => {
        if (activePane.id === 'incidentReports') render();
    }).observe(equipmentCatalog, {childList: true});
})();
