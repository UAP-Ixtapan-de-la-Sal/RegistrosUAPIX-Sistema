(function () {
    const template = document.getElementById('salaToastTemplate');
    const stack = document.querySelector('.sala-toast-stack');
    const announcer = stack.querySelector('.sala-toast-announcer');
    const duration = 4500;
    const types = {
        success: { title: 'Operación completada', icon: 'fa-check' },
        warning: { title: 'Advertencia', icon: 'fa-triangle-exclamation' },
        error: { title: 'No se pudo completar la operación', icon: 'fa-exclamation' },
        info: { title: 'Información', icon: 'fa-info' },
    };

    document.body.append(stack);

    function show(type, description, title) {
        const variant = Object.hasOwn(types, type) ? type : 'info';
        const settings = types[variant];
        const toast = template.content.firstElementChild.cloneNode(true);
        const closeButton = toast.querySelector('button');
        const heading = title || settings.title;
        const announcement = document.createElement('div');
        announcement.textContent = heading + '. ' + description;
        toast.classList.add('sala-toast--' + variant);
        toast.querySelector('.sala-toast-icon').classList.add(settings.icon);
        toast.querySelector('strong').textContent = heading;
        toast.querySelector('p').textContent = description;

        const timer = window.setTimeout(close, duration);
        function close() {
            if (toast.classList.contains('sala-toast--closing')) return;
            window.clearTimeout(timer);
            toast.classList.add('sala-toast--closing');
            window.setTimeout(() => {
                toast.remove();
                announcement.remove();
            }, 180);
        }

        closeButton.addEventListener('click', close, { once: true });
        stack.append(toast);
        announcer.append(announcement);
    }

    window.salaToast = show;

    requestAnimationFrame(() => {
        document.querySelectorAll('[data-sala-toast-message]').forEach((message) => {
            show(message.dataset.salaToastLevel, message.dataset.salaToastMessage);
            message.remove();
        });
    });
})();
