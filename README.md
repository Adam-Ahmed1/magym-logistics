# MAGYM Logistics

A database design project for a local delivery and fulfillment platform connecting customers, restaurants, pharmacies, and riders.

**Ongoing team project · September 2026–present**  
CSEN 501 · Databases I · German University in Cairo · Winter 2026

[Project walkthrough](https://Adam-Ahmed1.github.io/projects/magym-logistics/)

## Project progress

The project is developed collaboratively across **three distinct milestones** and is still under development. This repository currently contains the Milestone 1 design artifacts and Milestone 2 TSQL implementation.

| Milestone | Work | Repository status |
| --- | --- | --- |
| 1 | Enhanced Entity–Relationship Diagram (EERD) and relational schema | Done |
| 2 | TSQL Procedures, Views, and Functions for added features | Done |
| 3 | UI | Incomplete |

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
