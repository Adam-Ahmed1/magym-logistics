# Partner routes — Section 3.4 (a–d).
#
# Every action calls the Milestone 2 procedure / function / view named under
# "Uses" in the Milestone 3 description:
#   a) Partner_Register, PartnerLoginValidation (in auth.py)
#   b) Register_Business, Update_Business_Info, h_MyBusiness, h_BusinessPhones
#   c) Upsert_Product, Toggle_Product_Status, Set_Product_Promotion (+ h_MyProducts)
#   d) BusinessSalesReport, BusinessFeedbackOverview
#
# Python only collects and checks the input, calls the database and explains
# the result. The business rules stay in the Milestone 2 procedures.
#
# The partner is always the signed-in user, and their business and products are
# always looked up from that user: an ID in a form or URL is only used after it
# is confirmed to belong to them.

from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from flask import flash, redirect, render_template, request, session, url_for

import db
import error_codes
from auth import login_required, role_required

from . import partner_bp
from flask_babel import gettext as _
from i18n import join_and
from csv_report import csv_response, wants_csv


BUSINESS_TYPES = ('Restaurant', 'Pharmacy')


# ==================================================
# SMALL HELPERS
# ==================================================

def pid():
    """The signed-in partner. Never taken from a form or a URL."""
    return session['user_id']


def _text(value):
    """Stripped text, or None when empty (optional fields go to the DB as NULL)."""
    value = (value or '').strip()
    return value or None


def _int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _money(value):
    try:
        return Decimal(str(value).strip()).quantize(Decimal('0.01'))
    except (InvalidOperation, ValueError, AttributeError):
        return None


def _time(value):
    """'HH:MM' from an <input type=time> -> datetime.time, or None."""
    value = (value or '').strip()
    for fmt in ('%H:%M', '%H:%M:%S'):
        try:
            return datetime.strptime(value, fmt).time()
        except ValueError:
            pass
    return None


def _date(value):
    try:
        return datetime.strptime((value or '').strip(), '%Y-%m-%d').date()
    except ValueError:
        return None


def _my_business():
    rows = db.call_tvf('h_MyBusiness', [pid()])
    return rows[0] if rows else None


def _my_products():
    return db.call_tvf('h_MyProducts', [pid()])


def _my_product(product_id):
    """The product, only if it belongs to the signed-in partner's business."""
    for p in _my_products():
        if p['product_id'] == product_id:
            return p
    return None


def _flash_result(rc, success_message, messages):
    if rc == 0:
        flash(success_message, 'success')
    else:
        flash(error_codes.get_message(rc, messages), 'error')


def _need_business():
    """Redirect to the business page when the partner has no business yet."""
    flash(_("Register your business first. Products and performance open once it exists."), 'info')
    return redirect(url_for('partner.business'))


# ==================================================
# HOME (3.4)
# ==================================================

@partner_bp.route('/home')
@login_required
@role_required('partner')
def home():
    business = _my_business()
    products = _my_products() if business else []
    feedback = None
    if business:
        rows = db.call_tvf('BusinessFeedbackOverview', [business['business_id']])
        feedback = rows[0] if rows else None

    stats = {
        'products': len(products),
        'available': sum(1 for p in products if p['is_available']),
        'on_offer': sum(1 for p in products if p['discount_amount'] and p['discount_amount'] > 0),
    }
    attention, best = [], None
    if business and products:
        try:
            attention, best = _products_needing_attention(business['business_id'], products)
        except Exception as e:
            print(f"Error comparing recent product sales: {e}")
    return render_template('partner/home.html', business=business, stats=stats, feedback=feedback,
                           attention=attention, best=best, attention_days=ATTENTION_DAYS)


# Needs your attention (home): recent sales against the period before, both this long
ATTENTION_DAYS = 30
ATTENTION_LIMIT = 4


def _products_needing_attention(business_id, products):
    """The products to look at first, from what customers bought lately: BusinessSalesReport
    (3.4.d) for the last ATTENTION_DAYS days and for the same length before that.

    In this order: hidden products customers were buying, products that stopped selling,
    products whose sales fell by half or more, and visible products nobody bought in
    either period. Also returns the best seller of the last period (or None)."""
    today = date.today()
    recent_from = today - timedelta(days=ATTENTION_DAYS - 1)
    before_to = recent_from - timedelta(days=1)
    before_from = before_to - timedelta(days=ATTENTION_DAYS - 1)

    def units(from_date, to_date):
        rows = db.call_tvf('BusinessSalesReport', [business_id, from_date, to_date])
        return {r['product_id']: int(r['units_sold'] or 0) for r in rows}

    recent, before = units(recent_from, today), units(before_from, before_to)

    items = []
    for p in products:
        now, then = recent.get(p['product_id'], 0), before.get(p['product_id'], 0)
        item = dict(p, units_now=now, units_before=then, drop_pct=None)
        if not p['is_available']:
            if not (now or then):
                continue                                 # hidden, and nobody was buying it
            item['reason'], item['rank'] = 'hidden', 0
        elif now == 0 and then > 0:
            item['reason'], item['rank'] = 'stopped', 1
        elif then >= 2 and now * 2 <= then:
            item['reason'], item['rank'] = 'falling', 2
            item['drop_pct'] = round((then - now) * 100 / then)
        elif now == 0 and then == 0:
            item['reason'], item['rank'] = 'no_sales', 3
        else:
            continue
        items.append(item)
    items.sort(key=lambda i: (i['rank'], -i['units_before'], i['product_name']))

    best = None
    if recent:
        best_id = max(recent, key=lambda k: recent[k])
        best = next((dict(p, units_now=recent[best_id]) for p in products if p['product_id'] == best_id), None)
    return items[:ATTENTION_LIMIT], best


# ==================================================
# 3.4.b  MY BUSINESS
# ==================================================

@partner_bp.route('/business')
@login_required
@role_required('partner')
def business():
    business = _my_business()
    phones = []
    if business:
        phones = [r['phone'] for r in db.call_tvf('h_BusinessPhones', [business['business_id']])]
    zones = db.query_all("SELECT * FROM dbo.h_ZoneList ORDER BY zone_name")

    # Registering is possible when there is no business yet, or again after a rejection.
    can_register = business is None or business['status'] == 'Rejected'
    return render_template(
        'partner/business.html',
        business=business,
        phones=phones,
        zones=zones,
        can_register=can_register,
        business_types=BUSINESS_TYPES,
        form=request.args,
    )


@partner_bp.route('/business/register', methods=['POST'])
@login_required
@role_required('partner')
def register_business():
    f = request.form
    name = _text(f.get('name'))
    business_type = _text(f.get('business_type'))
    zone_id = _int(f.get('zone_id'))
    opening = _time(f.get('opening_hour'))
    closing = _time(f.get('closing_hour'))
    expected = _int(f.get('expected_delivery_time'))
    phone = _text(f.get('phone'))
    cuisine = _text(f.get('cuisine_type'))
    category = _text(f.get('food_category'))
    pharmacy_type = _text(f.get('pharmacy_type'))

    problems = []
    if not name:
        problems.append(_("enter the business name"))
    if business_type not in BUSINESS_TYPES:
        problems.append(_("choose Restaurant or Pharmacy"))
    if zone_id is None:
        problems.append(_("pick the zone the business operates in"))
    if opening is None or closing is None:
        problems.append(_("set the opening and closing hours"))
    if expected is None or expected <= 0:
        problems.append(_("enter the expected delivery time in minutes (more than 0)"))
    if phone and (len(phone) != 11 or not phone.isdigit()):
        problems.append(_("use an 11-digit phone number"))
    if business_type == _("Restaurant") and (not cuisine or not category):
        problems.append(_("enter the cuisine type and food category"))
    if business_type == _("Pharmacy") and not pharmacy_type:
        problems.append(_("enter the pharmacy type"))

    if problems:
        flash(_('To register your business, %(problems)s.', problems=join_and(problems)), 'error')
        return redirect(url_for('partner.business'))

    # Unused inputs go as NULL (4.5.a).
    if business_type == 'Restaurant':
        pharmacy_type = None
    else:
        cuisine = category = None

    was_rejected = (_my_business() or {}).get('status') == 'Rejected'
    rc = db.call_proc('Register_Business', [
        pid(), name, _text(f.get('description')), _text(f.get('link_website')),
        zone_id, opening, closing, expected, phone,
        business_type, cuisine, category, pharmacy_type,
    ])
    _flash_result(
        rc,
        (_("%(name)s was registered again and is back to Pending. An admin will review it.", name=name)
         if was_rejected else
         _("%(name)s was registered. It stays Pending, hidden from customers, until an admin approves it.", name=name)),
        {
            -1: _("Some business details are invalid. Check the hours, the delivery time, the phone and the type details, then try again."),
            -2: _("You already have a business. A partner can own only one, and it can only be registered again after it is Rejected."),
            -3: _("Only a partner account can register a business."),
        },
    )
    return redirect(url_for('partner.business'))


@partner_bp.route('/business/update', methods=['POST'])
@login_required
@role_required('partner')
def update_business():
    business = _my_business()
    if not business:
        return _need_business()

    f = request.form
    opening = _time(f.get('opening_hour'))
    closing = _time(f.get('closing_hour'))
    phone = _text(f.get('phone'))
    website = _text(f.get('link_website'))

    if (f.get('opening_hour') and opening is None) or (f.get('closing_hour') and closing is None):
        flash(_("Enter the hours as a time, for example 09:00."), 'error')
        return redirect(url_for('partner.business'))
    if phone and (len(phone) != 11 or not phone.isdigit()):
        flash(_("A phone number must be exactly 11 digits. Fix it and try again."), 'error')
        return redirect(url_for('partner.business'))
    if website and len(website) > 255:
        flash(_("The website link is too long (255 characters at most)."), 'error')
        return redirect(url_for('partner.business'))
    if not any([opening, closing, phone, website]):
        flash(_("Nothing to update. Change the hours or the website, or add a phone number."), 'info')
        return redirect(url_for('partner.business'))

    rc = db.call_proc('Update_Business_Info', [
        business['business_id'], opening, closing, phone, website,
    ])
    _flash_result(rc, _("Your business details were updated."), {
        -1: _("Some details are invalid. Use an 11-digit phone number and valid hours."),
        -2: _("The phone number %(phone)s is already listed for your business. Add a different one.", phone=phone),
    })
    return redirect(url_for('partner.business'))


# ==================================================
# 3.4.c  MY PRODUCTS
# ==================================================

@partner_bp.route('/products')
@login_required
@role_required('partner')
def products():
    business = _my_business()
    if not business:
        return _need_business()

    items = sorted(_my_products(), key=lambda p: (not p['is_available'], p['category'], p['product_name']))
    categories = sorted({p['category'] for p in items})
    return render_template(
        'partner/products.html',
        business=business,
        products=items,
        categories=categories,
        edit_id=_int(request.args.get('edit')),
    )


@partner_bp.route('/products/save', methods=['POST'])
@login_required
@role_required('partner')
def save_product():
    business = _my_business()
    if not business:
        return _need_business()

    f = request.form
    product_id = _int(f.get('product_id'))
    name = _text(f.get('name'))
    category = _text(f.get('category'))
    price = _money(f.get('price'))
    is_available = 1 if f.get('is_available') else 0

    if product_id is not None and not _my_product(product_id):
        flash(_("You can only edit products of your own business."), 'error')
        return redirect(url_for('partner.products'))

    problems = []
    if not name:
        problems.append(_("enter a product name"))
    if not category:
        problems.append(_("enter a category"))
    if price is None or price <= 0:
        problems.append(_("enter a price above 0"))
    if problems:
        flash(_('To save the product, %(problems)s.', problems=join_and(problems)), 'error')
        return redirect(url_for('partner.products', edit=product_id) if product_id else url_for('partner.products'))

    rc = db.call_proc('Upsert_Product', [
        business['business_id'], product_id, name, _text(f.get('description')),
        category, price, is_available,
    ])
    _flash_result(
        rc,
        (_('%(name)s was updated.', name=name) if product_id else _('%(name)s was added to your catalog.', name=name)),
        {
            -1: (_("The new price is too low for this product's current discount (a discount can be at "
                   "most %(max)s%% of the price). Lower or remove the discount first, then change the price.", max=50)
                 if product_id else
                 _("Some product details are invalid. Enter a name, a category and a price above 0.")),
            -3: _("You can only edit products of your own business."),
            -4: _("Your business is suspended, so its products cannot be added or changed until a Super Admin reinstates it."),
        },
    )
    return redirect(url_for('partner.products'))


@partner_bp.route('/products/<int:product_id>/availability', methods=['POST'])
@login_required
@role_required('partner')
def toggle_product(product_id):
    product = _my_product(product_id)
    if not product:
        flash(_("You can only change products of your own business."), 'error')
        return redirect(url_for('partner.products'))

    make_available = 0 if product['is_available'] else 1
    rc = db.call_proc('Toggle_Product_Status', [product_id, make_available])
    _flash_result(
        rc,
        (_("%(product_name)s is available again and customers can order it.", product_name=product['product_name'])
         if make_available else
         _("%(product_name)s was deactivated. Customers no longer see it, but it stays in your sales history.", product_name=product['product_name'])),
        {
            -1: _("This product could not be found. Refresh the page and try again."),
            -4: _("Your business is suspended, so products cannot be reactivated until a Super Admin reinstates it."),
        },
    )
    return redirect(url_for('partner.products'))


@partner_bp.route('/products/<int:product_id>/promotion', methods=['POST'])
@login_required
@role_required('partner')
def set_promotion(product_id):
    product = _my_product(product_id)
    if not product:
        flash(_("You can only change products of your own business."), 'error')
        return redirect(url_for('partner.products'))

    remove = request.form.get('remove') == '1'
    discount = Decimal('0.00') if remove else _money(request.form.get('discount_amount'))
    max_discount = (product['price'] * Decimal('0.5')).quantize(Decimal('0.01'))

    if discount is None or discount < 0 or discount > max_discount:
        flash(_("The discount on %(product_name)s must be between EGP 0.00 and EGP %(max_discount)s (50%% of its price). Enter a smaller amount.", product_name=product['product_name'], max_discount=format(max_discount, ',.2f')), 'error')
        return redirect(url_for('partner.products'))

    rc = db.call_proc('Set_Product_Promotion', [product_id, discount])
    _flash_result(
        rc,
        (_("The discount on %(product_name)s was removed.", product_name=product['product_name'])
         if discount == 0 else
         _("%(product_name)s now sells for EGP %(price)s (EGP %(discount)s off).", product_name=product['product_name'], price=format(product['price'] - discount, ',.2f'), discount=format(discount, ',.2f'))),
        {
            -1: _("The discount must be between EGP 0.00 and EGP %(max_discount)s (50%% of the price). Enter a smaller amount.", max_discount=format(max_discount, ',.2f')),
        },
    )
    return redirect(url_for('partner.products'))


# ==================================================
# 3.4.d  MY BUSINESS PERFORMANCE
# ==================================================

@partner_bp.route('/performance')
@login_required
@role_required('partner')
def performance():
    business = _my_business()
    if not business:
        return _need_business()

    today = date.today()
    from_date = _date(request.args.get('from')) or (today - timedelta(days=29))
    to_date = _date(request.args.get('to')) or today
    if from_date > to_date:
        flash(_("The start date must be on or before the end date. Showing the last 30 days instead."), 'error')
        from_date, to_date = today - timedelta(days=29), today

    sales = db.call_tvf('BusinessSalesReport', [business['business_id'], from_date, to_date])
    sales.sort(key=lambda r: (-(r['revenue_per_product'] or 0), r['product_id']))
    if wants_csv():
        return csv_response(f'sales-{from_date}-to-{to_date}', [
            (_('Product ID'), 'product_id'),
            (_('Product'), 'product_name'),
            (_('Units sold'), 'units_sold'),
            (_('Revenue (EGP)'), 'revenue_per_product'),
        ], sales)
    total_revenue = sum((r['revenue_per_product'] or 0) for r in sales)
    total_units = sum((r['units_sold'] or 0) for r in sales)
    top_revenue = max((r['revenue_per_product'] or 0 for r in sales), default=0)

    rows = db.call_tvf('BusinessFeedbackOverview', [business['business_id']])
    feedback = rows[0] if rows else None

    # Products in the catalog that sold nothing in the period.
    sold_ids = {r['product_id'] for r in sales}
    unsold = [p for p in _my_products() if p['product_id'] not in sold_ids and p['is_available']]

    presets = [
        (_("Last 7 days"), today - timedelta(days=6), today),
        (_("Last 30 days"), today - timedelta(days=29), today),
        (_("This month"), today.replace(day=1), today),
        (_("This year"), today.replace(month=1, day=1), today),
    ] + db.all_time_preset(_("All time"), today)
    return render_template(
        'partner/performance.html',
        business=business,
        sales=sales,
        total_revenue=total_revenue,
        total_units=total_units,
        top_revenue=top_revenue,
        feedback=feedback,
        unsold=unsold,
        from_date=from_date,
        to_date=to_date,
        presets=presets,
    )
