/* ==========================================================================
   MAGYM Logistics — partner and rider pages (Section 3.4)
   Small behaviours on top of app.js. Every feature is opt-in through a
   data-attribute, and the pages still work if this file does not load:
   every action is a normal form post.
   ========================================================================== */
(function () {
    'use strict';

    var doc = document;
    var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    function $(sel, ctx) { return (ctx || doc).querySelector(sel); }
    function $$(sel, ctx) { return Array.prototype.slice.call((ctx || doc).querySelectorAll(sel)); }
    function pad(n) { return (n < 10 ? '0' : '') + n; }
    function money(v) {
        var n = parseFloat(v);
        if (!isFinite(n)) return null;
        return 'EGP ' + n.toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    }
    function parseTime(text) {
        var m = /^(\d{1,2}):(\d{2})/.exec(text || '');
        return m ? (+m[1]) * 60 + (+m[2]) : null;
    }
    function hm(text) {
        var mins = parseTime(text);
        if (mins === null) return '';
        var h = Math.floor(mins / 60), m = mins % 60, ap = h < 12 ? 'AM' : 'PM';
        h = h % 12 || 12;
        return pad(h) + ':' + pad(m) + ' ' + ap;
    }
    /* Open now? Equal times mean 24 hours; a closing time before the opening time runs past midnight. */
    function isOpen(open, close, nowMins) {
        if (open === null || close === null) return null;
        if (open === close) return true;
        if (open < close) return nowMins >= open && nowMins < close;
        return nowMins >= open || nowMins < close;
    }
    function nowMinutes() { var d = new Date(); return d.getHours() * 60 + d.getMinutes(); }
    function parseLocal(iso) {
        /* "2026-12-01T11:41:00" is the server's local time; read it as local time. */
        var m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?/.exec(iso || '');
        return m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +(m[6] || 0)) : null;
    }

    /* ------------------------------------------------------------------
       1. Chart tooltips: hover or focus anything with data-tip
       ------------------------------------------------------------------ */
    var tip = doc.createElement('div');
    tip.className = 'viz-tip';
    tip.setAttribute('role', 'tooltip');
    doc.body.appendChild(tip);
    function placeTip(x, y) {
        var w = tip.offsetWidth, h = tip.offsetHeight;
        var left = Math.min(window.innerWidth - w - 8, Math.max(8, x - w / 2));
        var top = y - h - 14;
        if (top < 8) top = y + 20;
        tip.style.left = left + 'px';
        tip.style.top = top + 'px';
    }
    function tipFor(target) { return target && target.closest ? target.closest('[data-tip]') : null; }
    doc.addEventListener('mouseover', function (e) {
        var el = tipFor(e.target);
        if (!el) return;
        tip.textContent = el.getAttribute('data-tip');
        tip.classList.add('on');
        placeTip(e.clientX, e.clientY);
    });
    doc.addEventListener('mousemove', function (e) {
        if (!tip.classList.contains('on')) return;
        var el = tipFor(e.target);
        if (!el) { tip.classList.remove('on'); return; }
        if (tip.textContent !== el.getAttribute('data-tip')) tip.textContent = el.getAttribute('data-tip');
        placeTip(e.clientX, e.clientY);
    });
    doc.addEventListener('focusin', function (e) {
        var el = tipFor(e.target);
        if (!el) return;
        var r = el.getBoundingClientRect();
        tip.textContent = el.getAttribute('data-tip');
        tip.classList.add('on');
        placeTip(r.left + r.width / 2, r.top);
    });
    doc.addEventListener('focusout', function () { tip.classList.remove('on'); });
    window.addEventListener('scroll', function () { tip.classList.remove('on'); }, true);

    /* ------------------------------------------------------------------
       2. Switches flip straight away while the form is sent
       ------------------------------------------------------------------ */
    doc.addEventListener('submit', function (e) {
        if (e.defaultPrevented) return;
        var sw = $('.shift-switch, .mini-switch', e.target);
        if (!sw) return;
        var on = sw.getAttribute('aria-checked') === 'true';
        sw.setAttribute('aria-checked', on ? 'false' : 'true');
        sw.classList.toggle('is-on', !on);
        var label = $('[data-switch-label]', e.target.closest('[data-switch-scope]') || e.target);
        if (label && label.getAttribute('data-' + (on ? 'off' : 'on'))) label.textContent = label.getAttribute('data-' + (on ? 'off' : 'on'));
    });

    /* ------------------------------------------------------------------
       3. Live delivery timers: minutes since pickup vs the promised time
       ------------------------------------------------------------------ */
    var timers = $$('[data-timer]');
    function tickTimers() {
        var now = Date.now();
        timers.forEach(function (el) {
            var since = parseLocal(el.getAttribute('data-since'));
            if (!since) return;
            var secs = Math.max(0, Math.floor((now - since.getTime()) / 1000));
            var expected = parseFloat(el.getAttribute('data-expected')) || 0;
            var main = $('.t-main', el);
            var mins = Math.floor(secs / 60);
            if (main) main.textContent = mins >= 60 ? Math.floor(mins / 60) + 'h ' + pad(mins % 60) : mins + ':' + pad(secs % 60);
            var val = $('.val', el);
            if (val && expected) {
                var pct = Math.min(100, (secs / 60) / expected * 100);
                val.style.strokeDasharray = pct.toFixed(1) + ' 100';
                el.classList.toggle('is-close', pct >= 80 && secs / 60 < expected);
                el.classList.toggle('is-late', secs / 60 >= expected);
            }
            var note = el.getAttribute('data-note-target') && $(el.getAttribute('data-note-target'));
            if (note && expected) {
                var left = Math.round(expected - secs / 60);
                note.textContent = left > 0 ? left + ' min left of the ' + expected + ' min the business promised'
                                            : Math.abs(left) + ' min past the ' + expected + ' min the business promised';
            }
        });
    }
    if (timers.length) { tickTimers(); setInterval(tickTimers, 1000); }

    /* ------------------------------------------------------------------
       4. Route maps: the scooter rides to where the delivery is now
       ------------------------------------------------------------------ */
    $$('[data-route]').forEach(function (map) {
        var stage = map.getAttribute('data-route');
        var p = 1;   /* pickup: ride in from the edge of the map up to the business */
        if (stage === 'dropoff') {
            var since = parseLocal(map.getAttribute('data-since'));
            var expected = parseFloat(map.getAttribute('data-expected')) || 30;
            var mins = since ? (Date.now() - since.getTime()) / 60000 : expected / 2;
            p = Math.max(0.12, Math.min(0.88, mins / expected));
        }
        var done = $('.done', map);
        if (done && stage === 'dropoff') done.style.strokeDasharray = (p * 100).toFixed(1) + ' 100';
        var motion = $('animateMotion', map);
        if (motion) {
            motion.setAttribute('keyPoints', (reduceMotion ? p : 0) + ';' + p);
            if (typeof motion.beginElement === 'function') { try { motion.beginElement(); } catch (e) { /* ignore */ } }
        }
    });

    /* ------------------------------------------------------------------
       5. Slide to confirm (pick-up / delivered)
          Dragging to the end is the confirmation, so the form is sent
          straight away. A click or Enter on the knob opens the usual
          confirm dialog instead.
       ------------------------------------------------------------------ */
    $$('[data-slide]').forEach(function (slide) {
        var form = slide.closest('form');
        var fallback = $('[data-slide-fallback]', form);
        var knob = $('.slide-knob', slide);
        var fill = $('.slide-fill', slide);
        var text = $('.slide-text .shimmer', slide);
        if (!form || !fallback || !knob) return;
        slide.hidden = false;
        fallback.hidden = true;

        var startX = 0, x = 0, max = 0, dragging = false, moved = false;
        function setX(v) {
            x = Math.max(0, Math.min(max, v));
            knob.style.transform = 'translateX(' + x + 'px)';
            fill.style.width = (x + knob.offsetWidth + 8) + 'px';
        }
        function send(viaDrag) {
            if (viaDrag) {
                slide.classList.add('is-done');
                if (text && slide.getAttribute('data-done')) text.textContent = slide.getAttribute('data-done');
                form.__approved = true;
            }
            if (typeof form.requestSubmit === 'function') form.requestSubmit(fallback); else form.submit();
        }
        knob.addEventListener('pointerdown', function (e) {
            if (slide.classList.contains('is-done')) return;
            dragging = true; moved = false;
            max = slide.clientWidth - knob.offsetWidth - 8;
            startX = e.clientX - x;
            slide.classList.add('is-dragging');
            knob.setPointerCapture(e.pointerId);
        });
        knob.addEventListener('pointermove', function (e) {
            if (!dragging) return;
            if (Math.abs(e.clientX - startX - x) > 3) moved = true;
            setX(e.clientX - startX);
        });
        function release() {
            if (!dragging) return;
            dragging = false;
            slide.classList.remove('is-dragging');
            if (x >= max * 0.86) { setX(max); send(true); }
            else { knob.style.transform = ''; fill.style.width = ''; x = 0; }
        }
        knob.addEventListener('pointerup', release);
        knob.addEventListener('pointercancel', release);
        knob.addEventListener('click', function (e) {
            e.preventDefault();
            if (!moved && !slide.classList.contains('is-done')) send(false);
            moved = false;
        });
    });

    /* ------------------------------------------------------------------
       6. Opening hours: shop sign and 24-hour dial
       ------------------------------------------------------------------ */
    function openState(el) {
        return isOpen(parseTime(el.getAttribute('data-open')), parseTime(el.getAttribute('data-close')), nowMinutes());
    }
    $$('[data-open-sign]').forEach(function (sign) {
        var open = openState(sign);
        if (open === null) return;
        sign.classList.toggle('is-open', open);
        sign.classList.toggle('is-closed', !open);
        var st = $('[data-sign-state]', sign);
        if (st) st.textContent = open ? 'Open' : 'Closed';
    });
    $$('[data-dial]').forEach(function (dial) {
        var hand = $('.d-hand', dial);
        function update() {
            var mins = nowMinutes();
            if (hand) hand.style.transform = 'rotate(' + (mins / 1440 * 360) + 'deg)';
            var open = openState(dial);
            var label = $('[data-dial-state]', dial);
            if (label && open !== null) {
                label.textContent = open ? 'Open now' : 'Closed now';
                label.className = 'chip ' + (open ? 'chip-success' : '');
            }
            var clock = $('[data-dial-clock]', dial);
            if (clock) clock.textContent = hm(pad(Math.floor(mins / 60)) + ':' + pad(mins % 60));
        }
        update();
        setInterval(update, 30000);
    });

    /* ------------------------------------------------------------------
       7. Discount slider: range and number stay in sync, with a preview
       ------------------------------------------------------------------ */
    $$('[data-disc]').forEach(function (form) {
        var price = parseFloat(form.getAttribute('data-price')) || 0;
        var max = parseFloat(form.getAttribute('data-max')) || price / 2;
        var range = $('[data-disc-range]', form);
        var num = $('[data-disc-number]', form);
        var out = $('[data-disc-preview]', form);
        function render(v) {
            var d = parseFloat(v);
            var ok = isFinite(d) && d >= 0 && d <= max + 1e-9;
            num.setCustomValidity(ok ? '' : 'Enter a discount between EGP 0.00 and ' + money(max) + ' (50% of the price).');
            if (range) range.style.setProperty('--pct', (ok ? d / max * 100 : 100) + '%');
            if (out) {
                if (!ok) out.textContent = 'At most ' + money(max) + ' (50% of the price)';
                else if (d === 0) out.textContent = 'No discount: sells for ' + money(price);
                else out.textContent = 'Sells for ' + money(price - d) + ' · ' + Math.round(d / price * 100) + '% off';
                out.classList.toggle('text-error', !ok);
            }
        }
        if (range) range.addEventListener('input', function () { num.value = parseFloat(range.value).toFixed(2); render(num.value); });
        num.addEventListener('input', function () { if (range && isFinite(parseFloat(num.value))) range.value = num.value; render(num.value); });
        render(num.value);
    });

    /* ------------------------------------------------------------------
       8. Live previews: a card updates as the partner types
          Inputs:   data-bind="key"
          Preview:  data-show="key" (text), data-format="egp|hm|min|initial"
                    data-if="key=value" (shown only when it matches)
       ------------------------------------------------------------------ */
    $$('[data-live-form]').forEach(function (form) {
        var preview = $(form.getAttribute('data-live-form'));
        if (!preview) return;
        function values() {
            var v = {};
            $$('[data-bind]', form).forEach(function (el) {
                var key = el.getAttribute('data-bind');
                if (el.type === 'radio') { if (el.checked) v[key] = el.value; }
                else if (el.type === 'checkbox') v[key] = el.checked ? 'yes' : 'no';
                else if (el.tagName === 'SELECT') v[key] = el.value ? el.options[el.selectedIndex].text : '';
                else v[key] = el.value.trim();
            });
            return v;
        }
        function fmt(val, how) {
            if (!val) return '';
            if (how === 'egp') return money(val) || '';
            if (how === 'hm') return hm(val);
            if (how === 'min') return '~' + val + ' min';
            if (how === 'initial') return val.charAt(0).toUpperCase();
            return val;
        }
        var last = '';
        function render() {
            var v = values();
            $$('[data-show]', preview).forEach(function (el) {
                var out = fmt(v[el.getAttribute('data-show')], el.getAttribute('data-format'));
                el.textContent = out || el.getAttribute('data-empty') || '';
                el.classList.toggle('opacity-50', !out);
            });
            $$('[data-if]', preview).forEach(function (el) {
                var parts = el.getAttribute('data-if').split('=');
                el.hidden = (v[parts[0]] || '') !== parts[1];
            });
            var hours = $('[data-hours-text]', preview);
            if (hours) {
                var o = v.opening_hour, c = v.closing_hour;
                hours.textContent = (o && c) ? (o === c ? 'Open 24 hours' : hm(o) + ' to ' + hm(c)) : 'Set your hours';
                var open = isOpen(parseTime(o), parseTime(c), nowMinutes());
                var badge = $('[data-open-badge]', preview);
                if (badge && open !== null) {
                    badge.textContent = open ? 'Open now' : 'Closed now';
                    badge.className = 'chip ' + (open ? 'chip-success' : '');
                }
            }
            var key = JSON.stringify(v);
            if (last && key !== last && !reduceMotion) {
                var card = $('[data-pop]', preview) || preview;
                card.classList.remove('preview-pop'); void card.offsetWidth; card.classList.add('preview-pop');
            }
            last = key;
        }
        form.addEventListener('input', render);
        form.addEventListener('change', render);
        render();
    });
})();
