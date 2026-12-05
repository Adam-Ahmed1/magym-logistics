"""Language support: English (the default) and Egyptian Arabic.

The visitor's choice lives in the magym_lang cookie, which the language button
in base.html sets through /lang/<code>. Text is translated with Flask-Babel:
wrap it in _('...') in templates and Python, and its Arabic goes in
translations/ar_EG/LC_MESSAGES/messages.po (commands in the README).

Numbers stay in Western digits (125, not ١٢٥) in both languages. Use the helpers
here instead of formatting by hand:
  money(x)           / {{ x | egp }}            EGP 1,250.00  or  1,250.00 ج.م
  fmt_dt(d, '%d %b') / {{ d | dt('%d %b') }}    dates and times in the visitor's language
  label(value)       / {{ value | label }}      fixed database values (statuses, methods, ...)
  join_and(items)    / {{ items | join_and }}   "A, B and C"  or  "A، B وC"
"""
import re
from datetime import date, datetime, time
from urllib.parse import urlsplit

from babel.dates import format_datetime as _babel_datetime, format_time as _babel_time
from babel.units import format_unit as _babel_unit
from flask import Blueprint, abort, redirect, request, url_for
from flask_babel import Babel, get_locale, gettext, lazy_gettext as _l

LANG_COOKIE = 'magym_lang'
DEFAULT_LANG = 'en'

# Cookie value -> what the rest of the app needs to know about the language.
#   locale: the Babel locale, which names the folder under translations/
#   tag:    the HTML lang attribute
#   dir:    text direction for <html dir="...">
#   name:   the language's name in that language, shown on the switch button
LANGUAGES = {
    'en': {'locale': 'en', 'tag': 'en', 'dir': 'ltr', 'name': 'English'},
    'ar': {'locale': 'ar_EG', 'tag': 'ar-EG', 'dir': 'rtl', 'name': 'عربي'},
}

lang_bp = Blueprint('lang', __name__)


def N_(text):
    """Mark text for translation without translating it yet (pybabel picks up N_)."""
    return text


def current_lang() -> str:
    """The visitor's language code ('en' or 'ar'), from their cookie."""
    code = request.cookies.get(LANG_COOKIE)
    return code if code in LANGUAGES else DEFAULT_LANG


def _select_locale() -> str:
    return LANGUAGES[current_lang()]['locale']


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def money(value, decimals=2):
    """EGP 1,250.00 in English, 1,250.00 ج.م in Arabic (the .po decides the order)."""
    try:
        amount = f"{float(value or 0):,.{decimals}f}"
    except (TypeError, ValueError):
        return str(value)
    return gettext('EGP %(amount)s', amount=amount)


_STRFTIME_TO_CLDR = {
    '%d': 'dd', '%-d': 'd', '%#d': 'd', '%b': 'MMM', '%B': 'MMMM', '%m': 'MM', '%Y': 'y', '%y': 'yy',
    '%A': 'EEEE', '%a': 'EEE', '%H': 'HH', '%I': 'hh', '%M': 'mm', '%S': 'ss', '%p': 'a',
}


def _cldr_pattern(fmt):
    def conv(m):
        token = m.group(0)
        if token.startswith('%'):
            return _STRFTIME_TO_CLDR.get(token, '')
        return "'" + token.replace("'", "''") + "'" if re.search(r'[A-Za-z]', token) else token
    pattern = re.sub(r'%[-#]?[A-Za-z]|[^%]+', conv, fmt)
    if current_lang() == 'ar':
        pattern = pattern.replace(',', '،')
    return pattern


def fmt_dt(value, fmt='%d %b %Y, %I:%M %p', empty='—'):
    """strftime-style formatting in the visitor's language, with Western digits."""
    if value is None or value == '':
        return empty
    if isinstance(value, str):
        return value
    pattern = _cldr_pattern(fmt)
    if isinstance(value, time):
        return _babel_time(value, pattern, locale=get_locale())
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime.combine(value, time())
    return _babel_datetime(value, pattern, locale=get_locale())


def duration(n, unit, length='long'):
    """3 days / 3 أيام, with the language's plurals. unit: minute, hour, day, month, year;
    length: 'long' (3 أيام) or 'narrow' (3 ي)."""
    return _babel_unit(n, f'duration-{unit}', length=length, locale=get_locale())


# Elapsed times, for a rider's timers and a customer's order. A month is a twelfth of
# a year (30.4 days), so 12 months always make exactly 1 year. static/roles.js
# (shortElapsed / longElapsed) follows the same rules for the live timer.
_DAY = 24 * 60
_YEAR = 365 * _DAY
_MONTH = _YEAR / 12


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def elapsed(minutes):
    """45 -> '45 min', 135 -> '2 h 15 min', 3000 -> '2 days, 2 h', 103613 -> '2 months, 11 days'.
    Template filter: {{ part.actual_minutes | elapsed }}."""
    if minutes is None:
        return None
    minutes = int(minutes)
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


def elapsed_short(minutes):
    """The compact form that fits in the timer ring: '18:00', '5h 07', '3d 4h', '2mo 11d', '4y 2mo'."""
    if minutes is None:
        return None
    minutes = int(minutes)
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
        return gettext('%(a)s, %(b)s', a=first, b=second) if length == 'long' else f"{first} {second}"
    if minutes < 60:
        return duration(minutes, 'minute', length)
    if minutes < _DAY:
        return two(int(minutes // 60), 'hour', int(minutes % 60), 'minute')
    if minutes < _MONTH:
        return two(int(minutes // _DAY), 'day', int(minutes % _DAY // 60), 'hour')
    if minutes < _YEAR:
        return two(int(minutes // _MONTH), 'month', int(minutes % _MONTH // _DAY), 'day')
    return two(int(minutes // _YEAR), 'year', int(minutes % _YEAR // _MONTH), 'month')


def join_and(items):
    """'A, B and C' in English, 'A، B وC' in Arabic."""
    items = [str(i) for i in items if i not in (None, '')]
    if len(items) < 2:
        return ''.join(items)
    if current_lang() == 'ar':
        return '، '.join(items[:-1]) + ' و' + items[-1]
    return ', '.join(items[:-1]) + ' and ' + items[-1]


# Fixed values stored in the database, shown in the visitor's language. The database
# keeps the English value (code compares against it); only the display changes.
# Free-text columns (cuisine, category, vehicle) list the common values; anything
# else shows as typed.
VALUE_LABELS = {
    # statuses (accounts, businesses, orders, parts, carts, vouchers)
    'Active': _l('Active'), 'Blacklisted': _l('Blacklisted'), 'Pending': _l('Pending'),
    'Suspended': _l('Suspended'), 'Rejected': _l('Rejected'), 'Placed': _l('Placed'),
    'Assigned': _l('Assigned'), 'Picked Up': _l('Picked Up'), 'In Progress': _l('In Progress'),
    'Delivered': _l('Delivered'), 'Cancelled': _l('Cancelled'), 'Checked Out': _l('Checked Out'),
    'Unused': _l('Unused'), 'Used': _l('Used'),
    # payment methods
    'Cash': _l('Cash'), 'Card': _l('Card'), 'Wallet': _l('Wallet'),
    # admin roles
    'Super Admin': _l('Super Admin'), 'Zone Admin': _l('Zone Admin'),
    # business and pharmacy types
    'Restaurant': _l('Restaurant'), 'Pharmacy': _l('Pharmacy'), 'Retail': _l('Retail'),
    # zones (Cairo districts)
    'Heliopolis': _l('Heliopolis'), 'Maadi': _l('Maadi'), 'New Cairo': _l('New Cairo'),
    'Zamalek': _l('Zamalek'),
    # cuisines and product categories
    'Egyptian': _l('Egyptian'), 'Italian': _l('Italian'), 'Japanese': _l('Japanese'),
    'Chinese': _l('Chinese'), 'Indian': _l('Indian'), 'Lebanese': _l('Lebanese'),
    'Syrian': _l('Syrian'), 'American': _l('American'), 'Seafood': _l('Seafood'),
    'Grill': _l('Grill'), 'Grills': _l('Grills'), 'Fast Food': _l('Fast Food'),
    'Desserts': _l('Desserts'), 'Pizza': _l('Pizza'), 'Sandwiches': _l('Sandwiches'),
    'Soups': _l('Soups'), 'Sushi': _l('Sushi'), 'Main Dishes': _l('Main Dishes'),
    'Painkillers': _l('Painkillers'), 'Vitamins': _l('Vitamins'), 'Hygiene': _l('Hygiene'),
    # vehicles
    'Motorcycle': _l('Motorcycle'), 'Bicycle': _l('Bicycle'), 'Car': _l('Car'),
    'Scooter': _l('Scooter'),
}


def label(value):
    """A fixed database value in the visitor's language (unknown values as stored)."""
    if value is None:
        return ''
    text = VALUE_LABELS.get(str(value).strip())
    return str(text) if text is not None else value


# Text that app.js and roles.js write into the page. base.html hands the
# translations to the scripts in a JSON block (#magym-text); the scripts look them up by
# the English text, so English pages need nothing.
JS_TEXT = [
    N_('Up late'), N_('Good morning'), N_('Good afternoon'), N_('Good evening'),
    N_('YOUR NAME'), N_('MM/YY'), N_('PROMO'), N_('off'), N_('%% off'), N_('EGP off'),
    N_('Pick a date'), N_('Choose a customer'), N_('%(ok)s of %(total)s required fields'),
    N_('Delivered'), N_('%(n)s min'), N_('~%(n)s min'), N_('EGP %(amount)s'), N_('AM'), N_('PM'),
    N_('Open'), N_('Closed'), N_('Open now'), N_('Closed now'), N_('Open 24 hours'),
    N_('%(from)s to %(to)s'), N_('Set your hours'),
    N_('Enter a discount between %(min)s and %(max)s (50%% of the price).'),
    N_('At most %(max)s (50%% of the price)'), N_('No discount: sells for %(price)s'),
    N_('Sells for %(price)s · %(pct)s%% off'), N_('%(a)s, %(b)s'),
    N_('1 day+'), N_('over a day late'), N_('waiting over a day'),
    N_('Over a day late: the business promised %(n)s min.'),
]


def js_text():
    """{english: translation} for the scripts; empty in English."""
    if current_lang() == DEFAULT_LANG:
        return {}
    return {s: gettext(s) for s in JS_TEXT}


# ---------------------------------------------------------------------------
# Switching language
# ---------------------------------------------------------------------------

def _local_path(target):
    """Return target only if it is a path on this site, so /lang can't send
    people to another website (e.g. ?next=//evil.example)."""
    if not target or not target.startswith('/') or target.startswith(('//', '/\\')):
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc:
        return None
    return target


@lang_bp.route('/lang/<code>')
def set_language(code):
    """Remember the chosen language and go back to the page the visitor was on."""
    if code not in LANGUAGES:
        abort(404)
    response = redirect(_local_path(request.args.get('next')) or url_for('landing'))
    response.set_cookie(LANG_COOKIE, code, max_age=365 * 24 * 3600, httponly=True, samesite='Lax')
    return response


def _language_context():
    lang = current_lang()
    other = next(code for code in LANGUAGES if code != lang)
    return {
        'lang': LANGUAGES[lang] | {'code': lang},
        'other_lang': LANGUAGES[other] | {'code': other},
        'js_text': js_text,
    }


def init_i18n(app):
    """Turn on translations: _() in templates, the /lang route, the lang /
    other_lang template variables, and the label / join_and filters."""
    Babel(app, locale_selector=_select_locale)
    app.register_blueprint(lang_bp)
    app.context_processor(_language_context)
    app.add_template_filter(label, 'label')
    app.add_template_filter(join_and, 'join_and')
    app.add_template_filter(elapsed, 'elapsed')
