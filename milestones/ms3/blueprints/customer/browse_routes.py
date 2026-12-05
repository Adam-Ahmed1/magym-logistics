# Customer routes — Section 3.6: browsing, favorites, orders and feedback.
#
# Every action calls the Milestone 2 procedure / function / view named under
# "Uses" in the Milestone 3 description:
#   a) Search_Platform, Nearby_Businesses_By_Category, BusinessRatingsSummary
#      (+ h_BusinessDetails, h_BusinessProducts for the business page)
#   b) Toggle_Favorite, My_Favorites, Recommended_Products
#   c) My_Order_History, ZoneDeliveryPerformance, h_OrderSubOrders
#   d) Cancel_Order, Reorder
#   e) Submit_Feedback, Rate_Rider
# Team helpers used here (Team_44.sql): h_ProductCategories, h_MyFavoriteBusinesses
#
# Kept in its own module so it does not clash with Section 3.5 work in routes.py.

import math
from datetime import datetime, timedelta
from decimal import Decimal

from flask import (current_app, flash, redirect, render_template, request,
                   session, url_for)

import db
import error_codes
from auth import login_required, role_required
from i18n import fmt_dt, label, money
from csv_report import csv_response, wants_csv

from . import customer_bp
from flask_babel import gettext as _, lazy_gettext as _l, ngettext


# ==================================================
# SMALL HELPERS
# ==================================================

# The journey of one part (sub-order) of an order.
PART_STEPS = ['Placed', 'Assigned', 'Picked Up', 'Delivered']

STEP_LABELS = {
    'Placed': _l('Order placed'),
    'Assigned': _l('Rider assigned'),
    'Picked Up': _l('On the way'),
    'Delivered': _l('Delivered'),
}

# Used when a zone has no finished deliveries yet to learn from.
MIN_PREP_MINUTES = 5

# More than this many minutes past its estimate, a part shows as Delayed instead of
# "arriving any minute now".
DELAYED_AFTER_MINUTES = 120


def _cid():
    return session.get('user_id')


def _profile(customer_id):
    rows = db.call_tvf('h_CustomerProfile', [customer_id])
    return rows[0] if rows else None


def _db_now():
    """The database clock, so estimates use the same clock as the stored times."""
    try:
        row = db.query_one("SELECT GETDATE() AS now")
        if row and row.get('now'):
            return row['now']
    except Exception as e:  # pragma: no cover - fallback only
        print(f"Could not read the database clock: {e}")
    return datetime.now()


def _safe_next(default_endpoint, **kwargs):
    """Return to the page the user came from, but only inside this site."""
    target = request.form.get('next') or request.args.get('next') or ''
    if target.startswith('/') and not target.startswith('//'):
        return redirect(target)
    return redirect(url_for(default_endpoint, **kwargs))


def _int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _favorite_business_ids(customer_id):
    rows = db.call_tvf('h_MyFavoriteBusinesses', [customer_id])
    return {r['business_id'] for r in rows}


def _favorite_product_ids(customer_id):
    rows = db.call_tvf('My_Favorites', [customer_id])
    return {r['product_id'] for r in rows}


def _business_ids_for(product_ids):
    """Map product_id -> business_id so product cards can link to their business."""
    product_ids = [p for p in product_ids if p is not None]
    if not product_ids:
        return {}
    placeholders = ", ".join(["?"] * len(product_ids))
    rows = db.query_all(
        f"SELECT product_id, business_id FROM dbo.Product WHERE product_id IN ({placeholders})",
        product_ids
    )
    return {r['product_id']: r['business_id'] for r in rows}


def _my_order(customer_id, order_id):
    """The order only if it belongs to the signed-in customer."""
    return db.query_one(
        "SELECT * FROM dbo.My_Order_History(?) WHERE order_id = ?",
        [customer_id, order_id]
    )


def _money(value):
    return Decimal(str(value or 0)).quantize(Decimal('0.01'))


# Jinja helpers available on every page --------------------------------------

@customer_bp.app_context_processor
def _inject_template_helpers():
    def has_endpoint(name):
        return name in current_app.view_functions
    return {'has_endpoint': has_endpoint, 'STEP_LABELS': STEP_LABELS, 'PART_STEPS': PART_STEPS}


@customer_bp.app_template_filter('egp')
def _egp_filter(value):
    """EGP 1,250.00, or 1,250.00 ج.م in Arabic (i18n.money)."""
    return money(value)


@customer_bp.app_template_filter('dt')
def _dt_filter(value, fmt='%d %b %Y, %I:%M %p'):
    """A date / time in the visitor's language: {{ d | dt('%d %b %Y') }} (i18n.fmt_dt)."""
    return fmt_dt(value, fmt)


@customer_bp.app_template_filter('hm')
def _hm_filter(value):
    """Format a TIME / datetime as 09:30 AM (09:30 م in Arabic)."""
    if value is None:
        return '—'
    if hasattr(value, 'strftime'):
        return fmt_dt(value, '%I:%M %p')
    return str(value)[:5]


# ==================================================
# DELIVERY ESTIMATE (3.6.c)
# ==================================================

def _zone_performance():
    """zone_name -> {delivery_count, avg_tracking_time} from ZoneDeliveryPerformance."""
    rows = db.query_all(
        "SELECT zone_id, zone_name, delivery_count, avg_tracking_time FROM dbo.ZoneDeliveryPerformance"
    )
    return {r['zone_name']: r for r in rows}


def _annotate_part(part, order, zone_row, now):
    """
    Adds progress and an estimated arrival to one part (sub-order).

    How the estimate works, using only data the database already has:
      * expected_delivery_time — what the business promises from order to door.
      * avg_tracking_time      — how long riders in the order's zone really take
                                 from pickup to door (ZoneDeliveryPerformance).
    Before pickup: arrival = assigned time + max(promise, zone ride + short prep).
    After pickup:  arrival = pickup time + zone ride (or the rest of the promise
                   when the zone has no finished deliveries yet).
    """
    p = dict(part)
    status = p.get('status')
    business = p.get('business_name') or _('the business')
    zone_name = label(order.get('zone_name'))
    expected = int(p.get('expected_delivery_time') or 30)

    ride = None
    ride_count = 0
    if zone_row and zone_row.get('avg_tracking_time') is not None and (zone_row.get('delivery_count') or 0) > 0:
        ride = float(zone_row['avg_tracking_time'])
        ride_count = int(zone_row['delivery_count'])

    p['step_index'] = PART_STEPS.index(status) if status in PART_STEPS else -1
    p['is_cancelled'] = status == 'Cancelled'
    p['is_active'] = status in ('Placed', 'Assigned', 'Picked Up')
    p['eta'] = None
    p['eta_minutes'] = None
    p['eta_basis'] = None
    p['actual_minutes'] = None

    start = p.get('assigned_at') or order.get('order_date')

    if status in ('Placed', 'Assigned') and start:
        if ride is not None:
            total = max(expected, ride + MIN_PREP_MINUTES)
            p['eta_basis'] = ngettext(
                '%(business)s promises about %(expected)s min, and riders in %(zone)s take %(ride)s min '
                'on average from pickup to your door (%(num)s past delivery).',
                '%(business)s promises about %(expected)s min, and riders in %(zone)s take %(ride)s min '
                'on average from pickup to your door (%(num)s past deliveries).',
                ride_count, business=business, expected=expected, zone=zone_name, ride=f"{ride:.0f}")
        else:
            total = expected
            p['eta_basis'] = _(
                "Based on %(business)s's expected delivery time of %(expected)s min "
                "(no finished deliveries in %(zone)s yet to compare with).",
                business=business, expected=expected, zone=zone_name)
        p['eta'] = start + timedelta(minutes=total)

    elif status == 'Picked Up':
        picked = p.get('picked_up_at') or start
        if ride is not None and picked:
            p['eta'] = picked + timedelta(minutes=ride)
            p['eta_basis'] = _(
                'Your rider picked it up at %(picked)s; riders in %(zone)s take %(ride)s min on average '
                'from pickup to door.',
                picked=fmt_dt(picked, '%I:%M %p'), zone=zone_name, ride=f"{ride:.0f}")
        elif start:
            p['eta'] = max(start + timedelta(minutes=expected),
                           (picked or start) + timedelta(minutes=MIN_PREP_MINUTES))
            p['eta_basis'] = _("Based on %(business)s's expected delivery time of %(expected)s min.",
                                business=business, expected=expected)

    elif status == 'Delivered' and p.get('delivered_at') and start:
        p['actual_minutes'] = max(0, round((p['delivered_at'] - start).total_seconds() / 60))

    if p['eta'] is not None:
        p['eta_minutes'] = math.ceil((p['eta'] - now).total_seconds() / 60)

    # How late it is, and the estimate with its day when that isn't today
    p['late_minutes'] = max(0, -p['eta_minutes']) if p['eta_minutes'] is not None else 0
    p['is_delayed'] = p['late_minutes'] > DELAYED_AFTER_MINUTES
    p['eta_text'] = None
    if p['eta'] is not None:
        p['eta_text'] = fmt_dt(p['eta'], '%I:%M %p' if p['eta'].date() == now.date() else '%d %b, %I:%M %p')

    return p


def _load_parts(order, zone_perf, now):
    parts = db.call_tvf('h_OrderSubOrders', [order['order_id']])
    parts = sorted(parts, key=lambda r: r['suborder_id'])
    zone_row = zone_perf.get(order.get('zone_name'))
    return [_annotate_part(p, order, zone_row, now) for p in parts]


def _summarise_order(order, parts):
    o = dict(order)
    o['parts'] = parts
    active = [p for p in parts if p['is_active'] and p['eta'] is not None]
    o['eta'] = max((p['eta'] for p in active), default=None)
    o['eta_minutes'] = max((p['eta_minutes'] for p in active), default=None)
    o['eta_text'] = next((p['eta_text'] for p in active if p['eta'] == o['eta']), None)
    # The whole order is Delayed only when every part still on its way is
    o['late_minutes'] = max(0, -o['eta_minutes']) if o['eta_minutes'] is not None else 0
    o['is_delayed'] = o['late_minutes'] > DELAYED_AFTER_MINUTES
    o['can_cancel'] = (
        o.get('status') != 'Cancelled'
        and not any(p['status'] in ('Picked Up', 'Delivered') for p in parts)
        and any(p['status'] in ('Placed', 'Assigned') for p in parts)
    )
    o['refund_if_cancelled'] = _money(o.get('total_amount')) - _money(o.get('refunded_amount'))
    o['is_on_the_way'] = o.get('status') in ('Placed', 'In Progress')
    o['needs_feedback'] = any(
        p['status'] == 'Delivered' and (not p.get('has_feedback') or
                                        (p.get('delivery_id') and p.get('rider_rating') is None))
        for p in parts
    )
    return o


# ==================================================
# 3.6.a  SEARCH / BROWSE BUSINESSES
# ==================================================

@customer_bp.route('/browse')
@login_required
@role_required('customer')
def browse():
    customer_id = _cid()
    keyword = request.args.get('q', '').strip()
    category = request.args.get('category', '').strip()

    profile = None
    categories = []
    results = []
    mode = None
    favorite_ids = set()

    try:
        profile = _profile(customer_id)
        categories = db.query_all(
            "SELECT category, business_count FROM dbo.h_ProductCategories ORDER BY category"
        )
        favorite_ids = _favorite_business_ids(customer_id)
    except Exception as e:
        print(f"Error loading browse page: {e}")
        flash(_("We could not load the businesses right now. Please try again in a moment."), "error")

    has_address = bool(profile and profile.get('active_address_id'))

    if keyword or category:
        if not has_address:
            flash(_("Add a delivery address and make it active first, so we can show the businesses that deliver to you."), "error")
        elif keyword:
            mode = 'search'
            if len(keyword) > 100:
                flash(_("Your search is too long. Use at most 100 characters."), "error")
            else:
                try:
                    results = db.query_all(
                        """
                        SELECT s.business_id, s.business_name, s.priority,
                               r.avg_rating, r.ratings_count,
                               d.description, d.zone_name, d.is_open_now,
                               d.opening_hour, d.closing_hour, d.expected_delivery_time,
                               CAST(1 AS BIT) AS same_zone
                        FROM dbo.Search_Platform(?, ?) s
                        LEFT JOIN dbo.BusinessRatingsSummary r ON r.business_id = s.business_id
                        CROSS APPLY dbo.h_BusinessDetails(s.business_id) d
                        ORDER BY s.priority, s.business_id
                        """,
                        [customer_id, keyword]
                    )
                except Exception as e:
                    print(f"Error in Search_Platform: {e}")
                    flash(_("The search could not be completed. Please try again."), "error")
        else:
            mode = 'category'
            known = {c['category'] for c in categories}
            if category not in known:
                flash(_("Choose a category from the list."), "error")
            else:
                try:
                    results = db.query_all(
                        """
                        SELECT n.business_id, n.business_name, n.zone_name, n.same_zone,
                               n.zone_avg_delivery_time,
                               r.avg_rating, r.ratings_count,
                               d.description, d.is_open_now, d.opening_hour, d.closing_hour,
                               d.expected_delivery_time
                        FROM dbo.Nearby_Businesses_By_Category(?, ?) n
                        LEFT JOIN dbo.BusinessRatingsSummary r ON r.business_id = n.business_id
                        CROSS APPLY dbo.h_BusinessDetails(n.business_id) d
                        ORDER BY n.same_zone DESC,
                                 CASE WHEN n.zone_avg_delivery_time IS NULL THEN 1 ELSE 0 END,
                                 n.zone_avg_delivery_time,
                                 n.business_id
                        """,
                        [profile['active_address_id'], category]
                    )
                except Exception as e:
                    print(f"Error in Nearby_Businesses_By_Category: {e}")
                    flash(_("We could not load that category. Please try again."), "error")

    return render_template(
        'customer/browse.html',
        profile=profile,
        has_address=has_address,
        categories=categories,
        keyword=keyword,
        category=category,
        mode=mode,
        results=results,
        favorite_ids=favorite_ids,
    )


@customer_bp.route('/business/<int:business_id>')
@login_required
@role_required('customer')
def business_page(business_id):
    customer_id = _cid()

    try:
        details_rows = db.call_tvf('h_BusinessDetails', [business_id])
        if not details_rows:
            flash(_("We could not find that business. It may have been removed."), "error")
            return redirect(url_for('customer.browse'))
        details = details_rows[0]

        rating = db.query_one(
            "SELECT avg_rating, ratings_count FROM dbo.BusinessRatingsSummary WHERE business_id = ?",
            [business_id]
        ) or {'avg_rating': None, 'ratings_count': 0}

        products = db.call_tvf('h_BusinessProducts', [business_id])
        profile = _profile(customer_id)
        favorite_business = business_id in _favorite_business_ids(customer_id)
        favorite_products = _favorite_product_ids(customer_id)
    except Exception as e:
        print(f"Error loading business page: {e}")
        flash(_("We could not open this business right now. Please try again."), "error")
        return redirect(url_for('customer.browse'))

    # Group the products by category for an easy-to-scan menu.
    grouped = {}
    for p in sorted(products, key=lambda r: (r['category'], r['product_name'])):
        grouped.setdefault(p['category'], []).append(p)

    delivers_to_me = bool(profile and profile.get('active_zone') == details.get('zone_name'))

    return render_template(
        'customer/business.html',
        b=details,
        rating=rating,
        grouped=grouped,
        product_count=len(products),
        profile=profile,
        delivers_to_me=delivers_to_me,
        favorite_business=favorite_business,
        favorite_products=favorite_products,
    )


# ==================================================
# 3.6.b  FAVORITES AND RECOMMENDATIONS
# ==================================================

@customer_bp.route('/favorites')
@login_required
@role_required('customer')
def favorites():
    customer_id = _cid()
    fav_products, fav_businesses, recommended = [], [], []

    try:
        fav_products = db.call_tvf('My_Favorites', [customer_id])
        fav_businesses = db.call_tvf('h_MyFavoriteBusinesses', [customer_id])
        recommended = db.call_tvf('Recommended_Products', [customer_id])

        owners = _business_ids_for(
            [r['product_id'] for r in fav_products] + [r['product_id'] for r in recommended]
        )
        for row in fav_products + recommended:
            row['business_id'] = owners.get(row['product_id'])

        fav_products.sort(key=lambda r: (not r['is_orderable'], r['business_name'], r['product_name']))
        fav_businesses.sort(key=lambda r: (not r['is_orderable'], r['business_name']))
    except Exception as e:
        print(f"Error loading favorites: {e}")
        flash(_("We could not load your favorites right now. Please try again."), "error")

    favorite_product_ids = {r['product_id'] for r in fav_products}

    return render_template(
        'customer/favorites.html',
        fav_products=fav_products,
        fav_businesses=fav_businesses,
        recommended=recommended,
        favorite_product_ids=favorite_product_ids,
    )


@customer_bp.route('/favorites/toggle', methods=['POST'])
@login_required
@role_required('customer')
def toggle_favorite():
    customer_id = _cid()
    item_type = request.form.get('item_type', '').strip()
    item_id = _int(request.form.get('item_id'))
    item_name = (request.form.get('item_name') or '').strip()[:100] or _('This item')

    if item_type not in ('Business', 'Product') or item_id is None:
        flash(_("Choose a business or a product to add to your favorites."), "error")
        return _safe_next('customer.favorites')

    try:
        if item_type == 'Business':
            was_favorite = item_id in _favorite_business_ids(customer_id)
        else:
            was_favorite = item_id in _favorite_product_ids(customer_id)

        rc = db.call_proc('Toggle_Favorite', [customer_id, item_id, item_type])
    except Exception as e:
        print(f"Error in Toggle_Favorite: {e}")
        rc = None

    if rc == 0:
        if was_favorite:
            flash(_("%(item_name)s was removed from your favorites.", item_name=item_name), "success")
        else:
            flash(_("%(item_name)s was added to your favorites.", item_name=item_name), "success")
    else:
        flash(error_codes.get_message(rc, {
            -1: _("We could not find this %(lower)s. It may have been removed. Refresh the page and try again.", lower=item_type.lower()),
            -3: _("Only signed-in customers can keep favorites. Log in again and retry."),
        }) if rc is not None else "Your favorites could not be updated. Please try again.", "error")

    return _safe_next('customer.favorites')


# ==================================================
# 3.6.c  MY ORDERS — WHERE IS IT AND WHEN WILL IT ARRIVE?
# ==================================================

@customer_bp.route('/orders')
@login_required
@role_required('customer')
def orders():
    customer_id = _cid()
    on_the_way, past = [], []
    now = _db_now()

    try:
        history = db.query_all(
            "SELECT * FROM dbo.My_Order_History(?) ORDER BY order_date DESC, order_id DESC",
            [customer_id]
        )
        if wants_csv():
            return csv_response('my-orders', [
                (_('Order ID'), 'order_id'),
                (_('Order date'), 'order_date'),
                (_('Zone'), lambda o: label(o['zone_name'])),
                (_('Status'), lambda o: label(o['status'])),
                (_('Shops'), 'number_of_suborders'),
                (_('Discount (EGP)'), 'discount_amount'),
                (_('Total (EGP)'), 'total_amount'),
                (_('Payment method'), lambda o: label(o['payment_method'])),
                (_('Refunded (EGP)'), 'refunded_amount'),
            ], history)
        zone_perf = _zone_performance()
        for order in history:
            summary = _summarise_order(order, _load_parts(order, zone_perf, now))
            (on_the_way if summary['is_on_the_way'] else past).append(summary)
    except Exception as e:
        print(f"Error loading order history: {e}")
        flash(_("We could not load your orders right now. Please try again."), "error")

    return render_template(
        'customer/orders.html',
        on_the_way=on_the_way,
        past=past,
        now=now,
    )


@customer_bp.route('/orders/<int:order_id>')
@login_required
@role_required('customer')
def order_detail(order_id):
    customer_id = _cid()
    now = _db_now()

    try:
        order = _my_order(customer_id, order_id)
        if not order:
            flash(_("We could not find that order in your account."), "error")
            return redirect(url_for('customer.orders'))

        summary = _summarise_order(order, _load_parts(order, _zone_performance(), now))
        addresses = db.call_tvf('h_MyAddresses', [customer_id])
    except Exception as e:
        print(f"Error loading order {order_id}: {e}")
        flash(_("We could not open this order right now. Please try again."), "error")
        return redirect(url_for('customer.orders'))

    same_zone_addresses = [a for a in addresses if a['zone_name'] == order['zone_name']]
    same_zone_addresses.sort(key=lambda a: (not a['is_active'], a['description']))

    return render_template(
        'customer/order_detail.html',
        o=summary,
        now=now,
        reorder_addresses=same_zone_addresses,
        other_zone_count=len(addresses) - len(same_zone_addresses),
    )


@customer_bp.route('/orders/<int:order_id>/receipt')
@login_required
@role_required('customer')
def order_receipt(order_id):
    """A printable receipt for one of the customer's orders. It only reads: My_Order_History
    and h_OrderSubOrders, plus the order's own Milestone 2 rows (the items at the prices that
    Checkout_Cart stored, the delivery address, the voucher and the payment)."""
    customer_id = _cid()
    try:
        order = _my_order(customer_id, order_id)
        if not order:
            flash(_("We could not find that order in your account."), "error")
            return redirect(url_for('customer.orders'))
        # a receipt is for a finished order only
        if order['status'] != 'Delivered':
            flash(_("The receipt is ready once the order is delivered."), "info")
            return redirect(url_for('customer.order_detail', order_id=order_id))

        parts = sorted(db.call_tvf('h_OrderSubOrders', [order_id]), key=lambda r: r['suborder_id'])
        items = db.query_all(
            """SELECT p.business_id, p.name AS product_name, ci.quantity, ci.notes,
                      ci.unit_price, ci.quantity * ci.unit_price AS line_total
               FROM dbo.Orders o
               JOIN dbo.CartItem ci ON ci.cart_id = o.cart_id
               JOIN dbo.Product p ON p.product_id = ci.product_id
               WHERE o.order_id = ?
               ORDER BY p.name""",
            [order_id]
        )
        extra = db.query_one(
            """SELECT a.description AS address, v.promo_code, pay.transaction_date,
                      RIGHT(cd.card_no, 4) AS card_last4
               FROM dbo.Orders o
               JOIN dbo.Cart c ON c.cart_id = o.cart_id
               JOIN dbo.Address a ON a.address_id = c.address_id
               LEFT JOIN dbo.Voucher v ON v.voucher_id = o.voucher_id
               LEFT JOIN dbo.Payment pay ON pay.order_id = o.order_id
               LEFT JOIN dbo.Card cd ON cd.card_id = pay.card_id
               WHERE o.order_id = ?""",
            [order_id]
        ) or {}
    except Exception as e:
        print(f"Error loading the receipt of order {order_id}: {e}")
        flash(_("We could not open this receipt right now. Please try again."), "error")
        return redirect(url_for('customer.order_detail', order_id=order_id))

    by_business = {}
    for it in items:
        by_business.setdefault(it['business_id'], []).append(it)
    shops = [{'part': p, 'items': by_business.get(p['business_id'], [])} for p in parts]

    return render_template(
        'customer/receipt.html',
        o=order,
        shops=shops,
        extra=extra,
        item_count=sum(int(it['quantity'] or 0) for it in items),
        items_total=sum((_money(p['total_price']) for p in parts), Decimal('0.00')),
        delivery_total=sum((_money(p['delivery_fee']) for p in parts), Decimal('0.00')),
    )


# ==================================================
# 3.6.d  CANCEL AND REORDER
# ==================================================

def cancel_my_order(customer_id, order_id):
    """Cancel_Order for one of the customer's own orders. Returns (ok, message);
    the order page and the help assistant (assistant_routes.py) both use it.
    ok is None when the order isn't the customer's."""
    order = _my_order(customer_id, order_id)
    if not order:
        return None, _("We could not find that order in your account.")

    refunded_before = _money(order.get('refunded_amount'))

    try:
        rc = db.call_proc('Cancel_Order', [order_id])
    except Exception as e:
        print(f"Error in Cancel_Order: {e}")
        rc = None

    if rc == 0:
        after = _my_order(customer_id, order_id) or order
        refunded_now = _money(after.get('refunded_amount')) - refunded_before
        if after.get('payment_method') == 'Cash':
            return True, _("Order #%(order_id)s was cancelled. You chose cash on delivery, so you will not pay the %(refunded_now)s.", order_id=order_id, refunded_now=_egp_filter(refunded_now))
        if refunded_now > 0:
            return True, _("Order #%(order_id)s was cancelled and %(refunded_now)s was refunded to your wallet.", order_id=order_id, refunded_now=_egp_filter(refunded_now))
        return True, _("Order #%(order_id)s was cancelled.", order_id=order_id)
    if rc == -4:
        if order.get('status') == 'Cancelled':
            return False, _("Order #%(order_id)s is already cancelled.", order_id=order_id)
        return False, _("Order #%(order_id)s cannot be cancelled because a part of it was already picked up or delivered. You can still leave feedback once it arrives.", order_id=order_id)
    if rc is None:
        return False, _("The order could not be cancelled right now. Please try again.")
    return False, error_codes.get_message(rc, {
        -1: _("We could not find that order. Refresh the page and try again."),
    })


@customer_bp.route('/orders/<int:order_id>/cancel', methods=['POST'])
@login_required
@role_required('customer')
def cancel_order(order_id):
    ok, message = cancel_my_order(_cid(), order_id)
    flash(message, "success" if ok else "error")
    if ok is None:
        return redirect(url_for('customer.orders'))
    return redirect(url_for('customer.order_detail', order_id=order_id))


@customer_bp.route('/orders/<int:order_id>/reorder', methods=['POST'])
@login_required
@role_required('customer')
def reorder(order_id):
    customer_id = _cid()

    order = _my_order(customer_id, order_id)
    if not order:
        flash(_("We could not find that order in your account."), "error")
        return redirect(url_for('customer.orders'))

    address_id = _int(request.form.get('address_id'))
    if address_id is None:
        flash(_("Choose the address to deliver the new order to."), "error")
        return redirect(url_for('customer.order_detail', order_id=order_id))

    addresses = {a['address_id']: a for a in db.call_tvf('h_MyAddresses', [customer_id])}
    address = addresses.get(address_id)
    if not address:
        flash(_("Choose one of your own addresses from the list."), "error")
        return redirect(url_for('customer.order_detail', order_id=order_id))

    try:
        rc = db.call_proc('Reorder', [order_id, address_id])
    except Exception as e:
        print(f"Error in Reorder: {e}")
        rc = None

    if rc == 0:
        flash(_('The available products of order #%(order_id)s are now in a new cart for "%(description)s", which is now your active address. Review the cart and check out.', order_id=order_id, description=address['description']), "success")
        if 'customer.cart' in current_app.view_functions:
            return redirect(url_for('customer.cart'))
        return redirect(url_for('customer.order_detail', order_id=order_id))

    flash(error_codes.get_message(rc, {
        -1: _("We could not find that order. Refresh the page and try again."),
        -2: _('You already have an open cart for "%(description)s". Check out that cart first, or reorder to another address in %(zone_name)s.', description=address['description'], zone_name=order['zone_name']),
        -3: _("Your account is blacklisted, so you cannot place new orders. Contact support."),
        -5: _('This order was delivered in %(zone_name)s, but "%(description)s" is in %(zone_name2)s. Choose an address in %(zone_name3)s.', zone_name=order['zone_name'], description=address['description'], zone_name2=address['zone_name'], zone_name3=order['zone_name']),
        -9: _("None of the products from this order can be ordered right now (they are unavailable or the business is not taking orders). Browse for something else instead."),
    }) if rc is not None else "The order could not be repeated right now. Please try again.", "error")

    return redirect(url_for('customer.order_detail', order_id=order_id))


# ==================================================
# 3.6.e  FEEDBACK AND RIDER RATING
# ==================================================

def _my_part(customer_id, order_id, suborder_id):
    if not _my_order(customer_id, order_id):
        return None
    for part in db.call_tvf('h_OrderSubOrders', [order_id]):
        if part['suborder_id'] == suborder_id:
            return part
    return None


def review_my_part(customer_id, order_id, suborder_id, headline, description, rating):
    """Submit_Feedback for one part of the customer's own order. Returns (ok, message);
    the order page and the help assistant (assistant_routes.py) both use it.
    ok is None when the part isn't the customer's."""
    part = _my_part(customer_id, order_id, suborder_id)
    if not part:
        return None, _("We could not find that part of your order.")

    headline = (headline or '').strip()
    description = (description or '').strip() or None
    rating = _int(rating)

    if not headline:
        return False, _("Write a short headline for your review.")
    if len(headline) > 100:
        return False, _("The headline can have at most 100 characters. Shorten it and try again.")
    if description and len(description) > 500:
        return False, _("The review can have at most 500 characters. Shorten it and try again.")
    if rating is None or not 1 <= rating <= 5:
        return False, _("Pick a rating from 1 to 5 stars.")

    try:
        rc = db.call_proc('Submit_Feedback', [suborder_id, headline, description, rating])
    except Exception as e:
        print(f"Error in Submit_Feedback: {e}")
        rc = None

    if rc == 0:
        return True, _("Thank you! Your %(rating)s-star review of %(business_name)s was posted.", rating=rating, business_name=part['business_name'])
    return False, (error_codes.get_message(rc, {
        -1: _("Your review is missing a headline or a rating. Fill them in and try again."),
        -2: _("You already reviewed the %(business_name)s part of this order.", business_name=part['business_name']),
        -4: _("You can review %(business_name)s once this part of the order is delivered.", business_name=part['business_name']),
    }) if rc is not None else "Your review could not be saved right now. Please try again.")


@customer_bp.route('/orders/<int:order_id>/parts/<int:suborder_id>/feedback', methods=['POST'])
@login_required
@role_required('customer')
def submit_feedback(order_id, suborder_id):
    ok, message = review_my_part(
        _cid(), order_id, suborder_id,
        request.form.get('headline'), request.form.get('description'), request.form.get('rating'),
    )
    flash(message, "success" if ok else "error")
    if ok is None:
        return redirect(url_for('customer.orders'))
    return redirect(url_for('customer.order_detail', order_id=order_id) + f"#part-{suborder_id}")


@customer_bp.route('/orders/<int:order_id>/parts/<int:suborder_id>/rate-rider', methods=['POST'])
@login_required
@role_required('customer')
def rate_rider(order_id, suborder_id):
    customer_id = _cid()
    back = redirect(url_for('customer.order_detail', order_id=order_id) + f"#part-{suborder_id}")

    part = _my_part(customer_id, order_id, suborder_id)
    if not part:
        flash(_("We could not find that part of your order."), "error")
        return redirect(url_for('customer.orders'))

    rating = _int(request.form.get('rider_rating'))
    if rating is None or not 1 <= rating <= 5:
        flash(_("Pick a rider rating from 1 to 5 stars."), "error")
        return back

    try:
        rc = db.call_proc('Rate_Rider', [suborder_id, rating])
    except Exception as e:
        print(f"Error in Rate_Rider: {e}")
        rc = None

    rider = part.get('rider_name') or _('your rider')
    if rc == 0:
        flash(_("Thanks! You rated %(rider)s %(rating)s out of 5.", rider=rider, rating=rating), "success")
    else:
        flash(error_codes.get_message(rc, {
            -1: _("Pick a rider rating from 1 to 5 stars."),
            -2: _("You already rated %(rider)s for this delivery.", rider=rider),
            -4: _("You can rate the rider once this part of the order is delivered."),
        }) if rc is not None else "Your rating could not be saved right now. Please try again.", "error")

    return back
