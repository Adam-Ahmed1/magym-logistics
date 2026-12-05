/* ==========================================================================
   Mishwar — the command palette (templates/_palette.html)

   K (when not typing in a field), Ctrl+K or ⌘K, / or the search button opens it.
   A key that types a Latin letter or sign counts by what it types, so on Dvorak,
   Colemak or AZERTY it is the key marked K or /. A key that types something else
   (ن on an Arabic layout) counts by where it is (e.code). Type to filter the
   pages and actions of your role (command_palette.py lists them), move with the
   arrow keys and press Enter. Customers also see their latest orders, from the
   help assistant's /customer/assistant/orders.

   Everything is written with textContent, never as HTML.
   ========================================================================== */
(function () {
    'use strict';

    var dlg = document.querySelector('[data-cmdk]');
    var dataBlock = document.getElementById('palette-data');
    if (!dlg || !dataBlock || typeof dlg.showModal !== 'function') return;

    var D = JSON.parse(dataBlock.textContent);
    var T = D.text;
    var input = dlg.querySelector('[data-palette-input]');
    var list = dlg.querySelector('[data-palette-list]');
    var RECENT_KEY = 'mishwar-palette-recent';

    var items = D.items.slice();
    var shown = [];        // the options on screen, in order
    var active = 0;
    var ordersLoaded = false;

    /* ------------------------------------------------------------------
       Matching: case, Arabic letter forms and diacritics don't matter
       ------------------------------------------------------------------ */
    function norm(s) {
        return String(s || '').toLowerCase()
            .replace(/[ً-ْـ]/g, '')       // harakat and tatweel
            .replace(/[أإآ]/g, 'ا').replace(/ى/g, 'ي').replace(/ة/g, 'ه')
            .replace(/[“”"'.,،؟?!]/g, ' ').replace(/\s+/g, ' ').trim();
    }
    // How well one word of the query fits an item; 0 when it doesn't
    function tokenScore(tok, label, words) {
        if (label.indexOf(tok) === 0) return 100;
        if ((' ' + label).indexOf(' ' + tok) !== -1) return 80;
        if (label.indexOf(tok) !== -1) return 60;
        if ((' ' + words).indexOf(' ' + tok) !== -1) return 45;
        if (words.indexOf(tok) !== -1) return 30;
        // the letters in order, from the start of a word: "bapp" finds "Business approvals"
        if (tok.length < 3) return 0;
        for (var s = 0; s < label.length; s++) {
            if (label[s] !== tok[0] || (s && label[s - 1] !== ' ')) continue;
            var i = 0;
            for (var k = s; k < label.length && i < tok.length; k++) if (label[k] === tok[i]) i++;
            if (i === tok.length) return 15;
        }
        return 0;
    }
    function score(it, toks) {
        var label = norm(it.label), words = norm(it.words + ' ' + (it.sub || ''));
        var total = 0;
        for (var i = 0; i < toks.length; i++) {
            var s = tokenScore(toks[i], label, words);
            if (!s) return 0;
            total += s;
        }
        return total;
    }

    /* ------------------------------------------------------------------
       Recent choices float to the top of an empty palette
       ------------------------------------------------------------------ */
    function keyOf(it) { return it.url || it.action; }
    function recent() {
        try { return JSON.parse(localStorage.getItem(RECENT_KEY) || '[]'); } catch (e) { return []; }
    }
    function remember(it) {
        try {
            var r = recent().filter(function (k) { return k !== keyOf(it); });
            r.unshift(keyOf(it));
            localStorage.setItem(RECENT_KEY, JSON.stringify(r.slice(0, 5)));
        } catch (e) { /* private mode: no memory, that's fine */ }
    }

    /* ------------------------------------------------------------------
       Drawing the list
       ------------------------------------------------------------------ */
    function iconEl(name) {
        var tpl = document.querySelector('template[data-palette-icon="' + name + '"]');
        return tpl ? tpl.content.firstElementChild.cloneNode(true) : document.createElement('span');
    }
    function el(tag, cls, text) {
        var e = document.createElement(tag);
        if (cls) e.className = cls;
        if (text != null) e.textContent = text;
        return e;
    }
    // The label with the first match of the query marked
    function labelEl(text, q) {
        var span = el('span', 'cmdk-label');
        var tok = norm(q).split(' ')[0];
        var at = tok ? text.toLowerCase().indexOf(tok) : -1;
        if (at >= 0) {
            span.appendChild(document.createTextNode(text.slice(0, at)));
            span.appendChild(el('mark', '', text.slice(at, at + tok.length)));
            span.appendChild(document.createTextNode(text.slice(at + tok.length)));
        } else {
            span.textContent = text;
        }
        return span;
    }

    function render() {
        var q = input.value;
        var toks = norm(q) ? norm(q).split(' ') : [];
        var groups = [];   // [name, [items]]
        var byName = {};
        function put(name, it) {
            if (!byName[name]) { byName[name] = []; groups.push([name, byName[name]]); }
            byName[name].push(it);
        }

        if (!toks.length) {
            var r = recent();
            var recentItems = r.map(function (k) { return items.filter(function (it) { return keyOf(it) === k; })[0]; }).filter(Boolean);
            recentItems.forEach(function (it) { put(T.recent, it); });
            items.forEach(function (it) { if (recentItems.indexOf(it) === -1) put(it.group, it); });
        } else {
            items.map(function (it) { return [score(it, toks), it]; })
                .filter(function (p) { return p[0] > 0; })
                .sort(function (a, b) { return b[0] - a[0]; })
                .slice(0, 12)
                .forEach(function (p) { put(T.best, p[1]); });
            if (D.browse_url && q.trim()) {
                put(T.best, { label: T.search.replace('%(q)s', q.trim()), icon: 'search', url: D.browse_url + '?q=' + encodeURIComponent(q.trim()), isSearch: true });
            }
        }

        list.textContent = '';
        shown = [];
        groups.forEach(function (g) {
            var head = el('li', 'cmdk-group', g[0]);
            head.setAttribute('role', 'presentation');
            list.appendChild(head);
            g[1].forEach(function (it) {
                var n = shown.length;
                var li = el('li', 'cmdk-item');
                li.id = 'cmdk-opt-' + n;
                li.setAttribute('role', 'option');
                var ic = el('span', 'cmdk-icon');
                ic.appendChild(iconEl(it.icon));
                li.appendChild(ic);
                var txt = el('span', 'cmdk-text');
                txt.appendChild(labelEl(it.label, it.isSearch ? '' : q));
                if (it.sub) txt.appendChild(el('span', 'cmdk-sub', it.sub));
                li.appendChild(txt);
                var go = el('span', 'cmdk-go');
                go.appendChild(iconEl('corner-down-left'));
                li.appendChild(go);
                li.addEventListener('mousemove', function () { if (active !== n) setActive(n, false); });
                li.addEventListener('click', function () { run(it); });
                list.appendChild(li);
                shown.push({ item: it, node: li });
            });
        });
        if (!shown.length) {
            var none = el('li', 'cmdk-empty', T.none.replace('%(q)s', q.trim()));
            none.setAttribute('role', 'presentation');
            list.appendChild(none);
        }
        setActive(0, true);
    }

    function setActive(n, scroll) {
        if (!shown.length) { input.removeAttribute('aria-activedescendant'); return; }
        active = (n + shown.length) % shown.length;
        shown.forEach(function (s, i) {
            s.node.classList.toggle('is-active', i === active);
            s.node.setAttribute('aria-selected', i === active ? 'true' : 'false');
        });
        input.setAttribute('aria-activedescendant', shown[active].node.id);
        if (scroll) shown[active].node.scrollIntoView({ block: 'nearest' });
    }

    /* ------------------------------------------------------------------
       Running a choice
       ------------------------------------------------------------------ */
    function run(it) {
        if (!it.isSearch) remember(it);
        close();
        if (it.url) { window.location.href = it.url; return; }
        var a = it.action || '';
        // Each action presses the page's own control, so it behaves exactly as usual
        var target = null;
        if (a === 'theme') target = document.querySelector('[data-theme-toggle]');
        else if (a.indexOf('palette:') === 0) target = document.querySelector('[data-palette-set="' + a.slice(8) + '"]');
        else if (a === 'install') {
            var p = window.MAGYM && window.MAGYM.installPrompt;
            if (p) {
                p.prompt();
                p.userChoice.then(function () { window.MAGYM.installPrompt = null; });
            }
            return;
        }
        else if (a === 'assistant') {
            var assist = document.querySelector('.assist');
            if (assist && !assist.classList.contains('is-open')) target = document.querySelector('[data-assist-open]');
        }
        // after the dialog has closed, so focus and the view transition aren't caught in it
        if (target) setTimeout(function () { target.click(); }, 60);
    }

    /* ------------------------------------------------------------------
       Opening and closing
       ------------------------------------------------------------------ */
    function loadOrders() {
        if (ordersLoaded || !D.orders_url) return;
        ordersLoaded = true;
        fetch(D.orders_url, { headers: { 'Accept': 'application/json' }, credentials: 'same-origin' })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (data) {
                if (!data || !data.recent || !data.recent.length) return;
                var at = items.length;
                // after the pages, before the actions
                for (var i = 0; i < items.length; i++) if (items[i].group !== items[0].group) { at = i; break; }
                var orders = data.recent.map(function (o) {
                    return { group: T.orders, label: o.title, sub: o.sub, icon: 'package', url: data.orders_url + '/' + o.order_id, words: String(o.order_id) };
                });
                items.splice.apply(items, [at, 0].concat(orders));
                if (dlg.open) render();
            })
            .catch(function () { ordersLoaded = false; });
    }

    // "Install Mishwar as an app", while the browser offers it (app.js keeps its prompt)
    function syncInstall() {
        var can = !!(window.MAGYM && window.MAGYM.installPrompt);
        var has = items.some(function (it) { return it.action === 'install'; });
        if (can && !has) items.push({ group: items[items.length - 1].group, label: T.install, icon: 'download', action: 'install', words: 'install app pwa home screen download تثبيت' });
        if (!can && has) items = items.filter(function (it) { return it.action !== 'install'; });
    }

    function open() {
        if (dlg.open) return;
        syncInstall();
        // a menu it was opened from closes behind it
        Array.prototype.forEach.call(document.querySelectorAll('details[data-menu][open]'), function (m) { m.removeAttribute('open'); });
        input.value = '';
        render();
        dlg.showModal();
        input.focus();
        loadOrders();
    }
    function close() { if (dlg.open) dlg.close(); }

    input.addEventListener('input', render);
    input.addEventListener('keydown', function (e) {
        if (e.key === 'ArrowDown') { e.preventDefault(); setActive(active + 1, true); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(active - 1, true); }
        else if (e.key === 'Home' && !input.value) { e.preventDefault(); setActive(0, true); }
        else if (e.key === 'End' && !input.value) { e.preventDefault(); setActive(shown.length - 1, true); }
        else if (e.key === 'Enter') {
            e.preventDefault();
            if (shown[active]) run(shown[active].item);
        }
    });
    // A click on the dimmed backdrop closes it (the dialog itself is the backdrop's target)
    dlg.addEventListener('click', function (e) { if (e.target === dlg) close(); });
    dlg.querySelector('[data-palette-close]').addEventListener('click', close);

    document.addEventListener('keydown', function (e) {
        // By what the key types when that is a Latin letter or sign (the key marked K on
        // Dvorak or AZERTY too); otherwise by where it is (on an Arabic layout K types ن)
        var k = (e.key || '').toLowerCase();
        var latin = k.length === 1 && k.charCodeAt(0) < 128;
        var isK = latin ? k === 'k' : e.code === 'KeyK';
        var isSlash = latin ? k === '/' : e.code === 'Slash';
        if (!isK && !isSlash) return;
        // on a page with its own search box, / goes to that box (static/app.js, section 19)
        if (isSlash && !isK && document.querySelector('[data-hotkey-search]')) return;
        if (isK && (e.ctrlKey || e.metaKey) && !e.altKey) {
            e.preventDefault();
            if (dlg.open) close(); else open();
            return;
        }
        // K or / on their own open it too, unless the visitor is typing somewhere
        if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || dlg.open) return;
        if (document.documentElement.classList.contains('touring') || document.querySelector('dialog[open]')) return;
        var t = e.target;
        var typing = t && (t.isContentEditable || /^(input|textarea|select)$/i.test(t.tagName));
        if (!typing) { e.preventDefault(); open(); }
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-palette-open]'), function (b) {
        b.addEventListener('click', open);
    });
})();
