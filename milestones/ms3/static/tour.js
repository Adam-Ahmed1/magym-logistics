/* ==========================================================================
   Mishwar — the first-visit tour (tour.py, templates/_tour.html)

   On someone's first visit to their home page (per browser), or when the page
   is opened with ?tour=1 (the palette's "Take the tour"), a spotlight moves
   from one part of the page to the next with a short card about each. Skip it
   with the button or Esc; arrow keys and Enter move through it. When it ends,
   localStorage remembers so it does not start again.
   ========================================================================== */
(function () {
    'use strict';

    var block = document.getElementById('tour-data');
    if (!block) return;
    var D = JSON.parse(block.textContent);
    var T = D.text;
    var KEY = 'mishwar-tour:' + D.key;
    var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    var params = new URLSearchParams(location.search);
    var forced = params.get('tour') === '1';
    if (forced) {
        params.delete('tour');
        var q = params.toString();
        history.replaceState(null, '', location.pathname + (q ? '?' + q : '') + location.hash);
    }
    var seen = true;
    try { seen = localStorage.getItem(KEY) === 'done'; } catch (e) { /* no storage: don't nag */ }
    if (!forced && !(D.autostart && !seen)) return;

    function el(tag, cls, text) {
        var e = document.createElement(tag);
        if (cls) e.className = cls;
        if (text != null) e.textContent = text;
        return e;
    }
    function fmt(s, vars) {
        return String(s).replace(/%\((\w+)\)s/g, function (m, k) { return vars[k] != null ? vars[k] : m; });
    }
    function visible(node) {
        if (!node || !node.getClientRects().length) return false;
        var cs = getComputedStyle(node);
        return cs.visibility !== 'hidden' && cs.display !== 'none';
    }
    function targetOf(step) {
        for (var i = 0; i < step.target.length; i++) {
            var n = document.querySelector(step.target[i]);
            if (visible(n)) return n;
        }
        return null;
    }

    // Steps whose part of the page isn't there (say, on a small screen) are left out
    var steps = D.steps.filter(function (s) { return !s.target.length || targetOf(s); });
    if (steps.length < 2) return;

    var blocker, spot, card, titleEl, textEl, countEl, dots, backBtn, nextBtn;
    var at = 0, target = null, raf = 0, lastFocus = null;

    function build() {
        blocker = el('div', 'tour-blocker');
        spot = el('div', 'tour-spot');
        card = el('div', 'tour-card');
        card.setAttribute('role', 'dialog');
        card.setAttribute('aria-modal', 'true');
        card.setAttribute('aria-label', T.label);

        var top = el('div', 'tour-top');
        countEl = el('span', 'tour-count');
        var skip = el('button', 'tour-skip', T.skip);
        skip.type = 'button';
        skip.addEventListener('click', finish);
        top.appendChild(countEl);
        top.appendChild(skip);

        titleEl = el('h2', 'tour-title');
        titleEl.id = 'tour-title';
        textEl = el('p', 'tour-text');
        textEl.id = 'tour-text';
        card.setAttribute('aria-labelledby', 'tour-title');
        card.setAttribute('aria-describedby', 'tour-text');

        var foot = el('div', 'tour-foot');
        dots = el('div', 'tour-dots');
        dots.setAttribute('aria-hidden', 'true');
        steps.forEach(function () { dots.appendChild(el('i')); });
        backBtn = el('button', 'btn btn-sm btn-ghost', T.back);
        backBtn.type = 'button';
        backBtn.addEventListener('click', function () { go(at - 1); });
        nextBtn = el('button', 'btn btn-sm btn-primary', T.next);
        nextBtn.type = 'button';
        nextBtn.addEventListener('click', function () { at === steps.length - 1 ? finish() : go(at + 1); });
        foot.appendChild(dots);
        foot.appendChild(backBtn);
        foot.appendChild(nextBtn);

        card.appendChild(top);
        card.appendChild(titleEl);
        card.appendChild(textEl);
        card.appendChild(foot);

        document.body.appendChild(blocker);
        document.body.appendChild(spot);
        document.body.appendChild(card);
        document.documentElement.classList.add('touring');
        requestAnimationFrame(function () { blocker.classList.add('is-on'); });
    }

    function place() {
        raf = 0;
        if (!card) return;
        var vw = window.innerWidth, vh = window.innerHeight, pad = 8, gap = 14, margin = 12;
        var cw = card.offsetWidth, ch = card.offsetHeight;
        if (target && visible(target)) {
            var r = target.getBoundingClientRect();
            var x = r.left - pad, y = r.top - pad, w = r.width + pad * 2, h = r.height + pad * 2;
            spot.style.transform = 'translate(' + x + 'px,' + y + 'px)';
            spot.style.width = w + 'px';
            spot.style.height = h + 'px';
            spot.classList.remove('is-center');
            // the card goes below the part, or above it when there's no room below
            var top = y + h + gap;
            if (top + ch > vh - margin) top = y - gap - ch;
            if (top < margin) top = Math.min(vh - ch - margin, Math.max(margin, y + h + gap));
            var left = Math.min(vw - cw - margin, Math.max(margin, r.left + r.width / 2 - cw / 2));
            card.style.transform = 'translate(' + left + 'px,' + top + 'px)';
        } else {
            spot.style.transform = 'translate(' + vw / 2 + 'px,' + vh / 2 + 'px)';
            spot.style.width = '0px';
            spot.style.height = '0px';
            spot.classList.add('is-center');
            card.style.transform = 'translate(' + (vw - cw) / 2 + 'px,' + Math.max(margin, (vh - ch) / 2) + 'px)';
        }
    }
    function schedule() { if (!raf) raf = requestAnimationFrame(place); }

    function go(n) {
        if (n < 0 || n >= steps.length) return;
        at = n;
        var s = steps[n];
        target = s.target.length ? targetOf(s) : null;
        countEl.textContent = fmt(T.of, { n: n + 1, total: steps.length });
        titleEl.textContent = s.title;
        textEl.textContent = s.text;
        Array.prototype.forEach.call(dots.children, function (d, i) { d.classList.toggle('is-on', i === n); d.classList.toggle('is-past', i < n); });
        backBtn.hidden = n === 0;
        nextBtn.textContent = n === steps.length - 1 ? T.done : T.next;
        card.classList.remove('is-fresh');
        void card.offsetWidth;
        card.classList.add('is-fresh');
        if (target) {
            var r = target.getBoundingClientRect();
            if (r.top < 80 || r.bottom > window.innerHeight - 40) target.scrollIntoView({ block: 'center', behavior: reduceMotion ? 'auto' : 'smooth' });
        }
        place();
        // smooth scrolling moves the part: follow it for a moment
        setTimeout(place, 350);
        setTimeout(place, 700);
        nextBtn.focus();
    }

    function onKey(e) {
        if (e.key === 'Escape') { e.preventDefault(); finish(); }
        else if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
            var forward = (e.key === 'ArrowRight') !== (document.documentElement.dir === 'rtl');
            e.preventDefault();
            go(at + (forward ? 1 : -1));
        }
        else if (e.key === 'Tab') {
            // keep the focus inside the card
            var f = Array.prototype.filter.call(card.querySelectorAll('button'), function (b) { return !b.hidden; });
            var i = f.indexOf(document.activeElement);
            e.preventDefault();
            f[(i + (e.shiftKey ? -1 : 1) + f.length) % f.length].focus();
        }
    }

    function finish() {
        try { localStorage.setItem(KEY, 'done'); } catch (e) { /* fine */ }
        document.removeEventListener('keydown', onKey, true);
        window.removeEventListener('resize', schedule);
        window.removeEventListener('scroll', schedule, true);
        blocker.classList.remove('is-on');
        card.classList.add('is-leaving');
        spot.classList.add('is-leaving');
        setTimeout(function () {
            [blocker, spot, card].forEach(function (n) { n.remove(); });
            card = null;
            document.documentElement.classList.remove('touring');
            if (lastFocus && lastFocus.focus) lastFocus.focus();
        }, reduceMotion ? 0 : 260);
    }

    function start() {
        // not over an open dialog or the help chat
        if (document.querySelector('dialog[open]') || document.querySelector('.assist.is-open')) return;
        lastFocus = document.activeElement;
        build();
        document.addEventListener('keydown', onKey, true);
        window.addEventListener('resize', schedule);
        window.addEventListener('scroll', schedule, true);
        go(0);
    }

    // after the page's own entrance animations
    setTimeout(start, reduceMotion ? 0 : 900);
})();
