"""
One price per car version per model year, for a car in typical condition — the anchor every
valuation and the live board stand on.

Built once per model and market calibration (a few seconds for the whole catalog):
  1. the model's price, times the market correction (market_calibration.py), kept within
     0.6–1.6x of what that model year sells for (the guard);
  2. pulled onto the PakWheels listings (market_fit.py): the whole model year, then each
     engine/gearbox group, then each version the ads name — every cell in proportion to its
     listings, neighbouring years lending theirs;
  3. never above what the same version costs new today (+2%), before and after step 4;
  4. never dearer (beyond ORDER_TOL) for an older model year than for a newer one of the
     same version: the years are fitted with isotonic regression, weighted by listings;
  5. wherever 3+ listings back a cell, held inside its band after the fit: a model year
     within 12%, an engine/gearbox group within 10%, a single version within 7%.

A valuation asks `adjust(car, year)` — the multiplier from step 1's price to the anchor —
and applies it to everything it prices for that car, so the answers stay consistent with
each other and with the board.
"""

import math
import re
import threading

import numpy as np
import pandas as pd

import market_calibration as mc
import market_fit as fit
from pk_catalog import CATALOG, CURRENT_YEAR
from valuation import SECTION_KEYS, prepare, typical_mileage, typical_profile, typical_section

NEW_CAP = 1.02
TRIM_TOL = 0.08          # a version dearer new may sell this much below a cheaper one
TRIM_SPREAD = 0.35       # versions pooled to one price keep this share of their new-price gap
ORDER_TOL = 0.03          # an older year may stay this much dearer than the next (sellers do ask it)
ORDERED_YEARS = 25       # older than this, a car is a classic and the market may pay more for it

_lock = threading.Lock()
_cache = {}


def typical_row(car, year):
    """One 'typical condition' listing of this version in that model year."""
    age = CURRENT_YEAR - year
    row = {
        'make': car['make'], 'model': car['model'], 'variant': car['variant'], 'year': year,
        'mileage': typical_mileage(age, car['body_type'], car['assembly']), 'body_type': car['body_type'],
        'engine_cc': car['engine_cc'], 'fuel_type': car['fuel_type'],
        'transmission': car['transmission'], 'assembly': car['assembly'],
        **typical_profile(age),
    }
    for key in SECTION_KEYS:
        row[key] = typical_section(age, key)
    return row


def evidence(n):
    """How much a model year's price counts in the fit: a year with its own listings far
    more than one the model had to guess."""
    return 0.25 if not n else 1 + 2 * min(n, 30)


def isotonic(values, weights, tol=0.0):
    """Non-decreasing least-squares fit (pool adjacent violators), in log space. With `tol`,
    an older year may stay up to that share dearer than the next before it is pooled."""
    slack = np.log(1 + tol)
    blocks = []                                   # [mean, weight, count]
    for v, w in zip(np.log(values), weights):
        blocks.append([v, w, 1])
        while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0] + slack:
            v2, w2, n2 = blocks.pop()
            v1, w1, n1 = blocks.pop()
            blocks.append([(v1 * w1 + v2 * w2) / (w1 + w2), w1 + w2, n1 + n2])
    out = []
    for v, _, n in blocks:
        out += [float(np.exp(v))] * n
    return out


def ordered(years, targets, weights, tol=0.0):
    """Fit the recent years in order; classics keep their own prices."""
    start = next((i for i, y in enumerate(years) if y >= CURRENT_YEAR - ORDERED_YEARS), len(years))
    return list(targets[:start]) + (isotonic(targets[start:], weights[start:], tol) if start < len(years) else [])


SPEC_BAND = 0.10          # an engine/gearbox group in a year with 3+ listings: within 10% of them
MODEL_BAND = 0.12         # a model year with 3+ listings, its versions weighted as they are listed
OWN_BAND = 0.07          # a version-year with 3+ ads naming it
OWN_BAND_LOOSE = 0.10    # ... or 3+ ads that most likely are it


def _key(c):
    return (c['make'], c['model'], c['variant'])


def _spec(c):
    return mc.spec_key(c['fuel_type'], c['engine_cc'], c['transmission'])


def _groups(cars, y):
    """The versions of one model on sale in year y, by engine/gearbox group."""
    out = {}
    for c in cars:
        if c['year_from'] <= y <= min(c['year_to'], CURRENT_YEAR):
            out.setdefault(_spec(c), []).append(c)
    return out


def _group_price(price, group, y):
    """Where a group sits: its versions weighted as the year's listings matched them, or by
    how common each is when none did."""
    seen = mc.matched(group[0]['make'], group[0]['model'], y)
    if any(seen.get(c['variant']) for c in group):
        w = [seen.get(c['variant'], 0) + 0.3 for c in group]
    else:
        w = [c['pop'] + 1 for c in group]
    return fit.mean_price([price[(_key(c), y)] for c in group], w)


def _compress(price, cars):
    """Trim levels of one engine and gearbox drift together as a car ages: a 30-year-old GLX
    is not 50% dearer than the GL beside it, whatever their prices were new."""
    for y in sorted({y for c in cars for y in _years(c)}):
        alpha = max(0.55, 1 - (CURRENT_YEAR - y) / 45)
        for group in _groups(cars, y).values():
            if len(group) < 2:
                continue
            mid = fit.mean_price([price[(_key(c), y)] for c in group], [c['pop'] + 1 for c in group])
            for c in group:
                k = (_key(c), y)
                price[k] = mid * (price[k] / mid) ** alpha


def _model_gap(price, cars, y):
    """(log gap, listings) of a model year: each engine/gearbox group's listings against that
    group's price, weighted by how many are listed — so a year listed mostly as the cheap
    version is compared with the cheap version."""
    num, n = 0.0, 0
    for sp, group in _groups(cars, y).items():
        seen = mc.asked_spec(cars[0]['make'], cars[0]['model'], y, sp)
        if not seen or not seen[1]:
            continue
        g = math.log(seen[0] * mc.discount() / _group_price(price, group, y))
        if abs(g) > fit.MAX_GAP:
            continue
        num += g * seen[1]
        n += seen[1]
    return (num / n, n) if n else None


def _to_market(price, cars):
    """Correct one model's table (price[(version key, year)]) onto its listings: model year,
    then engine/gearbox group, then single version (market_fit.py)."""
    make, model = cars[0]['make'], cars[0]['model']
    years = sorted({y for (k, y) in price if k[:2] == (make, model)})
    # 1. the whole model, year by year
    cells = {}
    for y in years:
        gap = _model_gap(price, cars, y)
        if gap:
            cells[y] = gap
    corr = fit.spread(cells, years)
    for c in cars:
        for y in _years(c):
            price[(_key(c), y)] *= math.exp(corr[y])
    # 2. each engine/gearbox group
    for sp in {_spec(c) for c in cars}:
        group = [c for c in cars if _spec(c) == sp]
        gy = sorted({y for c in group for y in _years(c)})
        cells = {}
        for y in gy:
            seen = mc.asked_spec(make, model, y, sp)
            on = [c for c in group if y in _years(c)]
            if seen and seen[1] and on:
                cells[y] = (math.log(seen[0] * mc.discount() / _group_price(price, on, y)), seen[1])
        corr = fit.spread(cells, gy)
        for c in group:
            for y in _years(c):
                price[(_key(c), y)] *= math.exp(corr[y])
    # 3. single versions, where the ads name them
    for c in cars:
        ys = _years(c)
        cells = {}
        for y in ys:
            own = _own_cell(c, y)
            if own:
                cells[y] = (math.log(own[0] * mc.discount() / price[(_key(c), y)]), own[1])
        corr = fit.spread(cells, ys)
        for y in ys:
            price[(_key(c), y)] *= math.exp(corr[y])


def _years(c):
    return list(range(c['year_from'], min(c['year_to'], CURRENT_YEAR) + 1))


def _bands(price, cars):
    """Wherever 3+ listings back a model year, a group or a version, hold it in its band —
    broadest first, so the most specific evidence has the last word."""
    make, model = cars[0]['make'], cars[0]['model']
    years = sorted({y for c in cars for y in _years(c)})
    for y in years:
        gap = _model_gap(price, cars, y)
        if gap and gap[1] >= fit.MIN_BAND_N:
            f = fit.band_factor(1.0, math.exp(gap[0]), MODEL_BAND)
            for c in cars:
                if y in _years(c):
                    price[(_key(c), y)] *= f
        for sp, group in _groups(cars, y).items():
            seen = mc.asked_spec(make, model, y, sp)
            if seen and seen[1] >= fit.MIN_BAND_N:
                f = fit.band_factor(_group_price(price, group, y), seen[0] * mc.discount(), SPEC_BAND)
                for c in group:
                    price[(_key(c), y)] *= f
        for c in cars:
            if y not in _years(c):
                continue
            m, band = _own_market(c, y)
            if m:
                k = (_key(c), y)
                price[k] = min(max(price[k], m * (1 - band)), m * (1 + band))


def _own_cell(c, y):
    """[median, n] of the ads for one version in one year, and whether they name it: its named
    ads unless they are a small, pricier corner of all that matched it; otherwise every ad
    that most likely is it."""
    make, model = c['make'], c['model']
    sure = mc.asked(make, model, y)[0].get(c['variant'])
    every = mc.asked_matched(make, model, y).get(c['variant'])
    if sure and sure[1] and sure[1] >= 0.4 * (every or [0, 0])[1]:
        return [sure[0], sure[1], True]
    if every and every[1]:
        # ads that do not name their version and sit far off the rest of their engine/gearbox
        # group, which has more ads, are more likely something else than a dearer copy of it
        grp = mc.asked_spec(make, model, y, _spec(c))
        if grp and grp[1] >= 2 * every[1] and abs(math.log(every[0] / grp[0])) > math.log(1.15):
            return None
        return [every[0], every[1], False]
    return None


def _own_market(c, y):
    """(market price, band) for one version-year with 3+ ads behind it, or (None, None)."""
    own = _own_cell(c, y)
    if own and own[1] >= fit.MIN_BAND_N:
        return own[0] * mc.discount(), OWN_BAND if own[2] else OWN_BAND_LOOSE
    return None, None


def _build(model):
    rows, keys = [], []
    for c in CATALOG:
        for y in _years(c):
            rows.append(typical_row(c, y))
            keys.append((c, y))
    base = model.predict(prepare(pd.DataFrame(rows))) * np.array(mc.factors(rows, CURRENT_YEAR))

    by_model, raw, price = {}, {}, {}
    for c in CATALOG:
        by_model.setdefault((c['make'], c['model']), []).append(c)
    for (c, y), r, p in zip(keys, rows, base):
        p = float(p)
        raw[(_key(c), y)] = p
        price[(_key(c), y)] = p * mc.guard(r, p)

    table = {}
    for cars in by_model.values():
        _compress(price, cars)
        _to_market(price, cars)
        # order and market pull against each other a little: a few rounds settle them, and
        # the market has the last word wherever 3+ listings back a cell
        for _ in range(3):
            _order_years(price, cars)
            _order_trims(price, cars)
            _in_family(price, cars)
            _bands(price, cars)
        for c in cars:
            for y in _years(c):
                f = price[(_key(c), y)]
                if c['new_price_known']:
                    # pooling can lift the newest year again: the cap holds after the fit too —
                    # unless 3+ sellers of this very version ask more than the showroom (a
                    # premium on a car in short supply, or a price rise the list has not caught)
                    m, band = _own_market(c, y)
                    f = min(f, max(c['ref_price'] * NEW_CAP, m * (1 - band) if m else 0))
                table[(*_key(c), y)] = (raw[(_key(c), y)], f)   # (model x correction, anchor)
    return table


FAMILY = (0.5, 2.0)       # a version no listing speaks for, against its model that year
FAMILY_FAST = 3.5         # ... a performance version may sit this far above
_FAST = re.compile(r'\b(AMG|RS ?\d?|Type R|Evo|Evolution|Turbo|GTS?|M\d|SVR|SRT|Nismo|TRD|GR|V8|V10|V12|'
                   r'Hellcat|Trackhawk|\d{2} AMG|Sport|Supercharged)\b', re.I)


def _in_family(price, cars):
    """A version no listing speaks for is held within FAMILY of what its model sells for that
    year — the market's median where 3+ are listed, else the model's own versions weighted
    by how common each is. A generated catalog row can carry a new price wildly off its
    siblings (a Harrier at ten times the rest); this is where that stops."""
    make, model = cars[0]['make'], cars[0]['model']
    for y in sorted({y for c in cars for y in _years(c)}):
        on = [c for c in cars if y in _years(c)]
        if len(on) < 2:
            continue
        seen = mc.asked(make, model, y)[1]
        if seen and seen[1] >= fit.MIN_BAND_N:
            mid = seen[0] * mc.discount()
        else:
            mid = fit.mean_price([price[(_key(c), y)] for c in on], [c['pop'] + 1 for c in on])
        for c in on:
            own = _own_cell(c, y)
            grp = mc.asked_spec(make, model, y, _spec(c))
            if (own and own[1] >= fit.MIN_BAND_N) or (grp and grp[1] >= fit.MIN_BAND_N):
                continue
            hi = FAMILY_FAST if _FAST.search(c['variant']) else FAMILY[1]
            k = (_key(c), y)
            price[k] = min(max(price[k], mid * FAMILY[0]), mid * hi)


def _weight(c, y):
    """How firmly the market holds one version-year: its own ads, or a share of its group's."""
    own = _own_cell(c, y)
    grp = mc.asked_spec(c['make'], c['model'], y, _spec(c))
    return evidence(max(own[1] if own else 0, (grp[1] if grp else 0) / 3))


def _order_years(price, cars):
    """An older model year of a version is not dearer (beyond ORDER_TOL) than a newer one."""
    for c in cars:
        ys = _years(c)
        target = [price[(_key(c), y)] for y in ys]
        if c['new_price_known']:
            target = [min(t, c['ref_price'] * NEW_CAP) for t in target]
        fitted = ordered(ys, target, [_weight(c, y) for y in ys], ORDER_TOL)
        for y, f in zip(ys, fitted):
            price[(_key(c), y)] = f


def _order_trims(price, cars):
    """Within one engine and gearbox, the version that cost more new is not worth much less
    used (beyond TRIM_TOL) than one that cost less."""
    for y in sorted({y for c in cars for y in _years(c)}):
        for group in _groups(cars, y).values():
            if len(group) < 2:
                continue
            group = sorted(group, key=lambda c: (c['ref_price'], c['variant']))
            keys = [(_key(c), y) for c in group]
            weights = [_weight(c, y) for c in group]
            fitted = isotonic([price[k] for k in keys], weights, TRIM_TOL)
            # versions pooled to one price are spread again a little by what each cost new, so
            # the dearer one still reads dearer — the pool's weighted mean kept
            i = 0
            while i < len(fitted):
                j = i
                while j + 1 < len(fitted) and abs(fitted[j + 1] / fitted[i] - 1) < 1e-9:
                    j += 1
                if j > i:
                    run = range(i, j + 1)
                    logs = [TRIM_SPREAD * math.log(group[k]['ref_price']) for k in run]
                    mid = sum(weights[k] * v for k, v in zip(run, logs)) / sum(weights[k] for k in run)
                    for k, v in zip(run, logs):
                        fitted[k] *= math.exp(v - mid)
                i = j + 1
            for k, f in zip(keys, fitted):
                price[k] = f


def table(model):
    """The anchors for this model and the current calibration, built once and kept."""
    mc._load()
    key = (id(model), mc._stamp)
    with _lock:
        if key not in _cache:
            _cache.clear()
            _cache[key] = _build(model)
        return _cache[key]


def anchor(model, car, year):
    """The typical-condition price of this version in that model year, or None."""
    hit = table(model).get((car['make'], car['model'], car['variant'], int(year)))
    return hit[1] if hit else None


def adjust(model, car, year):
    """Multiplier from the corrected model price to the anchor for this version and year."""
    hit = table(model).get((car['make'], car['model'], car['variant'], int(year)))
    return hit[1] / hit[0] if hit and hit[0] > 0 else 1.0
