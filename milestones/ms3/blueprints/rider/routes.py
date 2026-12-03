# Rider routes — Section 3.4 (e–g).
#
# Every action calls the Milestone 2 procedure / function / view named under
# "Uses" in the Milestone 3 description:
#   e) Rider_Register, RiderLoginValidation (in auth.py), Set_Rider_Availability (+ h_RiderProfile)
#   f) My_Active_Deliveries, Mark_Picked_Up, Mark_Delivered (+ h_OrderSubOrders for the timeline)
#   g) My_Earnings, My_Rating_Summary, My_Delivery_History (+ ZoneDeliveryPerformance to compare)
#
# Python only collects and checks the input, calls the database and explains
# the result. The business rules stay in the Milestone 2 procedures.
#
# Mark_Picked_Up and Mark_Delivered take only a delivery_id, so the website
# first checks that the delivery is one of the signed-in rider's own.

from datetime import date, datetime, timedelta

from flask import flash, redirect, render_template, request, session, url_for

import db
import error_codes
from auth import login_required, role_required

from . import rider_bp
from flask_babel import gettext as _
from i18n import current_lang, duration


# ==================================================
# SMALL HELPERS
# ==================================================

def rid():
    """The signed-in rider. Never taken from a form or a URL."""
    return session['user_id']


def _date(value):
    try:
        return datetime.strptime((value or '').strip(), '%Y-%m-%d').date()
    except ValueError:
        return None


def _profile():
    rows = db.call_tvf('h_RiderProfile', [rid()])
    return rows[0] if rows else None


def _flash_result(rc, success_message, messages):
    if rc == 0:
        flash(success_message, 'success')
    else:
        flash(error_codes.get_message(rc, messages), 'error')


def _active_deliveries():
    """My_Active_Deliveries, with each delivery's timeline and fee from h_OrderSubOrders."""
    deliveries = db.call_tvf('My_Active_Deliveries', [rid()])
    parts_by_order = {}
    for d in deliveries:
        if d['order_id'] not in parts_by_order:
            parts_by_order[d['order_id']] = {
                p['suborder_id']: p for p in db.call_tvf('h_OrderSubOrders', [d['order_id']])
            }
        part = parts_by_order[d['order_id']].get(d['suborder_id'], {})
        d['picked_up_at'] = part.get('picked_up_at')
        d['delivery_fee'] = part.get('delivery_fee')
        d['expected_delivery_time'] = part.get('expected_delivery_time')
        elapsed = _minutes_since(d['picked_up_at'] or d['assigned_at'])
        d['since_label'] = _elapsed_label(elapsed)
        d['since_short'] = _elapsed_short(elapsed)
    # What to do next: picked-up orders first (a customer is waiting), then the oldest assignment.
    deliveries.sort(key=lambda d: (d['status'] != 'Picked Up', d['assigned_at']))
    return deliveries


def _minutes_since(moment):
    if not moment:
        return None
    return max(0, int((datetime.now() - moment).total_seconds() // 60))


# A month is a twelfth of a year (30.4 days), so 12 months always make exactly 1 year.
# static/roles.js (shortElapsed / longElapsed) follows the same rules for the live timer.
_DAY = 24 * 60
_YEAR = 365 * _DAY
_MONTH = _YEAR / 12


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _elapsed_label(minutes):
    """45 -> '45 min', 135 -> '2 h 15 min', 3000 -> '2 days, 2 h', 103613 -> '2 months, 11 days'."""
    if minutes is None:
        return None
    if current_lang() != 'en':
        return _elapsed_local(minutes, 'long')
    if minutes < 60:
        return f"{minutes} min"
    if minutes < _DAY:
        h, m = divmod(minutes, 60)
        return f"{h} h {m} min" if m else f"{h} h"
    if minutes < _MONTH:
        d, h = minutes // _DAY, minutes % _DAY // 60
        return _plural(d, 'day') + (f", {h} h" if h else "")
    if minutes < _YEAR:
        mo, d = int(minutes // _MONTH), int(minutes % _MONTH // _DAY)
        return _plural(mo, 'month') + (f", {_plural(d, 'day')}" if d else "")
    y, mo = minutes // _YEAR, int(minutes % _YEAR // _MONTH)
    return _plural(y, 'year') + (f", {_plural(mo, 'month')}" if mo else "")


def _elapsed_short(minutes):
    """The compact form that fits in the timer ring: '18:00', '5h 07', '3d 4h', '2mo 11d', '4y 2mo'."""
    if minutes is None:
        return None
    if minutes < 60:
        return f"{minutes}:00"
    if current_lang() != 'en':
        return _elapsed_local(minutes, 'narrow')
    if minutes < _DAY:
        return f"{minutes // 60}h {minutes % 60:02d}"
    if minutes < _MONTH:
        return f"{minutes // _DAY}d {minutes % _DAY // 60}h"
    if minutes < _YEAR:
        return f"{int(minutes // _MONTH)}mo {int(minutes % _MONTH // _DAY)}d"
    return f"{minutes // _YEAR}y {int(minutes % _YEAR // _MONTH)}mo"


def _elapsed_local(minutes, length):
    """The same steps as above in the visitor's language, with CLDR's units and plurals
    (Arabic: يوم، يومين، 3 أيام). length 'long' for labels, 'narrow' for the ring."""
    def two(a, unit_a, b, unit_b):
        first = duration(a, unit_a, length)
        if not b:
            return first
        second = duration(b, unit_b, length)
        return _('%(a)s, %(b)s', a=first, b=second) if length == 'long' else f"{first} {second}"
    if minutes < 60:
        return duration(minutes, 'minute', length)
    if minutes < _DAY:
        return two(int(minutes // 60), 'hour', int(minutes % 60), 'minute')
    if minutes < _MONTH:
        return two(int(minutes // _DAY), 'day', int(minutes % _DAY // 60), 'hour')
    if minutes < _YEAR:
        return two(int(minutes // _MONTH), 'month', int(minutes % _MONTH // _DAY), 'day')
    return two(int(minutes // _YEAR), 'year', int(minutes % _YEAR // _MONTH), 'month')


def _my_active_delivery(delivery_id):
    for d in db.call_tvf('My_Active_Deliveries', [rid()]):
        if d['delivery_id'] == delivery_id:
            return d
    return None


# ==================================================
# HOME (3.4.e)
# ==================================================

@rider_bp.route('/home')
@login_required
@role_required('rider')
def home():
    profile = _profile()
    active = _active_deliveries()
    today = date.today()
    earnings_rows = db.call_tvf('My_Earnings', [rid(), today, today])
    rating_rows = db.call_tvf('My_Rating_Summary', [rid()])
    return render_template(
        'rider/home.html',
        profile=profile,
        active=active,
        today_earnings=earnings_rows[0] if earnings_rows else None,
        rating=rating_rows[0] if rating_rows else None,
    )


@rider_bp.route('/availability', methods=['POST'])
@login_required
@role_required('rider')
def set_availability():
    wanted = request.form.get('is_available')
    if wanted not in ('0', '1'):
        flash(_("Choose whether you are available or not."), 'error')
        return redirect(url_for('rider.home'))

    rc = db.call_proc('Set_Rider_Availability', [rid(), int(wanted)])
    _flash_result(
        rc,
        (_("You are available. New deliveries in your zone can be assigned to you.")
         if wanted == '1' else
         _("You are now unavailable. You keep your current deliveries but get no new ones.")),
        {
            -1: _("Choose whether you are available or not, then try again."),
            -3: _("Only a rider account can change rider availability."),
        },
    )
    # Go back to the page the switch was on, but only inside this site.
    target = request.form.get('next') or ''
    if target.startswith('/') and not target.startswith('//'):
        return redirect(target)
    return redirect(url_for('rider.home'))


# ==================================================
# 3.4.f  MY ACTIVE DELIVERIES
# ==================================================

@rider_bp.route('/deliveries')
@login_required
@role_required('rider')
def deliveries():
    return render_template('rider/deliveries.html', profile=_profile(), deliveries=_active_deliveries())


@rider_bp.route('/deliveries/<int:delivery_id>/picked-up', methods=['POST'])
@login_required
@role_required('rider')
def mark_picked_up(delivery_id):
    d = _my_active_delivery(delivery_id)
    if not d:
        flash(_("This delivery is not one of your active deliveries. Refresh the list."), 'error')
        return redirect(url_for('rider.deliveries'))

    rc = db.call_proc('Mark_Picked_Up', [delivery_id])
    _flash_result(
        rc,
        _("Picked up from %(business_name)s. Head to %(customer_name)s at %(address_description)s.", business_name=d['business_name'], customer_name=d['customer_name'], address_description=d['address_description']),
        {
            -1: _("This delivery could not be found. Refresh the list."),
            -4: _("This delivery is not waiting for pickup any more. It may already be picked up or was cancelled. Refresh the list."),
        },
    )
    return redirect(url_for('rider.deliveries'))


@rider_bp.route('/deliveries/<int:delivery_id>/delivered', methods=['POST'])
@login_required
@role_required('rider')
def mark_delivered(delivery_id):
    d = _my_active_delivery(delivery_id)
    if not d:
        flash(_("This delivery is not one of your active deliveries. Refresh the list."), 'error')
        return redirect(url_for('rider.deliveries'))

    rc = db.call_proc('Mark_Delivered', [delivery_id])
    _flash_result(
        rc,
        _("Delivered to %(customer_name)s. Nice work!", customer_name=d['customer_name']),
        {
            -1: _("This delivery could not be found. Refresh the list."),
            -4: _("Mark this delivery as picked up first; only a picked-up delivery can be delivered."),
        },
    )
    return redirect(url_for('rider.deliveries'))


# ==================================================
# 3.4.g  MY PERFORMANCE
# ==================================================

@rider_bp.route('/performance')
@login_required
@role_required('rider')
def performance():
    profile = _profile()
    today = date.today()
    from_date = _date(request.args.get('from')) or (today - timedelta(days=29))
    to_date = _date(request.args.get('to')) or today
    if from_date > to_date:
        flash(_("The start date must be on or before the end date. Showing the last 30 days instead."), 'error')
        from_date, to_date = today - timedelta(days=29), today

    earnings_rows = db.call_tvf('My_Earnings', [rid(), from_date, to_date])
    rating_rows = db.call_tvf('My_Rating_Summary', [rid()])
    history = db.call_tvf('My_Delivery_History', [rid(), from_date, to_date])
    history.sort(key=lambda h: h['assigned_at'], reverse=True)

    # How fast am I: my average minutes from pickup to door in the period,
    # next to the zone's average from ZoneDeliveryPerformance.
    times = [h['tracking_time'] for h in history if h['status'] == 'Delivered' and h['tracking_time'] is not None]
    speed = {
        'mine': (sum(times) / len(times)) if times else None,
        'fastest': min(times) if times else None,
        'count': len(times),
        'zone': None,
    }
    if profile:
        zone = db.query_one(
            "SELECT avg_tracking_time FROM dbo.ZoneDeliveryPerformance WHERE zone_name = ?",
            [profile['zone_name']],
        )
        if zone and zone['avg_tracking_time'] is not None:
            speed['zone'] = float(zone['avg_tracking_time'])

    presets = [
        (_("Today"), today, today),
        (_("Last 7 days"), today - timedelta(days=6), today),
        (_("Last 30 days"), today - timedelta(days=29), today),
        (_("This year"), today.replace(month=1, day=1), today),
    ] + db.all_time_preset(_("All time"), today)
    return render_template(
        'rider/performance.html',
        profile=profile,
        earnings=earnings_rows[0] if earnings_rows else None,
        rating=rating_rows[0] if rating_rows else None,
        history=history,
        speed=speed,
        cancelled=sum(1 for h in history if h['status'] == 'Cancelled'),
        from_date=from_date,
        to_date=to_date,
        presets=presets,
    )
