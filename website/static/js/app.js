/* Cart interactions (vanilla JS, CSRF-protected fetch calls) */
(function () {
    const csrf = document.querySelector('meta[name="csrf-token"]');
    const token = csrf ? csrf.content : '';

    function notify(message, type) {
        const host = document.getElementById('flash-area');
        if (!host) return;
        const el = document.createElement('div');
        el.className = `alert alert-${type || 'warning'} alert-dismissible fade show`;
        el.setAttribute('role', 'alert');
        el.innerHTML = '<span></span><button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>';
        el.firstChild.textContent = message;
        host.appendChild(el);
        setTimeout(() => el.remove(), 4000);
    }

    function setText(id, value) {
        const el = document.getElementById(id);
        if (el) el.textContent = value;
    }

    function updateSummary(data) {
        setText('summary-subtotal', data.subtotal);
        setText('summary-shipping', data.shipping);
        setText('summary-total', data.total);
        const badge = document.getElementById('cart-count');
        if (badge) { badge.textContent = data.cart_count; badge.dataset.count = data.cart_count; }
    }

    document.addEventListener('click', async function (event) {
        const button = event.target.closest('[data-cart-url]');
        if (!button) return;
        event.preventDefault();

        const row = button.closest('[data-cart-row]');
        button.disabled = true;
        try {
            const response = await fetch(button.dataset.cartUrl, {
                method: 'POST',
                headers: { 'X-CSRFToken': token, 'Accept': 'application/json' },
                credentials: 'same-origin',
            });
            const data = await response.json();
            if (!response.ok) { notify(data.error || 'Something went wrong.', 'warning'); return; }

            updateSummary(data);
            if (data.cart_count === 0) { window.location.reload(); return; }
            if (button.dataset.cartAction === 'remove') { row.remove(); return; }
            row.querySelector('.qty-value').textContent = data.quantity;
            row.querySelector('.line-total').textContent = data.line_total;
        } catch (err) {
            notify('Network error. Please try again.', 'danger');
        } finally {
            button.disabled = false;
        }
    });

    // <select data-autosubmit> submits its form on change (e.g. shop sorting)
    document.querySelectorAll('select[data-autosubmit]').forEach(el =>
        el.addEventListener('change', () => el.form && el.form.submit()));

    // Auto-dismiss flash messages
    document.querySelectorAll('#flash-area .alert').forEach(el => setTimeout(() => {
        if (window.bootstrap) bootstrap.Alert.getOrCreateInstance(el).close(); else el.remove();
    }, 5000));
})();
