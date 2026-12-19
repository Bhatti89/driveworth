"""
Real prices, collected from the people who use the site.

We have no dealer network and no licence to anyone's listings, so the model is built on a
simulation calibrated to published ex-factory prices. That gets the shape of the market
right and the level roughly right. What it cannot know is that, say, Alto VXL keeps its
value better in 2026 than the curve suggests.

So we ask. Anyone who has just sold, bought or advertised a car can tell us what it
actually went for, and every one of those numbers nudges that model's prices toward
reality. One person's figure changes almost nothing; fifty change a lot. That is the whole
mechanism — no scraping, no contacts, no licence, just users helping each other.

The file is plain CSV so it can be read, corrected or thrown away by hand.
"""

import csv
import json
import math
import os
import threading
from datetime import datetime, timezone

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models')
PRICES_CSV = os.path.join(DATA_DIR, 'market_prices.csv')
ADJUST_JSON = os.path.join(MODEL_DIR, 'market_adjust.json')

FIELDS = ['submitted_at', 'kind', 'make', 'model', 'variant', 'year', 'mileage',
          'city', 'price', 'estimate', 'note']
KINDS = ('Sold', 'Bought', 'Advertised', 'Dealer offer')

# A single report should barely move a price; a settled body of them should move it a lot.
# These are the number of reports at which a group gets half the correction it asks for.
MODEL_HALF_WEIGHT = 6.0
MAKE_HALF_WEIGHT = 12.0
MAX_CORRECTION = 0.25          # never move a price by more than a quarter either way
ABSURD_RATIO = 2.5             # a figure this far from our estimate is a typo, not a price

_lock = threading.Lock()


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def record(entry):
    """Append one real price. Returns how many we now hold for that model."""
    price = float(entry.get('price') or 0)
    estimate = float(entry.get('estimate') or 0)
    if price <= 0:
        raise ValueError('Tell us the price the car actually went for.')
    if price < 50_000 or price > 500_000_000:
        raise ValueError('That price looks wrong — enter it in rupees.')
    kind = entry.get('kind') or 'Sold'
    if kind not in KINDS:
        raise ValueError(f"Kind must be one of: {', '.join(KINDS)}.")
    if not entry.get('make') or not entry.get('model'):
        raise ValueError('We need the make and model the price belongs to.')

    row = {key: entry.get(key, '') for key in FIELDS}
    row['submitted_at'] = _now()
    row['kind'] = kind
    row['price'] = int(price)
    row['estimate'] = int(estimate)
    row['note'] = (str(row['note'])[:200]).replace('\n', ' ')

    os.makedirs(DATA_DIR, exist_ok=True)
    with _lock:
        fresh = not os.path.exists(PRICES_CSV)
        with open(PRICES_CSV, 'a', newline='', encoding='utf-8') as fh:
            writer = csv.DictWriter(fh, fieldnames=FIELDS)
            if fresh:
                writer.writeheader()
            writer.writerow(row)
    return len(load_prices(entry['make'], entry['model']))


def load_prices(make=None, model=None):
    """Every price we hold, optionally for one model."""
    if not os.path.exists(PRICES_CSV):
        return []
    with open(PRICES_CSV, newline='', encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh))
    if make:
        rows = [r for r in rows if r['make'] == make]
    if model:
        rows = [r for r in rows if r['model'] == model]
    return rows


def _usable(row):
    """A report only counts if we had given an estimate to compare it against."""
    try:
        price, estimate = float(row['price']), float(row['estimate'])
    except (TypeError, ValueError, KeyError):
        return None
    if price <= 0 or estimate <= 0:
        return None
    ratio = price / estimate
    if not 1 / ABSURD_RATIO <= ratio <= ABSURD_RATIO:
        return None            # a typo, or a different car — do not let it drag the model
    # An advert is an asking price, and asking prices in Pakistan sit above what is paid.
    if row.get('kind') == 'Advertised':
        ratio /= 1.05
    elif row.get('kind') == 'Dealer offer':
        ratio /= 0.93          # a dealer buys below the private market
    return math.log(ratio)


def build_adjustments():
    """Turn the collected prices into a correction per model, and per make as a fallback.

    Each group's correction is the average gap between what we said and what the car went
    for, pulled back toward "no correction" in proportion to how few reports it rests on.
    """
    by_model, by_make = {}, {}
    for row in load_prices():
        gap = _usable(row)
        if gap is None:
            continue
        by_model.setdefault((row['make'], row['model']), []).append(gap)
        by_make.setdefault(row['make'], []).append(gap)

    def shrink(gaps, half_weight):
        n = len(gaps)
        mean = sum(gaps) / n
        confidence = n / (n + half_weight)
        factor = math.exp(mean * confidence)
        return {'factor': round(min(1 + MAX_CORRECTION, max(1 - MAX_CORRECTION, factor)), 4),
                'samples': n}

    adjustments = {
        'models': {f'{make}|{model}': shrink(gaps, MODEL_HALF_WEIGHT)
                   for (make, model), gaps in by_model.items()},
        'makes': {make: shrink(gaps, MAKE_HALF_WEIGHT) for make, gaps in by_make.items()},
        'built_at': _now(),
        'reports': sum(len(g) for g in by_make.values()),
    }
    os.makedirs(MODEL_DIR, exist_ok=True)
    with open(ADJUST_JSON, 'w', encoding='utf-8') as fh:
        json.dump(adjustments, fh, indent=1)
    # Hand the new figures to this process straight away. The file's timestamp can't be
    # trusted for that: two rebuilds a few milliseconds apart can land on the same tick, and
    # adjustments() would keep serving the older one.
    _cache['stamp'] = os.path.getmtime(ADJUST_JSON)
    _cache['data'] = adjustments
    return adjustments


_cache = {'stamp': None, 'data': {'models': {}, 'makes': {}, 'reports': 0}}


def adjustments():
    """The current corrections, reread whenever the file changes."""
    stamp = os.path.getmtime(ADJUST_JSON) if os.path.exists(ADJUST_JSON) else None
    if stamp != _cache['stamp']:
        _cache['stamp'] = stamp
        if stamp is None:
            _cache['data'] = {'models': {}, 'makes': {}, 'reports': 0}
        else:
            with open(ADJUST_JSON, encoding='utf-8') as fh:
                _cache['data'] = json.load(fh)
    return _cache['data']


def adjustment_for(make, model):
    """The correction to apply to one car, and what it rests on."""
    data = adjustments()
    entry = data.get('models', {}).get(f'{make}|{model}')
    if entry and entry['samples'] >= 2:
        return {'factor': entry['factor'], 'samples': entry['samples'], 'level': 'model',
                'label': f'{make} {model}'}
    entry = data.get('makes', {}).get(make)
    if entry and entry['samples'] >= 4:
        return {'factor': entry['factor'], 'samples': entry['samples'], 'level': 'make',
                'label': make}
    return {'factor': 1.0, 'samples': 0, 'level': 'none', 'label': None}


def summary():
    """What we hold, for the page that tells people why their figure matters."""
    rows = load_prices()
    data = adjustments()
    by_model = {}
    for row in rows:
        by_model[f"{row['make']} {row['model']}"] = by_model.get(f"{row['make']} {row['model']}", 0) + 1
    top = sorted(by_model.items(), key=lambda kv: -kv[1])[:12]
    return {
        'reports': len(rows),
        'models_covered': len(by_model),
        'calibrated_models': sum(1 for e in data.get('models', {}).values() if e['samples'] >= 2),
        'top_models': [{'model': name, 'reports': n} for name, n in top],
        'built_at': data.get('built_at'),
        'kinds': KINDS,
    }


if __name__ == '__main__':
    print(json.dumps(build_adjustments(), indent=1)[:2000])
