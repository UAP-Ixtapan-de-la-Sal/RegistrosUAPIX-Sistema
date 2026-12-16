(function () {
    const dialog = document.getElementById('appConfirmTitle')?.closest('dialog');
    const title = dialog?.querySelector('#appConfirmTitle');
    const icon = dialog?.querySelector('.app-confirm-icon > i');
    const message = dialog?.querySelector('#appConfirmMessage');
    const details = dialog?.querySelector('#appConfirmDetails');
    const reason = dialog?.querySelector('[data-confirm-reason]');
    const reasonSelect = reason?.querySelector('select');
    const otherReason = reason?.querySelector('[data-confirm-other-reason]');
    const reasonText = otherReason?.querySelector('textarea');
    const acceptButton = dialog?.querySelector('[data-confirm-accept]');
    const cancelButton = dialog?.querySelector('[data-confirm-cancel]');

    function updateOtherReason() {
        const show = !reason.hidden && reasonSelect.value === 'otro';
        otherReason.hidden = !show;
        reasonText.required = show;
        reasonText.setCustomValidity('');
    }

    reasonSelect?.addEventListener('change', updateOtherReason);
    reasonText?.addEventListener('input', () => reasonText.setCustomValidity(''));

    window.confirmarAccion = function (confirmationMessage, options) {
        const settings = options || {};
        if (!dialog || !title || !message || !acceptButton || !cancelButton) {
            return Promise.reject(new Error('No se encontró el diálogo de confirmación.'));
        }
        if (dialog.open) {
            return Promise.reject(new Error('Ya hay una confirmación abierta.'));
        }

        title.textContent = settings.title || '¿Confirmas esta acción?';
        message.textContent = confirmationMessage;
        if (details) {
            const rows = (settings.details || []).map(([label, value]) => {
                const row = document.createElement('div');
                const term = document.createElement('dt');
                const description = document.createElement('dd');
                term.textContent = label;
                description.textContent = value;
                row.append(term, description);
                return row;
            });
            details.replaceChildren(...rows);
            details.hidden = !rows.length;
            dialog.setAttribute('aria-describedby', rows.length ? `${message.id} ${details.id}` : message.id);
        }
        acceptButton.textContent = settings.acceptText || 'Confirmar';
        cancelButton.textContent = settings.cancelText || 'Cancelar';
        if (reason) {
            reason.hidden = !settings.reasonLabel;
            reason.querySelector('[data-confirm-reason-label]').textContent = settings.reasonLabel || '';
            reasonSelect.value = '';
            reasonSelect.required = !reason.hidden;
            reasonText.value = '';
            updateOtherReason();
        }
        dialog.classList.toggle('is-danger', Boolean(settings.danger));
        icon?.classList.toggle('fa-triangle-exclamation', Boolean(settings.warningIcon));
        icon?.classList.toggle('fa-clipboard-check', !settings.warningIcon);

        return new Promise(function (resolve) {
            let settled = false;

            function finish(accepted) {
                if (settled) return;
                settled = true;
                acceptButton.removeEventListener('click', accept);
                cancelButton.removeEventListener('click', cancel);
                dialog.removeEventListener('cancel', cancelDialog);
                dialog.removeEventListener('click', cancelBackdrop);
                dialog.removeEventListener('close', cancel);
                if (dialog.open) dialog.close();
                if (!accepted) settings.cancelFocus?.focus({ preventScroll: true });
                resolve(accepted);
            }

            function accept() {
                if (reasonSelect?.required && !reasonSelect.reportValidity()) return;
                if (reasonText?.required) {
                    reasonText.setCustomValidity(reasonText.value.trim() ? '' : 'Especifica el motivo de eliminación.');
                    if (!reasonText.reportValidity()) return;
                }
                finish(true);
            }

            function cancel() {
                finish(false);
            }

            function cancelDialog(event) {
                event.preventDefault();
                cancel();
            }

            function cancelBackdrop(event) {
                if (event.target === dialog) cancel();
            }

            acceptButton.addEventListener('click', accept);
            cancelButton.addEventListener('click', cancel);
            dialog.addEventListener('cancel', cancelDialog);
            dialog.addEventListener('click', cancelBackdrop);
            dialog.addEventListener('close', cancel);
            dialog.showModal();
            if (reasonSelect?.required) reasonSelect.focus();
            else acceptButton.focus();
        });
    };
})();
