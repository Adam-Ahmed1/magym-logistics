/* ==========================================================================
   MAGYM Logistics — interface motion & small behaviours
   Plain JavaScript, no libraries. Every feature is opt-in through a class or
   a data-attribute in the templates, and everything degrades gracefully: if
   this file fails to load, every form and link still works.
   ========================================================================== */
(function () {
    'use strict';

    var doc = document;
    var root = doc.documentElement;
    var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var finePointer = window.matchMedia && window.matchMedia('(pointer: fine)').matches;

    function $(sel, ctx) { return (ctx || doc).querySelector(sel); }
    function $$(sel, ctx) { return Array.prototype.slice.call((ctx || doc).querySelectorAll(sel)); }
    function store(key, value) {
        try {
            if (value === undefined) return window.localStorage.getItem(key);
            window.localStorage.setItem(key, value);
        } catch (e) { return null; }
    }

    window.MAGYM = window.MAGYM || {};

    /* Text this script writes into the page, in the visitor's language. base.html puts the
       translations in the #magym-text JSON block (JS_TEXT in i18n.py lists them); English pages have none.
       t('%(n)s min', {n: 5}) works like _() in the templates, %% included. */
    var textBlock = doc.getElementById('magym-text');
    var TEXT = textBlock ? JSON.parse(textBlock.textContent) : {};
    function t(s, vars) {
        var r = TEXT[s] || s;
        if (vars) r = r.replace(/%\((\w+)\)s/g, function (m, k) { return vars[k]; });
        return r.replace(/%%/g, '%');
    }
    window.MAGYM.t = t;
    var LOCALE = (doc.documentElement.lang || 'en') + '-u-nu-latn';   // dates in the page language, Western digits

    /* ------------------------------------------------------------------
       1. Theme toggle with a circular reveal from the button
       ------------------------------------------------------------------ */
    // The button's label says what a click will do. Both labels come from base.html
    // (data-day / data-night), where they're translated.
    function updateThemeLabels(name) {
        $$('[data-theme-label]').forEach(function (el) {
            el.textContent = name === 'magym-night'
                ? (el.getAttribute('data-day') || 'Switch to day mode')
                : (el.getAttribute('data-night') || 'Switch to night mode');
        });
    }
    // The theme was already picked before the first paint (base.html), so only the label needs it
    updateThemeLabels(root.getAttribute('data-theme'));
    function applyTheme(name) {
        root.setAttribute('data-theme', name);
        store('magym-theme', name);
        updateThemeLabels(name);
    }
    /* Swap the colours in one step: without this, every element with a colour
       transition fades on its own, at its own speed, inside the reveal. */
    function applyThemeInstantly(name) {
        root.classList.add('theme-instant');
        applyTheme(name);
        requestAnimationFrame(function () {
            requestAnimationFrame(function () { root.classList.remove('theme-instant'); });
        });
    }
    $$('[data-theme-toggle]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var next = root.getAttribute('data-theme') === 'magym-night' ? 'magym' : 'magym-night';
            if (!doc.startViewTransition || reduceMotion) { applyThemeInstantly(next); return; }
            var r = btn.getBoundingClientRect();
            root.style.setProperty('--tx', (r.left + r.width / 2) + 'px');
            root.style.setProperty('--ty', (r.top + r.height / 2) + 'px');
            root.classList.add('theme-switching');
            var t = doc.startViewTransition(function () { applyThemeInstantly(next); });
            t.finished.then(function () { root.classList.remove('theme-switching'); });
        });
    });

    /* ------------------------------------------------------------------
       2. Reveal on load / on scroll, with staggering
       ------------------------------------------------------------------ */
    function stagger(container) {
        var step = parseInt(container.getAttribute('data-stagger'), 10) || 70;
        var base = parseInt(container.getAttribute('data-delay'), 10) || 0;
        Array.prototype.forEach.call(container.children, function (child, i) {
            child.style.setProperty('--d', (base + Math.min(i, 14) * step) + 'ms');
        });
    }
    $$('[data-stagger]').forEach(stagger);

    // Auto-stagger [data-reveal] siblings that sit in the same parent on first paint.
    var seenParents = new Map();
    $$('[data-reveal]').forEach(function (el) {
        if (el.style.getPropertyValue('--d')) return;
        var parent = el.parentElement;
        var n = seenParents.get(parent) || 0;
        el.style.setProperty('--d', (n * 90) + 'ms');
        seenParents.set(parent, n + 1);
    });

    // Once an element has come in, drop its entrance transition and delay (.is-settled
    // in style.css), so its own hover and tilt movements start at once
    function settle(el) {
        if (el.__settling) return;
        el.__settling = true;
        var wait = (parseInt(el.style.getPropertyValue('--d'), 10) || 0) + 850;
        setTimeout(function () { el.classList.add('is-settled'); }, reduceMotion ? 0 : wait);
    }
    function reveal(el) {
        el.classList.add('is-in');
        if (el.hasAttribute('data-reveal')) settle(el);
        if (el.hasAttribute('data-stagger')) {
            Array.prototype.forEach.call(el.children, function (c) { c.classList.add('is-in'); settle(c); });
        }
        $$('[data-count]', el).forEach(countUp);
        if (el.matches('[data-count]')) countUp(el);
        $$('.journey', el).forEach(function (j) { j.classList.add('is-in'); });
        if (el.classList.contains('journey')) el.classList.add('is-in');
    }

    var revealTargets = $$('[data-reveal], [data-stagger], .journey');
    if ('IntersectionObserver' in window && !reduceMotion) {
        var io = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting) { reveal(entry.target); io.unobserve(entry.target); }
            });
        }, { rootMargin: '0px 0px -6% 0px', threshold: 0.08 });
        revealTargets.forEach(function (el) { io.observe(el); });
        // Safety net: never leave content hidden.
        setTimeout(function () { revealTargets.forEach(reveal); }, 2600);
    } else {
        revealTargets.forEach(reveal);
    }

    /* ------------------------------------------------------------------
       3. Count-up numbers ("EGP 1,250.00", "4.5", "12")
       ------------------------------------------------------------------ */
    function countUp(el) {
        if (el.__counted) return;
        el.__counted = true;
        var text = el.textContent.trim();
        var m = text.match(/-?[\d,]*\.?\d+/);
        if (!m || reduceMotion) return;
        var raw = m[0];
        var target = parseFloat(raw.replace(/,/g, ''));
        if (!isFinite(target) || target === 0) return;
        var decimals = (raw.split('.')[1] || '').length;
        var useCommas = raw.indexOf(',') !== -1 || Math.abs(target) >= 1000;
        var before = text.slice(0, m.index);
        var after = text.slice(m.index + raw.length);
        var start = null;
        var duration = Math.min(1600, 700 + Math.log10(Math.abs(target) + 1) * 260);
        function fmt(v) {
            var s = v.toFixed(decimals);
            if (useCommas) {
                var parts = s.split('.');
                parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
                s = parts.join('.');
            }
            return before + s + after;
        }
        function frame(ts) {
            if (start === null) start = ts;
            var p = Math.min(1, (ts - start) / duration);
            var eased = 1 - Math.pow(1 - p, 4);
            el.textContent = fmt(target * eased);
            if (p < 1) requestAnimationFrame(frame); else el.textContent = text;
        }
        requestAnimationFrame(frame);
    }

    /* ------------------------------------------------------------------
       4. Cursor spotlight, 3D tilt and magnetic buttons
       ------------------------------------------------------------------ */
    if (finePointer && !reduceMotion) {
        /* A mouse can send several pointermove events per frame. Handle only the
           latest one, once per frame, so each frame restyles the element once. */
        function perFrame(fn) {
            var id = 0, last = null;
            function run(e) {
                last = e;
                if (!id) id = requestAnimationFrame(function () { id = 0; fn(last); });
            }
            run.cancel = function () { if (id) { cancelAnimationFrame(id); id = 0; } };
            return run;
        }

        doc.addEventListener('pointermove', perFrame(function (e) {
            var t = e.target.closest && e.target.closest('.tile, .portal, [data-spot]');
            if (!t) return;
            var r = t.getBoundingClientRect();
            t.style.setProperty('--mx', (e.clientX - r.left) + 'px');
            t.style.setProperty('--my', (e.clientY - r.top) + 'px');
        }), { passive: true });

        $$('[data-tilt]').forEach(function (el) {
            var max = parseFloat(el.getAttribute('data-tilt')) || 6;
            var move = perFrame(function (e) {
                var r = el.getBoundingClientRect();
                var x = (e.clientX - r.left) / r.width - 0.5;
                var y = (e.clientY - r.top) / r.height - 0.5;
                el.style.transform = 'perspective(900px) rotateX(' + (-y * max) + 'deg) rotateY(' + (x * max) + 'deg) translateZ(0)';
            });
            el.addEventListener('pointermove', move, { passive: true });
            el.addEventListener('pointerleave', function () { move.cancel(); el.style.transform = ''; });
        });

        $$('[data-magnetic]').forEach(function (el) {
            var move = perFrame(function (e) {
                var r = el.getBoundingClientRect();
                var x = e.clientX - r.left - r.width / 2;
                var y = e.clientY - r.top - r.height / 2;
                el.style.transform = 'translate(' + x * 0.18 + 'px,' + y * 0.28 + 'px)';
            });
            el.addEventListener('pointermove', move, { passive: true });
            el.addEventListener('pointerleave', function () { move.cancel(); el.style.transform = ''; });
        });
    }

    /* ------------------------------------------------------------------
       5. Button ripple
       ------------------------------------------------------------------ */
    doc.addEventListener('pointerdown', function (e) {
        var btn = e.target.closest && e.target.closest('.btn');
        if (!btn || reduceMotion || btn.disabled) return;
        var r = btn.getBoundingClientRect();
        var size = Math.max(r.width, r.height);
        var ink = doc.createElement('span');
        ink.className = 'ripple';
        ink.style.width = ink.style.height = size + 'px';
        ink.style.left = (e.clientX - r.left - size / 2) + 'px';
        ink.style.top = (e.clientY - r.top - size / 2) + 'px';
        btn.appendChild(ink);
        setTimeout(function () { ink.remove(); }, 650);
    });

    /* ------------------------------------------------------------------
       6. Toasts (flash messages)
       ------------------------------------------------------------------ */
    function dismissToast(t) {
        if (!t || t.__leaving) return;
        t.__leaving = true;
        t.classList.add('is-leaving');
        setTimeout(function () { t.remove(); }, 420);
    }
    $$('.toast-card').forEach(bindToast);
    function bindToast(t, i) {
        var life = parseInt(t.getAttribute('data-life'), 10) || 6500;
        var timer = $('.toast-timer', t);
        var remaining = life, started = Date.now(), handle = null;
        t.style.animationDelay = (i * 120) + 'ms';
        function run() {
            started = Date.now();
            if (timer) { timer.style.animation = 'toast-timer ' + remaining + 'ms linear forwards'; timer.style.animationPlayState = 'running'; }
            handle = setTimeout(function () { dismissToast(t); }, remaining + i * 120);
        }
        function pause() {
            clearTimeout(handle);
            remaining -= Date.now() - started;
            if (timer) timer.style.animationPlayState = 'paused';
        }
        t.addEventListener('mouseenter', pause);
        t.addEventListener('mouseleave', run);
        t.addEventListener('focusin', pause);
        var close = $('.toast-close', t);
        if (close) close.addEventListener('click', function () { dismissToast(t); });
        run();
        if (t.hasAttribute('data-confetti')) setTimeout(confetti, 350);
    }
    // A toast without a page load: kind is 'success', 'error' or 'info'; the title
    // and icon come from the <template data-toast> blocks base.html wrote.
    // opts (all optional): title (instead of "Done" / "Good to know"), link {url, label}, life (ms)
    function showToast(kind, text, opts) {
        kind = kind === 'success' || kind === 'error' ? kind : 'info';
        var tpl = $('template[data-toast="' + kind + '"]');
        if (!tpl) return;
        var stack = $('.toast-stack');
        if (!stack) {
            stack = doc.createElement('div');
            stack.className = 'toast-stack';
            stack.setAttribute('aria-live', 'polite');
            doc.body.appendChild(stack);
        }
        var t = tpl.content.firstElementChild.cloneNode(true);
        $('.toast-msg', t).textContent = text;
        if (opts && opts.title) $('.toast-title', t).textContent = opts.title;
        if (opts && opts.link) {
            var a = doc.createElement('a');
            a.className = 'toast-link';
            a.href = opts.link.url;
            a.textContent = opts.link.label;
            $('.toast-msg', t).parentNode.appendChild(a);
        }
        if (opts && opts.life) t.setAttribute('data-life', opts.life);
        stack.appendChild(t);
        bindToast(t, 0);
    }
    window.MAGYM.toast = showToast;

    // The greyed-out Receipt button says why in a tooltip on a computer; phones have no
    // hover, so a tap shows the same words as a message (once, however often it is tapped).
    doc.addEventListener('click', function (e) {
        var off = e.target.closest && e.target.closest('.receipt-off');
        if (!off || !off.title) return;
        var shown = [].some.call(doc.querySelectorAll('.toast-stack .toast-msg'), function (m) { return m.textContent === off.title; });
        if (!shown) showToast('info', off.title);
    });

    /* ------------------------------------------------------------------
       7. Route loader: a scooter rides the top bar while the next page loads
       ------------------------------------------------------------------ */
    var loader = $('.route-loader');
    function startLoader() { if (loader) { loader.classList.remove('is-done'); loader.classList.add('is-active'); } }
    function stopLoader() { if (loader) { loader.classList.remove('is-active', 'is-done'); } }
    doc.addEventListener('click', function (e) {
        var a = e.target.closest && e.target.closest('a[href]');
        if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
        if (a.target === '_blank' || a.hasAttribute('download')) return;
        var href = a.getAttribute('href');
        if (!href || href.charAt(0) === '#' || href.indexOf('javascript:') === 0) return;
        if (a.origin && a.origin !== location.origin) return;
        if (a.pathname === location.pathname && a.search === location.search && a.hash) return;
        startLoader();
    });

    /* ------------------------------------------------------------------
       8. Confirm dialogs for actions that can't be undone
          <form data-confirm="What will happen" data-confirm-title="..."
                data-confirm-ok="Yes, delete" data-confirm-tone="error">
       ------------------------------------------------------------------ */
    var confirmDialog = $('#confirm-dialog');
    // Default title and OK text, as base.html wrote them (so in the visitor's language)
    var confirmDefaults = confirmDialog ? {
        title: $('[data-confirm-title]', confirmDialog).textContent,
        ok: $('[data-confirm-ok]', confirmDialog).textContent
    } : {};
    function askConfirm(form, onYes) {
        var message = form.getAttribute('data-confirm');
        if (!confirmDialog || typeof confirmDialog.showModal !== 'function') {
            if (window.confirm(message)) onYes();
            return;
        }
        $('[data-confirm-title]', confirmDialog).textContent = form.getAttribute('data-confirm-title') || confirmDefaults.title;
        $('[data-confirm-message]', confirmDialog).textContent = message;
        var ok = $('[data-confirm-ok]', confirmDialog);
        ok.textContent = form.getAttribute('data-confirm-ok') || confirmDefaults.ok;
        var tone = form.getAttribute('data-confirm-tone') || 'error';
        ok.className = 'btn ' + (tone === 'success' ? 'btn-success' : tone === 'primary' ? 'btn-primary' : 'btn-error');
        var icon = $('.confirm-icon', confirmDialog);
        if (icon) {
            icon.style.background = tone === 'success' ? 'oklch(var(--su) / .14)' : '';
            icon.style.color = tone === 'success' ? 'oklch(var(--su))' : '';
        }
        var fresh = ok.cloneNode(true);
        ok.parentNode.replaceChild(fresh, ok);
        fresh.addEventListener('click', function () { confirmDialog.close(); onYes(); });
        confirmDialog.showModal();
        setTimeout(function () { var c = $('[data-confirm-cancel]', confirmDialog); if (c) c.focus(); }, 60);
    }

    /* ------------------------------------------------------------------
       9. Form submit: confirm, heart burst, fly-to-cart, loading state
       ------------------------------------------------------------------ */
    function setLoading(form, submitter) {
        var btn = submitter || $('button[type="submit"], button:not([type])', form);
        if (btn && btn.classList.contains('btn') && !form.hasAttribute('data-no-loading')) {
            btn.classList.add('is-loading');
            btn.setAttribute('aria-busy', 'true');
        }
        if (!form.hasAttribute('data-no-loader')) startLoader();
    }
    function reallySubmit(form, submitter) {
        form.__approved = true;
        setLoading(form, submitter);
        if (submitter && typeof form.requestSubmit === 'function') {
            try { form.requestSubmit(submitter); return; } catch (e) { /* fall through */ }
        }
        if (typeof form.requestSubmit === 'function') form.requestSubmit(); else form.submit();
    }

    doc.addEventListener('submit', function (e) {
        var form = e.target;
        if (e.defaultPrevented) return;
        var submitter = e.submitter || null;

        if (form.__approved) { form.__approved = false; setLoading(form, submitter); return; }

        if (form.hasAttribute('data-confirm')) {
            e.preventDefault();
            askConfirm(form, function () { reallySubmit(form, submitter); });
            return;
        }

        if (form.classList.contains('fav-form') && !reduceMotion) {
            e.preventDefault();
            var heart = $('.heart-btn', form);
            if (heart) {
                heart.classList.add('is-popping');
                if (!heart.classList.contains('is-on')) {
                    for (var i = 0; i < 10; i++) {
                        var s = doc.createElement('span');
                        var ang = (Math.PI * 2 * i) / 10;
                        s.className = 'spark';
                        s.style.setProperty('--tx', Math.cos(ang) * 26 + 'px');
                        s.style.setProperty('--ty', Math.sin(ang) * 26 + 'px');
                        heart.appendChild(s);
                    }
                }
            }
            setTimeout(function () { reallySubmit(form, submitter); }, 420);
            return;
        }

        if (form.classList.contains('add-cart-form') && window.fetch && window.FormData) {
            e.preventDefault();
            addInBackground(form, submitter);
            return;
        }

        setLoading(form, submitter);
    });

    /* Add to cart without leaving the page. customer.add_to_cart answers a background
       request with its messages and the new cart count (JSON); the product's photo
       flies into Cart in the menu and the bubble there updates. If the request fails,
       the form is sent the normal way, so the product is still added. */
    function addInBackground(form, submitter) {
        var btn = submitter || $('button[type="submit"]', form);
        if (btn) { btn.classList.add('is-loading'); btn.setAttribute('aria-busy', 'true'); btn.disabled = true; }
        function done() { if (btn) { btn.classList.remove('is-loading'); btn.removeAttribute('aria-busy'); btn.disabled = false; } }
        fetch(form.action, {
            method: 'POST', body: new FormData(form), credentials: 'same-origin',
            headers: { 'X-Requested-With': 'fetch', 'Accept': 'application/json' }
        }).then(function (r) {
            if (!r.ok) throw new Error('HTTP ' + r.status);
            return r.json();
        }).then(function (data) {
            done();
            if (data.go) { location.href = data.go; return; }
            function report() {
                (data.messages || []).forEach(function (m) { showToast(m.category, m.text); });
                setCartCount(data.cart_count);
            }
            if (!data.ok) { report(); return; }
            var qty = $('input[name="quantity"]', form), note = $('input[name="notes"]', form);
            if (qty) qty.value = 1;
            if (note) note.value = '';
            var cart = $('#nav-cart');
            var card = form.closest('article');
            var photo = card && $('.prod-photo', card);
            if (reduceMotion || !cart || !cart.getBoundingClientRect().width) { report(); return; }
            if (photo) flyPhoto(photo, cart, report); else flyTo(btn || form, cart, report);
        }).catch(function () {
            done();
            reallySubmit(form, submitter);   // the normal post, as without JavaScript
        });
    }

    // The bubble on Cart in the menu: the number, hidden at 0, with a little bump
    function setCartCount(n) {
        if (typeof n !== 'number') return;
        $$('[data-cart-count]').forEach(function (b) {
            var changed = b.textContent !== String(n);
            b.textContent = n;
            b.hidden = n < 1;
            if (changed && n > 0 && !reduceMotion) { b.classList.remove('is-bumping'); void b.offsetWidth; b.classList.add('is-bumping'); }
        });
    }

    // A copy of the product's photo arcs up and shrinks into the Cart link
    function flyPhoto(img, toEl, done) {
        var a = img.getBoundingClientRect(), b = toEl.getBoundingClientRect();
        var fly = img.cloneNode(false);
        fly.className = 'fly-photo';
        fly.removeAttribute('loading');
        fly.style.left = a.left + 'px'; fly.style.top = a.top + 'px';
        fly.style.width = a.width + 'px'; fly.style.height = a.height + 'px';
        doc.body.appendChild(fly);
        var dx = (b.left + b.width / 2) - (a.left + a.width / 2);
        var dy = (b.top + b.height / 2) - (a.top + a.height / 2);
        var anim = fly.animate([
            { transform: 'translate(0,0) scale(1)', opacity: 1 },
            { transform: 'translate(' + dx * 0.45 + 'px,' + (dy * 0.45 - 90) + 'px) scale(.75) rotate(' + (-8 * (dx < 0 ? -1 : 1)) + 'deg)', opacity: 1, offset: 0.45 },
            { transform: 'translate(' + dx + 'px,' + dy + 'px) scale(.12)', opacity: 0.4 }
        ], { duration: 750, easing: 'cubic-bezier(.45,0,.25,1)' });
        anim.onfinish = function () {
            fly.remove();
            toEl.classList.remove('cart-shake'); void toEl.offsetWidth; toEl.classList.add('cart-shake');
            done();
        };
    }

    function flyTo(fromEl, toEl, done) {
        var a = fromEl.getBoundingClientRect();
        var b = toEl.getBoundingClientRect();
        var dot = doc.createElement('div');
        dot.className = 'fly-dot';
        dot.style.left = (a.left + a.width / 2 - 9) + 'px';
        dot.style.top = (a.top + a.height / 2 - 9) + 'px';
        doc.body.appendChild(dot);
        var dx = (b.left + b.width / 2) - (a.left + a.width / 2);
        var dy = (b.top + b.height / 2) - (a.top + a.height / 2);
        var anim = dot.animate([
            { transform: 'translate(0,0) scale(1)', opacity: 1 },
            { transform: 'translate(' + dx * 0.5 + 'px,' + (dy * 0.5 - 120) + 'px) scale(1.3)', opacity: 1, offset: 0.5 },
            { transform: 'translate(' + dx + 'px,' + dy + 'px) scale(.4)', opacity: 0.6 }
        ], { duration: 650, easing: 'cubic-bezier(.45,0,.25,1)' });
        anim.onfinish = function () {
            dot.remove();
            toEl.classList.remove('cart-shake'); void toEl.offsetWidth; toEl.classList.add('cart-shake');
            done();
        };
    }

    // Back/forward cache: undo loading states when the page is shown again.
    window.addEventListener('pageshow', function () {
        stopLoader();
        $$('.btn.is-loading').forEach(function (b) { b.classList.remove('is-loading'); b.removeAttribute('aria-busy'); });
        $$('.heart-btn.is-popping').forEach(function (h) { h.classList.remove('is-popping'); $$('.spark', h).forEach(function (s) { s.remove(); }); });
    });

    /* ------------------------------------------------------------------
       10. Quantity steppers
       ------------------------------------------------------------------ */
    $$('[data-stepper]').forEach(function (wrap) {
        var input = $('input', wrap);
        $$('[data-step]', wrap).forEach(function (b) {
            b.addEventListener('click', function () {
                var min = parseInt(input.min, 10) || 1, max = parseInt(input.max, 10) || 99;
                var v = (parseInt(input.value, 10) || min) + parseInt(b.getAttribute('data-step'), 10);
                input.value = Math.max(min, Math.min(max, v));
                input.classList.remove('bump'); void input.offsetWidth; input.classList.add('bump');
            });
        });
    });

    /* ------------------------------------------------------------------
       11. Password show / hide
       ------------------------------------------------------------------ */
    $$('[data-toggle-password]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var input = doc.getElementById(btn.getAttribute('data-toggle-password'));
            if (!input) return;
            var show = input.type === 'password';
            input.type = show ? 'text' : 'password';
            btn.setAttribute('aria-pressed', show ? 'true' : 'false');
            btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
            $$('[data-eye]', btn).forEach(function (s) { s.hidden = s.getAttribute('data-eye') === 'show' ? show : !show; });
        });
    });

    /* ------------------------------------------------------------------
       12. Rotating words (landing hero)
       ------------------------------------------------------------------ */
    $$('[data-rotator]').forEach(function (el) {
        var items = $$('span', el);
        if (items.length < 2) return;
        var i = 0;
        items[0].classList.add('is-on');
        if (reduceMotion) return;
        setInterval(function () {
            var cur = items[i];
            cur.classList.remove('is-on'); cur.classList.add('is-off');
            setTimeout(function () { cur.classList.remove('is-off'); }, 600);
            i = (i + 1) % items.length;
            items[i].classList.add('is-on');
        }, 2200);
    });

    /* ------------------------------------------------------------------
       13. Sliding pill in the customer sub-navigation
       ------------------------------------------------------------------ */
    $$('.subnav').forEach(function (nav) {
        var pill = $('.pill', nav);
        var active = $('a.active', nav);
        if (!pill) return;
        function moveTo(a, ghost) {
            if (!a) { pill.style.width = '0px'; return; }
            pill.classList.toggle('ghost', !!ghost);
            pill.style.width = a.offsetWidth + 'px';
            pill.style.transform = 'translateX(' + a.offsetLeft + 'px)';
        }
        var last = null;
        try { last = JSON.parse(sessionStorage.getItem('magym-subnav') || 'null'); } catch (e) { last = null; }
        if (active && last && !reduceMotion) {
            pill.style.transition = 'none';
            pill.style.width = last.w + 'px';
            pill.style.transform = 'translateX(' + last.x + 'px)';
            void pill.offsetWidth;
            pill.style.transition = '';
        }
        requestAnimationFrame(function () { moveTo(active, !active); });
        if (active) active.scrollIntoView({ block: 'nearest', inline: 'center' });
        $$('a', nav).forEach(function (a) {
            a.addEventListener('mouseenter', function () { if (!active) moveTo(a, true); });
            a.addEventListener('click', function () {
                try { sessionStorage.setItem('magym-subnav', JSON.stringify({ x: (active || a).offsetLeft, w: (active || a).offsetWidth })); } catch (e) { /* ignore */ }
                moveTo(a, false);
            });
        });
        nav.addEventListener('mouseleave', function () { moveTo(active, !active); });
        window.addEventListener('resize', function () { moveTo(active, !active); });
    });

    /* ------------------------------------------------------------------
       14. Scrollspy for menu category chips (business page)
       ------------------------------------------------------------------ */
    var spyLinks = $$('[data-spy] a[href^="#"]');
    if (spyLinks.length && 'IntersectionObserver' in window) {
        var map = new Map();
        spyLinks.forEach(function (a) { var s = doc.getElementById(a.getAttribute('href').slice(1)); if (s) map.set(s, a); });
        var spy = new IntersectionObserver(function (entries) {
            entries.forEach(function (en) {
                if (en.isIntersecting) {
                    spyLinks.forEach(function (l) { l.classList.remove('chip-primary'); });
                    var link = map.get(en.target);
                    if (link) { link.classList.add('chip-primary'); link.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' }); }
                }
            });
        }, { rootMargin: '-30% 0px -60% 0px' });
        map.forEach(function (_, sec) { spy.observe(sec); });
    }

    /* ------------------------------------------------------------------
       15. Greeting by time of day
       ------------------------------------------------------------------ */
    $$('[data-greeting]').forEach(function (el) {
        var h = new Date().getHours();
        el.textContent = h < 5 ? t('Up late') : h < 12 ? t('Good morning') : h < 17 ? t('Good afternoon') : t('Good evening');
    });

    /* ------------------------------------------------------------------
       16. Live credit-card preview + number formatting (cards page)
       ------------------------------------------------------------------ */
    var cardForm = $('[data-card-form]');
    if (cardForm) {
        var num = $('[name="card_no"]', cardForm);
        var holder = $('[name="card_holder_name"]', cardForm);
        var exp = $('[name="expiration_date"]', cardForm);
        var pNum = $('[data-preview-number]'), pName = $('[data-preview-name]'), pExp = $('[data-preview-exp]');
        var preview = $('[data-preview-card]');
        function paint() {
            var digits = (num.value || '').replace(/\D/g, '').slice(0, 16);
            var padded = (digits + '••••••••••••••••').slice(0, 16);
            if (pNum) pNum.textContent = padded.replace(/(.{4})/g, '$1 ').trim();
            if (pName) pName.textContent = (holder.value || '').trim().toUpperCase() || t('YOUR NAME');
            if (pExp) {
                var v = exp.value; // yyyy-mm-dd
                pExp.textContent = v ? v.slice(5, 7) + '/' + v.slice(2, 4) : t('MM/YY');
            }
            if (preview) preview.style.setProperty('--hue', 200 + (parseInt(digits.slice(0, 2) || '0', 10) * 3) % 160);
        }
        num.addEventListener('input', function () {
            var start = num.selectionStart, before = num.value.length;
            var digits = num.value.replace(/\D/g, '').slice(0, 16);
            num.value = digits.replace(/(.{4})/g, '$1 ').trim();
            var delta = num.value.length - before;
            try { num.setSelectionRange(start + delta, start + delta); } catch (e) { /* ignore */ }
            paint();
        });
        holder.addEventListener('input', paint);
        exp.addEventListener('input', paint);
        exp.addEventListener('change', paint);
        paint();
    }

    /* ------------------------------------------------------------------
       17. Live voucher ticket preview (admin vouchers)
       ------------------------------------------------------------------ */
    var vForm = $('[data-voucher-form]');
    if (vForm) {
        var code = $('[name="promo_code"]', vForm), type = $('[name="is_percentage"]', vForm),
            amt = $('[name="amount"]', vForm), vexp = $('[name="expiry_date"]', vForm), cust = $('[name="customer_id"]', vForm);
        var out = {
            code: $('[data-v-code]'), amount: $('[data-v-amount]'), unit: $('[data-v-unit]'),
            exp: $('[data-v-exp]'), who: $('[data-v-who]')
        };
        function vpaint() {
            if (out.code) out.code.textContent = (code.value || t('PROMO')).toUpperCase();
            var a = parseFloat(amt.value);
            var pct = type.value === '1';
            if (out.amount) out.amount.textContent = isFinite(a) && a > 0 ? (pct ? (a % 1 ? a.toFixed(2) : a) : a.toFixed(2)) : '—';
            if (out.unit) out.unit.textContent = type.value === '' ? t('off') : (pct ? t('%% off') : t('EGP off'));
            if (out.exp) out.exp.textContent = vexp.value ? new Date(vexp.value + 'T00:00:00').toLocaleDateString(LOCALE, { day: 'numeric', month: 'short', year: 'numeric' }) : t('Pick a date');
            if (out.who) out.who.textContent = cust.value ? cust.options[cust.selectedIndex].text.replace(/\s+/g, ' ').trim() : t('Choose a customer');
        }
        [code, type, amt, vexp, cust].forEach(function (el) { if (el) { el.addEventListener('input', vpaint); el.addEventListener('change', vpaint); } });
        vpaint();
    }

    /* ------------------------------------------------------------------
       18. Registration progress meter
       ------------------------------------------------------------------ */
    $$('[data-progress-form]').forEach(function (form) {
        var bar = $('[data-progress-bar]');
        var label = $('[data-progress-label]');
        var fields = $$('input[required], select[required]', form);
        function update() {
            var ok = fields.filter(function (f) { return f.value && f.checkValidity(); }).length;
            var pct = fields.length ? Math.round((ok / fields.length) * 100) : 0;
            if (bar) bar.style.width = pct + '%';
            if (label) label.textContent = t('%(ok)s of %(total)s required fields', { ok: ok, total: fields.length });
        }
        form.addEventListener('input', update);
        form.addEventListener('change', update);
        update();
    });

    /* ------------------------------------------------------------------
       19. "/" focuses the search box
       ------------------------------------------------------------------ */
    var hotSearch = $('[data-hotkey-search]');
    if (hotSearch) {
        doc.addEventListener('keydown', function (e) {
            // the key that types /; on a layout where it types no Latin sign, the key
            // where / is on an English keyboard (on an Arabic layout it types ظ)
            var k = e.key || '';
            var latin = k.length === 1 && k.charCodeAt(0) < 128;
            if ((latin ? k !== '/' : e.code !== 'Slash') || e.ctrlKey || e.metaKey || e.altKey) return;
            var tag = (doc.activeElement && doc.activeElement.tagName) || '';
            if (/INPUT|TEXTAREA|SELECT/.test(tag)) return;
            e.preventDefault(); hotSearch.focus();
        });
    }

    /* ------------------------------------------------------------------
       20. Landing map ETA chip counting down with the scooter
       ------------------------------------------------------------------ */
    var eta = $('[data-eta-loop]');
    if (eta && !reduceMotion) {
        var cycle = 6000, startT = performance.now();
        (function tick(now) {
            var p = ((now - startT) % cycle) / cycle;
            var ride = Math.min(1, p / 0.55);
            eta.textContent = ride >= 1 ? t('Delivered') : t('%(n)s min', { n: Math.max(1, Math.round(14 * (1 - ride))) });
            requestAnimationFrame(tick);
        })(startT);
    }

    /* ------------------------------------------------------------------
       21. Confetti (used once, when an order is placed)
       ------------------------------------------------------------------ */
    function confetti() {
        if (reduceMotion) return;
        var c = doc.createElement('canvas');
        c.className = 'confetti-canvas';
        doc.body.appendChild(c);
        var ctx = c.getContext('2d');
        var dpr = window.devicePixelRatio || 1;
        c.width = innerWidth * dpr; c.height = innerHeight * dpr;
        ctx.scale(dpr, dpr);
        // PALETTE PREVIEW: pistachio and burgundy confetti with the cream palette
        var colors = root.getAttribute('data-palette') === 'cream'
            ? ['#B5D38C', '#6B1D33', '#14B8A6', '#6D4DFF', '#C0536B', '#8DB35E']
            : ['#FFB703', '#0B2545', '#14B8A6', '#6D4DFF', '#F43F5E', '#FFD166'];
        var parts = [];
        for (var i = 0; i < 160; i++) {
            var fromLeft = i % 2 === 0;
            parts.push({
                x: fromLeft ? -10 : innerWidth + 10, y: innerHeight * 0.65,
                vx: (fromLeft ? 1 : -1) * (6 + Math.random() * 9), vy: -(9 + Math.random() * 11),
                w: 6 + Math.random() * 6, h: 8 + Math.random() * 10, r: Math.random() * 6, vr: (Math.random() - 0.5) * 0.4,
                color: colors[i % colors.length]
            });
        }
        var t0 = performance.now();
        (function draw(now) {
            var age = now - t0;
            ctx.clearRect(0, 0, innerWidth, innerHeight);
            parts.forEach(function (p) {
                p.vy += 0.32; p.vx *= 0.99; p.x += p.vx; p.y += p.vy; p.r += p.vr;
                ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.r);
                ctx.globalAlpha = Math.max(0, 1 - age / 3200);
                ctx.fillStyle = p.color; ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h * Math.abs(Math.cos(p.r)));
                ctx.restore();
            });
            if (age < 3300) requestAnimationFrame(draw); else c.remove();
        })(t0);
    }
    window.MAGYM.confetti = confetti;

    /* ------------------------------------------------------------------
       22. Instant table filters (admin lists)
       ------------------------------------------------------------------ */
    // Each group of chips filters on one attribute of the rows: data-filter-key names it
    // ("type" reads data-type); without one it is data-status.
    var filterState = {};
    function stateOf(sel) { return filterState[sel] || (filterState[sel] = { q: '', keys: {} }); }
    function chipKey(chip) { return chip.getAttribute('data-filter-key') || 'status'; }
    function applyFilter(sel) {
        var tbody = $(sel);
        if (!tbody) return;
        var st = stateOf(sel);
        var shown = 0;
        Array.prototype.forEach.call(tbody.children, function (tr) {
            var ok = !st.q || tr.textContent.toLowerCase().indexOf(st.q) !== -1;
            Object.keys(st.keys).forEach(function (k) {
                if (st.keys[k] && tr.getAttribute('data-' + k) !== st.keys[k]) ok = false;
            });
            tr.hidden = !ok;
            if (!tr.hidden) shown++;
        });
        var empty = $('[data-filter-empty="' + sel + '"]');
        if (empty) empty.classList.toggle('hidden', shown > 0);
    }
    $$('[data-filter-input]').forEach(function (input) {
        var sel = input.getAttribute('data-filter-input');
        input.addEventListener('input', function () {
            stateOf(sel).q = input.value.trim().toLowerCase();
            applyFilter(sel);
        });
    });
    $$('[data-filter-chip]').forEach(function (chip) {
        var sel = chip.getAttribute('data-filter-chip');
        chip.addEventListener('click', function () {
            var key = chipKey(chip);
            stateOf(sel).keys[key] = chip.getAttribute('data-value') || '';
            $$('[data-filter-chip="' + sel + '"]').forEach(function (c) {
                if (chipKey(c) !== key) return;
                var on = c === chip;
                c.setAttribute('aria-pressed', on ? 'true' : 'false');
                c.classList.toggle('bg-base-100', on);
                c.classList.toggle('shadow-sm', on);
                c.classList.toggle('text-base-content/60', !on);
            });
            applyFilter(sel);
        });
    });

    /* ------------------------------------------------------------------
       23. Small menus built on <details data-menu> (the Sign in menu):
           close on a click outside or on Escape
       ------------------------------------------------------------------ */
    var menus = $$('details[data-menu]');
    if (menus.length) {
        doc.addEventListener('click', function (e) {
            menus.forEach(function (m) { if (m.open && !m.contains(e.target)) m.open = false; });
        });
        doc.addEventListener('keydown', function (e) {
            if (e.key !== 'Escape') return;
            menus.forEach(function (m) { if (m.open) { m.open = false; $('summary', m).focus(); } });
        });
    }

    /* ------------------------------------------------------------------
       24. Wide tables on phones (class table-stack): copy each column
           header into its cells as data-label, so style.css can show a
           row as a card with every value labelled
       ------------------------------------------------------------------ */
    $$('table.table-stack').forEach(function (table) {
        var heads = $$('thead th', table).map(function (th) { return th.textContent.trim(); });
        $$('tbody tr', table).forEach(function (tr) {
            var col = 0;
            Array.prototype.forEach.call(tr.children, function (cell) {
                if (!cell.hasAttribute('data-label')) cell.setAttribute('data-label', cell.colSpan > 1 ? '' : (heads[col] || ''));
                col += cell.colSpan || 1;
            });
        });
    });

    /* ------------------------------------------------------------------
       25. Install as an app (pwa.py, static/sw.js). The browser offers it
           when it can; the command palette then shows "Install Mishwar".
       ------------------------------------------------------------------ */
    if ('serviceWorker' in navigator && window.isSecureContext) {
        window.addEventListener('load', function () {
            navigator.serviceWorker.register('/sw.js').catch(function () { /* the site works without it */ });
        });
    }
    window.addEventListener('beforeinstallprompt', function (e) {
        e.preventDefault();
        window.MAGYM.installPrompt = e;
    });
    window.addEventListener('appinstalled', function () { window.MAGYM.installPrompt = null; });

    root.classList.add('is-ready');
})();
