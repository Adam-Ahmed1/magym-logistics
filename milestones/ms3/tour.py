"""
The first-visit tour: the first time someone opens their home page on a browser,
a few steps light up the main parts of the site and say what they are for.
Skip it at any time; it can be taken again from the command palette ("Take the
tour"), which opens the home page with ?tour=1.

This file says which steps each role gets, with the text in the visitor's
language; templates/_tour.html hands them to static/tour.js, which shows them
and remembers in the browser (localStorage) that the tour was seen. Nothing is
stored on the server.

Each step: 'target' is a list of CSS selectors (the first one that is visible on
the page is lit up; none means a centred card), 'title' and 'text'.
"""
from flask import request, session
from flask_babel import gettext as _

ROLES = ('customer', 'partner', 'rider', 'admin')


def _search_step():
    return {
        'target': ['.topbar .cmdk-btn', '.topbar summary.user-chip'],
        'title': _('Jump anywhere'),
        'text': _('Press K, or use Search, to open any page or action in a second. On a phone, Search is in your account menu.'),
    }


def _settings_step():
    return {
        'target': ['.topbar .lang-toggle[hreflang]'],
        'title': _('Make it yours'),
        'text': _('Switch between English and Arabic here. Next to it you can pick your colours or turn on night mode.'),
    }


def _steps(role, name):
    welcome = {
        'target': [],
        'title': _('Welcome to Mishwar, %(name)s!', name=name),
        'text': _('Here is a quick look around. It takes about 20 seconds, and you can skip it at any time.'),
    }
    if role == 'customer':
        middle = [
            {'target': ['.subnav a[href$="/customer/browse"]'],
             'title': _('Many shops, one basket'),
             'text': _('Browse the shops that deliver to your address and put items from any of them into a single order.')},
            {'target': ['.subnav a[href$="/customer/orders"]'],
             'title': _('Follow every order'),
             'text': _('See where each part of an order is and when it should arrive. Once it is delivered, you can print its receipt.')},
            _search_step(),
            {'target': ['.assist-fab'],
             'title': _('Mishwar Bolt is here to help'),
             'text': _('Ask where your order is, cancel or rate one, check your vouchers or report a problem.')},
        ]
    elif role == 'partner':
        middle = [
            {'target': ['.subnav a[href$="/partner/business"]'],
             'title': _('Your shop'),
             'text': _('Open or close your shop and keep its details up to date.')},
            {'target': ['.subnav a[href$="/partner/products"]'],
             'title': _('Your menu'),
             'text': _('Add products, change prices and discounts, and mark what is out of stock.')},
            {'target': ['.subnav a[href$="/partner/performance"]'],
             'title': _('How you are doing'),
             'text': _('Sales, ratings and what customers say, all in one place.')},
            _search_step(),
        ]
    elif role == 'rider':
        middle = [
            {'target': ['.subnav a[href$="/rider/deliveries"]'],
             'title': _('Your deliveries'),
             'text': _('See what to pick up and where to take it, then mark each step as you go.')},
            {'target': ['.subnav a[href$="/rider/performance"]'],
             'title': _('Your performance'),
             'text': _('Your deliveries, ratings and earnings over time.')},
            _search_step(),
        ]
    else:
        middle = [
            {'target': ['a[href$="/admin/business-approvals"]'],
             'title': _('Start with approvals'),
             'text': _('New shops wait here for you to approve or reject them.')},
            {'target': ['a[href$="/admin/zones"]'],
             'title': _('Zones and insights'),
             'text': _('Manage zones and delivery fees, and see which zones, riders and products do best.')},
            _search_step(),
        ]
    return [welcome] + middle + [_settings_step()]


def tour_data():
    role = session.get('role')
    if not session.get('user_id') or role not in ROLES:
        return None
    name = session.get('first_name') or session.get('username') or ''
    return {
        'key': f"{role}:{session.get('user_id')}",
        'autostart': request.endpoint == f'{role}.home',
        'steps': _steps(role, name),
        'text': {
            'of': _('%(n)s of %(total)s'),
            'next': _('Next'),
            'back': _('Back'),
            'skip': _('Skip the tour'),
            'done': _('Let’s go'),
            'label': _('Tour of Mishwar'),
        },
    }


def init_tour(app):
    @app.context_processor
    def _inject_tour():
        return {'tour_data': tour_data}
