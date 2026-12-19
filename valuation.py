"""
Feature engineering shared by training (train_model.py) and serving (application.py),
so the model always sees exactly the same columns in both places.

The inspection inputs mirror a PakWheels CarSure report: the eight section scores it
prints as percentages, the 16-point body-frame accident checklist, and the handful of
line items that move a price on their own (paint, service record, overhaul, CNG).
"""

import json
import os

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin, clone

from inspection_items import all_section_scores
from pk_catalog import CURRENT_YEAR, find_car

# Measured from the market data by train_model.py. Until it exists, the formulas
# below are used — they are the same shape, just not yet fitted.
TYPICAL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models', 'typical_profile.json')
_measured = None


def measured_typical():
    """What cars of each age actually look like on the market (or None before training)."""
    global _measured
    if _measured is None:
        try:
            with open(TYPICAL_PATH, encoding='utf-8') as f:
                _measured = json.load(f)
        except (OSError, ValueError):
            _measured = {}
    return _measured


def _from_curve(curve, age, default):
    if not curve:
        return default
    ages = sorted(int(a) for a in curve)
    age = min(max(age, ages[0]), ages[-1])
    return curve.get(str(age), default)


def mileage_class(body_type=None, assembly=None):
    if body_type in ('Pickup', 'Van'):
        return 'utility'
    if assembly == 'Imported':
        return 'imported'
    return 'standard'

# (column, label on the inspection sheet, how much 10 points of it moves the price)
SECTIONS = [
    ('engine_pct', 'Engine / transmission / clutch', 0.045),
    ('exterior_pct', 'Exterior & body', 0.050),
    ('suspension_pct', 'Suspension / steering', 0.018),
    ('interior_pct', 'Interior', 0.015),
    ('brakes_pct', 'Brakes', 0.010),
    ('ac_pct', 'AC / heater', 0.010),
    ('electrical_pct', 'Electrical & electronics', 0.008),
    ('tyres_pct', 'Tyres', 0.008),
]
SECTION_KEYS = [key for key, _, _ in SECTIONS]
SECTION_LABELS = {key: label for key, label, _ in SECTIONS}
SECTION_WEIGHTS = {key: weight for key, _, weight in SECTIONS}

ACCIDENT_POINTS_MAX = 16  # the body-frame checklist on the report has 16 points

# Faults a Pakistani buyer discounts far beyond their share of a section average:
# a smoking engine, a gearbox that slips, or a dashboard full of fault codes.
CRITICAL_FAULTS = {
    'engine_blow': ('engine_blow', ('Present', 'Slight')),
    'gearbox_slipping': ('td_gear_shifting', ('Slipping',)),
    'computer_errors': ('computer_check', ('Errors Found',)),
}

# What the car has been used for and what paperwork comes with it. None of these shows on
# an inspection sheet, and every one of them moves the price a Pakistani buyer pays: an
# ex-taxi, a car on an open letter, a flooded car from Karachi's monsoon, rust, a warranty.
HISTORY_KEYS = ['usage_type', 'documents', 'flood_damage', 'rust', 'modified', 'warranty',
                'token_tax', 'keys']

CATEGORICAL = [
    'make', 'model', 'variant', 'body_type', 'fuel_type', 'transmission', 'assembly',
    'city', 'registered_in', 'color', 'owners', 'paint_status', 'service_history',
    'engine_overhauled', 'cng_fitted', 'engine_blow', 'gearbox_slipping', 'computer_errors',
] + HISTORY_KEYS + ['retention_class']
NUMERIC = ['age', 'mileage', 'engine_cc', 'log_ref_price', 'accident_points'] + SECTION_KEYS
FEATURES = CATEGORICAL + NUMERIC

# What a "normal" used car looks like — the baseline each factor in the price
# breakdown is measured against. Location and colour are neutral; everything else
# depends on age, because a 20-year-old car is normally on its third owner with a
# repainted panel or two, and pricing it like a 3-year-old car inflates the estimate.
TYPICAL = {
    'city': 'Karachi', 'registered_in': 'Punjab', 'color': 'Silver', 'owners': '2nd Owner',
    'paint_status': 'Few Pieces Touchup', 'service_history': 'Partial Record',
    'engine_overhauled': 'No', 'cng_fitted': 'No',
    'engine_blow': 'No', 'gearbox_slipping': 'No', 'computer_errors': 'No',
    'usage_type': 'Private', 'documents': 'Complete original file', 'flood_damage': 'No',
    'rust': 'None', 'modified': 'Stock', 'warranty': 'No', 'token_tax': 'Paid up to date',
    'keys': 'Two keys',
}


def typical_profile(age):
    """The ownership and body history a car of this age normally carries."""
    age = max(0, int(age))
    measured = measured_typical().get('profile', {})
    profile = {
        **TYPICAL,
        'owners': '1st Owner' if age < 6 else '2nd Owner' if age < 15 else '3rd Owner',
        'paint_status': ('Total Genuine' if age < 3 else
                         'Few Pieces Touchup' if age < 15 else 'Partial Repaint'),
        'service_history': ('Full Dealer Record' if age < 3 else
                            'Partial Record' if age < 20 else 'No Record'),
        'engine_overhauled': 'No',
        'cng_fitted': 'No',
        'engine_blow': 'No',
        'gearbox_slipping': 'No',
        'computer_errors': 'No',
        'accident_points': 0 if age < 10 else 1 if age < 30 else 2,
    }
    for key, curve in measured.items():
        value = _from_curve(curve, age, profile.get(key))
        if value is not None:
            profile[key] = int(value) if key == 'accident_points' else value
    return profile

CHOICES = {
    'engine_blow': ['No', 'Yes'],
    'gearbox_slipping': ['No', 'Yes'],
    'computer_errors': ['No', 'Yes'],
    'owners': ['1st Owner', '2nd Owner', '3rd Owner', '4th+ Owner'],
    'paint_status': ['Total Genuine', 'Few Pieces Touchup', 'Partial Repaint', 'Full Repaint'],
    'service_history': ['Full Dealer Record', 'Partial Record', 'No Record'],
    'engine_overhauled': ['No', 'Yes'],
    'cng_fitted': ['No', 'Yes'],
    'usage_type': ['Private', 'Rent a car', 'Taxi / ride-hailing'],
    'documents': ['Complete original file', 'Duplicate file / papers missing', 'Open letter'],
    'flood_damage': ['No', 'Yes'],
    'rust': ['None', 'Surface rust', 'Heavy rust'],
    'modified': ['Stock', 'Minor (alloys, lights)', 'Heavily modified'],
    'warranty': ['No', 'Yes'],
    'token_tax': ['Paid up to date', 'Pending'],
    'keys': ['Two keys', 'One key'],
}

# A car that has never been inspected still needs sensible numbers: these are what a
# car of a given age normally scores.
def raw_typical_section(age, key='engine_pct'):
    """The shape of section scores by age — used to build the market data."""
    base = 98 - 1.9 * max(age, 0)
    if key == 'exterior_pct':
        base -= 0.9 * max(age, 0)      # paint and panels age fastest
    if key in ('tyres_pct', 'suspension_pct'):
        base -= 0.4 * max(age, 0)
    if key in ('electrical_pct', 'brakes_pct'):
        base += 0.6 * max(age, 0)      # these are repaired rather than left broken
    return int(np.clip(round(base), 35, 99))


def typical_section(age, key='engine_pct'):
    """What this section scores on a typical car of this age, as measured on the market.

    The offset is fitted during training: taking the median of every input separately
    describes a car that is slightly better than the median car (a few unlucky cars
    drag prices down more than the lucky ones lift them), so the curve is nudged until
    a valuation with nothing filled in matches what that car actually sells for.
    """
    age = int(max(age, 0))
    measured = measured_typical().get('sections', {}).get(key)
    base = _from_curve(measured, age, None) if measured else None
    if base is None:
        base = raw_typical_section(age, key)
    offset = _from_curve(measured_typical().get('section_offset', {}), age, 0) or 0
    return int(np.clip(round(base - offset), 5, 99))


def typical_mileage(age, body_type=None, assembly=None):
    """Odometer reading a car of this age normally shows."""
    measured = measured_typical().get('mileage', {}).get(mileage_class(body_type, assembly))
    if measured:
        return int(round(_from_curve(measured, int(max(age, 0)), 13000 * max(age, 1)), -3))
    factor = 1.4 if body_type in ('Pickup', 'Van') else 0.8 if assembly == 'Imported' else 1.0
    return int(round(13000 * max(age, 0.3) * factor, -3))


# Weights fitted to four real CarSure sheets (a 2014 Hilux, a 2021 Yaris, a 2007 Alto
# and a 2019 City) so our figure lands within ~0.3 of the rating each one prints. It is
# an approximation of PakWheels' own formula, not the formula itself — when a report
# states its rating, the app shows that number instead of this one.
# A CarSure sheet's overall rating behaves like the average of every line item on it, not
# of the eight section percentages — so a section's weight is simply how many items it
# contains, and Interior with its forty-two checks counts for far more than Brakes with
# five. On top of that a repaired frame point costs about a quarter of a point, which is
# what drags a car with tidy sections and a bent chassis down to 2.4/10.
#
# Measured against eight real sheets (ratings 2.4 to 8.4) this lands within 0.5 of every
# one of them; the section weights come from the checklist itself rather than being fitted,
# so only the two accident terms are tuned. When the sheet is in front of us we print its
# own number anyway — this is for the people filling the form in by hand.
RATING_WEIGHTS = {'engine_pct': 26, 'brakes_pct': 5, 'suspension_pct': 19, 'interior_pct': 42,
                  'ac_pct': 7, 'electrical_pct': 13, 'exterior_pct': 20, 'tyres_pct': 4}
RATING_PER_FRAME_POINT = -0.269
RATING_OFFSET = -0.435


def overall_rating(sections, accident_points=0):
    """Our estimate of the 'Overall Rating x/10' a CarSure sheet prints."""
    total = sum(RATING_WEIGHTS.values())
    score = sum(sections[k] * RATING_WEIGHTS[k] for k in RATING_WEIGHTS) / total / 10
    score += RATING_PER_FRAME_POINT * (accident_points or 0) + RATING_OFFSET
    return round(min(10.0, max(0.0, score)), 1)


class RelativeToNewPrice(BaseEstimator, RegressorMixin):
    """Learns what share of its new price a car keeps, instead of the raw rupee amount.

    Every prediction is anchored to that car's own new (or new-equivalent) price, so a
    1995 Corolla is priced off a 1995 Corolla — not smoothed towards the crowd of
    5-year-old cars that dominate the data.
    """

    def __init__(self, estimator=None):
        self.estimator = estimator

    def fit(self, X, y):
        self.estimator_ = clone(self.estimator)
        self.estimator_.fit(X, np.log(np.asarray(y, dtype=float)) - X['log_ref_price'].to_numpy())
        return self

    def predict(self, X):
        return np.exp(self.estimator_.predict(X) + X['log_ref_price'].to_numpy())


def prepare(df):
    """Add derived columns (age, catalog reference price) to raw listing rows."""
    df = df.copy()
    df['age'] = CURRENT_YEAR - df['year'].astype(int)
    refs, classes = {}, {}
    for key in df[['make', 'model', 'variant']].drop_duplicates().itertuples(index=False):
        car = find_car(*key)
        refs[tuple(key)] = car['ref_price'] if car else np.nan
        # how this brand holds its value (strong / medium / chinese / luxury / ev) — from the
        # catalog, never from prices, so the model knows a Toyota from a BMW before it looks
        classes[tuple(key)] = car['retention_class'] if car else 'medium'
    keys = list(zip(df['make'], df['model'], df['variant']))
    df['log_ref_price'] = np.log([refs[k] for k in keys])
    df['retention_class'] = [classes[k] for k in keys]
    for key, default in TYPICAL.items():          # listings saved before a field existed
        if key not in df.columns:
            df[key] = default
    for col in CATEGORICAL:
        df[col] = df[col].astype(str)
    return df[FEATURES]


def quick_to_sections(answers, age):
    """The plain questions, scored. Imported late — quick_check reads our curves."""
    from quick_check import to_sections
    return to_sections(answers, age)


def auction_to_sections(sheet, age):
    """A Japanese auction sheet's grades, scored. Imported late, as above."""
    from auction_sheet import sections_from_grade
    return sections_from_grade(sheet.get('grade'), sheet.get('interior'),
                               sheet.get('damages') or [], age)


def listing_from_input(data):
    """Turn an API payload into a single fully-populated listing row."""
    car = find_car(data.get('make'), data.get('model'), data.get('variant'))
    if car is None:
        raise ValueError('Unknown make / model / variant.')
    year = int(data['year'])
    if not car['year_from'] <= year <= min(car['year_to'], CURRENT_YEAR):
        raise ValueError(f"{car['model']} {car['variant']} was sold from {car['year_from']} to {car['year_to']}.")
    age = CURRENT_YEAR - year
    mileage = data.get('mileage')
    mileage = (typical_mileage(age, car['body_type'], car['assembly'])
               if mileage in (None, '') else int(mileage))
    if mileage < 0 or mileage > 1_500_000:
        raise ValueError('Mileage must be between 0 and 1,500,000 km.')

    row = {
        'make': car['make'], 'model': car['model'], 'variant': car['variant'], 'year': year,
        'mileage': mileage, 'body_type': car['body_type'], 'engine_cc': car['engine_cc'],
        'fuel_type': car['fuel_type'], 'transmission': car['transmission'], 'assembly': car['assembly'],
    }
    # Someone with no inspection report answers ten plain questions instead; those answers
    # stand in for the sections and for the faults a sheet would have flagged.
    quick_sections, quick_extras = {}, {}
    if data.get('quick'):
        quick_sections, quick_extras = quick_to_sections(data['quick'], age)

    # An imported car usually arrives with its Japanese auction sheet instead. Its grades
    # say more about the body than any questionnaire could, so they win over the answers.
    if (data.get('auction') or {}).get('grade'):
        auction_sections, auction_points = auction_to_sections(data['auction'], age)
        quick_sections = {**quick_sections, **auction_sections}
        quick_extras = {**quick_extras, 'accident_points': auction_points}

    profile = typical_profile(age)
    for key in TYPICAL:
        row[key] = data.get(key) or quick_extras.get(key) or profile[key]
    # the checklist answers these three directly
    items = data.get('items') or {}
    for field, (item_key, bad_options) in CRITICAL_FAULTS.items():
        if item_key in items:
            row[field] = 'Yes' if items[item_key] in bad_options else 'No'
        else:
            row[field] = data.get(field) or quick_extras.get(field) or 'No'
    for key, allowed in CHOICES.items():
        if row.get(key) not in allowed:
            raise ValueError(f'Invalid value for {key}: {row.get(key)}')
    # a warranty only exists on a nearly new car
    if age > 5:
        row['warranty'] = 'No'

    # A filled-in checklist scores its own sections, exactly as a CarSure sheet does.
    # An explicit percentage (from an uploaded sheet) always wins over our arithmetic.
    checklist = {**(data.get('items') or {}),
                 **{f'panel_{k}': v for k, v in (data.get('panels') or {}).items()}}
    from_items = all_section_scores(checklist, fill_defaults=True) if checklist else {}

    for key in SECTION_KEYS:
        value = data.get(key)
        if value in (None, ''):
            value = from_items.get(key)
        if value in (None, ''):
            value = quick_sections.get(key)
        value = typical_section(age, key) if value in (None, '') else float(value)
        if not 0 <= value <= 100:
            raise ValueError(f'{SECTION_LABELS[key]} must be a percentage between 0 and 100.')
        row[key] = round(value, 1)

    points = data.get('accident_points')
    if points in (None, '') and 'accident_points' in quick_extras:
        points = quick_extras['accident_points']
    points = profile['accident_points'] if points in (None, '') else int(points)
    if not 0 <= points <= ACCIDENT_POINTS_MAX:
        raise ValueError(f'Accident checklist points must be between 0 and {ACCIDENT_POINTS_MAX}.')
    row['accident_points'] = points

    return row, car
