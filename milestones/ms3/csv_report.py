# CSV downloads for the report pages.
#
# A report page answers ?format=csv with the same rows it shows, from the same
# Milestone 2 call and the same filters (day, period), so a download never
# disagrees with the page. Pages with two tables pick one with &table=...
#
#   if wants_csv():
#       return csv_response('daily-revenue-2026-11-28', [(_('Zone'), 'zone_name'), ...], rows)
#
# In a template, csv_button() (templates/_ui.html) links to csv_url().

import csv
import io
from datetime import date, datetime, time
from decimal import Decimal

from flask import Response, request, url_for

# Excel opens a UTF-8 file as Arabic only when the file starts with this mark
BOM = '﻿'

# A text cell starting with one of these runs as a formula in Excel, so names
# typed by users ("=HYPERLINK(...)") are written with a leading apostrophe.
FORMULA_START = ('=', '+', '-', '@', '\t', '\r')


def wants_csv(table=None):
    """True when this request asks for the CSV of the page (or of one of its tables)."""
    if request.args.get('format') != 'csv':
        return False
    return table is None or request.args.get('table') == table


def csv_url(table=None):
    """This page's address, with the same filters, asking for the CSV."""
    args = {k: v for k, v in request.args.items() if k not in ('format', 'table')}
    args['format'] = 'csv'
    if table:
        args['table'] = table
    return url_for(request.endpoint, **(request.view_args or {}), **args)


def _cell(value):
    if value is None:
        return ''
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d %H:%M')
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, 'f')
    if isinstance(value, (int, float)):
        return value
    text = str(value)
    return "'" + text if text.startswith(FORMULA_START) else text


def csv_response(name, columns, rows):
    """A CSV download. columns: [(header, key or function of the row), ...]."""
    out = io.StringIO()
    out.write(BOM)
    writer = csv.writer(out)
    writer.writerow([str(header) for header, _ in columns])
    for row in rows:
        writer.writerow([
            _cell(get(row) if callable(get) else row.get(get))
            for _, get in columns
        ])
    filename = 'mishwar-' + ''.join(c if c.isalnum() or c in '-_' else '-' for c in name) + '.csv'
    return Response(
        out.getvalue().encode('utf-8'),
        mimetype='text/csv',
        headers={
            'Content-Disposition': f'attachment; filename="{filename}"',
            'Cache-Control': 'no-store',
        },
    )


def init_csv(app):
    app.add_template_global(csv_url, 'csv_url')
