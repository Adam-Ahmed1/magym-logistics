"""Photos for businesses and products, chosen by rules.

The database stores no pictures (its schema is the Milestone 2 one), so a photo
is picked from what the database already knows, first match wins:

  product   1. a dish word in its name ("Koshary Large" -> koshary)
            2. its category ("Desserts" -> oriental sweets)
  business  1. a word in its name ("Cairo Grill" -> grill)
            2. its food category (Restaurant.food_category)
            3. the category most of its products are in
            4. its cuisine, then its type (pharmacy)

No match means no photo: the page keeps the coloured letter tile. The facts come
from two helper views in Team_44.sql (h_BusinessPictureKeys, h_ProductPictureKeys),
read once per request. The photos are in static/img/food (see CREDITS.txt there).

Templates:  {% set photo = business_photo(b.business_id) %}  /  product_photo(p.product_id)
"""
from flask import g, url_for

import db

# Words are matched in lower case, English and Arabic. Order matters: the first
# match wins, so "Kofta Sandwich" is a sandwich before it is a grill.
DISH_WORDS = [
    (('koshary', 'koshari', 'kushari', 'كشري'), 'koshary'),
    (('pizza', 'بيتزا'), 'pizza'),
    (('sushi', 'maki', 'سوشي'), 'sushi'),
    (('tiramisu', 'تيراميسو'), 'tiramisu'),
    (('ice cream', 'gelato', 'آيس كريم', 'ايس كريم'), 'ice-cream'),
    (('rice pudding', 'roz bel laban', 'رز باللبن', 'أرز باللبن'), 'rice-pudding'),
    (('konafa', 'kunafa', 'kunafeh', 'basbousa', 'baklava', 'كنافة', 'بسبوسة', 'بقلاوة'), 'oriental-sweets'),
    (('soup', 'شوربة'), 'soup'),
    (('sandwich', 'hawawshi', 'burger', 'ساندوتش', 'سندوتش', 'حواوشي'), 'sandwich'),
    (('grill', 'kofta', 'kebab', 'shish', 'مشوي', 'كفتة', 'كباب'), 'grill'),
    (('sanitizer', 'sanitiser', 'mask', 'soap', 'wipes', 'معقم', 'كمامة', 'صابون'), 'hygiene'),
    (('vitamin', 'supplement', 'فيتامين'), 'vitamins'),
    (('panadol', 'aspirin', 'paracetamol', 'ibuprofen', 'brufen', 'بنادول', 'أسبرين', 'اسبرين'), 'pills'),
]

# Extra words that only make sense in a business name
NAME_WORDS = [
    (('pharmacy', 'pharma', 'صيدلية'), 'pharmacy'),
    (('sweet', 'dessert', 'patisserie', 'حلواني', 'حلويات'), 'oriental-sweets'),
    (('sushi',), 'sushi'),
    (('grill', 'مشويات'), 'grill'),
]

CATEGORIES = {
    'main dishes': 'egyptian-meal', 'main dish': 'egyptian-meal', 'egyptian': 'egyptian-meal',
    'desserts': 'oriental-sweets', 'dessert': 'oriental-sweets', 'sweets': 'oriental-sweets',
    'pizza': 'pizza', 'italian': 'pizza',
    'sushi': 'sushi', 'seafood': 'sushi', 'japanese': 'sushi',
    'grill': 'grill', 'grills': 'grill',
    'sandwiches': 'sandwich', 'sandwich': 'sandwich', 'fast food': 'sandwich',
    'soups': 'soup', 'soup': 'soup',
    'painkillers': 'pills', 'medicine': 'pills', 'medicines': 'pills',
    'vitamins': 'vitamins', 'supplements': 'vitamins',
    'hygiene': 'hygiene', 'personal care': 'hygiene',
    'ice cream': 'ice-cream',
    'pharmacy': 'pharmacy',
}


def _from_words(text, table):
    text = ' ' + (text or '').lower() + ' '
    for words, key in table:
        if any(w in text for w in words):
            return key
    return None


def _from_category(value):
    return CATEGORIES.get((value or '').strip().lower())


def _keys():
    """The facts each photo is chosen from, read once per request."""
    if 'picture_keys' not in g:
        try:
            businesses = {r['business_id']: r for r in db.query_all("SELECT * FROM dbo.h_BusinessPictureKeys")}
            products = {r['product_id']: r for r in db.query_all("SELECT * FROM dbo.h_ProductPictureKeys")}
        except Exception as e:
            # Without the helper views the pages still work, with letter tiles
            print(f"Error loading picture keys: {e}")
            businesses, products = {}, {}
        g.picture_keys = (businesses, products)
    return g.picture_keys


def _url(key):
    return url_for('static', filename=f'img/food/{key}.webp') if key else ''


def product_photo(product_id):
    p = _keys()[1].get(product_id)
    if not p:
        return ''
    return _url(_from_words(p['product_name'], DISH_WORDS) or _from_category(p['category']))


def business_photo(business_id):
    b = _keys()[0].get(business_id)
    if not b:
        return ''
    return _url(
        _from_words(b['business_name'], NAME_WORDS + DISH_WORDS)
        or _from_category(b['food_category'])
        or _from_category(b['main_category'])
        or _from_category(b['cuisine_type'])
        or _from_category(b['business_type'])
    )


def business_type(business_id):
    """'Restaurant' or 'Pharmacy', from the same helper view, for pages whose listing
    doesn't include the type (a pharmacy says "products" and shows a pill, not a menu)."""
    b = _keys()[0].get(business_id)
    return b['business_type'] if b else None


def init_media(app):
    app.add_template_global(business_photo, 'business_photo')
    app.add_template_global(product_photo, 'product_photo')
    app.add_template_global(business_type, 'business_type')
