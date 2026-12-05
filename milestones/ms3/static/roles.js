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
    // Text in the visitor's language (app.js defines MAGYM.t; see JS_TEXT in i18n.py)
    var t = (window.MAGYM && window.MAGYM.t) || function (s) { return s; };
    function money(v) {
        var n = parseFloat(v);
        if (!isFinite(n)) return null;
        return t('EGP %(amount)s', { amount: n.toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ',') });
    }
    function parseTime(text) {
        var m = /^(\d{1,2}):(\d{2})/.exec(text || '');
        return m ? (+m[1]) * 60 + (+m[2]) : null;
    }
    function hm(text) {
        var mins = parseTime(text);
        if (mins === null) return '';
        var h = Math.floor(mins / 60), m = mins % 60, ap = h < 12 ? t('AM') : t('PM');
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
        if (!m) return null;
        var d = new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +(m[6] || 0));
        d.setFullYear(+m[1]);   /* new Date() reads years 0-99 as 1900-1999 */
        return d;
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

    /* Linked charts: point at a [data-link] item and every item with the same
       key in its [data-link-group] lights up, the rest fade (zone comparison). */
    function linkTarget(node) { return node && node.closest ? node.closest('[data-link]') : null; }
    function setLink(group, key) {
        group.classList.toggle('has-link', key !== null);
        $$('[data-link]', group).forEach(function (el) {
            el.classList.toggle('is-linked', key !== null && el.getAttribute('data-link') === key);
        });
    }
    doc.addEventListener('mouseover', function (e) {
        var el = linkTarget(e.target), group = el && el.closest('[data-link-group]');
        if (group) setLink(group, el.getAttribute('data-link'));
    });
    doc.addEventListener('mouseout', function (e) {
        var el = linkTarget(e.target);
        if (!el || el.contains(e.relatedTarget)) return;
        var group = el.closest('[data-link-group]');
        if (group && !(linkTarget(e.relatedTarget) && group.contains(e.relatedTarget))) setLink(group, null);
    });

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
    /* Elapsed time in two forms. A month is a twelfth of a year (30.4 days), so 12 months = 1 year.
       Short, for the ring:   18:05 · 5h 07 · 3d 4h · 2mo 11d · 4y 2mo
       Long, for sentences:   45 min · 2 h 15 min · 3 days, 4 h · 2 months, 11 days · 4 years, 2 months
       The same rules are in _elapsed_short / _elapsed_label in blueprints/rider/routes.py. */
    var MIN_DAY = 24 * 60, MIN_YEAR = 365 * MIN_DAY, MIN_MONTH = MIN_YEAR / 12;
    /* Outside English, elapsed times use the browser's CLDR units and plurals
       (Arabic: يوم، يومين، 3 أيام), like _elapsed_local in rider/routes.py. */
    var LANG = doc.documentElement.lang || 'en', UNIT_FMT = {};
    function unit(n, u, style) {
        var key = u + style;
        UNIT_FMT[key] = UNIT_FMT[key] || new Intl.NumberFormat(LANG + '-u-nu-latn', { style: 'unit', unit: u, unitDisplay: style });
        return UNIT_FMT[key].format(n);
    }
    function localElapsed(mins, style) {
        function two(a, ua, b, ub) {
            if (!b) return unit(a, ua, style);
            return style === 'long' ? t('%(a)s, %(b)s', { a: unit(a, ua, style), b: unit(b, ub, style) }) : unit(a, ua, style) + ' ' + unit(b, ub, style);
        }
        if (mins < 60) return unit(mins, 'minute', style);
        if (mins < MIN_DAY) return two(Math.floor(mins / 60), 'hour', mins % 60, 'minute');
        if (mins < MIN_MONTH) return two(Math.floor(mins / MIN_DAY), 'day', Math.floor(mins % MIN_DAY / 60), 'hour');
        if (mins < MIN_YEAR) return two(Math.floor(mins / MIN_MONTH), 'month', Math.floor(mins % MIN_MONTH / MIN_DAY), 'day');
        return two(Math.floor(mins / MIN_YEAR), 'year', Math.floor(mins % MIN_YEAR / MIN_MONTH), 'month');
    }
    function shortElapsed(secs) {
        var mins = Math.floor(secs / 60);
        if (mins < 60) return mins + ':' + pad(secs % 60);
        if (LANG !== 'en') return localElapsed(mins, 'narrow');
        if (mins < MIN_DAY) return Math.floor(mins / 60) + 'h ' + pad(mins % 60);
        if (mins < MIN_MONTH) return Math.floor(mins / MIN_DAY) + 'd ' + Math.floor(mins % MIN_DAY / 60) + 'h';
        if (mins < MIN_YEAR) return Math.floor(mins / MIN_MONTH) + 'mo ' + Math.floor(mins % MIN_MONTH / MIN_DAY) + 'd';
        return Math.floor(mins / MIN_YEAR) + 'y ' + Math.floor(mins % MIN_YEAR / MIN_MONTH) + 'mo';
    }
    function plural(n, word) { return n + ' ' + word + (n === 1 ? '' : 's'); }
    function longElapsed(mins) {
        var a, b;
        if (LANG !== 'en') return localElapsed(mins, 'long');
        if (mins < 60) return mins + ' min';
        if (mins < MIN_DAY) { b = mins % 60; return Math.floor(mins / 60) + ' h' + (b ? ' ' + b + ' min' : ''); }
        if (mins < MIN_MONTH) { a = Math.floor(mins / MIN_DAY); b = Math.floor(mins % MIN_DAY / 60); return plural(a, 'day') + (b ? ', ' + b + ' h' : ''); }
        if (mins < MIN_YEAR) { a = Math.floor(mins / MIN_MONTH); b = Math.floor(mins % MIN_MONTH / MIN_DAY); return plural(a, 'month') + (b ? ', ' + plural(b, 'day') : ''); }
        a = Math.floor(mins / MIN_YEAR); b = Math.floor(mins % MIN_YEAR / MIN_MONTH);
        return plural(a, 'year') + (b ? ', ' + plural(b, 'month') : '');
    }
    /* Never let the number spill out of the ring: shrink it if it is wider than the inner circle. */
    function fitInRing(ring, main) {
        main.style.fontSize = '';
        var room = ring.clientWidth * 0.68;   /* the inner circle, minus a little breathing room */
        if (main.offsetWidth > room) {
            main.style.fontSize = (parseFloat(getComputedStyle(main).fontSize) * room / main.offsetWidth).toFixed(1) + 'px';
        }
    }

    var timers = $$('[data-timer]');
    function tickTimers() {
        var now = Date.now();
        timers.forEach(function (el) {
            var since = parseLocal(el.getAttribute('data-since'));
            if (!since) return;
            var secs = Math.max(0, Math.floor((now - since.getTime()) / 1000));
            var expected = parseFloat(el.getAttribute('data-expected')) || 0;
            /* Past a day the exact time no longer helps: the ring says "1 day+" and the
               note "over a day late" (the timer macro in rider/_macros.html does the same) */
            var overADay = secs >= MIN_DAY * 60;
            var main = $('.t-main', el);
            if (overADay) {
                var sub = $('.t-sub', el);
                if (sub && !sub.__capped) { sub.__capped = true; sub.textContent = expected ? t('over a day late') : t('waiting over a day'); }
            }
            if (main) {
                var text = overADay ? t('1 day+') : shortElapsed(secs);
                /* Digits are all the same width, so only re-fit when the shape changes (5:09 -> 1h 00). */
                var shape = text.replace(/\d/g, '0');
                main.textContent = text;
                if (main.__shape !== shape) { main.__shape = shape; fitInRing(el, main); }
            }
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
                note.textContent = overADay ? t('Over a day late: the business promised %(n)s min.', { n: expected })
                                 : left > 0 ? longElapsed(left) + ' left of the ' + expected + ' min the business promised'
                                            : longElapsed(Math.abs(left)) + ' past the ' + expected + ' min the business promised';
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

        var startX = 0, x = 0, max = 0, dir = 1, dragging = false, moved = false;
        function setX(v) {
            x = Math.max(0, Math.min(max, v));
            knob.style.transform = 'translateX(' + (dir * x) + 'px)';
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
            dir = getComputedStyle(slide).direction === 'rtl' ? -1 : 1;   // Arabic slides right to left
            startX = e.clientX - dir * x;
            slide.classList.add('is-dragging');
            knob.setPointerCapture(e.pointerId);
        });
        knob.addEventListener('pointermove', function (e) {
            if (!dragging) return;
            var nx = dir * (e.clientX - startX);
            if (Math.abs(nx - x) > 3) moved = true;
            setX(nx);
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
        if (st) st.textContent = open ? t('Open') : t('Closed');
    });
    $$('[data-dial]').forEach(function (dial) {
        var hand = $('.d-hand', dial);
        function update() {
            var mins = nowMinutes();
            if (hand) hand.style.transform = 'rotate(' + (mins / 1440 * 360) + 'deg)';
            var open = openState(dial);
            var label = $('[data-dial-state]', dial);
            if (label && open !== null) {
                label.textContent = open ? t('Open now') : t('Closed now');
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
            num.setCustomValidity(ok ? '' : t('Enter a discount between %(min)s and %(max)s (50%% of the price).', { min: money(0), max: money(max) }));
            if (range) range.style.setProperty('--pct', (ok ? d / max * 100 : 100) + '%');
            if (out) {
                if (!ok) out.textContent = t('At most %(max)s (50%% of the price)', { max: money(max) });
                else if (d === 0) out.textContent = t('No discount: sells for %(price)s', { price: money(price) });
                else out.textContent = t('Sells for %(price)s · %(pct)s%% off', { price: money(price - d), pct: Math.round(d / price * 100) });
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
            if (how === 'min') return t('~%(n)s min', { n: val });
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
                hours.textContent = (o && c) ? (o === c ? t('Open 24 hours') : t('%(from)s to %(to)s', { from: hm(o), to: hm(c) })) : t('Set your hours');
                var open = isOpen(parseTime(o), parseTime(c), nowMinutes());
                var badge = $('[data-open-badge]', preview);
                if (badge && open !== null) {
                    badge.textContent = open ? t('Open now') : t('Closed now');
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
