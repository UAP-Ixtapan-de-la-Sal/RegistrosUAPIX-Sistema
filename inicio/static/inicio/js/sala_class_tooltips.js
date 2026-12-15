(() => {
    const kiosk = document.querySelector('.registros-sala-page');
    if (!kiosk) return;

    const descriptions = [
        ['[data-open-kiosk-exit]', 'Requiere la contraseña del personal.'],
        ['[data-back-menu]', 'Elige entrada o salida.'],
        ['[data-change-entry-type]', 'Elige clase, evento o visita.'],
        ['[data-back-classes]', 'Vuelve sin cancelar la clase.'],
        ['[data-manual-teacher-search]', 'Busca al docente por cuenta.'],
        ['[data-review-manual-class]', 'Revisa los datos antes de crear la clase.'],
        ['[data-preview-toggle-add]', 'Busca tu cuenta de siete dígitos.'],
        ['[data-preview-include-student]', 'Te incorpora solo a esta clase.'],
        ['[data-entry-start]', 'Valida tu cuenta para registrar la entrada.'],
        ['[data-register-exit]', 'Cierra la sesión y libera el equipo.'],
    ];

    const tip = document.createElement('div');
    tip.id = 'ayudaRegistroClase';
    tip.className = 'registros-class-tooltip';
    tip.setAttribute('role', 'tooltip');
    tip.setAttribute('popover', 'manual');
    let owner, previousDescription, hold, longPress, timeout;

    function target(event) {
        const button = event.target.closest?.('button');
        if (!button || !kiosk.contains(button)) return null;
        return description(button) ? button : null;
    }

    function description(button) {
        return button.dataset.classHelp || descriptions.find(([selector]) => button.matches(selector))?.[1];
    }

    function hide() {
        clearTimeout(hold);
        clearTimeout(timeout);
        if (!owner) return;
        if (previousDescription === null) owner.removeAttribute('aria-describedby');
        else owner.setAttribute('aria-describedby', previousDescription);
        tip.remove();
        owner = null;
    }

    function position() {
        if (!owner) return;
        if (!owner.getClientRects().length) return hide();
        const rect = owner.getBoundingClientRect();
        const viewport = window.visualViewport;
        const x = viewport?.offsetLeft ?? 0;
        const y = viewport?.offsetTop ?? 0;
        const width = viewport?.width ?? document.documentElement.clientWidth;
        const height = viewport?.height ?? window.innerHeight;
        if (rect.bottom <= y || rect.top >= y + height || rect.right <= x || rect.left >= x + width) return hide();
        tip.style.width = 'max-content';
        if (tip.offsetWidth > width - 24) tip.style.width = Math.max(1, width - 24) + 'px';
        const w = tip.offsetWidth, h = tip.offsetHeight;
        const cx = rect.left + rect.width / 2, cy = rect.top + rect.height / 2;
        const clamp = (value, min, max) => Math.max(min, Math.min(value, max));
        const scope = owner.closest('dialog') || kiosk;
        const obstacles = [...scope.querySelectorAll('h1,h2,h3,h4,button,input,select,label,summary,[role="button"]')]
            .filter(node => node !== owner && !node.contains(owner))
            .map(node => node.getBoundingClientRect())
            .filter(box => box.width && box.height && box.bottom > y && box.top < y + height);

        // Probar los cuatro lados y desplazar la flecha sin perder su referencia al botón.
        const candidates = [];
        function consider(side, left, top, arrow) {
            if (left < x + 8 || left + w > x + width - 8 || top < y + 8 || top + h > y + height - 8) return;
            let overlap = 0;
            for (const box of obstacles) {
                const dx = Math.min(left + w + 3, box.right) - Math.max(left - 3, box.left);
                const dy = Math.min(top + h + 3, box.bottom) - Math.max(top - 3, box.top);
                if (dx > 0 && dy > 0) overlap += dx * dy;
            }
            candidates.push({ side, left, top, arrow, overlap });
        }
        for (const offset of [w / 2, 16, w - 16]) {
            const left = clamp(cx - offset, x + 10, x + width - w - 10);
            const arrow = clamp(cx - left, 12, w - 12);
            consider('above', left, rect.top - h - 10, arrow);
            consider('below', left, rect.bottom + 10, arrow);
        }
        const middle = clamp(cy - h / 2, y + 10, y + height - h - 10);
        const arrow = clamp(cy - middle, 12, h - 12);
        consider('right', rect.right + 10, middle, arrow);
        consider('left', rect.left - w - 10, middle, arrow);
        const best = candidates.sort((a, b) => a.overlap - b.overlap)[0];
        if (!best) return hide();
        tip.dataset.side = best.side;
        tip.style.setProperty('--arrow', best.arrow + 'px');
        tip.style.left = best.left + 'px';
        tip.style.top = best.top + 'px';
    }

    function show(button) {
        hide();
        const text = description(button);
        if (!text || !button.getClientRects().length) return;
        owner = button;
        previousDescription = owner.getAttribute('aria-describedby');
        tip.textContent = text;
        tip.classList.toggle('is-detailed', Boolean(button.dataset.classHelp));
        (button.closest('dialog') || document.body).append(tip);
        owner.setAttribute('aria-describedby', [previousDescription, tip.id].filter(Boolean).join(' '));
        tip.showPopover?.();
        position();
    }

    document.addEventListener('pointerover', event => {
        const button = target(event);
        if (event.pointerType === 'mouse' && button && !button.contains(event.relatedTarget)) show(button);
    });
    document.addEventListener('pointerout', event => {
        if (event.pointerType === 'mouse' && owner?.contains(event.target) && !owner.contains(event.relatedTarget)) hide();
    });
    document.addEventListener('focusin', event => {
        const button = target(event);
        if (button?.matches(':focus-visible')) show(button);
    });
    document.addEventListener('focusout', event => {
        if (owner === event.target) hide();
    });
    document.addEventListener('keydown', event => {
        if (owner && event.key === 'Escape') {
            event.preventDefault();
            event.stopPropagation();
            hide();
        }
    }, true);

    // El toque breve conserva la acción original. Una pulsación larga solo consulta la ayuda.
    document.addEventListener('pointerdown', event => {
        hide();
        longPress = null;
        const button = target(event);
        if (event.pointerType !== 'touch' || !button || button.dataset.classHelp) return;
        hold = setTimeout(() => {
            show(button);
            if (owner) {
                longPress = button;
                timeout = setTimeout(hide, 4500);
            }
        }, 500);
    }, true);
    document.addEventListener('pointerup', () => clearTimeout(hold), true);
    document.addEventListener('pointercancel', hide, true);
    document.addEventListener('click', event => {
        const button = target(event);
        if (longPress && button === longPress && (event.detail !== 0 || event.pointerType === 'touch')) {
            event.preventDefault();
            event.stopImmediatePropagation();
            longPress = null;
            return;
        }
        if (button?.dataset.classHelp) show(button);
        else hide();
    }, true);
    document.addEventListener('scroll', () => {
        if (owner?.matches(':focus-visible')) position();
        else hide();
    }, true);
    document.addEventListener('close', hide, true);
    window.addEventListener('blur', hide);
    window.addEventListener('resize', position);
    window.visualViewport?.addEventListener('resize', position);
})();
