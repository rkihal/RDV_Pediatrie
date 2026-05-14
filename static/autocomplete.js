(function (global) {
    'use strict';

    /**
     * Wire up a patient search autocomplete.
     *
     * opts:
     *   wrapId      - id of the wrapping element (.autocomplete)
     *   inputId     - id of the visible <input type=text>
     *   hiddenId    - id of the <input type=hidden> that stores the selected id
     *   listId      - id of the <ul> that holds suggestions
     *   url         - search endpoint, called as `${url}?q=...`
     *   onSelect    - optional callback(item) after a pick
     *   requireSelection - if true, blocks form submit until an item is picked
     */
    function attachPatientAutocomplete(opts) {
        const wrap = document.getElementById(opts.wrapId);
        if (!wrap) return;
        const input = document.getElementById(opts.inputId);
        const hidden = document.getElementById(opts.hiddenId);
        const list = document.getElementById(opts.listId);
        const url = opts.url || '/patients/search';

        let debounceTimer = null;
        let activeIndex = -1;
        let items = [];

        function close() {
            list.replaceChildren();
            list.style.display = 'none';
            activeIndex = -1;
            items = [];
        }

        function render(data) {
            items = data;
            list.replaceChildren();
            if (!data.length) {
                const li = document.createElement('li');
                li.className = 'autocomplete-empty';
                li.textContent = 'Aucun patient trouvé';
                list.appendChild(li);
                list.style.display = 'block';
                return;
            }
            data.forEach((p, i) => {
                const li = document.createElement('li');
                li.className = 'autocomplete-item';
                li.dataset.index = String(i);
                li.setAttribute('role', 'option');
                const name = (p.nom + ' ' + (p.prenom || '')).trim();
                li.appendChild(document.createTextNode(name));
                if (p.telephone) {
                    const meta = document.createElement('span');
                    meta.className = 'autocomplete-meta';
                    meta.textContent = ' · ' + p.telephone;
                    li.appendChild(meta);
                }
                list.appendChild(li);
            });
            list.style.display = 'block';
        }

        function select(i) {
            const p = items[i];
            if (!p) return;
            if (hidden) hidden.value = p.id;
            input.value = (p.nom + ' ' + (p.prenom || '')).trim();
            close();
            if (typeof opts.onSelect === 'function') opts.onSelect(p);
        }

        function setActive(i) {
            const els = list.querySelectorAll('.autocomplete-item');
            els.forEach(el => el.classList.remove('is-active'));
            if (i >= 0 && els[i]) {
                els[i].classList.add('is-active');
                els[i].scrollIntoView({ block: 'nearest' });
            }
            activeIndex = i;
        }

        input.addEventListener('input', () => {
            if (hidden) hidden.value = '';
            const q = input.value.trim();
            clearTimeout(debounceTimer);
            if (q.length < 1) { close(); return; }
            debounceTimer = setTimeout(() => {
                fetch(url + '?q=' + encodeURIComponent(q))
                    .then(r => r.json())
                    .then(render)
                    .catch(close);
            }, 150);
        });

        input.addEventListener('keydown', (e) => {
            if (list.style.display !== 'block') return;
            if (e.key === 'ArrowDown') { e.preventDefault(); setActive(Math.min(activeIndex + 1, items.length - 1)); }
            else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(Math.max(activeIndex - 1, 0)); }
            else if (e.key === 'Enter' && activeIndex >= 0) { e.preventDefault(); select(activeIndex); }
            else if (e.key === 'Escape') { close(); }
        });

        list.addEventListener('mousedown', (e) => {
            const el = e.target.closest('.autocomplete-item');
            if (!el) return;
            e.preventDefault();
            select(parseInt(el.dataset.index, 10));
        });

        document.addEventListener('click', (e) => {
            if (!wrap.contains(e.target)) close();
        });

        if (opts.requireSelection) {
            const form = wrap.closest('form');
            if (form && hidden) {
                form.addEventListener('submit', (e) => {
                    if (!hidden.value) {
                        e.preventDefault();
                        input.focus();
                        input.setCustomValidity('Veuillez sélectionner un patient dans la liste.');
                        input.reportValidity();
                    }
                });
                input.addEventListener('input', () => input.setCustomValidity(''));
            }
        }
    }

    global.attachPatientAutocomplete = attachPatientAutocomplete;
})(window);
