/* ==========================================================================
   MAGYM Logistics — the customer's help assistant (templates/_assistant.html)

   It is not an AI. It holds a few short conversations driven by buttons, and
   understands a handful of keywords (English and Egyptian Arabic) when the
   customer types. The answers come from the customer's own data through
   /customer/assistant/... (blueprints/customer/assistant_routes.py), which call
   the same Milestone 2 objects as the pages.

   THE COMPLAINT FORM IS A DEMO. It asks its questions and says the complaint
   was sent to the team, but nothing leaves the browser: no request is made and
   nothing is saved anywhere. The database has no place for complaints, and
   nothing new was added to it for this.

   Everything is written with textContent, never as HTML, so nothing the
   customer types (or that comes from the database) can inject markup.
   ========================================================================== */
(function () {
    'use strict';

    var root = document.querySelector('[data-assistant]');
    var textBlock = document.getElementById('assistant-text');
    if (!root || !textBlock || !window.fetch) return;

    var T = JSON.parse(textBlock.textContent);
    var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var finePointer = window.matchMedia && window.matchMedia('(pointer: fine)').matches;
    var URLS = {
        orders: root.getAttribute('data-orders-url'),
        cancel: root.getAttribute('data-cancel-url'),
        toReview: root.getAttribute('data-to-review-url'),
        review: root.getAttribute('data-review-url'),
        vouchers: root.getAttribute('data-vouchers-url'),
        shops: root.getAttribute('data-shops-url')
    };
    // The conversation survives page loads in this tab, per customer. It is one chat in both
    // languages: switching language carries on the same chat, and each message keeps the
    // language it was written in (see draw).
    var LANG = root.getAttribute('data-lang');
    var KEY = 'magym-assist:' + root.getAttribute('data-user');
    var MAX_SAVED = 80;

    var fab = root.querySelector('[data-assist-open]');
    var panel = root.querySelector('.assist-panel');
    var log = root.querySelector('[data-assist-log]');
    var repliesBox = root.querySelector('[data-assist-replies]');
    var form = root.querySelector('[data-assist-form]');
    var input = root.querySelector('[data-assist-input]');
    var closeBtn = root.querySelector('[data-assist-close]');
    var restartBtn = root.querySelector('[data-assist-restart]');

    var messages = [];      // what is in the log, so it can be drawn again on the next page
    var waiting = null;     // what typed text means right now: {max, placeholder, then(text)}
    var busy = false;
    var lastRecent = null;  // the latest orders, for the complaint form

    /* ------------------------------------------------------------------
       Small helpers
       ------------------------------------------------------------------ */
    function fmt(s, vars) {
        return String(s || '').replace(/%\((\w+)\)s/g, function (m, k) { return vars && vars[k] != null ? vars[k] : m; });
    }
    function el(tag, cls, text) {
        var e = document.createElement(tag);
        if (cls) e.className = cls;
        if (text != null) e.textContent = text;
        return e;
    }
    function iconEl(name) {
        var tpl = root.querySelector('template[data-assist-icon="' + name + '"]');
        return tpl ? tpl.content.firstElementChild.cloneNode(true) : el('span');
    }
    function wait(ms) { return new Promise(function (done) { setTimeout(done, reduceMotion ? 0 : ms); }); }

    function save() {
        try {
            sessionStorage.setItem(KEY, JSON.stringify({
                open: root.classList.contains('is-open'),
                messages: messages.slice(-MAX_SAVED)
            }));
        } catch (e) { /* private mode or full: the chat just won't come back */ }
    }
    function load() {
        try { return JSON.parse(sessionStorage.getItem(KEY) || 'null'); } catch (e) { return null; }
    }

    function setBusy(on) {
        busy = on;
        root.classList.toggle('is-busy', on);
    }

    function scrollDown() {
        log.scrollTo({ top: log.scrollHeight, behavior: 'auto' });
    }

    /* ------------------------------------------------------------------
       Drawing messages
       ------------------------------------------------------------------ */
    function draw(m, fresh) {
        var node;
        if (m.kind === 'bot' || m.kind === 'me') {
            node = el('div', 'assist-msg ' + (m.kind === 'me' ? 'from-me' : 'from-bot'), m.text);
            if (m.tone === 'good') node.classList.add('is-good');
            if (m.tone === 'bad') node.classList.add('is-bad');
            if (m.kind === 'me') node.setAttribute('aria-label', T.you_said + ': ' + m.text);
        } else if (m.kind === 'cards') {
            node = el('div', 'assist-cards');
            m.cards.forEach(function (c) { node.appendChild(drawCard(c, m.of, fresh)); });
        } else if (m.kind === 'summary') {
            node = el('div', 'assist-msg from-bot');
            node.appendChild(el('p', '', m.text));
            var dl = el('dl', 'assist-summary');
            m.rows.forEach(function (r) { dl.appendChild(el('dt', '', r[0])); dl.appendChild(el('dd', '', r[1])); });
            node.appendChild(dl);
        }
        if (!node) return;
        // A message from before a language switch stays in its own language. Its words then
        // run in that language's direction (assist-msg uses unicode-bidi: plaintext), and a
        // card is laid out in it too; a bubble keeps the page's side and corner.
        if (m.lang && m.lang !== LANG) {
            node.lang = m.lang;
            if (m.kind === 'cards') node.dir = m.lang.indexOf('ar') === 0 ? 'rtl' : 'ltr';
        }
        if (fresh) node.classList.add('assist-new');
        log.appendChild(node);
        if (fresh) {
            // Progress bars grow in once they're on the page
            requestAnimationFrame(function () {
                Array.prototype.forEach.call(node.querySelectorAll('[data-width]'), function (b) { b.style.width = b.getAttribute('data-width'); });
            });
        } else {
            Array.prototype.forEach.call(node.querySelectorAll('[data-width]'), function (b) { b.style.width = b.getAttribute('data-width'); });
        }
    }

    function add(m) {
        m.lang = LANG;
        messages.push(m);
        draw(m, true);
        scrollDown();
        save();
    }

    function drawCard(c, of, live) {
        var card = el('article', 'assist-card');
        if (c.chip && c.chip.tone === 'error') card.classList.add('is-late');

        var top = el('div', 'assist-card-top');
        var head = el('div', 'min-w-0');
        head.appendChild(el('p', 'assist-card-title', c.title));
        if (c.sub) head.appendChild(el('p', 'assist-card-sub', c.sub));
        top.appendChild(head);
        var chip = c.chip || (of === 'voucher' && c.soon ? { text: T.ends_soon, tone: 'warning' } : null);
        if (chip) top.appendChild(el('span', 'chip flex-none ' + (chip.tone && chip.tone !== 'muted' ? 'chip-' + chip.tone : ''), chip.text));
        card.appendChild(top);

        if (c.eta || (c.lines && c.lines.length)) {
            var ul = el('ul', 'assist-card-lines');
            if (c.eta) ul.appendChild(el('li', 'is-eta', c.eta));
            (c.lines || []).forEach(function (line) { ul.appendChild(el('li', '', line)); });
            card.appendChild(ul);
        }
        if (c.progress != null) {
            var bar = el('div', 'assist-bar');
            var fill = el('span');
            fill.setAttribute('data-width', Math.round(Math.max(.06, Math.min(1, c.progress)) * 100) + '%');
            bar.appendChild(fill);
            card.appendChild(bar);
        }

        var actions = el('div', 'assist-card-actions');
        if (c.code) {
            var code = el('span', 'assist-code', c.code);
            code.setAttribute('dir', 'ltr');
            actions.appendChild(code);
        }
        if (c.link) {
            var a = el('a', 'assist-link', c.link.label);
            a.href = c.link.url;
            a.appendChild(iconEl('chevron-right'));
            actions.appendChild(a);
        }
        // Buttons that act are only on fresh cards; an old card from an earlier page may be out of date
        if (live && of === 'order' && c.can_cancel) {
            var b = el('button', 'assist-link is-danger');
            b.type = 'button';
            b.appendChild(iconEl('ban'));
            b.appendChild(document.createTextNode(T.cancel_this));
            b.addEventListener('click', function () {
                if (busy) return;
                say(T.cancel_this, 'me');
                confirmCancel(c);
            });
            actions.appendChild(b);
        }
        if (actions.childNodes.length) card.appendChild(actions);
        return card;
    }

    /* The helper "types" for a moment before it answers, so answers don't flash in */
    var typingNode = null;
    function typing(on) {
        if (on && !typingNode) {
            typingNode = el('div', 'assist-typing');
            typingNode.setAttribute('role', 'status');
            typingNode.setAttribute('aria-label', T.typing);
            typingNode.appendChild(el('i')); typingNode.appendChild(el('i')); typingNode.appendChild(el('i'));
            log.appendChild(typingNode);
            scrollDown();
        } else if (!on && typingNode) {
            typingNode.remove();
            typingNode = null;
        }
    }

    function say(text, who, tone) {
        add({ kind: who === 'me' ? 'me' : 'bot', text: text, tone: tone || null });
    }

    async function botSays(text, tone, delay) {
        setBusy(true);
        typing(true);
        await wait(delay == null ? 450 : delay);
        typing(false);
        setBusy(false);
        say(text, 'bot', tone);
    }

    /* ------------------------------------------------------------------
       Quick replies and typed answers
       ------------------------------------------------------------------ */
    // items: [{label, sub, cls, icon, stars, href, echo, run}]
    function offer(items) {
        repliesBox.textContent = '';
        items.forEach(function (it) {
            var b;
            if (it.href) {
                b = el('a', 'assist-reply ' + (it.cls || ''));
                b.href = it.href;
            } else {
                b = el('button', 'assist-reply ' + (it.cls || ''));
                b.type = 'button';
            }
            if (it.icon) b.appendChild(iconEl(it.icon));
            if (it.stars) {
                b.classList.add('is-star');
                b.setAttribute('aria-label', it.label);
                b.appendChild(el('span', '', String(it.stars)));
                b.appendChild(iconEl('star'));
            } else {
                b.appendChild(el('span', '', it.label));
                if (it.sub) b.appendChild(el('span', 'assist-reply-sub', it.sub));
            }
            if (!it.href) {
                b.addEventListener('click', function () {
                    if (busy) return;
                    repliesBox.textContent = '';
                    waiting = null;
                    setPlaceholder();
                    if (it.echo !== false) say(it.label, 'me');
                    it.run();
                });
            }
            repliesBox.appendChild(b);
        });
        // The buttons take room from the log, so keep its newest message in view
        scrollDown();
    }

    function setPlaceholder(text) {
        input.placeholder = text || T.placeholder;
    }

    // Typed text answers the current question: {max, placeholder, then(text)}
    function ask(w) {
        waiting = w;
        setPlaceholder(w.placeholder);
        if (finePointer && root.classList.contains('is-open')) input.focus();
    }

    function back() {
        return { label: T.back, cls: 'is-quiet', run: function () { menu(); } };
    }

    /* ------------------------------------------------------------------
       Talking to the server
       ------------------------------------------------------------------ */
    async function call(url, body) {
        var opts = { credentials: 'same-origin', headers: { 'Accept': 'application/json' } };
        if (body) {
            opts.method = 'POST';
            opts.headers['Content-Type'] = 'application/json';
            opts.body = JSON.stringify(body);
        }
        var r = await fetch(url, opts);
        var type = r.headers.get('Content-Type') || '';
        // Signed out: the login page answers instead of the JSON
        if (r.redirected || type.indexOf('application/json') === -1) throw { text: T.signed_out };
        var data = await r.json();
        if (!r.ok) throw { text: data.error || T.error };
        return data;
    }

    // Shows the typing dots while it waits; on a failure says so and offers the menu
    async function fetchOr(url, body) {
        setBusy(true);
        typing(true);
        try {
            var both = await Promise.all([call(url, body), wait(350)]);
            return both[0];
        } catch (e) {
            typing(false);
            setBusy(false);
            say((e && e.text) || T.error, 'bot', 'bad');
            offer(menuItems());
            return null;
        } finally {
            typing(false);
            setBusy(false);
        }
    }

    /* ------------------------------------------------------------------
       The menu
       ------------------------------------------------------------------ */
    function menuItems() {
        return [
            { label: T.menu_orders, icon: 'bike', run: showOrders },
            { label: T.menu_cancel, icon: 'ban', run: cancelFlow },
            { label: T.menu_review, icon: 'star', run: reviewFlow },
            { label: T.menu_vouchers, icon: 'ticket', run: showVouchers },
            { label: T.menu_shops, icon: 'store', run: function () { showShops(''); } },
            { label: T.menu_problem, icon: 'flag', run: complaintFlow }
        ];
    }

    async function menu(text) {
        waiting = null;
        setPlaceholder();
        await botSays(text || T.anything_else);
        offer(menuItems());
    }

    function greet() {
        var name = root.getAttribute('data-name') || '';
        say(fmt(T.greet, { name: name }).replace(/\s+!/, '!'), 'bot');
        offer(menuItems());
    }

    /* ------------------------------------------------------------------
       Where is my order?
       ------------------------------------------------------------------ */
    async function showOrders() {
        var data = await fetchOr(URLS.orders);
        if (!data) return;
        lastRecent = data.recent;
        say(data.summary);
        if (data.on_the_way.length) add({ kind: 'cards', of: 'order', cards: data.on_the_way });
        var next = [];
        var late = data.on_the_way.filter(function (o) { return o.delayed; });
        if (late.length) {
            await botSays(late.length === 1 ? fmt(T.delay_sorry_one, { order_id: late[0].order_id }) : T.delay_sorry_many, null, 300);
            next.push({ label: T.report_delay, icon: 'flag', run: function () { pickLate(late); } });
        }
        if (data.on_the_way.some(function (o) { return o.can_cancel; })) next.push({ label: T.menu_cancel, icon: 'ban', run: cancelFlow });
        next.push({ label: T.something_wrong, icon: 'flag', run: complaintFlow });
        if (data.total) next.push({ label: T.see_all_orders, icon: 'package', href: data.orders_url });
        next.push(back());
        offer(next);
    }

    /* ------------------------------------------------------------------
       Cancel an order (Cancel_Order, through cancel_my_order)
       ------------------------------------------------------------------ */
    async function cancelFlow() {
        var data = await fetchOr(URLS.orders);
        if (!data) return;
        lastRecent = data.recent;
        var open = data.on_the_way.filter(function (o) { return o.can_cancel; });
        if (!open.length) {
            say(T.cancel_none);
            offer([{ label: T.menu_orders, icon: 'bike', run: showOrders }, back()]);
            return;
        }
        say(T.cancel_pick);
        offer(open.map(function (o) {
            return { label: o.title, sub: o.sub, run: function () { confirmCancel(o); } };
        }).concat([back()]));
    }

    async function confirmCancel(o) {
        await botSays(fmt(T.cancel_confirm, { order_id: o.order_id, note: o.cancel_note }));
        offer([
            { label: T.cancel_yes, cls: 'is-danger', run: function () { doCancel(o); } },
            { label: T.cancel_keep, cls: 'is-quiet', run: function () { menu(T.cancel_kept + ' ' + T.anything_else); } }
        ]);
    }

    async function doCancel(o) {
        var res = await fetchOr(URLS.cancel, { order_id: o.order_id });
        if (!res) return;
        say(res.message, 'bot', res.ok ? 'good' : 'bad');
        menu();
    }

    /* ------------------------------------------------------------------
       Rate an order (Submit_Feedback, through review_my_part)
       ------------------------------------------------------------------ */
    async function reviewFlow() {
        var data = await fetchOr(URLS.toReview);
        if (!data) return;
        if (!data.parts.length) {
            say(T.review_none);
            offer(menuItems());
            return;
        }
        say(T.review_pick);
        offer(data.parts.map(function (p) {
            return { label: p.title, sub: p.sub, run: function () { askStars(p); } };
        }).concat([back()]));
    }

    async function askStars(part) {
        await botSays(fmt(T.review_stars, { name: part.title }));
        offer([5, 4, 3, 2, 1].map(function (n) {
            return { label: fmt(T.star_n, { n: n }), stars: n, run: function () { askHeadline(part, n); } };
        }).concat([back()]));
    }

    async function askHeadline(part, rating) {
        await botSays(T.review_headline);
        var pick = function (text) { askDetails(part, rating, text); };
        offer((T.headlines[String(rating)] || []).map(function (h) {
            return { label: h, run: function () { pick(h); } };
        }));
        ask({ max: 100, placeholder: T.placeholder_headline, then: pick });
    }

    async function askDetails(part, rating, headline) {
        await botSays(T.review_details);
        var send = function (text) { sendReview(part, rating, headline, text); };
        offer([{ label: T.skip, cls: 'is-quiet', run: function () { send(''); } }]);
        ask({ max: 500, placeholder: T.placeholder_details, then: send });
    }

    async function sendReview(part, rating, headline, description) {
        var res = await fetchOr(URLS.review, {
            order_id: part.order_id, suborder_id: part.suborder_id,
            rating: rating, headline: headline, description: description
        });
        if (!res) return;
        say(res.message, 'bot', res.ok ? 'good' : 'bad');
        menu();
    }

    /* ------------------------------------------------------------------
       My vouchers
       ------------------------------------------------------------------ */
    async function showVouchers() {
        var data = await fetchOr(URLS.vouchers);
        if (!data) return;
        say(data.summary);
        if (data.vouchers.length) {
            add({ kind: 'cards', of: 'voucher', cards: data.vouchers });
            offer([{ label: T.go_cart, icon: 'shopping-cart', href: data.cart_url }, back()]);
        } else {
            offer(menuItems());
        }
    }

    /* ------------------------------------------------------------------
       Is a shop open?
       ------------------------------------------------------------------ */
    async function showShops(keyword) {
        var url = URLS.shops + (keyword ? '?q=' + encodeURIComponent(keyword) : '');
        var data = await fetchOr(url);
        if (!data) return;
        say(data.summary);
        if (data.need_address) {
            offer([{ label: T.add_address, icon: 'map-pin', href: data.addresses_url }, back()]);
            return;
        }
        if (data.shops.length) add({ kind: 'cards', of: 'shop', cards: data.shops });
        if (!keyword) await botSays(T.shops_more, null, 300);
        offer([back()]);
        ask({
            max: 100, placeholder: T.placeholder_shop,
            then: function (text) {
                // A clear question about something else still gets its own answer
                var intent = intentOf(text);
                if (intent && intent !== 'shops') return answerTyped(text);
                showShops(intent === 'shops' ? shopWords(text) : text);
            }
        });
    }

    /* ------------------------------------------------------------------
       Report a problem: THE DEMO COMPLAINT FORM.
       Asks what it is about, what went wrong, which order and the details,
       then says it was sent. Nothing is sent and nothing is saved.
       ------------------------------------------------------------------ */
    function complaintFlow() {
        var c = { topic: null, problem: null, order: null, text: '' };
        botSays(T.c_intro).then(function () {
            offer(T.topics.map(function (topic) {
                return { label: topic.label, run: function () { c.topic = topic; askProblem(c); } };
            }).concat([back()]));
        });
    }

    async function askProblem(c) {
        if (!c.topic.ask) { askOrder(c); return; }
        await botSays(c.topic.ask);
        offer(c.topic.options.concat([T.other_problem]).map(function (p) {
            return { label: p, run: function () { c.problem = p; askOrder(c); } };
        }));
    }

    async function askOrder(c) {
        if (['order', 'rider', 'shop'].indexOf(c.topic.key) === -1) { askText(c); return; }
        var recent = lastRecent;
        if (!recent) {
            var data = await fetchOr(URLS.orders);
            if (!data) return;
            recent = lastRecent = data.recent;
        }
        if (!recent.length) { askText(c); return; }
        await botSays(T.c_which_order, null, 250);
        offer(recent.map(function (o) {
            return { label: o.title, sub: o.sub, run: function () { c.order = o.title; askText(c); } };
        }).concat([{ label: T.c_no_order, cls: 'is-quiet', run: function () { askText(c); } }]));
    }

    async function askText(c, prompt) {
        await botSays(prompt || T.c_details);
        var next = function (text) { c.text = text; showSummary(c); };
        offer([{ label: T.skip, cls: 'is-quiet', run: function () { next(''); } }]);
        ask({ max: 500, placeholder: T.placeholder_details, then: next });
    }

    async function showSummary(c) {
        setBusy(true); typing(true); await wait(450); typing(false); setBusy(false);
        var rows = [[T.c_about, c.topic.label]];
        if (c.problem) rows.push([T.c_problem, c.problem]);
        if (c.order) rows.push([T.c_order, c.order]);
        rows.push([T.c_text, c.text || T.c_no_text]);
        add({ kind: 'summary', text: T.c_summary, rows: rows });
        offer([
            { label: T.c_send, icon: 'circle-check', run: function () { sendComplaint(); } },
            { label: T.c_again, cls: 'is-quiet', run: complaintFlow },
            { label: T.c_drop, cls: 'is-quiet', run: function () { menu(T.c_dropped + ' ' + T.anything_else); } }
        ]);
    }

    /* Reporting a very late order: the same demo form, with the topic, the problem
       and the order filled in, so it only asks for the details */
    function topicOf(key) {
        return T.topics.filter(function (t) { return t.key === key; })[0];
    }
    async function reportDelay(orderId, saidSorry) {
        var c = { topic: topicOf('order'), problem: T.late_problem, order: fmt(T.order_n, { order_id: orderId }), text: '' };
        if (!saidSorry) await botSays(fmt(T.delay_sorry_one, { order_id: orderId }));
        askText(c, T.delay_details);
    }
    async function pickLate(late) {
        if (late.length === 1) { reportDelay(late[0].order_id, true); return; }
        await botSays(T.delay_which, null, 250);
        offer(late.map(function (o) {
            return { label: o.title, sub: o.sub, run: function () { reportDelay(o.order_id, true); } };
        }).concat([back()]));
    }

    async function sendComplaint() {
        // Demo only: no request, nothing stored. The reference is made up here.
        var ref = 'MG-' + String(Math.floor(10000 + Math.random() * 90000));
        await botSays(fmt(T.c_sent, { ref: ref }), 'good', 900);
        menu();
    }

    /* ------------------------------------------------------------------
       Typed questions: a few keywords in English and Egyptian Arabic
       ------------------------------------------------------------------ */
    function norm(s) {
        return String(s).toLowerCase()
            .replace(/[ً-ْـ]/g, '')       // tashkeel and tatweel
            .replace(/[أإآ]/g, 'ا')  // أ إ آ -> ا
            .replace(/ة/g, 'ه')                // ة -> ه
            .replace(/ى/g, 'ي');               // ى -> ي
    }
    // In order: "cancel my order" is about cancelling, "is the pharmacy open" about shops
    var INTENTS = [
        ['cancel', ['cancel', 'الغ', 'كانسل', 'كنسل']],
        ['review', ['rate', 'rating', 'review', 'feedback', 'star', 'قيم', 'تقييم', 'رايي']],
        ['vouchers', ['voucher', 'promo', 'coupon', 'discount', 'code', 'كوبون', 'خصم', 'كود', 'قسيمه', 'فاوتشر', 'بروموكود']],
        ['problem', ['complain', 'problem', 'issue', 'report', 'wrong', 'شكوي', 'شكوه', 'مشكله', 'اشتكي', 'بلاغ', 'غلط']],
        ['shops', ['open', 'shop', 'store', 'hours', 'closed', 'pharmacy', 'restaurant', 'مفتوح', 'فاتح', 'محل', 'مطعم', 'صيدليه', 'مقفول', 'قافل', 'مواعيد']],
        ['orders', ['where', 'order', 'track', 'late', 'arrive', 'eta', 'delivery', 'فين', 'طلب', 'اوردر', 'متاخر', 'اتاخر', 'توصيل', 'امتي', 'وصل']],
        ['thanks', ['thank', 'thx', 'شكرا', 'متشكر', 'ميرسي']],
        ['hello', ['hi', 'hello', 'hey', 'اهلا', 'مرحبا', 'السلام', 'هاي']]
    ].map(function (pair) { return [pair[0], pair[1].map(norm)]; });
    var FILLER = ['is', 'are', 'the', 'a', 'an', 'it', 'still', 'now', 'right', 'today', 'my', 'of', 'at', 'in', 'for', 'and',
        'هل', 'هو', 'هي', 'ده', 'دي', 'دلوقتي', 'النهارده', 'لسه', 'في', 'و'].map(norm);

    function hits(token, kw) {
        if (/^[a-z]+$/.test(kw)) return kw.length > 3 ? token.indexOf(kw) === 0 : token === kw;
        return token.indexOf(kw) !== -1;   // Arabic words carry prefixes: الطلب, والمحل
    }
    function tokens(text) {
        return norm(text).split(/[^a-z0-9؀-ۿ]+/).filter(Boolean);
    }
    function intentOf(text) {
        var words = tokens(text);
        for (var i = 0; i < INTENTS.length; i++) {
            var kws = INTENTS[i][1];
            if (words.some(function (w) { return kws.some(function (k) { return hits(w, k); }); })) return INTENTS[i][0];
        }
        return null;
    }
    // "is koshary open" -> "koshary": what's left once the keywords and small words are gone
    function shopWords(text) {
        var all = [];
        INTENTS.forEach(function (p) { all = all.concat(p[1]); });
        return text.split(/\s+/).filter(function (w) {
            var t = tokens(w)[0];
            return t && FILLER.indexOf(t) === -1 && !all.some(function (k) { return hits(t, k); });
        }).join(' ').replace(/[?؟!.,،]+$/g, '').trim();
    }

    function answerTyped(text) {
        var intent = intentOf(text);
        if (intent === 'orders') return showOrders();
        if (intent === 'cancel') return cancelFlow();
        if (intent === 'review') return reviewFlow();
        if (intent === 'vouchers') return showVouchers();
        if (intent === 'problem') return complaintFlow();
        if (intent === 'shops') { var w = shopWords(text); return showShops(w.length > 1 ? w : ''); }
        if (intent === 'thanks') return menu(T.thanks_back);
        if (intent === 'hello') return menu(T.hello_back);
        return menu(T.didnt_get);
    }

    form.addEventListener('submit', function (e) {
        e.preventDefault();
        if (busy) return;
        var text = input.value.trim();
        if (!text) return;
        if (waiting && text.length > waiting.max) {
            botSays(fmt(T.too_long, { max: waiting.max }), 'bad', 200);
            return;
        }
        input.value = '';
        say(text, 'me');
        repliesBox.textContent = '';
        var w = waiting;
        waiting = null;
        setPlaceholder();
        if (w) w.then(text); else answerTyped(text);
    });

    /* ------------------------------------------------------------------
       Opening, closing and starting over
       ------------------------------------------------------------------ */
    function setOpen(open, focus) {
        root.classList.toggle('is-open', open);
        panel.hidden = !open;
        fab.setAttribute('aria-expanded', open ? 'true' : 'false');
        fab.setAttribute('aria-label', open ? T.close : T.open_aria);
        if (open) {
            if (!messages.length) greet();
            scrollDown();
            if (focus) (finePointer ? input : closeBtn).focus();
        } else if (focus) {
            fab.focus();
        }
        save();
    }

    Array.prototype.forEach.call(document.querySelectorAll('[data-assist-report]'), function (b) { b.style.display = ''; });
    document.addEventListener('click', function (e) {
        var b = e.target.closest && e.target.closest('[data-assist-report]');
        if (!b || busy) return;
        setOpen(true, false);
        repliesBox.textContent = '';
        waiting = null;
        say(T.report_delay, 'me');
        reportDelay(b.getAttribute('data-assist-report'), false);
    });

    fab.addEventListener('click', function () { setOpen(!root.classList.contains('is-open'), true); });
    closeBtn.addEventListener('click', function () { setOpen(false, true); });
    panel.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') { e.stopPropagation(); setOpen(false, true); }
    });
    restartBtn.addEventListener('click', function () {
        if (busy) return;
        messages = [];
        waiting = null;
        lastRecent = null;
        log.textContent = '';
        setPlaceholder();
        greet();
        if (finePointer) input.focus();
    });

    // Draw the conversation from earlier pages in this tab, then show the menu again
    var saved = load();
    // A chat that is still only the greeting says hello again in the page's language
    if (saved && saved.messages && saved.messages.length === 1 && saved.messages[0].kind === 'bot'
        && saved.messages[0].lang !== LANG) saved.messages = [];
    if (saved && saved.messages && saved.messages.length) {
        messages = saved.messages;
        messages.forEach(function (m) { draw(m, false); });
        offer(menuItems());
    }
    root.hidden = false;
    if (!saved) fab.classList.add('is-new');
    // Stay open across pages on a computer; on a phone the sheet would cover the new page
    if (saved && saved.open && finePointer) setOpen(true, false);
})();
