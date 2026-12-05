# Mishwar · MAGYM Logistics

A local delivery marketplace for Cairo: customers order from several restaurants and pharmacies in one checkout, and each shop's part of the order gets its own rider. Built on a SQL Server database, with a Flask website on top.

**Team project · September–December 2026**  
CSEN 501 · Databases I · German University in Cairo · Winter 2026

[Project walkthrough](https://Adam-Ahmed1.github.io/projects/magym-logistics/)

![The Mishwar landing page](docs/mishwar-landing.webp)

## Milestones

The project was built in three milestones, all of them done.

| Milestone | Work | Folder |
| --- | --- | --- |
| 1 | Enhanced Entity–Relationship Diagram (EERD) and relational schema | [`milestones/ms1`](milestones/ms1) |
| 2 | SQL Server database: tables, stored procedures, views and functions | [`milestones/ms2`](milestones/ms2) |
| 3 | Mishwar, the website for customers, partners, riders and admins | [`milestones/ms3`](milestones/ms3) |

## Milestone 3: the Mishwar website

The site was first called MAGYM and is now **Mishwar** (مشوار). It is a Flask app that calls the Milestone 2 procedures, views and functions for every action, so the business rules stay in the database.

- **Four roles, one site.** Customers browse shops, fill a cart, check out and follow each part of their order. Partners run their business and products. Riders go on shift and deliver. Admins approve businesses, manage zones, vouchers and blacklists, and read reports with charts and CSV downloads.
- **English and Egyptian Arabic**, with right-to-left layout in Arabic.
- **Two colour palettes**, each with a day and a night mode, and layouts that work on phones.
- **Extras:** a search palette (Ctrl+K), live order updates, printable receipts, a help assistant called Mishwar Bolt, a first-visit tour, and an installable app with an offline page.

## Overview

Customers build carts from products offered by local businesses. At checkout, an order can split into business-specific suborders. Riders handle delivery, payments belong to the main order, and feedback is associated with individual suborders. Zones organize geographic coverage and delivery fees; vouchers support customer discounts.

The model brings together four user roles—Admin, Partner, Rider, and Customer—and two business types: Restaurant and Pharmacy.

### Design files

- [Complete EERD · PDF](milestones/ms1/eerd.pdf)
- [Relational schema · PDF](milestones/ms1/relational-schema.pdf)
- [Editable EERD · draw.io](milestones/ms1/magym-logistics.drawio)

### Open the editable diagram

Download the `.drawio` file and open it in [diagrams.net](https://app.diagrams.net/)

## Milestone 3 UI: rebuilding the CSS

The site's Tailwind and DaisyUI styles are built ahead of time into `milestones/ms3/static/build/` (`daisy.css` and `tailwind.css`). These files are committed, so running the app needs no Node.js.

If you add or change a Tailwind or DaisyUI class in a template or in `static/*.js`, rebuild before you commit, or the new class will have no style:

```
cd milestones/ms3
npm install          # first time only
npm run build:css
```

Commit the updated files in `static/build/` along with your change. Write class names in full (`btn-success`, not `'btn-' + tone`), because the build only finds classes it can read in the files. Settings are in `tailwind.config.js` (utilities, fonts, colours) and `tailwind.daisy.config.js` (components). Our own styles stay in `static/style.css` and `static/roles.css`, which need no build.

## Milestone 3 UI: English and Egyptian Arabic

The site can be shown in English or Egyptian Arabic (العامية المصرية). The button next to the day/night switch changes the language and remembers the choice in a cookie. Arabic pages are laid out right to left. Numbers use Western digits (125, not ١٢٥) in both languages.

Translations use [Flask-Babel](https://python-babel.github.io/flask-babel/). Install it once with `pip install -r requirements.txt`.

**Making text translatable.** Wrap it in `_()`. Put values in with named placeholders; never build a sentence from pieces, because Arabic word order differs:

```
{{ _('Sign in') }}                               {# template #}
{{ _('Hi, %(name)s', name=first) }}              {# template, with a value #}
flash(_('Your address was updated.'), 'success') # Python: from flask_babel import gettext as _
```

Text defined when a module loads (like `error_codes.py`) uses `lazy_gettext as _l` instead. In a template's `_()` text, write a literal `%` as `%%`.

**Adding the Arabic.** From `milestones/ms3`:

```
pybabel extract -F babel.cfg -k _l -k lazy_gettext -o translations/messages.pot .
pybabel update -i translations/messages.pot -d translations
```

Fill in the empty `msgstr ""` lines in `translations/ar_EG/LC_MESSAGES/messages.po` (any text editor, or [Poedit](https://poedit.net/)). Check entries marked `#, fuzzy`: those are guesses, and they're skipped until you remove the mark. Then:

```
pybabel compile -d translations
```

Commit `messages.po` and `messages.mo` together. Text with no Arabic yet shows in English.

**Layout.** Use direction-neutral Tailwind classes (`ms-`, `me-`, `ps-`, `pe-`, `start-`, `end-`, `text-start`) instead of left/right ones (`ml-`, `mr-`, `pl-`, `left-`, `text-left`), and `rtl:` for things that must flip, such as arrows (`rtl:-scale-x-100`). In CSS, use `margin-inline-start` and similar instead of `margin-left`.
