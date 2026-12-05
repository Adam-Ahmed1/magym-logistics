
import re
from datetime import date
from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
import db
import error_codes
from flask_babel import gettext as _, lazy_gettext as _l

from i18n import join_and

auth_bp = Blueprint('auth', __name__)

LOGIN_FUNCS = {
    'admin': 'AdminLoginValidation',
    'customer': 'CustomerLoginValidation',
    'partner': 'PartnerLoginValidation',
    'rider': 'RiderLoginValidation'
}

ROLE_LABELS = {
    'admin': _l('Admin'),
    'customer': _l('Customer'),
    'partner': _l('Partner'),
    'rider': _l('Rider')
}

# Read by base.html to put the last used role first in the Sign in menu.
LAST_ROLE_COOKIE = 'magym_last_role'


EMAIL_RE = re.compile(r'[^@\s]+@[^@\s]+\.[^@\s]+')


def _account_problem(first_name, middle_name, last_name, username, password, email, phone, dob):
    """The checks Milestone 2's h_ValidateAccount makes, made here first so the form can
    say exactly what to fix (3.1.e). A message, or None when everything is fine."""
    missing = [label for label, value in (
        (_('first name'), first_name), (_('last name'), last_name), (_('username'), username),
        (_('password'), password), (_('email'), email), (_('phone number'), phone),
    ) if not value]
    if missing:
        return _('Please fill in your %(fields)s.', fields=join_and(missing))
    too_long = [label for label, value, size in (
        (_('First name'), first_name, 30), (_('Middle name'), middle_name or '', 30),
        (_('Last name'), last_name, 30), (_('Username'), username, 30),
        (_('Password'), password, 30), (_('Email'), email, 100),
    ) if len(value) > size]
    if too_long:
        return _("%(too_long)s is too long. Shorten it and try again.", too_long=too_long[0])
    if not EMAIL_RE.fullmatch(email):
        return _("Enter a valid email address, like name@example.com.")
    if len(phone) != 11 or not phone.isdigit():
        return _("Enter your phone number as exactly 11 digits, like 01012345678.")
    if dob:
        try:
            born = date.fromisoformat(dob)
        except ValueError:
            return _("Enter your date of birth as a real date.")
        if born > date.today():
            return _("Your date of birth can't be in the future. Check it and try again.")
    return None


def signed_in_home():
    """The home page of whoever is signed in on this browser, or None. The landing,
    sign-in and sign-up pages send a signed-in user there, so the top bar and the
    page never disagree about who is signed in (log out first to switch accounts)."""
    role = session.get('role')
    if 'user_id' in session and role in ROLE_LABELS:
        return url_for(f'{role}.home')
    return None


# Access control decorators
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash(_("Please log in to access this page."), "error")
            return redirect(url_for('landing'))

        return f(*args, **kwargs)

    return decorated_function


def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                flash(_("Please log in to access this page."), "error")
                return redirect(url_for('landing'))

            user_role = session.get('role')

            if user_role not in allowed_roles:
                flash(_("You are not authorized to view this page."), "error")

                if user_role in ROLE_LABELS:
                    return redirect(url_for(f'{user_role}.home'))

                return redirect(url_for('landing'))

            return f(*args, **kwargs)

        return decorated_function

    return decorator


@auth_bp.route('/login/<role>', methods=['GET', 'POST'])
def login(role):
    home = signed_in_home()
    if home:
        return redirect(home)

    role = role.lower()

    if role not in LOGIN_FUNCS:
        flash(_("Invalid user role specified."), "error")
        return redirect(url_for('landing'))

    role_label = ROLE_LABELS.get(role, role.capitalize())

    if request.method == 'POST':
        username = request.form.get('username', '').strip()

        # Do not strip passwords; spaces may be part of the password.
        password = request.form.get('password', '')

        if not username or not password:
            flash(_("Please provide both username and password."), "error")
            return render_template(
                'login.html',
                role=role,
                role_label=role_label
            )

        login_func = LOGIN_FUNCS[role]
        is_valid = db.call_func(login_func, [username, password])

        if is_valid == 1:
            user_id = db.call_func("h_GetUserId", [username])

            if user_id is None:
                user_record = db.query_one(
                    "SELECT user_id FROM dbo.Users WHERE username = ?",
                    [username]
                )
                user_id = user_record['user_id'] if user_record else None

            if user_id is None:
                flash(_("Unable to retrieve your account information."), "error")
                return render_template(
                    'login.html',
                    role=role,
                    role_label=role_label
                )

            user_info = db.query_one(
                """
                SELECT first_name, last_name, email
                FROM dbo.Users
                WHERE user_id = ?
                """,
                [user_id]
            )

            if not user_info:
                flash(_("Unable to retrieve your account information."), "error")
                return render_template(
                    'login.html',
                    role=role,
                    role_label=role_label
                )

            session.clear()
            session['user_id'] = user_id
            session['username'] = username
            session['role'] = role
            session['first_name'] = user_info['first_name']
            session['last_name'] = user_info['last_name']

            if role == 'admin':
                admin_info = db.query_one(
                    """
                    SELECT
                        a.role AS admin_role,
                        a.zone_id,
                        z.zone_name
                    FROM dbo.Admin a
                    LEFT JOIN dbo.Zone z
                        ON a.zone_id = z.zone_id
                    WHERE a.admin_id = ?
                    """,
                    [user_id]
                )

                if not admin_info:
                    session.clear()
                    flash(_("Admin account information could not be found."), "error")
                    return render_template(
                        'login.html',
                        role=role,
                        role_label=role_label
                    )

                session['admin_role'] = admin_info['admin_role']
                session['admin_zone_id'] = admin_info['zone_id']
                session['admin_zone_name'] = admin_info['zone_name']

            flash(_("Signed in successfully."), "success")
            response = redirect(url_for(f'{role}.home'))
            # Remember the role on this browser so the Sign in menu lists it first next time.
            # Only the role name is stored; it is not used for access control.
            response.set_cookie(LAST_ROLE_COOKIE, role, max_age=365 * 24 * 3600, httponly=True, samesite='Lax')
            return response

        flash(_("Wrong username or password."), "error")

    return render_template(
        'login.html',
        role=role,
        role_label=role_label
    )


@auth_bp.route('/register/<role>', methods=['GET', 'POST'])
def register(role):
    home = signed_in_home()
    if home:
        return redirect(home)

    role = role.lower()

    if role not in ['customer', 'partner', 'rider']:
        flash(_("Registration is not available for this role."), "error")
        return redirect(url_for('landing'))

    role_label = ROLE_LABELS.get(role, role.capitalize())

    zones = []

    if role == 'rider':
        zones = db.query_all(
            "SELECT zone_id, zone_name FROM dbo.Zone ORDER BY zone_name"
        )

    if request.method == 'POST':
        first_name = request.form.get('first_name', '').strip()
        middle_name = request.form.get('middle_name', '').strip() or None
        last_name = request.form.get('last_name', '').strip()
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()

        # Do not strip passwords; spaces may be part of the password.
        password = request.form.get('password', '')

        phone = request.form.get('phone', '').strip()
        dob = request.form.get('dob', '').strip() or None

        problem = _account_problem(first_name, middle_name, last_name, username, password, email, phone, dob)
        if problem:
            flash(problem, "error")
            return render_template('register.html', role=role, role_label=role_label, zones=zones,
                                   today=date.today().isoformat())

        rc = -1

        if role == 'customer':
            rc = db.call_proc("Customer_Register", [
                first_name,
                middle_name,
                last_name,
                username,
                password,
                email,
                phone,
                dob
            ])

        elif role == 'partner':
            rc = db.call_proc("Partner_Register", [
                first_name,
                middle_name,
                last_name,
                username,
                password,
                email,
                phone,
                dob
            ])

        elif role == 'rider':
            vehicle_type = request.form.get('vehicle_type', '').strip()
            plate_no = request.form.get('plate_no', '').strip()
            license_no = request.form.get('license_no', '').strip()
            zone_id = request.form.get('zone_id')

            try:
                zone_id = int(zone_id) if zone_id else None
            except ValueError:
                zone_id = None

            # The rider's own vehicle details are required (MS1 3.1); never invent them.
            missing = [label for label, value in (
                (_('vehicle type'), vehicle_type),
                (_('plate number'), plate_no),
                (_('license number'), license_no),
                (_('zone'), zone_id),
            ) if not value]
            if missing:
                flash(_('Please fill in your %(fields)s.', fields=join_and(missing)), "error")
                return render_template(
                    'register.html',
                    role=role,
                    role_label=role_label,
                    zones=zones,
                    today=date.today().isoformat()
                )

            too_long = [label for label, value, size in (
                (_('Vehicle type'), vehicle_type, 30),
                (_('Plate number'), plate_no, 15),
                (_('License number'), license_no, 20),
            ) if len(value) > size]
            if too_long:
                flash(_("%(too_long)s is too long. Shorten it and try again.", too_long=too_long[0]), "error")
                return render_template(
                    'register.html',
                    role=role,
                    role_label=role_label,
                    zones=zones,
                    today=date.today().isoformat()
                )

            rc = db.call_proc("Rider_Register", [
                first_name,
                middle_name,
                last_name,
                username,
                password,
                email,
                phone,
                dob,
                vehicle_type,
                plate_no,
                license_no,
                zone_id
            ])

        if rc == 0:
            flash(
                _("Account registered successfully. Please log in."),
                "success"
            )
            return redirect(url_for('auth.login', role=role))

        flash(error_codes.get_message(rc, {
            -1: _("Some details are missing or invalid. Fill in first name, last name, username, password and email, use an 11-digit phone number and a birth date in the past."),
            -2: (_("This username or email is already taken. Choose another one, or log in instead.") if role != 'rider' else _("This username, email, plate number or license number is already registered. Check them and try again.")),
        }), "error")

    return render_template(
        'register.html',
        role=role,
        role_label=role_label,
        zones=zones,
        today=date.today().isoformat()
    )


@auth_bp.route('/logout')
def logout():
    session.clear()
    flash(_("You have been logged out."), "info")
    return redirect(url_for('landing'))


# --------------------------------------------------
# CHANGE PASSWORD (every role): Change_Password (4.3.h)
# Reached from the account menu in the header. The procedure returns -1 for every
# problem, so the form checks the obvious ones first and names them; a -1 after
# that means the current password was wrong.
# --------------------------------------------------

@auth_bp.route('/account/password', methods=['GET', 'POST'])
@login_required
def change_password():
    if request.method == 'POST':
        # Not stripped: spaces may be part of a password
        current = request.form.get('current_password', '')
        new = request.form.get('new_password', '')
        repeat = request.form.get('repeat_password', '')

        problem = None
        if not current or not new or not repeat:
            problem = _("Fill in your current password, then the new one twice.")
        elif len(new) > 30:
            problem = _("The new password can be at most 30 characters. Choose a shorter one.")
        elif new != repeat:
            problem = _("The two new passwords are not the same. Type the new password again in both boxes.")
        elif new == current:
            problem = _("The new password is the same as your current one. Choose a different password.")

        if problem:
            flash(problem, "error")
            return redirect(url_for('auth.change_password'))

        result = db.call_proc('Change_Password', [session['user_id'], current, new, repeat, 0])

        if result == 0:
            flash(_("Your password was changed. Use the new one the next time you log in."), "success")
            role = session.get('role')
            return redirect(url_for(f'{role}.home') if role in ROLE_LABELS else url_for('landing'))

        flash(error_codes.get_message(result, {
            -1: _("Your current password is not right. Type it again, exactly as you use it to log in."),
        }), "error")
        return redirect(url_for('auth.change_password'))

    return render_template('change_password.html')
