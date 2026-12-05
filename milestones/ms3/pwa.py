"""
Install Mishwar as an app (a Progressive Web App): the web app manifest, the
service worker and the offline page. See static/sw.js for what is cached
(only /static/ files and the offline page: never anyone's pages).

The service worker has to be served from the site's root (/sw.js) to look after
every page, so it gets its own route instead of /static/sw.js.
Browsers only allow this on https:// or on localhost.
"""
import json
import os

from flask import make_response, render_template, send_from_directory
from flask_babel import gettext as _

from i18n import current_lang


def init_pwa(app):
    @app.route('/manifest.webmanifest')
    def web_manifest():
        # static/manifest.webmanifest, with its words in the visitor's language, so the
        # app is installed as مشوار from the Arabic site
        with open(os.path.join(app.static_folder, 'manifest.webmanifest'), encoding='utf-8') as f:
            m = json.load(f)
        ar = current_lang() == 'ar'
        m['lang'], m['dir'] = ('ar', 'rtl') if ar else ('en', 'ltr')
        m['name'] = m['short_name'] = _('Mishwar')
        m['description'] = _('Many shops, one basket: local delivery in Cairo.')
        names = {'/customer/orders': _('My orders'), '/customer/browse': _('Browse shops')}
        for s in m.get('shortcuts', []):
            s['name'] = names.get(s['url'], s['name'])
        res = make_response(json.dumps(m, ensure_ascii=False, indent=4))
        res.mimetype = 'application/manifest+json'
        res.headers['Cache-Control'] = 'no-cache'
        res.headers['Vary'] = 'Cookie'
        return res

    @app.route('/sw.js')
    def service_worker():
        res = send_from_directory(app.static_folder, 'sw.js', mimetype='application/javascript')
        res.headers['Cache-Control'] = 'no-cache'
        return res

    @app.route('/offline')
    def offline():
        # in both languages: it is saved once and shown whatever the language is later
        res = make_response(render_template('offline.html'))
        res.headers['Cache-Control'] = 'no-cache'
        return res
