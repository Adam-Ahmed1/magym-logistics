
import math
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from flask import render_template, session, redirect, url_for, flash, request
from . import admin_bp
from auth import login_required, role_required
import db
import error_codes
from flask_babel import gettext as _, ngettext
from csv_report import csv_response, wants_csv
from i18n import label


# --------------------------------------------------
# HELPER: CHECK SUPER ADMIN
# --------------------------------------------------

def is_super_admin():
    return session.get('admin_role') == 'Super Admin'


def flash_result(result, success_message, messages=None):
    """Flash the outcome of a Milestone 2 procedure from its return code.

    `messages` maps the codes this procedure can return to a message that names
    the problem and says how to fix it (Table 3.1). Codes it does not list fall
    back to the general messages in error_codes.py.
    """
    if result == 0:
        flash(success_message, "success")
    else:
        flash(error_codes.get_message(result, messages), "error")


# --------------------------------------------------
# ADMIN HOME
# --------------------------------------------------

@admin_bp.route('/home')
@login_required
@role_required('admin')
def home():
    health = None
    mismatches = []

    try:
        rows = db.call_tvf('Platform_Health_Snapshot')
        health = rows[0] if rows else None
        mismatches = db.call_tvf('Reconcile_Order_Totals')
    except Exception as e:
        print(f"Error loading platform dashboard: {e}")
        flash(
            _("Could not load the platform dashboard. Please check the database connection."),
            "error"
        )

    problems = []

    if health:
        if mismatches:
            count = len(mismatches)
            problems.append(ngettext('%(num)s order with totals that do not match. Check it below.',
                                    '%(num)s orders with totals that do not match. Check them below.', count))
        if health['available_riders'] == 0:
            problems.append(_("No rider is available right now, so new orders cannot be assigned."))
        if health['active_businesses'] == 0:
            problems.append(_("There are no active businesses, so customers have nothing to order."))
        if health['low_ratings_today']:
            count = health['low_ratings_today']
            problems.append(ngettext('%(num)s low rating (2 stars or less) given today.',
                                    '%(num)s low ratings (2 stars or less) given today.', count))

    return render_template(
        'admin/home.html',
        health=health,
        mismatches=mismatches,
        problems=problems
    )

# --------------------------------------------------
# BUSINESS APPROVALS
# --------------------------------------------------

@admin_bp.route('/business-approvals')
@login_required
@role_required('admin')
def business_approvals():
    pending_businesses = []

    try:
        pending_businesses = db.query_all(
            "SELECT * FROM dbo.PendingBusinessApprovals"
        )
        # A Zone Admin can only approve or reject in their own zone (the procedures
        # return -3 otherwise), so they see just those
        if not is_super_admin():
            pending_businesses = [b for b in pending_businesses
                                  if b['zone_name'] == session.get('admin_zone_name')]
    except Exception as e:
        print(f"Error loading pending businesses: {e}")
        flash(
            _("Could not load pending businesses. Please check the database connection."),
            "error"
        )

    return render_template(
        'business_approvals.html',
        businesses=pending_businesses
    )


@admin_bp.route('/approve-business/<int:business_id>', methods=['POST'])
@login_required
@role_required('admin')
def approve_business(business_id):
    admin_id = session.get('user_id')

    try:
        result = db.call_proc(
            'Approve_Business',
            [business_id, admin_id]
        )

        flash_result(result, _("Business approved. It is now Active and visible to customers."), {
            -1: _("This business no longer exists. Refresh the list and try again."),
            -3: _("This business is outside your zone. Only its Zone Admin or a Super Admin can approve it."),
            -4: _("This business is no longer Pending, so it cannot be approved. Refresh the list to see its current status."),
        })

    except Exception as e:
        print(f"Error approving business: {e}")
        flash(_("An error occurred while approving the business."), "error")

    return redirect(url_for('admin.business_approvals'))


@admin_bp.route('/reject-business/<int:business_id>', methods=['POST'])
@login_required
@role_required('admin')
def reject_business(business_id):
    admin_id = session.get('user_id')

    try:
        result = db.call_proc(
            'Reject_Business',
            [business_id, admin_id]
        )

        flash_result(result, _("Business rejected. The partner can register it again with corrected details."), {
            -1: _("This business no longer exists. Refresh the list and try again."),
            -3: _("This business is outside your zone. Only its Zone Admin or a Super Admin can reject it."),
            -4: _("This business is no longer Pending, so it cannot be rejected. Refresh the list to see its current status."),
        })

    except Exception as e:
        print(f"Error rejecting business: {e}")
        flash(_("An error occurred while rejecting the business."), "error")

    return redirect(url_for('admin.business_approvals'))


# --------------------------------------------------
# BUSINESS MANAGEMENT
# --------------------------------------------------

@admin_bp.route('/business-management')
@login_required
@role_required('admin')
def business_management():
    businesses = []

    try:
        businesses = db.query_all(
            "SELECT * FROM dbo.allBusinessProfiles"
        )
    except Exception as e:
        print(f"Error loading businesses: {e}")
        flash(
            _("Could not load businesses. Please check the database connection."),
            "error"
        )

    return render_template(
        'business_management.html',
        businesses=businesses
    )


# --------------------------------------------------
# SUSPEND BUSINESS - A SUPER ADMIN, OR A ZONE ADMIN IN THEIR ZONE
# --------------------------------------------------

@admin_bp.route('/suspend-business/<int:business_id>', methods=['POST'])
@login_required
@role_required('admin')
def suspend_business(business_id):
    # Any admin may ask: Suspend_Business itself returns -3 for a Zone Admin outside
    # their zone. Only reinstating is for a Super Admin (Reinstate_Business).

    admin_id = session.get('user_id')
    reason = request.form.get('reason', '').strip()

    if not reason:
        flash(_("Please provide a reason for suspension."), "error")
        return redirect(url_for('admin.business_management'))

    if len(reason) > 255:
        flash(_("The suspension reason cannot exceed 255 characters."), "error")
        return redirect(url_for('admin.business_management'))

    try:
        result = db.call_proc(
            'Suspend_Business',
            [business_id, admin_id, reason]
        )

        flash_result(result, _("Business suspended. Its products were hidden and its open orders were cancelled and refunded."), {
            -1: _("Enter a reason for the suspension, then try again."),
            -3: _("This business is outside your zone, so you cannot suspend it."),
            -4: _("Only an Active business can be suspended. Refresh the list to see its current status."),
        })

    except Exception as e:
        print(f"Error suspending business: {e}")
        flash(_("An error occurred while suspending the business."), "error")

    return redirect(url_for('admin.business_management'))


# --------------------------------------------------
# REINSTATE BUSINESS - SUPER ADMIN ONLY
# --------------------------------------------------

@admin_bp.route('/reinstate-business/<int:business_id>', methods=['POST'])
@login_required
@role_required('admin')
def reinstate_business(business_id):

    if not is_super_admin():
        flash(_("Only Super Admins can reinstate businesses."), "error")
        return redirect(url_for('admin.business_management'))

    super_admin_id = session.get('user_id')

    try:
        result = db.call_proc(
            'Reinstate_Business',
            [business_id, super_admin_id]
        )

        flash_result(result, _("Business reinstated. It is Active again; the partner must re-enable its products."), {
            -1: _("This business no longer exists. Refresh the list and try again."),
            -3: _("Only a Super Admin can reinstate a business."),
            -4: _("Only a Suspended business can be reinstated. Refresh the list to see its current status."),
        })

    except Exception as e:
        print(f"Error reinstating business: {e}")
        flash(_("An error occurred while reinstating the business."), "error")

    return redirect(url_for('admin.business_management'))


# --------------------------------------------------
# ADMIN MANAGEMENT PAGE - SUPER ADMIN ONLY
# --------------------------------------------------

@admin_bp.route('/admin-management')
@login_required
@role_required('admin')
def admin_management():

    if not is_super_admin():
        flash(_("Only Super Admins can access Admin Management."), "error")
        return redirect(url_for('admin.home'))

    zones = []
    zone_admins = []

    try:
        zones = db.query_all(
            """
            SELECT zone_id, zone_name
            FROM dbo.Zone
            ORDER BY zone_name
            """
        )

        zone_admins = db.query_all(
            """
            SELECT
                a.admin_id,
                u.first_name,
                u.last_name,
                u.username,
                a.zone_id,
                z.zone_name
            FROM dbo.Admin a
            INNER JOIN dbo.Users u
                ON a.admin_id = u.user_id
            LEFT JOIN dbo.Zone z
                ON a.zone_id = z.zone_id
            WHERE a.role = 'Zone Admin'
            ORDER BY u.first_name, u.last_name
            """
        )

    except Exception as e:
        print(f"Error loading admin management data: {e}")
        flash(
            _("Could not load zones or administrators. Please check the database connection."),
            "error"
        )

    return render_template(
        'admin_management.html',
        zones=zones,
        zone_admins=zone_admins,
        today=date.today().isoformat()
    )


# --------------------------------------------------
# CREATE ADMIN - SUPER ADMIN ONLY
# --------------------------------------------------

@admin_bp.route('/create-admin', methods=['POST'])
@login_required
@role_required('admin')
def create_admin():

    if not is_super_admin():
        flash(_("Only Super Admins can create administrators."), "error")
        return redirect(url_for('admin.home'))

    first_name = request.form.get('first_name', '').strip()
    middle_name = request.form.get('middle_name', '').strip() or None
    last_name = request.form.get('last_name', '').strip()
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    email = request.form.get('email', '').strip()
    phone = request.form.get('phone', '').strip()
    dob_input = request.form.get('dob', '').strip()
    role = request.form.get('role', '').strip()
    zone_input = request.form.get('zone_id', '').strip()

    if not first_name or not last_name or not username or not password:
        flash(_("Please fill in all required name and login fields."), "error")
        return redirect(url_for('admin.admin_management'))

    if not email or not phone or not role:
        flash(_("Please fill in all required fields."), "error")
        return redirect(url_for('admin.admin_management'))

    if len(phone) != 11 or not phone.isdigit():
        flash(_("Phone number must contain exactly 11 digits."), "error")
        return redirect(url_for('admin.admin_management'))

    if role not in ('Super Admin', 'Zone Admin'):
        flash(_("Please select a valid admin role."), "error")
        return redirect(url_for('admin.admin_management'))

    if role == 'Zone Admin' and not zone_input:
        flash(_("Please select a zone for the Zone Admin."), "error")
        return redirect(url_for('admin.admin_management'))

    if role == 'Super Admin' and zone_input:
        flash(_("A Super Admin cannot be assigned to a zone."), "error")
        return redirect(url_for('admin.admin_management'))

    try:
        dob = datetime.strptime(dob_input, '%Y-%m-%d').date() if dob_input else None
        if dob and dob > date.today():
            flash(_("The date of birth can't be in the future. Check it and try again."), "error")
            return redirect(url_for('admin.admin_management'))
        zone_id = int(zone_input) if zone_input else None

        result = db.call_proc(
            'Create_Admin',
            [
                first_name,
                middle_name,
                last_name,
                username,
                password,
                email,
                phone,
                dob,
                role,
                zone_id,
                session.get('user_id')
            ]
        )

        flash_result(result, _("Admin %(username)s was created as a %(role)s.", username=username, role=role), {
            -1: _("Some details are invalid. Fill in first name, last name, username, password and email, use an 11-digit phone and a past birth date, and pick a zone only for a Zone Admin."),
            -2: _("This username or email is already registered. Choose another one."),
            -3: _("Only a Super Admin can create administrators."),
        })

    except ValueError:
        flash(_("Please enter a valid date of birth or zone."), "error")
    except Exception as e:
        print(f"Error creating admin: {e}")
        flash(_("An error occurred while creating the admin."), "error")

    return redirect(url_for('admin.admin_management'))


# --------------------------------------------------
# ASSIGN / MOVE ZONE ADMIN - SUPER ADMIN ONLY
# --------------------------------------------------

@admin_bp.route('/assign-admin-zone', methods=['POST'])
@login_required
@role_required('admin')
def assign_admin_zone():

    if not is_super_admin():
        flash(_("Only Super Admins can assign administrator zones."), "error")
        return redirect(url_for('admin.home'))

    admin_input = request.form.get('admin_id', '').strip()
    zone_input = request.form.get('zone_id', '').strip()

    try:
        admin_id = int(admin_input)
        zone_id = int(zone_input)

        result = db.call_proc(
            'Assign_Admin_Zone',
            [
                admin_id,
                zone_id,
                session.get('user_id')
            ]
        )

        flash_result(result, _("The Zone Admin was moved to the selected zone."), {
            -1: _("Pick a Zone Admin and an existing zone. Super Admins cannot be assigned to a zone."),
            -3: _("Only a Super Admin can assign Zone Admins to zones."),
        })

    except ValueError:
        flash(_("Please select a valid administrator and zone."), "error")
    except Exception as e:
        print(f"Error assigning admin zone: {e}")
        flash(_("An error occurred while assigning the zone."), "error")

    return redirect(url_for('admin.admin_management'))


# --------------------------------------------------
# VOUCHER MANAGEMENT PAGE - ALL ADMINS
# --------------------------------------------------

@admin_bp.route('/voucher-management')
@login_required
@role_required('admin')
def voucher_management():

    customers = []
    vouchers = []

    try:
        customers = db.query_all(
            """
            SELECT
                c.customer_id,
                u.first_name,
                u.last_name
            FROM dbo.Customer c
            INNER JOIN dbo.Users u
                ON c.customer_id = u.user_id
            WHERE u.account_status = 'Active'
            ORDER BY u.first_name, u.last_name
            """
        )

        vouchers = db.query_all(
            """
            SELECT *
            FROM dbo.ActiveVouchers
            ORDER BY expiry_date
            """
        )

    except Exception as e:
        print(f"Error loading voucher management data: {e}")
        flash(
            _("Could not load customers or vouchers. Please check the database connection."),
            "error"
        )

    return render_template(
        'voucher_management.html',
        customers=customers,
        vouchers=vouchers
    )


# --------------------------------------------------
# ISSUE VOUCHER - ALL ADMINS
# --------------------------------------------------

@admin_bp.route('/issue-voucher', methods=['POST'])
@login_required
@role_required('admin')
def issue_voucher():

    customer_input = request.form.get('customer_id', '').strip()
    promo_code = request.form.get('promo_code', '').strip()
    percentage_input = request.form.get('is_percentage', '').strip()
    amount_input = request.form.get('amount', '').strip()
    expiry_input = request.form.get('expiry_date', '').strip()

    if not customer_input or not promo_code or not percentage_input:
        flash(_("Please fill in all required voucher fields."), "error")
        return redirect(url_for('admin.voucher_management'))

    if percentage_input not in ('0', '1'):
        flash(_("Please select a valid discount type."), "error")
        return redirect(url_for('admin.voucher_management'))

    if len(promo_code) > 30:
        flash(_("Promo code cannot exceed 30 characters."), "error")
        return redirect(url_for('admin.voucher_management'))

    try:
        customer_id = int(customer_input)
        is_percentage = int(percentage_input)
        amount = Decimal(amount_input)
        expiry_date = datetime.strptime(expiry_input, '%Y-%m-%d').date()

        if amount <= 0:
            flash(_("Discount amount must be greater than zero."), "error")
            return redirect(url_for('admin.voucher_management'))

        if is_percentage == 1 and (amount < 1 or amount > 100):
            flash(_("Percentage discount must be between 1 and 100."), "error")
            return redirect(url_for('admin.voucher_management'))

        if expiry_date < datetime.today().date():
            flash(_("Expiry date cannot be in the past."), "error")
            return redirect(url_for('admin.voucher_management'))

        result = db.call_proc(
            'Issue_Voucher',
            [
                customer_id,
                promo_code,
                is_percentage,
                amount,
                expiry_date,
                session.get('user_id')
            ]
        )

        flash_result(result, _("The voucher %(promo_code)s was issued.", promo_code=promo_code), {
            -1: _("Some voucher details are invalid. Pick a customer, enter an amount above 0 (1 to 100 for a percentage) and an expiry date of today or later."),
            -2: _("This promo code already exists. Choose another code."),
            -3: _("This customer is blacklisted, so they cannot receive vouchers. Lift the blacklist first."),
        })

    except (ValueError, InvalidOperation):
        flash(_("Please enter valid customer, amount and expiry date values."), "error")
    except Exception as e:
        print(f"Error issuing voucher: {e}")
        flash(_("An error occurred while issuing the voucher."), "error")

    return redirect(url_for('admin.voucher_management'))


# --------------------------------------------------
# CUSTOMER BLACKLIST PAGE - ALL ADMINS
# --------------------------------------------------

@admin_bp.route('/customer-blacklist')
@login_required
@role_required('admin')
def customer_blacklist():

    customers = []
    blacklisted_customers = []

    try:

        if is_super_admin():

            customers = db.query_all(
                """
                SELECT
                    c.customer_id,
                    u.first_name,
                    u.last_name
                FROM dbo.Customer c
                INNER JOIN dbo.Users u
                    ON c.customer_id = u.user_id
                WHERE u.account_status = 'Active'
                ORDER BY u.first_name, u.last_name
                """
            )

            blacklisted_customers = db.query_all(
                """
                SELECT
                    c.customer_id,
                    u.first_name,
                    u.last_name,
                    u.username,
                    u.account_status,
                    b.admin_id,
                    b.reason
                FROM dbo.Blacklist b
                INNER JOIN dbo.Customer c
                    ON b.customer_id = c.customer_id
                INNER JOIN dbo.Users u
                    ON c.customer_id = u.user_id
                ORDER BY u.first_name, u.last_name
                """
            )

        else:

            zone_id = session.get('admin_zone_id')

            if zone_id is None:
                flash(
                    _("Your account does not have an assigned zone. Please contact a Super Admin."),
                    "error"
                )

            else:

                customers = db.query_all(
                    """
                    SELECT
                        c.customer_id,
                        u.first_name,
                        u.last_name
                    FROM dbo.Customer c
                    INNER JOIN dbo.Users u
                        ON c.customer_id = u.user_id
                    WHERE u.account_status = 'Active'
                      AND EXISTS (
                          SELECT 1
                          FROM dbo.Address a
                          WHERE a.customer_id = c.customer_id
                            AND a.zone_id = ?
                      )
                    ORDER BY u.first_name, u.last_name
                    """,
                    [zone_id]
                )

                blacklisted_customers = db.query_all(
                    """
                    SELECT
                        c.customer_id,
                        u.first_name,
                        u.last_name,
                        u.username,
                        u.account_status,
                        b.admin_id,
                        b.reason
                    FROM dbo.Blacklist b
                    INNER JOIN dbo.Customer c
                        ON b.customer_id = c.customer_id
                    INNER JOIN dbo.Users u
                        ON c.customer_id = u.user_id
                    WHERE EXISTS (
                        SELECT 1
                        FROM dbo.Address a
                        WHERE a.customer_id = c.customer_id
                          AND a.zone_id = ?
                    )
                    ORDER BY u.first_name, u.last_name
                    """,
                    [zone_id]
                )

    except Exception as e:
        print(f"Error loading customer blacklist data: {e}")
        flash(
            _("Could not load customer blacklist data. Please check the database connection."),
            "error"
        )

    admin_names = {}
    try:
        admin_names = {a['admin_id']: a['admin_name'] for a in db.query_all(
            "SELECT admin_id, admin_name FROM dbo.h_AdminList")}
    except Exception as e:
        print(f"Error loading admin names: {e}")

    return render_template(
        'customer_blacklist.html',
        customers=customers,
        blacklisted_customers=blacklisted_customers,
        admin_names=admin_names
    )


# --------------------------------------------------
# BLACKLIST CUSTOMER - ALL ADMINS
# --------------------------------------------------

@admin_bp.route('/blacklist-customer', methods=['POST'])
@login_required
@role_required('admin')
def blacklist_customer():

    customer_input = request.form.get('customer_id', '').strip()
    reason = request.form.get('reason', '').strip()

    if not customer_input or not reason:
        flash(_("Please select a customer and provide a reason."), "error")
        return redirect(url_for('admin.customer_blacklist'))

    if len(reason) > 255:
        flash(_("The reason cannot exceed 255 characters."), "error")
        return redirect(url_for('admin.customer_blacklist'))

    try:
        customer_id = int(customer_input)

        result = db.call_proc(
            'Blacklist_Customer',
            [
                customer_id,
                session.get('user_id'),
                reason
            ]
        )

        flash_result(result, _("Customer blacklisted. Their open orders were cancelled and their unused vouchers removed."), {
            -1: _("Pick an existing customer and enter a reason, then try again."),
            -3: _("This customer has no address in your zone, so only a Super Admin can blacklist them."),
            -4: _("This customer is already blacklisted."),
        })

    except ValueError:
        flash(_("Please select a valid customer."), "error")
    except Exception as e:
        print(f"Error blacklisting customer: {e}")
        flash(_("An error occurred while blacklisting the customer."), "error")

    return redirect(url_for('admin.customer_blacklist'))


# --------------------------------------------------
# LIFT CUSTOMER BLACKLIST - ORIGINAL ADMIN ONLY
# --------------------------------------------------

@admin_bp.route(
    '/lift-customer-blacklist/<int:customer_id>',
    methods=['POST']
)
@login_required
@role_required('admin')
def lift_customer_blacklist(customer_id):

    try:
        result = db.call_proc(
            'Lift_Customer_Blacklist',
            [
                customer_id,
                session.get('user_id')
            ]
        )

        flash_result(result, _("Blacklist lifted. The customer's account is Active again."), {
            -3: _("Only the admin who blacklisted this customer can lift it. Ask that admin to do it."),
            -4: _("This customer is not blacklisted any more. Refresh the list."),
        })

    except Exception as e:
        print(f"Error lifting customer blacklist: {e}")
        flash(_("An error occurred while restoring the customer account."), "error")

    return redirect(url_for('admin.customer_blacklist'))


def read_period():
    today = date.today()
    default = (today - timedelta(days=29), today)

    from_input = request.args.get('from', '').strip()
    to_input = request.args.get('to', '').strip()

    if not from_input and not to_input:
        return default

    try:
        from_date = datetime.strptime(from_input, '%Y-%m-%d').date()
        to_date = datetime.strptime(to_input, '%Y-%m-%d').date()
    except ValueError:
        flash(_("Please pick a valid start and end date. Showing the last 30 days instead."), "error")
        return default

    if from_date > to_date:
        flash(_("The start date must be on or before the end date. Showing the last 30 days instead."), "error")
        return default

    return from_date, to_date


def period_presets():
    today = date.today()
    return [
        (_("Last 7 days"), today - timedelta(days=6), today),
        (_("Last 30 days"), today - timedelta(days=29), today),
        (_("This month"), today.replace(day=1), today),
        (_("This year"), today.replace(month=1, day=1), today),
    ] + db.all_time_preset(_("All time"), today)


def nice_ticks(top, count=4, whole=False):
    """Round steps for a chart axis whose largest value is `top`: (ticks, axis end).

    nice_ticks(220) gives ([0, 100, 200, 300], 300). whole=True keeps the steps
    whole numbers, for counts such as deliveries.
    """
    top = float(top or 0)
    if top <= 0:
        return [0, 1], 1

    raw = top / count
    magnitude = 10 ** math.floor(math.log10(raw))
    steps = (1, 2, 5, 10) if whole else (1, 2, 2.5, 5, 10)
    step = next(m * magnitude for m in steps if m * magnitude >= raw)
    if whole:
        step = max(1, round(step))

    end = step * math.ceil(top / step)
    return [step * i for i in range(round(end / step) + 1)], end


@admin_bp.route('/zones')
@login_required
@role_required('admin')
def zones():
    zone_list = []

    try:
        zone_list = db.query_all(
            "SELECT * FROM dbo.h_ZoneList ORDER BY zone_name"
        )
    except Exception as e:
        print(f"Error loading zones: {e}")
        flash(
            _("Could not load zones. Please check the database connection."),
            "error"
        )

    return render_template(
        'zones.html',
        zones=zone_list
    )


@admin_bp.route('/create-zone', methods=['POST'])
@login_required
@role_required('admin')
def create_zone():

    if not is_super_admin():
        flash(_("Only Super Admins can create zones."), "error")
        return redirect(url_for('admin.zones'))

    zone_name = request.form.get('zone_name', '').strip()
    fee_input = request.form.get('delivery_fee', '').strip()

    if not zone_name or not fee_input:
        flash(_("Please enter a zone name and a delivery fee."), "error")
        return redirect(url_for('admin.zones'))

    if len(zone_name) > 50:
        flash(_("The zone name cannot exceed 50 characters."), "error")
        return redirect(url_for('admin.zones'))

    try:
        delivery_fee = Decimal(fee_input)

        if delivery_fee < 0:
            flash(_("The delivery fee cannot be negative. Enter 0 or more."), "error")
            return redirect(url_for('admin.zones'))

        result = db.call_proc(
            'Create_Zone',
            [zone_name, delivery_fee, session.get('user_id')]
        )

        flash_result(result, _("The zone %(zone_name)s was created with a delivery fee of EGP %(delivery_fee)s.", zone_name=zone_name, delivery_fee=format(delivery_fee, '.2f')), {
            -1: _("Enter a zone name and a delivery fee of 0 or more, then try again."),
            -2: _("A zone called %(zone_name)s already exists. Choose another name.", zone_name=zone_name),
            -3: _("Only a Super Admin can create zones."),
        })

    except InvalidOperation:
        flash(_("Please enter the delivery fee as a number, for example 25 or 25.50."), "error")
    except Exception as e:
        print(f"Error creating zone: {e}")
        flash(_("An error occurred while creating the zone."), "error")

    return redirect(url_for('admin.zones'))


@admin_bp.route('/update-zone-fee/<int:zone_id>', methods=['POST'])
@login_required
@role_required('admin')
def update_zone_fee(zone_id):

    if not is_super_admin():
        flash(_("Only Super Admins can change zone fees."), "error")
        return redirect(url_for('admin.zones'))

    fee_input = request.form.get('new_fee', '').strip()

    if not fee_input:
        flash(_("Please enter the new delivery fee."), "error")
        return redirect(url_for('admin.zones'))

    try:
        new_fee = Decimal(fee_input)

        if new_fee < 0:
            flash(_("The delivery fee cannot be negative. Enter 0 or more."), "error")
            return redirect(url_for('admin.zones'))

        result = db.call_proc(
            'Update_Zone_Fee',
            [zone_id, new_fee, session.get('user_id')]
        )

        flash_result(result, _("The delivery fee was changed to EGP %(new_fee)s. New orders in this zone will use it.", new_fee=format(new_fee, '.2f')), {
            -1: _("This zone no longer exists, or the fee is invalid. Refresh the list and enter a fee of 0 or more."),
            -3: _("Only a Super Admin can change zone fees."),
        })

    except InvalidOperation:
        flash(_("Please enter the delivery fee as a number, for example 25 or 25.50."), "error")
    except Exception as e:
        print(f"Error updating zone fee: {e}")
        flash(_("An error occurred while changing the zone fee."), "error")

    return redirect(url_for('admin.zones'))


@admin_bp.route('/zone-comparison')
@login_required
@role_required('admin')
def zone_comparison():
    from_date, to_date = read_period()
    rows = []

    try:
        businesses = {
            z['zone_id']: z['business_count']
            for z in db.query_all("SELECT * FROM dbo.BusinessesPerZone")
        }

        speed = {
            z['zone_id']: z
            for z in db.query_all("SELECT * FROM dbo.ZoneDeliveryPerformance")
        }

        for zone in db.query_all("SELECT zone_id, zone_name FROM dbo.h_ZoneList ORDER BY zone_name"):
            report = db.call_tvf(
                'ZoneOrderReport',
                [zone['zone_id'], from_date, to_date]
            )
            report = report[0] if report else {}
            delivery = speed.get(zone['zone_id'], {})

            rows.append({
                'zone_id': zone['zone_id'],
                'zone_name': zone['zone_name'],
                'businesses': businesses.get(zone['zone_id'], 0),
                'orders': report.get('number_of_orders') or 0,
                'avg_order': report.get('avg_order_total'),
                'commission': report.get('platform_commission') or 0,
                'deliveries': delivery.get('delivery_count') or 0,
                'avg_time': delivery.get('avg_tracking_time'),
            })

    except Exception as e:
        print(f"Error loading zone comparison: {e}")
        flash(
            _("Could not load the zone comparison. Please check the database connection."),
            "error"
        )

    if wants_csv():
        return csv_response(f'zone-comparison-{from_date}-to-{to_date}', [
            (_('Zone'), lambda r: label(r['zone_name'])),
            (_('Businesses'), 'businesses'),
            (_('Orders'), 'orders'),
            (_('Average order (EGP)'), 'avg_order'),
            (_('Platform earned (EGP)'), 'commission'),
            (_('Deliveries'), 'deliveries'),
            (_('Average delivery time (min)'), 'avg_time'),
        ], rows)

    strongest = None
    weakest = None

    if len(rows) > 1 and any(r['orders'] for r in rows):
        ranked = sorted(rows, key=lambda r: (r['commission'], r['orders'], r['businesses']))
        strongest = ranked[-1]
        weakest = ranked[0]

    # The longest bar of each small chart (one chart per measure)
    tops = {
        'orders': max((r['orders'] for r in rows), default=0),
        'businesses': max((r['businesses'] for r in rows), default=0),
        'avg_time': max((r['avg_time'] for r in rows if r['avg_time'] is not None), default=0),
    }

    return render_template(
        'zone_comparison.html',
        zones=rows,
        strongest=strongest,
        weakest=weakest,
        tops=tops,
        top_commission=max((r['commission'] for r in rows), default=0),
        from_date=from_date,
        to_date=to_date,
        presets=period_presets()
    )


@admin_bp.route('/daily-revenue')
@login_required
@role_required('admin')
def daily_revenue():
    # Without a day in the address, open on the latest day with sales, so the
    # report never starts empty just because nobody ordered today.
    last_day = db.last_order_day()
    report_date = last_day or date.today()
    date_input = request.args.get('date', '').strip()

    if date_input:
        try:
            report_date = datetime.strptime(date_input, '%Y-%m-%d').date()
        except ValueError:
            flash(_("Please pick a valid date. Showing the last day with orders instead."), "error")

    rows = []

    try:
        rows = db.call_tvf('Daily_Revenue_Report', [report_date])
        rows.sort(key=lambda r: r['gross_sales'] or 0, reverse=True)
    except Exception as e:
        print(f"Error loading daily revenue: {e}")
        flash(
            _("Could not load the revenue report. Please check the database connection."),
            "error"
        )

    if wants_csv():
        return csv_response(f'daily-revenue-{report_date}', [
            (_('Zone'), lambda r: label(r['zone_name'])),
            (_('Business type'), lambda r: label(r['business_type'])),
            (_('Order parts'), 'number_of_suborders'),
            (_('Gross sales (EGP)'), 'gross_sales'),
            (_('Delivery fees (EGP)'), 'delivery_fees'),
            (_('Platform earned (EGP)'), 'platform_commission'),
        ], rows)

    totals = {
        'suborders': sum(r['number_of_suborders'] or 0 for r in rows),
        'gross': sum(r['gross_sales'] or 0 for r in rows),
        'fees': sum(r['delivery_fees'] or 0 for r in rows),
        'commission': sum(r['platform_commission'] or 0 for r in rows),
    }

    # The two weeks up to this day, one Daily_Revenue_Report call per day, so
    # the chart shows how this day compares and leads to the days with sales.
    trend = []
    try:
        for back in range(13, -1, -1):
            day = report_date - timedelta(days=back)
            day_rows = rows if back == 0 else db.call_tvf('Daily_Revenue_Report', [day])
            trend.append({
                'day': day,
                'gross': sum(r['gross_sales'] or 0 for r in day_rows),
                'parts': sum(r['number_of_suborders'] or 0 for r in day_rows),
            })
    except Exception as e:
        print(f"Error loading the revenue of the two weeks: {e}")
        trend = []

    trend_ticks, trend_top = nice_ticks(max((d['gross'] for d in trend), default=0))

    return render_template(
        'daily_revenue.html',
        rows=rows,
        totals=totals,
        trend=trend,
        trend_ticks=trend_ticks,
        trend_top=trend_top,
        report_date=report_date,
        previous_day=report_date - timedelta(days=1),
        next_day=report_date + timedelta(days=1),
        today=date.today(),
        last_day=last_day
    )


@admin_bp.route('/riders')
@login_required
@role_required('admin')
def riders():
    from_date, to_date = read_period()
    top_riders = []
    all_riders = []

    try:
        top_riders = db.call_tvf('TopRiders', [from_date, to_date])
        top_riders.sort(key=lambda r: r['rider_rank'])

        all_riders = db.query_all("SELECT * FROM dbo.RiderPerformanceSummary")
        all_riders.sort(key=lambda r: (-(r['completed_deliveries'] or 0), r['rider_name']))
    except Exception as e:
        print(f"Error loading riders: {e}")
        flash(
            _("Could not load rider performance. Please check the database connection."),
            "error"
        )

    if wants_csv('top'):
        return csv_response(f'top-riders-{from_date}-to-{to_date}', [
            (_('Rank'), 'rider_rank'),
            (_('Rider ID'), 'rider_id'),
            (_('Rider'), 'rider_name'),
            (_('Completed deliveries'), 'completed_delivery_count'),
        ], top_riders)
    if wants_csv('all'):
        return csv_response('rider-performance', [
            (_('Rider ID'), 'rider_id'),
            (_('Rider'), 'rider_name'),
            (_('Zone'), lambda r: label(r['zone_name'])),
            (_('Completed deliveries'), 'completed_deliveries'),
            (_('Average rating'), 'avg_rating'),
        ], all_riders)

    behind = [
        r for r in all_riders
        if not r['completed_deliveries'] or (r['avg_rating'] is not None and r['avg_rating'] < 3)
    ]

    # Deliveries against rating, for the chart. Riders with no rating yet are
    # listed under it; riders on the same spot share one dot.
    spots = {}
    for r in all_riders:
        if r['avg_rating'] is not None:
            key = (r['completed_deliveries'] or 0, float(r['avg_rating']))
            spots.setdefault(key, []).append(r)

    x_ticks, x_top = nice_ticks(max((k[0] for k in spots), default=0), whole=True)
    scatter = [
        {
            'deliveries': deliveries,
            'rating': rating,
            'riders': group,
            'x': deliveries / x_top,
            'y': min(1, max(0, (rating - 1) / 4)),
        }
        for (deliveries, rating), group in sorted(spots.items())
    ]

    return render_template(
        'riders.html',
        top_riders=top_riders,
        top_count=max((r['completed_delivery_count'] or 0 for r in top_riders), default=0),
        all_riders=all_riders,
        behind=behind,
        scatter=scatter,
        x_ticks=x_ticks,
        x_top=x_top,
        unrated=[r for r in all_riders if r['avg_rating'] is None],
        from_date=from_date,
        to_date=to_date,
        presets=period_presets()
    )


@admin_bp.route('/market')
@login_required
@role_required('admin')
def market():
    products = []
    ratings = []

    try:
        products = db.query_all("SELECT * FROM dbo.TopSellingProducts")
        products.sort(key=lambda p: (-(p['units_sold'] or 0), p['product_id']))

        ratings = db.query_all("SELECT * FROM dbo.BusinessRatingsSummary")
    except Exception as e:
        print(f"Error loading market data: {e}")
        flash(
            _("Could not load market data. Please check the database connection."),
            "error"
        )

    if wants_csv('products'):
        return csv_response('top-selling-products', [
            (_('Product ID'), 'product_id'),
            (_('Product'), 'product_name'),
            (_('Business'), 'business_name'),
            (_('Business type'), lambda r: label(r['business_type'])),
            (_('Units sold'), 'units_sold'),
            (_('Revenue (EGP)'), 'total_revenue'),
        ], products)

    rated = [b for b in ratings if b['ratings_count']]
    rated.sort(key=lambda b: (-b['avg_rating'], -b['ratings_count']))
    if wants_csv('ratings'):
        return csv_response('business-ratings', [
            (_('Business ID'), 'business_id'),
            (_('Business'), 'business_name'),
            (_('Average rating'), 'avg_rating'),
            (_('Reviews'), 'ratings_count'),
        ], rated)

    loved = [b for b in rated if b['avg_rating'] >= 4][:5]
    avoided = [b for b in reversed(rated) if b['avg_rating'] < 3][:5]
    unrated = [b for b in ratings if not b['ratings_count']]

    return render_template(
        'market.html',
        products=products,
        top_units=max((p['units_sold'] or 0 for p in products), default=0),
        loved=loved,
        avoided=avoided,
        unrated=unrated,
        rated=rated
    )
