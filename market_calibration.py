"""
What the used-car market in Pakistan actually pays, as a correction on the model.

The model learns from simulated listings, and on its own it drifts from the real market —
a 2019 Corolla came out ~17% under what PakWheels sellers ask, a 1985 one half of it.
A separate calibration job (kept with the private data) compares the model with thousands of
real PakWheels listings, model by model and model year by model year, and writes the
factor that closes the gap (times 0.97: a listing is an opening price). Every price the
site shows passes through here: valuations, deal checks, the live board, the market pages.

A model and year with enough listings uses its own factor; a model year just outside what
was seen uses its nearest year; anything else uses its resale class at that age; and with
no file at all every factor is exactly 1.
"""

import json
import os

# DW_CALIBRATION points a test run at a trial file, leaving the live one alone
PATH = os.environ.get('DW_CALIBRATION') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models',
                                                     'market_calibration.json')
NEAREST_YEARS = 2        # how far past the crawled years a model's own curve still applies

_data = None
_stamp = None


def _load():
    global _data, _stamp
    try:
        st = os.stat(PATH)
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        _data, _stamp = {}, None
        return _data
    if stamp != _stamp:
        try:
            with open(PATH, encoding='utf-8') as f:
                _data = json.load(f)
            _data['_absent'] = {'car': set(_data.get('absent') or []), 'bike': set(_data.get('bike_absent') or [])}
        except (OSError, ValueError):
            _data = {}
        _stamp = stamp
    return _data or {}


SECTIONS = {'car': ('cars', 'classes'), 'bike': ('bikes', 'bike_classes')}


def spec_key(fuel, cc, transmission):
    """Versions of a model with the same engine, fuel and gearbox hold their value alike."""
    return f"{fuel}|{round((cc or 0) / 100)}|{(transmission or '')[:4]}"


def factor(make, model, year, retention_class=None, current_year=None, kind='car', variant=None, spec=None):
    """The market correction for one car (or bike). 1.0 when nothing is known.

    Most specific first: this very version, then versions sharing its engine, fuel and
    gearbox (a petrol HS and a plug-in HS age very differently), then the whole model,
    then its resale class at that age.
    """
    data = _load()
    own_key, class_key = SECTIONS[kind]
    year = int(year)
    tables = [(data.get(t) or {}).get(f'{make}|{model}|{k}') if k else None
              for t, k in (('variants', variant), ('specs', spec))]
    for y in (year, year - 1, year + 1):          # that very year before a neighbouring one
        for mine in tables:
            if mine and str(y) in mine:
                return mine[str(y)]['f']
    own = (data.get(own_key) or {}).get(f'{make}|{model}')
    if own:
        if str(year) in own:
            return own[str(year)]['f']
        years = [int(y) for y in own]
        near = min(years, key=lambda y: abs(y - year))
        if abs(near - year) <= NEAREST_YEARS:
            return own[str(near)]['f']
    curve = (data.get(class_key) or {}).get(retention_class or '')
    if curve and current_year is not None:
        def at(y):
            age = max(0, int(current_year) - y)
            return curve[str(min((int(a) for a in curve), key=lambda a: abs(a - age)))]
        if own:
            # further out, the class curve's shape at this model's own level: a model the
            # valuation under-prices is under-priced in every year, not only the crawled ones
            return own[str(near)]['f'] * at(year) / at(near)
        return at(year)
    return own[str(near)]['f'] if own else 1.0


def factors(rows, current_year=None, kind='car', retention_of=None):
    """Factors for many rows at once; each row needs make, model and year."""
    if retention_of is None:
        from pk_catalog import BRAND_RETENTION
        retention_of = lambda make, model: BRAND_RETENTION.get(make)  # noqa: E731
    cache = {}
    out = []
    for r in rows:
        sp = spec_key(r['fuel_type'], r.get('engine_cc'), r.get('transmission')) if kind == 'car' and 'fuel_type' in r else None
        key = (r['make'], r['model'], int(r['year']), r.get('variant'), sp)
        if key not in cache:
            cache[key] = factor(*key[:3], retention_of(key[0], key[1]), current_year, kind, key[3], sp)
        out.append(cache[key])
    return out


def asked(make, model, year, kind='car'):
    """What PakWheels sellers asked that model year: ({variant: [median, n]}, [median, n] of
    all of them). Bikes have one entry per model year, so their variant map stays empty."""
    data = _load()
    if kind == 'bike':
        return {}, (data.get('bike_asked') or {}).get(f'{make}|{model}', {}).get(str(year))
    return ((data.get('asked') or {}).get(f'{make}|{model}', {}).get(str(year), {}),
            (data.get('asked_all') or {}).get(f'{make}|{model}', {}).get(str(year)))


def matched(make, model, year):
    """How many listings of that model year matched each of our versions, named or not."""
    return (_load().get('matched') or {}).get(f'{make}|{model}', {}).get(str(year)) or {}


def asked_matched(make, model, year):
    """What sellers asked that model year for each of our versions, counting the ads that do
    not name their version as the version they most likely are: {variant: [median, n]}."""
    return (_load().get('asked_matched') or {}).get(f'{make}|{model}', {}).get(str(year)) or {}


def asked_spec(make, model, year, spec):
    """What sellers asked that model year for versions with this engine, fuel and gearbox."""
    return (_load().get('asked_spec') or {}).get(f'{make}|{model}|{spec}', {}).get(str(year))


GUARD = (0.6, 1.6)


def guard(row, typical_price):
    """The multiplier that brings a typical car of this model year inside GUARD times what
    it sells for; 1.0 when it already is, or when too few are listed to say."""
    _, everything = asked(row['make'], row['model'], row['year'])
    same = asked_spec(row['make'], row['model'], row['year'],
                      spec_key(row.get('fuel_type'), row.get('engine_cc'), row.get('transmission')))
    ref = same if same and same[1] >= 5 else everything
    if not ref or ref[1] < 5 or typical_price <= 0:
        return 1.0
    market = ref[0] * discount()
    return min(max(typical_price, market * GUARD[0]), market * GUARD[1]) / typical_price


def crawled(make, model, kind='car'):
    """Whether the market was read for this model at all (so a year with no listings is
    known to have none, not merely unchecked)."""
    data = _load()
    return f'{make}|{model}' in (data.get('bike_asked' if kind == 'bike' else 'asked_all') or {})


def on_market(make, model, kind='car'):
    """False only for a model the market was read for and nobody is selling."""
    return f'{make}|{model}' not in (_load().get('_absent') or {}).get(kind, set())


def discount():
    return _load().get('discount', 0.97)


def summary():
    data = _load()
    return {'source': data.get('source'), 'listings': data.get('listings', 0),
            'models': len(data.get('cars') or {}), 'bike_models': len(data.get('bikes') or {})}
