"""
DriveWorth — motorcycles.

The same idea as the cars, for the bikes Pakistan rides: a catalog built from the
PakWheels bike pages (pk_bikes_catalog.py), a simulated used-bike market built on that
catalog with brand-specific depreciation, a gradient-boosting model trained on it, and a
valuation that says what each answer about the bike adds or takes away.

    python bikes.py generate [rows]   builds data/pk_used_bikes.csv   (default 150,000)
    python bikes.py train             trains models/bike_model.joblib + bike_metadata.json

The web server imports BikeEngine; every answer it gives has the same shape as the car
one (a 'car' block describing the vehicle, price, range, breakdown, forecast…) so the
history, garage and dashboard keep working unchanged.
"""

import json
import os
import sys
import time

import numpy as np
import pandas as pd

from pk_bikes_catalog import BIKES
from pk_catalog import CITIES, CURRENT_YEAR, REGISTRATIONS

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, 'data', 'pk_used_bikes.csv')
MODEL_PATH = os.path.join(BASE, 'models', 'bike_model.joblib')
META_PATH = os.path.join(BASE, 'models', 'bike_metadata.json')

# ── the catalog ──
FIELDS = ('make', 'model', 'category', 'engine_cc', 'fuel_type', 'year_from', 'year_to', 'ref_price',
          'is_current', 'pop', 'retention_class', 'kmpl', 'top_speed', 'transmission')
CATALOG = [dict(zip(FIELDS, row)) for row in BIKES]
_BY_NAME = {(b['make'], b['model']): b for b in CATALOG}


def find_bike(make, model):
    return _BY_NAME.get((make, model))


# How much of today's new price a bike keeps: (first-owner hit, yearly decay, floor).
# Atlas Honda's CD 70 and CG 125 are the benchmark — a five-year-old one still fetches
# about 70% of a new one — while the Chinese 70s lose half in the same time.
# the floors: a running bike of any age still sells — an old CD 70 for Rs 40–60k, a 2000s
# Chinese 70 for Rs 25–35k — on its engine, parts and the scrap value underneath.
RETENTION = {
    'honda': (0.06, 0.09, 0.40),
    'japanese': (0.08, 0.11, 0.33),
    'chinese': (0.12, 0.14, 0.30),
    'heavy': (0.12, 0.12, 0.25),
    'electric': (0.18, 0.20, 0.12),
}


def retention(age, cls):
    first, decay, floor = RETENTION[cls]
    if age <= 0:
        return 0.97
    return (1 - first) * (floor + (1 - floor) * np.exp(-decay * age))


def yearly_km(bike):
    """How far a bike of this kind is ridden in a year."""
    cc, cat = bike['engine_cc'], bike['category']
    if bike['fuel_type'] == 'Electric':
        return 6000
    if cat == 'Scooter':
        return 6500
    if cc <= 110:
        return 9500      # the 70s carry a family to work and back every day
    if cc <= 200:
        return 8500
    return 4000          # a big bike is a weekend toy


# ── what a buyer asks about a used bike ──
#
# Twelve questions, the ones a used bike's price really turns on. Eight are a percentage
# (100% = like new, nothing to fix), so the answer is the buyer's own reading of the bike
# rather than a choice among our words; four are facts (papers, owners, accidents, use).
# Every answer is priced against what a bike of the same age normally shows, so a bike
# answered "typical" everywhere — or not answered at all — gets exactly the typical price.

# key: (label, hint, price multiplier at 0% against 100%, how fast it wears, applies to)
SLIDERS = {
    'engine': ('Engine / motor', 'Starts easily, runs smooth and quiet, no smoke or oil leaks, pulls strongly. '
               'On an electric bike: motor and battery range.', 0.70, 1.0, None),
    'gearbox': ('Gearbox, clutch & chain', 'Gears change cleanly, the clutch grips, chain and sprockets not worn.',
                0.90, 1.0, 'manual'),
    'body': ('Body, tank & frame', 'No dents, cracks, rust or welding; tank, side covers and mudguards intact.',
             0.80, 1.0, None),
    'paint': ('Paint & chrome', 'Original paint that still shines; chrome and silencer not rusted or pitted.',
              0.93, 1.2, None),
    'tyres': ('Tyres', 'How much tread is left on both tyres.', 0.96, 0.8, None),
    'brakes': ('Brakes, suspension & wheels', 'Brakes grip, the fork does not leak, shocks are firm, rims straight.',
               0.91, 1.0, None),
    'electrics': ('Electrics', 'Headlight, indicators, horn, self-start and battery all work.', 0.95, 1.0, None),
    'controls': ('Seat, meter & controls', 'Seat not torn, speedometer and odometer work, levers, grips, mirrors '
                 'and locks intact.', 0.95, 1.0, None),
}
# key: (label, options with their price effect, hint)
FACTS = {
    'accident': ('Accident history', {'None': 1.0, 'Minor fall': 0.96, 'Major accident': 0.86},
                 'A bent fork, a welded frame or a new tank usually means a major one.'),
    'documents': ('Papers', {'Complete original file': 1.0, 'Duplicate file': 0.93, 'Open letter': 0.95,
                             'No papers (NCP)': 0.62},
                  'Original file: registration book or card, sale certificate, invoice — and the engine and '
                  'chassis numbers match them.'),
    'owners': ('Owners', {'1st Owner': 1.03, '2nd Owner': 1.0, '3rd Owner': 0.98, '4th+ Owner': 0.96}, None),
    'usage': ('Used for', {'Private': 1.0, 'Delivery / ride-hailing': 0.92}, None),
}
CONDITION_KEYS = [*SLIDERS, *FACTS]
COLORS = {'Red': (40, 1.01), 'Black': (30, 1.0), 'Blue': (7, 0.99), 'Silver': (6, 0.99),
          'White': (6, 0.99), 'Grey': (4, 0.99), 'Other': (7, 0.98)}


def applies(bike, kind):
    if kind == 'manual':
        return bike['fuel_type'] != 'Electric' and bike['category'] != 'Scooter'
    return True


def typical_score(key, age):
    """What a bike of this age normally scores on a slider: ~96% new, ~75% at ten years."""
    wear = SLIDERS[key][3]
    return float(np.clip(96 - 32 * wear * (1 - np.exp(-max(age, 0) / 9)), 30, 98))


def slider_mult(key, score):
    worst = SLIDERS[key][2]
    return 1 - (1 - worst) * (100 - float(np.clip(score, 0, 100))) / 100


def fact_weights(key, bike, age):
    """How the answers to a fact are spread among bikes of this kind and age."""
    heavy = bike['retention_class'] == 'heavy'
    if key == 'accident':
        minor, major = min(0.08 + 0.012 * age, 0.35), min(0.02 + 0.004 * age, 0.12)
        return [1 - minor - major, minor, major]
    if key == 'documents':
        return [1, 0.05 + age * 0.004, 0.18 + age * 0.006, 0.08 if heavy else 0.005]
    if key == 'owners':
        return [max(6 - age * 0.6, 0.4), 3, 0.5 + age * 0.18, age * 0.1]
    if key == 'usage':
        able = bike['engine_cc'] <= 150 and bike['category'] in ('Standard', 'Scooter') and age <= 12
        return [1, 0.1 if able else 0.0]
    raise KeyError(key)


def fact_mean(key, bike, age):
    w = np.asarray(fact_weights(key, bike, age), float)
    return float((w / w.sum()) @ np.array(list(FACTS[key][1].values())))


def relative(key, answer, bike, age):
    """What one answer does to the price against a typical bike of this age (1.0 = typical)."""
    if key in SLIDERS:
        if not applies(bike, SLIDERS[key][4]):
            return 1.0
        return slider_mult(key, answer) / slider_mult(key, typical_score(key, age))
    return FACTS[key][1][answer] / fact_mean(key, bike, age)


def condition_factor(bike, age, answers):
    """The product of every answered question's effect; unanswered ones are typical (1.0)."""
    f = 1.0
    for k, v in answers.items():
        f *= relative(k, v, bike, age)
    return f


def parse_answers(bike, data):
    """The answers in a request that this bike can have, cleaned; the rest are left out."""
    out = {}
    for k, (_, _, _, _, only) in SLIDERS.items():
        v = data.get(k)
        if v in (None, '') or isinstance(v, bool) or not applies(bike, only):
            continue
        try:
            out[k] = float(np.clip(float(v), 0, 100))
        except (TypeError, ValueError):
            continue                   # an answer from the old multiple-choice form
    for k, (_, opts, _) in FACTS.items():
        if data.get(k) in opts:
            out[k] = data[k]
    return out


def rating(bike, age, answers):
    """Condition out of 10, like a car's inspection sheet."""
    scores = [answers.get(k, typical_score(k, age)) for k, v in SLIDERS.items() if applies(bike, v[4])]
    r = float(np.mean(scores)) / 10
    r -= {'None': 0, 'Minor fall': 0.4, 'Major accident': 1.6}.get(answers.get('accident'), 0)
    return round(float(np.clip(r, 1, 10)), 1)


# ── the simulated market ──

def pick(rng, options, weights):
    w = np.asarray(weights, dtype=float)
    return options[int(rng.choice(len(options), p=w / w.sum()))]


def one_listing(bike, rng):
    y0, y1 = bike['year_from'], min(bike['year_to'], CURRENT_YEAR)
    years = np.arange(y0, y1 + 1)
    ages = CURRENT_YEAR - years
    yw = np.exp(-((ages - 5) ** 2) / 50) + 0.15 + 0.01 * ages
    year = int(years[rng.choice(len(years), p=yw / yw.sum())])
    age = CURRENT_YEAR - year

    answers = {k: pick(rng, list(opts), fact_weights(k, bike, age)) for k, (_, opts, _) in FACTS.items()}
    delivery = answers['usage'] != 'Private'
    annual = rng.lognormal(np.log(yearly_km(bike)), 0.4) * (1.8 if delivery else 1)
    mileage = int(max(0, annual * max(age, 0.2) + rng.normal(0, 800)))
    mileage = int(round(mileage, -2)) if mileage > 1000 else mileage

    # one bike's care shows everywhere at once: the sliders move together, each with its own noise
    care = rng.normal(0, 1) - (mileage / max(yearly_km(bike) * max(age, 0.5), 1) - 1) * 0.3
    for k, v in SLIDERS.items():
        if applies(bike, v[4]):
            answers[k] = int(round(np.clip(typical_score(k, age) + 11 * care + rng.normal(0, 8), 0, 100) / 5) * 5)
    if answers['accident'] == 'Major accident':
        answers['body'] = min(answers['body'], int(rng.integers(30, 70)))

    city = pick(rng, list(CITIES), [v[0] for v in CITIES.values()])
    reg_w = {'Islamabad': 8, 'Lahore': 24, 'Karachi': 22, 'Punjab': 26, 'Sindh': 8, 'KPK': 8,
             'Balochistan': 2, 'Un-Registered': 2 + (30 if age == 0 else 0)}
    registered_in = pick(rng, list(reg_w), list(reg_w.values()))
    color = pick(rng, list(COLORS), [v[0] for v in COLORS.values()])

    price = bike['ref_price'] * retention(age, bike['retention_class'])
    expected = yearly_km(bike) * max(age, 0.5)
    km_weight = 0.10 * np.exp(-age / 10) + 0.03
    price *= np.exp(-km_weight * (mileage - expected) / 30000)
    cond = condition_factor(bike, age, answers)
    price *= cond
    price *= CITIES[city][1] ** 0.6 * REGISTRATIONS[registered_in] * COLORS[color][1]
    price *= rng.lognormal(0, 0.03)                   # the seller: what no question explains
    if age <= 1:
        price = min(price, bike['ref_price'] * (0.98 if age == 0 else 0.93))
    price = int(round(price, -3 if price < 1_000_000 else -4))

    return {'make': bike['make'], 'model': bike['model'], 'category': bike['category'],
            'engine_cc': bike['engine_cc'], 'fuel_type': bike['fuel_type'],
            'year': year, 'mileage': mileage, 'city': city, 'registered_in': registered_in,
            'color': color, **{k: answers.get(k, '') for k in CONDITION_KEYS},
            'condition': round(cond, 5), 'rating': rating(bike, age, answers), 'price': price}


def generate(n_rows=150000):
    rng = np.random.default_rng(2026)
    weights = np.array([b['pop'] for b in CATALOG], dtype=float) ** 0.8
    floor = np.repeat(np.arange(len(CATALOG)), 4)       # every bike seen at least four times
    idx = np.concatenate([floor, rng.choice(len(CATALOG), size=max(n_rows - len(floor), 0), p=weights / weights.sum())])
    df = pd.DataFrame([one_listing(CATALOG[i], rng) for i in idx])
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    df.to_csv(DATA, index=False)
    print(f'Saved {DATA} — {len(df):,} listings, {df["make"].nunique()} makes, {df["model"].nunique()} models')


# ── the model ──
# the model prices a bike in typical condition for its age — make, model, year, mileage, where
# it is — and the twelve answers are applied on top, exactly (condition_factor)
CATEGORICAL = ['make', 'category', 'fuel_type', 'retention_class', 'city', 'registered_in', 'color']
NUMERIC = ['model_rank', 'year', 'age', 'mileage', 'engine_cc', 'log_ref_price']
FEATURES = CATEGORICAL + NUMERIC
MONOTONE = {'mileage': -1}
# the models ordered by new price, cheapest first: a split on "everything cheaper than a
# CG 125" is one cut, and the order comes from the catalog, never from used prices
_RANK = {key: i for i, key in enumerate(sorted(_BY_NAME, key=lambda k: (_BY_NAME[k]['ref_price'], k)))}


def prepare(df):
    df = df.copy()
    bikes = [find_bike(m, n) for m, n in zip(df['make'], df['model'])]
    df['age'] = CURRENT_YEAR - df['year'].astype(int)
    df['log_ref_price'] = np.log([b['ref_price'] if b else np.nan for b in bikes])
    df['retention_class'] = [b['retention_class'] if b else 'chinese' for b in bikes]
    df['model_rank'] = [_RANK.get((m, n), -1) for m, n in zip(df['make'], df['model'])]
    return df[FEATURES]


def _pipeline(**kw):
    from sklearn.compose import ColumnTransformer
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OrdinalEncoder
    enc = ColumnTransformer([('cat', OrdinalEncoder(handle_unknown='use_encoded_value', unknown_value=-1), CATEGORICAL),
                             ('num', 'passthrough', NUMERIC)])
    mask = [True] * len(CATEGORICAL) + [False] * len(NUMERIC)
    # fewer kilometres never make a bike worth less (the order of the years is kept by the anchors)
    mono = [0] * len(CATEGORICAL) + [MONOTONE.get(f, 0) for f in NUMERIC]
    return make_pipeline(enc, HistGradientBoostingRegressor(categorical_features=mask, monotonic_cst=mono,
                                                            random_state=42, **kw))


class Relative:
    """Learns the share of its new price a bike in typical condition keeps, anchored to that
    bike's own price; `cond` takes each training bike's answers out of its price first."""

    def __init__(self, pipe):
        self.pipe = pipe

    def fit(self, X, y, cond=None):
        target = np.log(np.asarray(y, float)) - X['log_ref_price'].to_numpy()
        if cond is not None:
            target -= np.log(np.asarray(cond, float))
        self.pipe.fit(X, target)
        return self

    def predict(self, X):
        return np.exp(self.pipe.predict(X) + X['log_ref_price'].to_numpy())


def _mode_by_age(frame, col, max_age=60):
    out = {}
    for age in range(max_age + 1):
        w = frame[(frame['age'] >= age - 2) & (frame['age'] <= age + 2)]
        if len(w) < 20:
            w = frame[(frame['age'] >= age - 6) & (frame['age'] <= age + 6)]
        if len(w) >= 5:
            out[str(age)] = w[col].mode().iloc[0]
    return out


def train():
    import joblib
    from sklearn.model_selection import train_test_split
    t0 = time.time()
    raw = pd.read_csv(DATA, keep_default_na=False)
    X, y, cond = prepare(raw), raw['price'].astype(float), raw['condition'].astype(float)
    X_tr, X_te, y_tr, y_te, c_tr, c_te = train_test_split(X, y, cond, test_size=0.15, random_state=42)
    params = dict(max_iter=2500, learning_rate=0.08, max_leaf_nodes=31, min_samples_leaf=25, l2_regularization=1.0)

    model = Relative(_pipeline(**params)).fit(X_tr, y_tr, c_tr)
    pred = model.predict(X_te) * c_te.to_numpy()
    err = np.abs(pred - y_te) / y_te
    holdout = {'n': int(len(y_te)), 'mape': round(float(err.mean() * 100), 2),
               'accuracy': round(float(100 - err.mean() * 100), 2),
               'within_10': round(float((err <= 0.10).mean() * 100), 1),
               'mae': int(np.abs(pred - y_te).mean()),
               'r2': round(float(1 - ((pred - y_te) ** 2).sum() / ((y_te - y_te.mean()) ** 2).sum()), 4)}
    print(f'hold-out: {holdout}')

    # the full data for the final fit, plus the 10th/90th percentile models for the range
    model = Relative(_pipeline(**params)).fit(X, y, cond)
    q_low = Relative(_pipeline(loss='quantile', quantile=0.1, max_iter=600, learning_rate=0.06)).fit(X, y, cond)
    q_high = Relative(_pipeline(loss='quantile', quantile=0.9, max_iter=600, learning_rate=0.06)).fit(X, y, cond)
    lo, hi = q_low.predict(X_te) * c_te.to_numpy(), q_high.predict(X_te) * c_te.to_numpy()
    coverage = round(float(((y_te >= lo) & (y_te <= hi)).mean() * 100), 1)

    frame = raw.assign(age=CURRENT_YEAR - raw['year'])
    typical = {'registered_in': _mode_by_age(frame, 'registered_in')}
    km = {}
    for age in range(61):
        w = frame[(frame['age'] >= age - 1) & (frame['age'] <= age + 1)]
        if len(w) >= 20:
            km[str(age)] = float((w['mileage'] / w.apply(lambda r: yearly_km(find_bike(r['make'], r['model'])), axis=1)).median())
    meta = {'trained_at': time.strftime('%Y-%m-%d %H:%M'), 'listings': int(len(raw)),
            'model_name': 'Gradient Boosting', 'holdout': holdout, 'range_coverage': coverage,
            'typical': typical, 'km_years': km, 'stats': market_stats(raw)}
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    joblib.dump({'model': model, 'q_low': q_low, 'q_high': q_high}, MODEL_PATH)
    json.dump(meta, open(META_PATH, 'w'), indent=1)
    print(f'Saved {MODEL_PATH} in {time.time() - t0:.0f}s — range covers {coverage}% of unseen prices')


def market_stats(raw):
    frame = raw.assign(age=CURRENT_YEAR - raw['year'])
    by_make = frame.groupby('make').agg(listings=('price', 'size'), median_price=('price', 'median'),
                                        models=('model', 'nunique')).reset_index()
    ret = []
    mid = frame[(frame['age'] >= 3) & (frame['age'] <= 7)]
    for (make, model), g in mid.groupby(['make', 'model']):
        b = find_bike(make, model)
        if len(g) >= 20 and b:
            ret.append({'make': make, 'model': model, 'retention_5y': round(float(g['price'].median() / b['ref_price'] * 100), 1)})
    models = []
    for (make, model), g in frame.groupby(['make', 'model']):
        r = next((x['retention_5y'] for x in ret if x['make'] == make and x['model'] == model), None)
        models.append({'make': make, 'model': model, 'listings': int(len(g)), 'median_price': int(g['price'].median()),
                       'retention_5y': r})
    make_ret = []
    for make, g in mid.groupby('make'):
        refs = [find_bike(make, m)['ref_price'] for m in g['model']]
        if len(g) >= 40:
            make_ret.append({'make': make, 'retention_5y': round(float(np.median(g['price'].to_numpy() / np.array(refs)) * 100), 1)})
    national = frame['price'].median()
    cities = []
    for city, g in frame.groupby('city'):
        if len(g) >= 60:
            cities.append({'city': city, 'listings': int(len(g)), 'index': round(float(CITIES[city][1] ** 0.6 * 100), 1)})
    years = frame.groupby('year').agg(listings=('price', 'size'), median_price=('price', 'median')).reset_index()
    return {
        'dataset': {'listings': int(len(frame)), 'makes': int(frame['make'].nunique()), 'models': int(frame['model'].nunique()),
                    'median_price': int(national), 'avg_mileage': int(frame['mileage'].mean()),
                    'year_min': int(frame['year'].min()), 'year_max': int(frame['year'].max()), 'cities': int(frame['city'].nunique())},
        'makes': by_make.sort_values('listings', ascending=False).to_dict('records'),
        'make_retention': sorted(make_ret, key=lambda x: -x['retention_5y']),
        'models': sorted(models, key=lambda x: -x['listings']),
        'cities': cities,
        'by_year': years.to_dict('records'),
        'category': frame['category'].value_counts().to_dict(),
        'fuel': frame['fuel_type'].value_counts().to_dict(),
        'cc_band': pd.cut(frame['engine_cc'], [-1, 0, 80, 110, 130, 200, 400, 5000],
                          labels=['Electric', '70cc', '100–110cc', '125cc', '150–200cc', '250–400cc', 'Heavy (400cc+)']
                          ).value_counts().to_dict(),
    }


# ── valuing one bike ──

BIKE_BAND = 0.10         # a bike-year with 3+ listings: held within 10% of what they ask
OWN_BAND_N = 3
NEW_CAP = 0.98           # a used bike, even this year's, is never priced above the same bike new
ORDER_TOL = 0.03         # an older year may stay this much dearer than the next
MAX_STEP = 1.25          # ... and, with no ads of its own, at most this much cheaper
REPLICA = (0.35, 4.0)    # asking vs our price outside this is not this bike (a Chinese 'S1000RR')
NEW_FLOOR = {0: 0.88, 1: 0.75}   # this year's / last year's bike vs new, where no 3+ ads say otherwise


class BikeEngine:
    """Loaded once by the web server. Nothing here runs until a bike is asked about."""

    def __init__(self):
        import joblib
        self.bundle = joblib.load(MODEL_PATH)
        self.meta = json.load(open(META_PATH, encoding='utf-8'))
        self.listings = pd.read_csv(DATA, keep_default_na=False)
        # the same real-market footing as every price the model gives (market_calibration.py)
        self.listings['price'] = (self.listings['price'] * self._calibration(
            self.listings[['make', 'model', 'year']].to_dict('records'))).round(-2)
        self._board = None
        self._board_stamp = None

    # ── one price per bike per model year: the anchor everything stands on ──

    def anchors(self):
        """The typical-condition price of every bike in every model year it was sold: the model's
        price, pulled onto what PakWheels sellers ask for it (market_fit.py, neighbouring years
        lending theirs), never above the same bike new, never dearer for an older year than a
        newer one, and — wherever 3+ are listed — within BIKE_BAND of their median."""
        import anchors as A
        import market_calibration as mc
        import market_fit as fit
        mc._load()
        if getattr(self, '_anchor_stamp', None) == mc._stamp:
            return self._anchor_table
        rows, spans = [], []
        for b in CATALOG:
            years = self.years(b)
            spans.append((b, years, len(rows)))
            rows.extend(self.typical_row(b, y) for y in years)
        base_all = self.predict(rows)
        table, ignored, used = {}, set(), {}
        for b, years, start in spans:
            base = [float(p) for p in base_all[start:start + len(years)]]
            price = dict(zip(years, base))
            seen = {y: self.seen(b, y, p) for y, p in price.items()}
            cells = {y: (np.log(s[0] * mc.discount() / price[y]), s[1]) for y, s in seen.items() if s}
            # a year whose few ads sit far off the years around it (three scrapped bikes, one
            # dealer's stock) says more about those ads than about the bike: set it aside
            for y, (g, n) in list(cells.items()):
                near = [(cells[yy][0], cells[yy][1]) for yy in (y - 2, y - 1, y + 1, y + 2) if yy in cells]
                if n < 8 and sum(k for _, k in near) >= 3:
                    mean = sum(gg * k for gg, k in near) / sum(k for _, k in near)
                    if abs(g - mean) > np.log(1.4):
                        del cells[y]
                        seen[y] = None
                        ignored.add((b['make'], b['model'], y))
            used.update({(b['make'], b['model'], y): seen[y] for y in cells})
            corr = fit.spread(cells, years)
            price = {y: p * np.exp(corr[y]) for y, p in price.items()}
            new = self.new_price(b)
            cap = new * NEW_CAP if new else None
            for y in years:
                floor = NEW_FLOOR.get(CURRENT_YEAR - y)
                if new and floor and not (seen[y] and seen[y][1] >= OWN_BAND_N):
                    price[y] = max(price[y], new * floor)
            def capped(y, p):
                # a classic the market pays more for than a new one keeps its market price
                if not cap or (CURRENT_YEAR - y > A.ORDERED_YEARS and seen[y] and seen[y][1] >= OWN_BAND_N):
                    return p
                return min(p, cap)
            for _ in range(3):
                target = [capped(y, price[y]) for y in years]
                fitted = A.ordered(years, target, [A.evidence(seen[y][1] if seen[y] else 0) for y in years], ORDER_TOL)
                price = dict(zip(years, fitted))
                for y in years:
                    if seen[y] and seen[y][1] >= OWN_BAND_N:
                        m = seen[y][0] * mc.discount()
                        price[y] = min(max(price[y], m * (1 - BIKE_BAND)), m * (1 + BIKE_BAND))
            # a newer year no 3+ ads speak for is not cheaper than the year before it, and an
            # older one sits at most MAX_STEP below the next
            banded = {y for y in years if seen[y] and seen[y][1] >= OWN_BAND_N}
            for y in years[1:]:
                if y not in banded and CURRENT_YEAR - y <= A.ORDERED_YEARS:
                    price[y] = capped(y, max(price[y], price[y - 1] / (1 + ORDER_TOL)))
            for y in reversed(years[:-1]):
                if y not in banded and CURRENT_YEAR - y <= A.ORDERED_YEARS:
                    price[y] = max(price[y], min(price[y + 1], capped(y + 1, price[y + 1])) / MAX_STEP)
            for y, p in zip(years, base):
                table[(b['make'], b['model'], y)] = (p, capped(y, price[y]))
        self._anchor_table, self._anchor_stamp, self.ignored, self.used = table, mc._stamp, ignored, used
        return table

    @staticmethod
    def new_price(bike):
        """What the bike costs new today, or None if it is no longer sold. The catalog's price,
        unless 8+ sellers of this year's bike already ask more — then the catalog is behind a
        price rise and their median is the better figure."""
        import market_calibration as mc
        if not bike['is_current']:
            return None
        s = mc.asked(bike['make'], bike['model'], CURRENT_YEAR, 'bike')[1]
        if s and s[1] >= 8 and bike['ref_price'] < s[0] <= bike['ref_price'] * 1.6:
            return int(round(s[0], -3))
        return bike['ref_price']

    @staticmethod
    def seen(bike, year, ours):
        """[median, n] of what sellers ask for this bike that year, unless the ads are for
        something else — a replica, a typo — judged against our own price."""
        import market_calibration as mc
        s = mc.asked(bike['make'], bike['model'], year, 'bike')[1]
        if not s or not s[1] or not REPLICA[0] <= s[0] / max(ours, 1) <= REPLICA[1]:
            return None
        return s

    @staticmethod
    def years(bike):
        return list(range(bike['year_from'], min(bike['year_to'], CURRENT_YEAR) + 1))

    def anchor(self, bike, year):
        hit = self.anchors().get((bike['make'], bike['model'], int(year)))
        return hit[1] if hit else None

    def adjust(self, bike, year):
        hit = self.anchors().get((bike['make'], bike['model'], int(year)))
        return hit[1] / hit[0] if hit and hit[0] > 0 else 1.0

    @staticmethod
    def _calibration(rows):
        import market_calibration

        def retention_of(make, model):
            b = find_bike(make, model)
            return b['retention_class'] if b else None
        return np.array(market_calibration.factors(rows, CURRENT_YEAR, 'bike', retention_of))

    def typical_mileage(self, bike, age):
        years = self.meta['km_years'].get(str(int(np.clip(age, 0, 60))), max(age, 0.3))
        return int(round(yearly_km(bike) * max(years, 0.3), -2))

    def typical_row(self, bike, year):
        age = CURRENT_YEAR - year
        return {'make': bike['make'], 'model': bike['model'], 'category': bike['category'],
                'engine_cc': bike['engine_cc'], 'fuel_type': bike['fuel_type'], 'year': year,
                # the form's own defaults: a bike valued without touching them gets this very price
                'mileage': self.typical_mileage(bike, age), 'city': 'Lahore',
                'registered_in': 'Lahore', 'color': 'Red'}

    def catalog_json(self):
        import market_calibration as mc
        makes = {}
        for b in CATALOG:
            # a bike nobody in Pakistan is selling, used or new, has no price we can stand behind
            if not b['is_current'] and not mc.on_market(b['make'], b['model'], 'bike'):
                continue
            makes.setdefault(b['make'], []).append(b)
        order = sorted(makes, key=lambda m: -sum(b['pop'] for b in makes[m]))
        questions = [{'key': k, 'kind': 'slider', 'label': label, 'hint': hint, 'only': only,
                      'section': 'Condition', 'worst_pct': round((1 - worst) * 100),
                      'typical': [round(typical_score(k, a)) for a in range(61)]}
                     for k, (label, hint, worst, _, only) in SLIDERS.items()]
        questions += [{'key': k, 'kind': 'choice', 'label': label, 'hint': hint, 'options': list(opts),
                       'section': 'History & papers', 'only': None}
                      for k, (label, opts, hint) in FACTS.items()]
        return {
            'current_year': CURRENT_YEAR,
            'makes': [{'make': m, 'models': [{**{k: b[k] for k in FIELDS if k != 'retention_class'},
                                              'ref_price': self.new_price(b) or b['ref_price']}
                                             for b in sorted(makes[m], key=lambda b: -b['pop'])]} for m in order],
            'questions': questions,
            'cities': sorted(CITIES, key=lambda c: -CITIES[c][0]),
            'registrations': list(REGISTRATIONS),
            'colors': list(COLORS),
            'metrics': self.meta['holdout'],
        }

    def row_from_input(self, data):
        bike = find_bike(data.get('make'), data.get('model'))
        if not bike:
            raise ValueError('Pick a bike from the list.')
        try:
            year = int(data.get('year') or 0)
        except (TypeError, ValueError):
            year = 0
        if not bike['year_from'] <= year <= min(bike['year_to'], CURRENT_YEAR):
            raise ValueError(f"The {bike['make']} {bike['model']} was sold from {bike['year_from']} to {min(bike['year_to'], CURRENT_YEAR)}.")
        row = self.typical_row(bike, year)
        if data.get('mileage') not in (None, ''):
            try:
                row['mileage'] = int(max(0, min(float(data['mileage']), 500000)))
            except (TypeError, ValueError):
                raise ValueError('Mileage must be a number of kilometres.')
        for key in ('city', 'registered_in', 'color'):
            if data.get(key):
                row[key] = str(data[key])
        if row['city'] not in CITIES:
            raise ValueError('Unknown city.')
        if row['registered_in'] not in REGISTRATIONS:
            raise ValueError('Unknown registration.')
        if row['color'] not in COLORS:
            row['color'] = 'Other'
        return row, bike

    def predict(self, rows, anchor=None):
        """The model's typical-condition price for each row, corrected to what the real market
        pays (with an `anchor`, every row takes that one bike's correction — the same bike, aged)."""
        cal = self._calibration([anchor] * len(rows) if anchor else rows)
        return self.bundle['model'].predict(prepare(pd.DataFrame(rows))) * cal

    def valuate(self, data):
        row, bike = self.row_from_input(data)
        answers = parse_answers(bike, data)
        age = CURRENT_YEAR - row['year']
        cond = condition_factor(bike, age, answers)
        typical = self.typical_row(bike, row['year'])
        factors = ['mileage', 'city', 'registered_in', 'color']
        variants = [row] + [{**row, k: typical[k]} for k in factors] + [typical]
        annual = float(np.clip(row['mileage'] / age if age >= 1 else yearly_km(bike), 1500, 30000))
        for k in range(1, 6):
            variants.append({**row, 'year': max(row['year'] - k, bike['year_from']),
                             'mileage': int(row['mileage'] + annual * k)})
        preds = self.predict(variants, anchor=row) * self.adjust(bike, row['year'])
        n = len(factors)
        price = float(preds[0]) * cond
        typical_price = float(preds[1 + n])
        # the forecast ages the bike by aging its year; a model the catalog starts later is
        # aged through the curve instead
        forecast = [{'year': CURRENT_YEAR, 'price': round(price, -2)}]
        for k in range(1, 6):
            p = float(preds[1 + n + k]) * cond
            if row['year'] - k < bike['year_from']:
                p = price * retention(age + k, bike['retention_class']) / retention(age, bike['retention_class'])
            forecast.append({'year': CURRENT_YEAR + k, 'price': round(min(p, forecast[-1]['price']), -2)})

        X = prepare(pd.DataFrame([row]))
        f = cond * float(self._calibration([row])[0]) * self.adjust(bike, row['year'])
        low = min(float(self.bundle['q_low'].predict(X)[0]) * f, price * 0.96)
        high = max(float(self.bundle['q_high'].predict(X)[0]) * f, price * 1.04)
        # an unexamined bike is less certain: every question left out widens the range a little
        asked = sum(1 for k, v in SLIDERS.items() if applies(bike, v[4])) + len(FACTS)
        widen = 1 + 0.5 * (1 - len(answers) / asked)
        low, high = price - (price - low) * widen, price + (high - price) * widen

        labels = {'mileage': 'Mileage', 'city': 'City', 'registered_in': 'Registration', 'color': 'Colour'}
        breakdown = []
        for i, key in enumerate(factors):
            impact = price - float(preds[1 + i]) * cond
            if abs(impact) >= price * 0.004:
                breakdown.append({'factor': key, 'label': labels[key], 'value': row[key], 'typical': typical[key],
                                  'impact': round(impact, -2)})
        for key, value in answers.items():
            impact = price - price / relative(key, value, bike, age)
            if abs(impact) >= price * 0.004:
                if key in SLIDERS:
                    breakdown.append({'factor': key, 'label': SLIDERS[key][0], 'value': f'{value:.0f}%',
                                      'typical': f'{typical_score(key, age):.0f}%', 'impact': round(impact, -2)})
                else:
                    w = fact_weights(key, bike, age)
                    breakdown.append({'factor': key, 'label': FACTS[key][0], 'value': value,
                                      'typical': list(FACTS[key][1])[int(np.argmax(w))], 'impact': round(impact, -2)})
        breakdown.sort(key=lambda b: -abs(b['impact']))
        drop = (price - forecast[1]['price']) / price * 100
        if drop > 10:
            advice = ('sell', 'Sell soon', f'This bike is losing about {drop:.0f}% of its value a year.')
        elif drop > 6:
            advice = ('neutral', 'No rush', f'Normal depreciation (~{drop:.0f}%/yr). Sell when it suits you.')
        else:
            advice = ('hold', 'Hold', f'Strong resale — only ~{drop:.0f}%/yr, and rupee prices of new bikes keep rising.')
        spread = (high - low) / price
        shown = {k: (f'{v:.0f}%' if k in SLIDERS else v) for k, v in answers.items()}
        return {
            'vehicle': 'bike',
            'car': {**row, **shown, 'variant': '', 'title': f"{row['make']} {row['model']} {row['year']}",
                    'is_current': bike['is_current'], 'transmission': bike['transmission'] or '',
                    'assembly': '', 'kmpl': bike['kmpl'], 'top_speed': bike['top_speed'],
                    'overall_rating': rating(bike, age, answers), 'typical_rating': rating(bike, age, {})},
            'answered': len(answers), 'questions': asked,
            'price': round(price, -2), 'range': {'low': round(low, -2), 'high': round(high, -2)},
            'confidence': int(np.clip(round(100 - spread * 110), 55, 97)),
            'typical_price': round(typical_price, -2),
            'new_price': self.new_price(bike),
            'retained_pct': round(price / (self.new_price(bike) or bike['ref_price']) * 100, 1),
            'breakdown': breakdown, 'forecast': forecast,
            'advice': {'code': advice[0], 'title': advice[1], 'text': advice[2], 'yearly_drop_pct': round(drop, 1)},
            'market': self.market_position(row, price),
            'comparables': self.comparables(row),
        }

    def market_position(self, row, price):
        L = self.listings
        same = L[(L['make'] == row['make']) & (L['model'] == row['model']) & (L['year'] == row['year'])]
        if len(same) < 5:
            return None
        return {'listings': int(len(same)), 'median': int(same['price'].median()),
                'min': int(same['price'].quantile(0.05)), 'max': int(same['price'].quantile(0.95)),
                'percentile': round(float((same['price'] < price).mean() * 100), 0)}

    def comparables(self, row, n=6):
        L = self.listings
        pool = L[(L['make'] == row['make']) & (L['model'] == row['model']) & ((L['year'] - row['year']).abs() <= 1)]
        if pool.empty:
            return []
        score = (pool['year'] - row['year']).abs() + (pool['mileage'] - row['mileage']).abs() / 15000
        cols = ['make', 'model', 'year', 'mileage', 'city', 'rating', 'engine', 'accident', 'price']
        return pool.assign(_s=score).nsmallest(n, '_s')[cols].to_dict('records')

    def deal_check(self, data):
        asking = float(data.get('asking_price') or 0)
        if asking <= 0:
            raise ValueError('Enter the asking price.')
        result = self.valuate(data)
        fair, low, high = result['price'], result['range']['low'], result['range']['high']
        diff_pct = (asking - fair) / fair * 100
        if asking <= low:
            verdict = ('great', 'Great deal', 'Priced below the expected range. Check the papers and the engine — then move fast.')
        elif diff_pct <= 3:
            verdict = ('good', 'Fair price', 'In line with the market for this condition.')
        elif asking <= high:
            verdict = ('warning', 'Slightly high', 'Upper end of the market. There is room to bargain.')
        else:
            verdict = ('critical', 'Overpriced', 'Above what comparable bikes sell for.')
        result['deal'] = {'asking': asking, 'diff_pct': round(diff_pct, 1), 'diff': round(asking - fair, -2),
                          'code': verdict[0], 'title': verdict[1], 'text': verdict[2],
                          'offer': round(min(asking, (fair + low) / 2), -3)}
        return result

    BOARD_SIZE = 24

    def board_bikes(self):
        """The bikes on the board: Pakistan's most ridden, at most three per brand (four for Honda), plus the
        best-selling scooter, electric and big bike so every kind of rider finds theirs."""
        import market_calibration as mc
        pool = [b for b in sorted(CATALOG, key=lambda b: -b['pop'])
                if b['is_current'] or mc.on_market(b['make'], b['model'], 'bike')]
        picked, per_make = [], {}
        for b in pool:
            if len(picked) >= self.BOARD_SIZE - 3:
                break
            if per_make.get(b["make"], 0) < (4 if b["make"] == "Honda" else 3):
                picked.append(b)
                per_make[b['make']] = per_make.get(b['make'], 0) + 1
        for want in (lambda b: b['category'] == 'Scooter' and b['fuel_type'] != 'Electric',
                     lambda b: b['fuel_type'] == 'Electric',
                     lambda b: b['retention_class'] == 'heavy' and b['is_current']):
            if not any(want(b) for b in picked):
                extra = next((b for b in pool if want(b) and b not in picked), None)
                if extra:
                    picked.append(extra)
        return picked

    def board(self):
        """Each board bike priced for every year it is really on sale — in typical condition,
        the very price a valuation of that bike and year gives before any question is answered."""
        import market_calibration as mc
        mc._load()
        if self._board is not None and self._board_stamp == mc._stamp:
            return self._board
        table = self.anchors()
        items = []
        for b in self.board_bikes():
            years = self.years(b)
            if mc.crawled(b['make'], b['model'], 'bike'):
                # only the years really on sale on PakWheels (and this year's, sold new): the
                # board shows prices, not guesses
                years = [y for y in years if (mc.asked(b['make'], b['model'], y, 'bike')[1] or [0, 0])[1] >= 3
                         or (b['is_current'] and y == CURRENT_YEAR)]
            if not years:
                continue
            prices = [round(table[(b['make'], b['model'], y)][1], -2) for y in years]
            items.append({'key': f"{b['make']}|{b['model']}", 'make': b['make'], 'model': b['model'],
                          'category': b['category'], 'engine_cc': b['engine_cc'], 'fuel_type': b['fuel_type'],
                          'transmission': b['transmission'] or '',
                          'is_current': b['is_current'], 'new_price': self.new_price(b),
                          'year': years[-1], 'first_year': years[0], 'price': prices[-1],
                          'by_year': [{'year': y, 'price': p} for y, p in zip(years, prices)]})
        self._board = {'updated_at': int(time.time()), 'items': items}
        self._board_stamp = mc._stamp
        return self._board

    def stats(self):
        return {**self.meta['stats'], 'metrics': {'holdout': self.meta['holdout'], 'range_coverage': self.meta['range_coverage']}}


if __name__ == '__main__':
    # run through the module's own name, so the saved model refers to bikes.Relative and
    # not to __main__.Relative — which the web server could not load
    import bikes
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'generate':
        bikes.generate(int(sys.argv[2]) if len(sys.argv) > 2 else 150000)
    elif cmd == 'train':
        bikes.train()
    else:
        print(__doc__)
