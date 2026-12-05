"""
The command palette (the K key, or the search button in the top bar): jump to any
page or run an action without hunting through menus. templates/_palette.html
draws it and static/palette.js runs it.

This file only lists what the palette offers for the signed-in role, with the
names in the visitor's language and a few extra words to match on. It reads
nothing from the database; for customers, palette.js adds their latest orders
from /customer/assistant/orders (the help assistant's own endpoint).
"""
from flask import request, session, url_for
from flask_babel import gettext as _

from i18n import current_lang

# (endpoint, name, icon, extra words to match)
PAGES = {
    'customer': [
        ('customer.home', lambda: _('Home'), 'house', 'start dashboard'),
        ('customer.browse', lambda: _('Browse shops'), 'search', 'shops products food restaurants pharmacy'),
        ('customer.favorites', lambda: _('Favorites'), 'heart', 'saved liked'),
        ('customer.orders', lambda: _('My orders'), 'package', 'track history receipt'),
        ('customer.cart', lambda: _('Cart'), 'shopping-cart', 'basket checkout vouchers promo code'),
        ('customer.addresses', lambda: _('Addresses'), 'map-pin', 'location zone deliver'),
        ('customer.cards', lambda: _('Cards'), 'credit-card', 'payment visa wallet'),
    ],
    'partner': [
        ('partner.home', lambda: _('Home'), 'house', 'start dashboard'),
        ('partner.business', lambda: _('My business'), 'store', 'shop hours open close'),
        ('partner.products', lambda: _('My products'), 'layers', 'menu items price stock'),
        ('partner.performance', lambda: _('Performance'), 'gauge', 'sales revenue ratings report'),
    ],
    'rider': [
        ('rider.home', lambda: _('Home'), 'house', 'start dashboard shift'),
        ('rider.deliveries', lambda: _('Active deliveries'), 'navigation', 'pickup deliver orders'),
        ('rider.performance', lambda: _('Performance'), 'gauge', 'earnings ratings report'),
    ],
    'admin': [
        ('admin.home', lambda: _('Home'), 'house', 'start dashboard'),
        ('admin.business_approvals', lambda: _('Business approvals'), 'clipboard-check', 'pending applications approve reject'),
        ('admin.business_management', lambda: _('Business management'), 'store', 'suspend reinstate shops'),
        ('admin.admin_management', lambda: _('Admin management'), 'shield-check', 'create admin zone admin'),
        ('admin.voucher_management', lambda: _('Voucher management'), 'ticket', 'issue promo code discount'),
        ('admin.customer_blacklist', lambda: _('Customer blacklist'), 'ban', 'block restore customers'),
        ('admin.zones', lambda: _('Zones'), 'map', 'delivery fee area'),
        ('admin.zone_comparison', lambda: _('Zone comparison'), 'radar', 'compare best worst'),
        ('admin.daily_revenue', lambda: _('Revenue of a day'), 'banknote', 'money income report'),
        ('admin.riders', lambda: _('Riders'), 'bike', 'best worst ratings'),
        ('admin.market', lambda: _('Market'), 'tag', 'best sellers products businesses'),
    ],
}


def _item(group, label, icon, url=None, action=None, words='', sub=''):
    return {'group': group, 'label': label, 'icon': icon, 'url': url, 'action': action,
            'words': words, 'sub': sub}


def palette_data():
    role = session.get('role') if session.get('user_id') else None
    here = request.full_path.rstrip('?')
    arabic = current_lang() == 'ar'
    pages, actions = _('Pages'), _('Actions')
    items = []

    if role in PAGES:
        for endpoint, name, icon, words in PAGES[role]:
            # hidden for a Zone Admin, like everywhere else (3.2.a)
            if endpoint == 'admin.admin_management' and session.get('admin_role') != 'Super Admin':
                continue
            items.append(_item(pages, name(), icon, url=url_for(endpoint), words=words))
    else:
        items += [
            _item(pages, _('Home'), 'house', url=url_for('landing'), words='start landing'),
            _item(pages, _('How it works'), 'route', url=url_for('landing') + '#how', words='steps'),
            _item(pages, _('Where we deliver'), 'map', url=url_for('landing') + '#zones', words='zones areas'),
            _item(pages, _('Create an account'), 'user-plus', url=url_for('landing') + '#get-started', words='sign up register join'),
            _item(pages, _('Sign in as a customer'), 'shopping-bag', url=url_for('auth.login', role='customer'), words='log in login'),
            _item(pages, _('Sign in as a shop partner'), 'store', url=url_for('auth.login', role='partner'), words='log in login business'),
            _item(pages, _('Sign in as a rider'), 'bike', url=url_for('auth.login', role='rider'), words='log in login driver'),
            _item(pages, _('Staff (admin)'), 'shield-check', url=url_for('auth.login', role='admin'), words='log in login admin'),
        ]

    if role == 'customer':
        items.append(_item(actions, _('Ask Mishwar Bolt'), 'message-circle', action='assistant',
                           words='help assistant chat support bot bolt complaint problem vouchers track cancel rate '
                                 'مساعد مساعدة شات دعم شكوى مشكلة'))
    items += [
        _item(actions, _('Switch between day and night mode'), 'moon', action='theme', words='dark light theme'),
        _item(actions, _('Cream & pistachio colours'), 'sparkles', action='palette:cream', words='theme colors palette'),
        _item(actions, _('Navy & saffron colours'), 'sparkles', action='palette:classic', words='theme colors palette'),
        _item(actions, _('Switch to English') if arabic else _('Switch to Egyptian Arabic'),
              'languages', url=url_for('lang.set_language', code='en' if arabic else 'ar', next=here),
              words='language arabic english عربي انجليزي'),
    ]
    if role:
        items += [
            _item(actions, _('Take the tour'), 'route', url=url_for(f'{role}.home') + '?tour=1',
                  words='help guide intro tutorial welcome'),
            _item(actions, _('Change password'), 'lock', url=url_for('auth.change_password'), words='security account'),
            _item(actions, _('Log out'), 'log-out', url=url_for('auth.logout'), words='sign out exit'),
        ]

    return {
        'items': items,
        'role': role,
        'orders_url': url_for('customer.assistant_orders') if role == 'customer' else None,
        'browse_url': url_for('customer.browse') if role == 'customer' else None,
        'text': {
            'recent': _('Recent'),
            'best': _('Best matches'),
            'orders': _('Your latest orders'),
            'install': _('Install Mishwar as an app'),
            'search': _('Search shops and products for “%(q)s”'),
            'none': _('Nothing matches “%(q)s”.'),
        },
    }


def init_palette(app):
    @app.context_processor
    def _inject_palette():
        return {'palette_data': palette_data}
