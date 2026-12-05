# The customer's help assistant: the chat panel in the corner of every customer
# page (templates/_assistant.html, static/assistant.js).
#
# It is not an AI. It asks with buttons and answers from the customer's own data,
# through the same Milestone 2 objects as the pages:
#   Where is my order   My_Order_History, h_OrderSubOrders, ZoneDeliveryPerformance
#   Cancel an order     Cancel_Order (cancel_my_order in browse_routes.py)
#   Rate an order       Submit_Feedback (review_my_part in browse_routes.py)
#   My vouchers         h_MyVouchers
#   Is a shop open      Nearby_Businesses_By_Category / Search_Platform, h_BusinessDetails
# Nothing new is stored. The complaint form is a demo that lives only in the
# browser: it never sends or saves anything (see assistant.js).

from flask import jsonify, request, url_for
from flask_babel import gettext as _, ngettext

import db
from auth import login_required, role_required
from i18n import elapsed, fmt_dt, join_and, label

from . import customer_bp
from .browse_routes import (STEP_LABELS, _cid, _db_now, _egp_filter as _money_text, _hm_filter,
                            _int, _load_parts, _summarise_order, _zone_performance,
                            cancel_my_order, review_my_part)
from .routes import _my_vouchers, _nearby_businesses, _profile

# How many cards one answer shows at most
LIMIT = 6
# How many recent orders to look through for parts that wait for a review
FEEDBACK_SCAN = 10


def _history(customer_id):
    return db.query_all(
        "SELECT * FROM dbo.My_Order_History(?) ORDER BY order_date DESC, order_id DESC",
        [customer_id]
    )


def _eta_line(o):
    """When the order should arrive, in words."""
    if o['eta_minutes'] is None:
        return None
    if o['is_delayed']:
        return _("Sorry, this is %(late)s late. It was due %(time)s.", late=elapsed(o['late_minutes']), time=o['eta_text'])
    if o['eta_minutes'] > 0:
        return _("Arriving around %(time)s, in about %(minutes)s.",
                 time=o['eta_text'], minutes=elapsed(o['eta_minutes']))
    return _("Arriving any minute now (the estimate was %(time)s).", time=o['eta_text'])


def _part_line(p):
    step = STEP_LABELS.get(p['status'])
    text = f"{p['business_name']}: {step if step else label(p['status'])}"
    if p['status'] in ('Assigned', 'Picked Up') and p.get('rider_name'):
        text += _(", with %(rider)s", rider=p['rider_name'])
    return text


def _order_card(o):
    parts = o['parts']
    active = [p for p in parts if p['is_active']]
    steps = [p['step_index'] for p in (active or parts) if p['step_index'] >= 0]
    if o['is_delayed']:
        chip = {'text': _('Delayed'), 'tone': 'error'}
    else:
        chip = {'text': label(o['status']), 'tone': 'info'}
    if o['payment_method'] == 'Cash':
        cancel_note = _("You chose cash, so you will not pay anything.")
    else:
        cancel_note = _("%(amount)s goes back to your wallet.", amount=_money_text(o['refund_if_cancelled']))
    return {
        'order_id': o['order_id'],
        'title': _("Order #%(order_id)s", order_id=o['order_id']),
        'sub': join_and([p['business_name'] for p in parts]),
        'chip': chip,
        'eta': _eta_line(o),
        'lines': [_part_line(p) for p in parts],
        'progress': (max(steps) / 3) if steps else None,
        'link': {'url': url_for('customer.order_detail', order_id=o['order_id']), 'label': _('Track this order')},
        'delayed': bool(o['is_delayed']),
        'can_cancel': bool(o['can_cancel']),
        'cancel_note': cancel_note,
    }


@customer_bp.route('/assistant/orders')
@login_required
@role_required('customer')
def assistant_orders():
    """Orders on the way, with where each part is and when it should arrive,
    plus the latest orders (for the complaint form)."""
    customer_id = _cid()
    try:
        history = _history(customer_id)
        now = _db_now()
        zone_perf = _zone_performance()
        on_the_way = [
            _order_card(_summarise_order(o, _load_parts(o, zone_perf, now)))
            for o in history if o['status'] in ('Placed', 'In Progress')
        ][:LIMIT]
    except Exception as e:
        print(f"Assistant could not load orders: {e}")
        return jsonify(error=_("I could not load your orders right now. Please try again.")), 500

    recent = [{
        'order_id': o['order_id'],
        'title': _("Order #%(order_id)s", order_id=o['order_id']),
        'sub': f"{fmt_dt(o['order_date'], '%d %b')} · {_money_text(o['total_amount'])} · {label(o['status'])}",
    } for o in history[:4]]

    n = len(on_the_way)
    summary = (ngettext('You have %(num)s order on the way.', 'You have %(num)s orders on the way.', n)
               if n else _('Nothing is on the way right now.'))
    return jsonify(on_the_way=on_the_way, recent=recent, total=len(history), summary=summary,
                   orders_url=url_for('customer.orders'))


@customer_bp.route('/assistant/to-review')
@login_required
@role_required('customer')
def assistant_to_review():
    """Delivered parts of the latest orders that the customer hasn't reviewed yet."""
    customer_id = _cid()
    waiting = []
    try:
        for o in _history(customer_id)[:FEEDBACK_SCAN]:
            if o['status'] == 'Cancelled':
                continue
            for p in sorted(db.call_tvf('h_OrderSubOrders', [o['order_id']]), key=lambda r: r['suborder_id']):
                if p['status'] == 'Delivered' and not p['has_feedback']:
                    waiting.append({
                        'order_id': o['order_id'],
                        'suborder_id': p['suborder_id'],
                        'title': p['business_name'],
                        'sub': _("Order #%(order_id)s, delivered %(when)s", order_id=o['order_id'],
                                 when=fmt_dt(p['delivered_at'] or o['order_date'], '%d %b')),
                    })
            if len(waiting) >= LIMIT:
                break
    except Exception as e:
        print(f"Assistant could not load the parts to review: {e}")
        return jsonify(error=_("I could not load your orders right now. Please try again.")), 500
    return jsonify(parts=waiting[:LIMIT])


@customer_bp.route('/assistant/review', methods=['POST'])
@login_required
@role_required('customer')
def assistant_review():
    data = request.get_json(silent=True) or {}
    ok, message = review_my_part(
        _cid(), _int(data.get('order_id')), _int(data.get('suborder_id')),
        str(data.get('headline') or ''), str(data.get('description') or ''), data.get('rating'),
    )
    return jsonify(ok=bool(ok), message=message)


@customer_bp.route('/assistant/cancel', methods=['POST'])
@login_required
@role_required('customer')
def assistant_cancel():
    data = request.get_json(silent=True) or {}
    order_id = _int(data.get('order_id'))
    if order_id is None:
        return jsonify(ok=False, message=_("We could not find that order in your account."))
    ok, message = cancel_my_order(_cid(), order_id)
    return jsonify(ok=bool(ok), message=message)


def _expiry_text(v):
    days = v['days_left']
    if days is None:
        return None
    if days <= 0:
        return _('Expires today')
    if days <= 14:
        return ngettext('Expires tomorrow', 'Expires in %(num)s days', days)
    return _('Expires %(date)s', date=fmt_dt(v['expiry_date'], '%d %b %Y'))


@customer_bp.route('/assistant/vouchers')
@login_required
@role_required('customer')
def assistant_vouchers():
    try:
        vouchers = _my_vouchers()
    except Exception as e:
        print(f"Assistant could not load vouchers: {e}")
        return jsonify(error=_("I could not load your vouchers right now. Please try again.")), 500
    cards = [{
        'title': _('%(value)s off', value=v['off']),
        'sub': _expiry_text(v),
        'code': v['promo_code'],
        'soon': v['days_left'] is not None and v['days_left'] <= 3,
    } for v in vouchers]
    n = len(cards)
    summary = (ngettext('You have %(num)s voucher. Pick it at checkout to use it.',
                        'You have %(num)s vouchers. Pick one at checkout to use it.', n)
               if n else _('You have no vouchers right now.'))
    return jsonify(vouchers=cards, summary=summary, cart_url=url_for('customer.cart'))


def _shop_card(b):
    if b['opening_hour'] == b['closing_hour']:
        hours = _('Open 24 hours')
    else:
        hours = _('%(opening_hour)s to %(closing_hour)s',
                  opening_hour=_hm_filter(b['opening_hour']), closing_hour=_hm_filter(b['closing_hour']))
    return {
        'title': b['business_name'],
        'sub': hours,
        'chip': {'text': _('Open now'), 'tone': 'success'} if b['is_open_now'] else {'text': _('Closed now'), 'tone': 'muted'},
        'link': {'url': url_for('customer.business_page', business_id=b['business_id']), 'label': _('Open the shop')},
    }


@customer_bp.route('/assistant/shops')
@login_required
@role_required('customer')
def assistant_shops():
    """Is a shop open: the shops near the active address, or the ones whose name
    or products match what the customer typed."""
    customer_id = _cid()
    keyword = (request.args.get('q') or '').strip()[:100]
    try:
        profile = _profile()
        if not (profile and profile.get('active_address_id')):
            return jsonify(shops=[], need_address=True, addresses_url=url_for('customer.addresses'),
                           summary=_('Add a delivery address first, so I know which shops reach you.'))
        if keyword:
            rows = db.query_all(
                """
                SELECT s.business_id, s.business_name, d.is_open_now, d.opening_hour, d.closing_hour
                FROM dbo.Search_Platform(?, ?) s
                CROSS APPLY dbo.h_BusinessDetails(s.business_id) d
                ORDER BY d.is_open_now DESC, s.priority, s.business_id
                """,
                [customer_id, keyword]
            )
        else:
            rows = _nearby_businesses(profile['active_address_id'])
    except Exception as e:
        print(f"Assistant could not look up shops: {e}")
        return jsonify(error=_("I could not look up shops right now. Please try again.")), 500
    shops = [_shop_card(b) for b in rows[:LIMIT]]
    if keyword and shops:
        summary = _('Here is what matches “%(keyword)s”:', keyword=keyword)
    elif keyword:
        summary = _('I could not find a shop or product matching “%(keyword)s” near you.', keyword=keyword)
    elif shops:
        summary = _('These shops deliver to your active address:')
    else:
        summary = _('No shops deliver to your active address yet.')
    return jsonify(shops=shops, keyword=keyword, summary=summary)


# The panel's own text, in the visitor's language. _assistant.html hands it to
# assistant.js in a JSON block (#assistant-text), next to the endpoint addresses.
def assistant_text():
    return {
        # The panel
        'title': _('Mishwar Bolt'),
        'subtitle': _('Your orders, vouchers and shops in one tap'),
        'open': _('Help'),
        'open_aria': _('Open the help chat'),
        'close': _('Close the help chat'),
        'restart': _('Start over'),
        'placeholder': _('Type a question…'),
        'placeholder_shop': _('Type a shop or a product…'),
        'placeholder_headline': _('Type a short headline…'),
        'placeholder_details': _('Type the details…'),
        'send': _('Send'),
        'you_said': _('You said'),
        'typing': _('The helper is typing'),
        # The menu
        'greet': _('Hi %(name)s! I can check your orders, vouchers and shops, or pass a problem on to our team. Pick a question below or type one.'),
        'menu_orders': _('Where is my order?'),
        'menu_cancel': _('Cancel an order'),
        'menu_review': _('Rate an order'),
        'menu_vouchers': _('My vouchers'),
        'menu_shops': _('Is a shop open?'),
        'menu_problem': _('Report a problem'),
        'back': _('Back to the menu'),
        'anything_else': _('Anything else I can help with?'),
        'didnt_get': _('Sorry, I did not catch that. I can help with these:'),
        'hello_back': _('Hello! What can I do for you?'),
        'thanks_back': _('You are welcome! Anything else?'),
        'error': _('Something went wrong. Please try again.'),
        'signed_out': _('You seem to be signed out. Please sign in again.'),
        'too_long': _('Please keep it under %(max)s characters.'),
        'skip': _('Skip'),
        # Orders and cancelling
        'see_all_orders': _('See all my orders'),
        'cancel_this': _('Cancel this order'),
        'something_wrong': _('Something is wrong'),
        'cancel_pick': _('Which order do you want to cancel?'),
        'cancel_none': _('None of your orders can be cancelled now. An order can be cancelled only before a rider picks up any part of it.'),
        'cancel_confirm': _('Cancel order #%(order_id)s? %(note)s This cannot be undone.'),
        'cancel_yes': _('Yes, cancel it'),
        'cancel_keep': _('No, keep it'),
        'cancel_kept': _('OK, the order stays as it is.'),
        # Rating
        'review_pick': _('Which delivery do you want to rate?'),
        'review_none': _('You have rated everything you received. Thank you!'),
        'review_stars': _('How was %(name)s?'),
        'star_n': _('%(n)s of 5 stars'),
        'review_headline': _('Sum it up in a few words. Pick one or type your own.'),
        'review_details': _('Anything to add? This part is optional.'),
        'headlines': {
            '5': [_('Excellent'), _('Fast delivery'), _('Great quality')],
            '4': [_('Very good'), _('Arrived on time')],
            '3': [_('It was OK'), _('Could be better')],
            '2': [_('Not great'), _('Arrived late')],
            '1': [_('Very disappointed'), _('Wrong or missing item')],
        },
        # Vouchers and shops
        'go_cart': _('Go to my cart'),
        'ends_soon': _('Ends soon'),
        'check_another': _('Check another shop'),
        'shops_more': _('Type the name of a shop or a product, and I will check it.'),
        'add_address': _('Add an address'),
        # Complaints (a demo: nothing is sent or saved)
        'c_intro': _('Sorry to hear that. What is your complaint about?'),
        'topics': [
            {'key': 'order', 'label': _('An order'), 'ask': _('What went wrong with the order?'),
             'options': [_('It is late or has not arrived'), _('An item was missing'), _('I got the wrong item'), _('It was damaged or spilled')]},
            {'key': 'rider', 'label': _('A rider'), 'ask': _('What happened with the rider?'),
             'options': [_('They were rude'), _('They were late'), _('They did not follow my instructions')]},
            {'key': 'shop', 'label': _('A shop'), 'ask': _('What was the problem with the shop?'),
             'options': [_('Poor quality'), _('Wrong prices'), _('It was closed when it said open')]},
            {'key': 'payment', 'label': _('Payment or refund'), 'ask': _('What went wrong with the payment?'),
             'options': [_('I was charged the wrong amount'), _('My refund did not arrive'), _('A voucher did not work')]},
            {'key': 'app', 'label': _('The website'), 'ask': _('What went wrong on the website?'),
             'options': [_('A page did not load'), _('It was hard to use')]},
            {'key': 'other', 'label': _('Something else'), 'ask': None, 'options': []},
        ],
        'other_problem': _('Something else'),
        # A very late order (the banner on My orders and the order page, or a late order card)
        'order_n': _('Order #%(order_id)s'),
        'report_delay': _('Report the delay'),
        'delay_sorry_one': _('I’m really sorry order #%(order_id)s is this late. I can pass a report on to our team right away.'),
        'delay_sorry_many': _('I’m sorry some of your orders are this late. I can pass a report on to our team right away.'),
        'delay_which': _('Which order do you want to report?'),
        'delay_details': _('Is there anything the team should know? This part is optional.'),
        'late_problem': _('It is very late'),
        'c_which_order': _('Which order was it?'),
        'c_no_order': _('Not about one order'),
        'c_details': _('Tell us what happened, in your own words. This part is optional.'),
        'c_summary': _('Here is your complaint. Shall I send it to the team?'),
        'c_about': _('About'),
        'c_problem': _('Problem'),
        'c_order': _('Order'),
        'c_text': _('Details'),
        'c_no_text': _('No details'),
        'c_send': _('Send it'),
        'c_again': _('Start again'),
        'c_drop': _('Never mind'),
        'c_sent': _('Sent! Your complaint is with the Mishwar team, and they will get back to you. Your reference is %(ref)s.'),
        'c_dropped': _('OK, I did not send anything.'),
    }


@customer_bp.app_context_processor
def _inject_assistant_text():
    return {'assistant_text': assistant_text}
