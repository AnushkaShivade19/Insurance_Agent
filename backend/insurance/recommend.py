"""Policy recommendation. Eligibility is plain code; the language model only explains the result."""
from decimal import Decimal

from .models import InsuranceProduct

FARM_WORDS = ('farm', 'kisan', 'agri', 'crop', 'cultivat', 'kheti', 'shet')
ANIMAL_WORDS = ('dairy', 'cattle', 'buffalo', 'cow', 'goat', 'livestock', 'pashu', 'poultry')
BUSINESS_WORDS = ('shop', 'business', 'trader', 'store', 'dukan')
AFFORDABLE_SHARE = Decimal('0.10')  # premium above this share of yearly income is flagged


def recommend(age=None, occupation='', annual_income=None, owns_vehicle=None,
              owns_livestock=None, has_dependents=None, need='', limit=3):
    """Return up to `limit` eligible products with the reasons, best first."""
    products = InsuranceProduct.objects.filter(is_active=True)
    if age is not None:
        products = products.filter(min_entry_age__lte=age, max_entry_age__gte=age)

    occupation = (occupation or '').lower()
    need = (need or '').upper()
    income = Decimal(str(annual_income)) if annual_income else None
    results = []
    for product in products:
        score, reasons, codes = 0, [], []

        def add(points, code, reason):
            nonlocal score
            score += points
            codes.append(code)
            reasons.append(reason)

        kind = product.product_type
        if need and kind == need:
            add(5, "asked", "You asked for this kind of cover")
        if kind == 'CROP' and any(w in occupation for w in FARM_WORDS):
            add(3, "farm", "You farm, so crop loss is a main risk")
        if kind == 'LIVESTOCK' and (owns_livestock or any(w in occupation for w in ANIMAL_WORDS)):
            add(3, "animals", "You keep animals")
        if kind == 'VEHICLE' and owns_vehicle:
            add(3, "vehicle", "You own a vehicle")
        if kind == 'PROPERTY' and any(w in occupation for w in BUSINESS_WORDS):
            add(2, "business", "You run a shop or business")
        if kind == 'HEALTH':
            add(2, "hospital", "Hospital bills are a common cause of debt")
        if kind == 'LIFE' and has_dependents:
            add(3, "family", "Your family depends on your income")
        if kind == 'VEHICLE' and owns_vehicle is False:
            continue
        if income:
            if product.base_premium <= income * AFFORDABLE_SHARE:
                score += 1
            else:
                score -= 2
                codes.append("pricey")
                reasons.append("The premium is high for this income")
        if score > 0:
            results.append((score, product, reasons, codes))

    results.sort(key=lambda r: (-r[0], r[1].base_premium, r[1].pk))
    return [
        {
            'id': product.pk,
            'name': product.name,
            'type': product.product_type,
            'type_label': product.get_product_type_display(),
            'premium': f"{product.base_premium:,.0f}",
            'coverage': f"{product.coverage_amount:,.0f}" if product.coverage_amount else '',
            'age_range': f"{product.min_entry_age}-{product.max_entry_age}",
            'description': product.description,
            'features': [f.strip() for f in product.key_features.splitlines() if f.strip()],
            'reasons': reasons,
            'reason_codes': codes,  # the app shows these in the customer's language
        }
        for score, product, reasons, codes in results[:limit]
    ]
