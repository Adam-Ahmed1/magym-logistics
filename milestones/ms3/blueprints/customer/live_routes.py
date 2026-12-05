# Live order updates: while a customer has the site open, static/live.js asks this
# endpoint every 20 seconds what state their orders are in, and shows a pop-up when a
# part changes (a rider picked it up, it was delivered, it was cancelled).
#
# It only reads, through the same Milestone 2 objects as My orders:
# My_Order_History and h_OrderSubOrders. Nothing new is stored; live.js keeps the
# last state it saw in the browser tab (sessionStorage) to compare with.

from flask import jsonify, url_for
from flask_babel import gettext as _

import db
from auth import login_required, role_required

from . import customer_bp
from .browse_routes import _cid

# The orders on the way, plus this many of the latest (so a delivery that just
# finished is still seen once it is no longer "on the way")
LATEST = 5


def _part_message(p):
    """What changed, in words, for a part that has just reached its status."""
    shop = p['business_name']
    rider = p.get('rider_name') or _('Your rider')
    return {
        'Assigned': _('%(rider)s will pick up your order from %(shop)s.', rider=rider, shop=shop),
        'Picked Up': _('%(rider)s picked up your order from %(shop)s and is on the way to you.', rider=rider, shop=shop),
        'Delivered': _('Your order from %(shop)s was delivered. Enjoy!', shop=shop),
        'Cancelled': _('The %(shop)s part of your order was cancelled.', shop=shop),
    }.get(p['status'])


@customer_bp.route('/orders/live')
@login_required
@role_required('customer')
def orders_live():
    customer_id = _cid()
    try:
        history = db.query_all(
            "SELECT order_id, status FROM dbo.My_Order_History(?) ORDER BY order_date DESC, order_id DESC",
            [customer_id]
        )
        watch = [o for o in history if o['status'] in ('Placed', 'In Progress')]
        watch += [o for o in history[:LATEST] if o not in watch]

        orders = []
        for o in watch:
            parts = sorted(db.call_tvf('h_OrderSubOrders', [o['order_id']]), key=lambda r: r['suborder_id'])
            orders.append({
                'order_id': o['order_id'],
                'status': o['status'],
                'title': _('Order #%(order_id)s', order_id=o['order_id']),
                'url': url_for('customer.order_detail', order_id=o['order_id']),
                'message': {
                    'Delivered': _('Everything has arrived. Tell us how it went!'),
                    'Cancelled': _('This order was cancelled.'),
                }.get(o['status']),
                'parts': [{
                    'suborder_id': p['suborder_id'],
                    'status': p['status'],
                    'message': _part_message(p),
                } for p in parts],
            })
    except Exception as e:
        print(f"Live order updates could not load: {e}")
        return jsonify(error=True), 500

    return jsonify(orders=orders)
