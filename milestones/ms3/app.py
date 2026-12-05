from flask import Flask, render_template, request, redirect
from werkzeug.exceptions import HTTPException
from config import Config
from i18n import init_i18n
from landing_data import landing_data
from media import init_media
from csv_report import init_csv
from command_palette import init_palette
from tour import init_tour
from pwa import init_pwa

from auth import auth_bp, signed_in_home
from blueprints.admin import admin_bp
from blueprints.partner import partner_bp
from blueprints.rider import rider_bp
from blueprints.customer import customer_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # English / Egyptian Arabic: _() in templates, /lang/<code>, <html dir> (see i18n.py)
    init_i18n(app)

    # Photos for businesses and products, chosen by rules (see media.py)
    init_media(app)

    # CSV downloads of the report pages: ?format=csv (see csv_report.py)
    init_csv(app)

    # The command palette, Ctrl+K: pages and actions for each role (see command_palette.py)
    init_palette(app)

    # The first-visit tour of each role's home page (see tour.py)
    init_tour(app)

    # Install as an app: manifest, service worker and offline page (see pwa.py)
    init_pwa(app)

    # Register authentication blueprint at root level (/login, /register, /logout)
    app.register_blueprint(auth_bp)

    # Register role-specific blueprints with their respective URL prefixes
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(partner_bp, url_prefix='/partner')
    app.register_blueprint(rider_bp, url_prefix='/rider')
    app.register_blueprint(customer_bp, url_prefix='/customer')

    # The landing page shows live, read-only facts (zones, shops, a real basket).
    # landing_data() never raises: without a database the page still renders.
    # Someone already signed in goes straight to their own home page instead.
    @app.route('/')
    def landing():
        home = signed_in_home()
        if home:
            return redirect(home)
        return render_template('landing.html', **landing_data())

    # Error pages (templates/error.html): a page that doesn't exist gets a 404 with
    # links back home; an unexpected error gets a friendly page instead of a raw
    # traceback (3.1.a). The full traceback still goes to the terminal.
    @app.errorhandler(404)
    def page_not_found(e):
        return render_template('error.html', code=404), 404

    @app.errorhandler(Exception)
    def unexpected_error(e):
        if isinstance(e, HTTPException):
            return e    # 405 and the like keep Flask's own response
        app.logger.exception('Unexpected error on %s', request.path)
        try:
            return render_template('error.html', code=500), 500
        except Exception:
            return 'Something went wrong. Please try again.', 500

    return app


app = create_app()

if __name__ == '__main__':
    app.run(debug=True, port=5000)
