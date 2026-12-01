"""Read-only facts for the public landing page. Everything here is safe to show a visitor
who is not signed in. If the database is unreachable the page still renders, it just
leaves out the sections that need data."""
from collections import defaultdict

import db


def _money(v):
    return float(v or 0)


def landing_data():
    data = {'zones': [], 'shops': [], 'example': None, 'cuisines': [], 'pharmacy_types': [], 'highlights': []}
    try:
        zones = db.query_all("""
            SELECT z.zone_id, z.zone_name, z.delivery_fee, p.delivery_count, p.avg_tracking_time
            FROM dbo.h_ZoneList z
            LEFT JOIN dbo.ZoneDeliveryPerformance p ON p.zone_id = z.zone_id
            ORDER BY z.delivery_fee, z.zone_name""")
        shops = db.query_all("""
            SELECT b.business_id, b.zone_id, d.business_name, d.description, d.zone_name, d.is_open_now,
                   d.opening_hour, d.closing_hour, d.expected_delivery_time, d.avg_rating, d.number_of_ratings,
                   rr.cuisine_type, rr.food_category, ph.pharmacy_type,
                   CASE WHEN rr.business_id IS NOT NULL THEN 'Restaurant' ELSE 'Pharmacy' END AS business_type
            FROM dbo.Business b
            CROSS APPLY dbo.h_BusinessDetails(b.business_id) d
            LEFT JOIN dbo.Restaurant rr ON rr.business_id = b.business_id
            LEFT JOIN dbo.Pharmacy ph ON ph.business_id = b.business_id
            WHERE b.status = 'Active'
            ORDER BY d.is_open_now DESC, d.avg_rating DESC, b.business_id""")
        products = db.query_all("""
            SELECT p.business_id, p.name, p.price, p.discount_amount
            FROM dbo.Product p
            JOIN dbo.Business b ON b.business_id = p.business_id
            WHERE b.status = 'Active' AND p.is_available = 1
            ORDER BY p.business_id, p.discount_amount DESC, p.price DESC""")
    except Exception as e:  # the landing page must never fail because of the database
        print(f"Landing data unavailable: {e}")
        return data

    shops_by_zone = defaultdict(list)
    for s in shops:
        shops_by_zone[s['zone_id']].append(s)
    for z in zones:
        z['shop_count'] = len(shops_by_zone[z['zone_id']])
    data['zones'] = zones
    data['shops'] = shops
    data['cuisines'] = sorted({s['cuisine_type'] for s in shops if s['cuisine_type']})
    data['pharmacy_types'] = sorted({s['pharmacy_type'] for s in shops if s['pharmacy_type']})

    items_by_shop = defaultdict(list)
    for p in products:
        items_by_shop[p['business_id']].append(p)

    # The hero's rotating line: each active shop's signature item (its most expensive
    # available product), open shops first, at most six.
    data['highlights'] = [
        {'name': max(items_by_shop[s['business_id']], key=lambda p: p['price'])['name'],
         'shop': s['business_name']}
        for s in shops if items_by_shop[s['business_id']]
    ][:6]

    # A real basket for "how an order moves": two shops in the same zone, preferably a
    # restaurant and a pharmacy, with two items from the first and one from the second.
    best = None
    for z in zones:
        candidates = [s for s in shops_by_zone[z['zone_id']] if items_by_shop[s['business_id']]]
        if len(candidates) < 2:
            continue
        candidates.sort(key=lambda s: (s['business_type'] != 'Restaurant', not s['is_open_now']))
        pair = candidates[:1] + [next((s for s in candidates[1:] if s['business_type'] != candidates[0]['business_type']), candidates[1])]
        score = (len({s['business_type'] for s in pair}), len(candidates))
        if best is None or score > best[0]:
            best = (score, z, pair)
    if best:
        _, z, pair = best
        fee = _money(z['delivery_fee'])
        parts = []
        for i, shop in enumerate(pair):
            items = [{'name': p['name'], 'price': _money(p['price']),
                      'final': _money(p['price']) - _money(p['discount_amount'])}
                     for p in items_by_shop[shop['business_id']][:2 if i == 0 else 1]]
            parts.append({'shop': shop, 'items': items, 'fee': fee,
                          'subtotal': sum(it['final'] for it in items)})
        data['example'] = {
            'zone': z, 'parts': parts, 'fee': fee,
            'items_total': sum(p['subtotal'] for p in parts),
            'total': sum(p['subtotal'] for p in parts) + fee * len(parts),
        }
    return data
