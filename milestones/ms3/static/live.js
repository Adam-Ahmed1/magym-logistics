/* ==========================================================================
   Mishwar — live order updates for customers (templates/_live.html)

   Every 20 seconds, while the tab is in view, it asks /customer/orders/live
   (blueprints/customer/live_routes.py) what state the customer's orders are in
   and compares it with the last state it saw, kept in this tab's sessionStorage
   so it carries across pages. When a part has moved on (a rider will pick it up,
   picked it up, delivered it) a pop-up says so, with a link to the order.

   Cancellations get no pop-up: only the customer can cancel, and the page they
   cancelled on already told them. Nothing is stored on the server.
   ========================================================================== */
(function () {
    'use strict';

    var el = document.querySelector('[data-live]');
    if (!el || !window.fetch || !window.MAGYM || !window.MAGYM.toast) return;

    var URL = el.getAttribute('data-url');
    var ORDERS_PATH = el.getAttribute('data-orders-path');
    var KEY = 'mishwar-live:' + el.getAttribute('data-user');
    var EVERY = 20000;
    var stopped = false;
    var busy = false;

    function load() {
        try { return JSON.parse(sessionStorage.getItem(KEY) || 'null'); } catch (e) { return null; }
    }
    function save(state) {
        try { sessionStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* no memory: it still works on this page */ }
    }
    function snapshot(data) {
        var s = {};
        data.orders.forEach(function (o) {
            var parts = {};
            o.parts.forEach(function (p) { parts[p.suborder_id] = p.status; });
            s[o.order_id] = { status: o.status, parts: parts };
        });
        return s;
    }

    function announce(o, text, kind) {
        // On the order's own page (or My orders) the link reloads it, to show the change
        var onIt = location.pathname === o.url || location.pathname === ORDERS_PATH;
        var link = onIt
            ? { url: location.href, label: el.getAttribute('data-refresh') }
            : { url: o.url, label: el.getAttribute(o.status === 'Delivered' ? 'data-rate' : 'data-track') };
        window.MAGYM.toast(kind, text, { title: o.title, link: link, life: 12000 });
    }

    function compare(before, data) {
        if (!before) return;
        data.orders.forEach(function (o) {
            var was = before[o.order_id];
            if (!was) return;    // a new order: the customer has just placed it
            var moved = o.parts.filter(function (p) {
                var old = was.parts[p.suborder_id];
                return old && old !== p.status && p.status !== 'Cancelled' && p.message;
            });
            // The whole order has just arrived: one pop-up for it, not one per part plus one
            // for the order (for a several-shop order it also says everything is in)
            if (o.status === 'Delivered' && was.status !== 'Delivered') {
                var text = moved.map(function (p) { return p.message; });
                if (o.parts.length > 1 && o.message) text.push(o.message);
                if (text.length) announce(o, text.join(' '), 'success');
                return;
            }
            moved.slice(0, 2).forEach(function (p) {
                announce(o, p.message, p.status === 'Delivered' ? 'success' : 'info');
            });
        });
    }

    function poll() {
        if (stopped || busy || document.visibilityState === 'hidden') return;
        busy = true;
        fetch(URL, { headers: { 'Accept': 'application/json' }, credentials: 'same-origin' })
            .then(function (r) {
                // signed out, or no longer a customer: stop asking
                if (r.redirected || r.status === 401 || r.status === 403) { stopped = true; return null; }
                return r.ok ? r.json() : null;
            })
            .then(function (data) {
                if (!data || !data.orders) return;
                compare(load(), data);
                save(snapshot(data));
            })
            .catch(function () { /* offline for a moment: try again next time */ })
            .then(function () { busy = false; });
    }

    poll();
    setInterval(poll, EVERY);
    document.addEventListener('visibilitychange', function () {
        if (document.visibilityState === 'visible') poll();
    });
})();
