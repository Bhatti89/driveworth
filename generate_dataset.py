"""
Builds data/pk_used_cars.csv — a Pakistani used-car market dataset.

Each row is one used-car listing: a car from pk_catalog.py plus its year, mileage,
location, ownership and an inspection report laid out like a PakWheels CarSure sheet —
eight section scores in percent, the 16-point body-frame accident checklist, and the
line items that move a price on their own (paint, service record, overhaul, CNG).

Prices come from the catalog's reference price, a brand-specific depreciation curve
and that inspection report, with market noise on top.

Run:  python generate_dataset.py [n_rows]   (default 150,000)
"""

import os
import sys
import numpy as np
import pandas as pd

from pk_catalog import CATALOG, CITIES, REGISTRATIONS, COLORS, RETENTION, CURRENT_YEAR
from valuation import (ACCIDENT_POINTS_MAX, SECTION_KEYS, SECTION_WEIGHTS, overall_rating,
                       raw_typical_section as typical_section)

RNG = np.random.default_rng(2026)

PAINT = {'Total Genuine': 1.04, 'Few Pieces Touchup': 1.0, 'Partial Repaint': 0.95, 'Full Repaint': 0.86}
SERVICE = {'Full Dealer Record': 1.03, 'Partial Record': 1.0, 'No Record': 0.965}
OWNERS = {'1st Owner': 1.02, '2nd Owner': 1.0, '3rd Owner': 0.975, '4th+ Owner': 0.95}
# history and paperwork — what a buyer asks before he asks about the engine
USAGE = {'Private': 1.0, 'Rent a car': 0.94, 'Taxi / ride-hailing': 0.90}
DOCUMENTS = {'Complete original file': 1.0, 'Duplicate file / papers missing': 0.95, 'Open letter': 0.93}
RUST = {'None': 1.0, 'Surface rust': 0.975, 'Heavy rust': 0.90}
MODIFIED = {'Stock': 1.0, 'Minor (alloys, lights)': 1.0, 'Heavily modified': 0.94}
COASTAL = {'Karachi', 'Hyderabad', 'Thatta', 'Badin', 'Gwadar', 'Hub', 'Turbat'}


def retention(age, cls):
    """Share of today's new price a car of this age keeps."""
    first_hit, decay, floor = RETENTION[cls]
    if age <= 0:
        return 0.97  # "zero meter" cars still sell a little under showroom + own money
    return (1 - first_hit) * (floor + (1 - floor) * np.exp(-decay * age))


def pick(options, weights, size=None):
    w = np.asarray(weights, dtype=float)
    return RNG.choice(options, p=w / w.sum(), size=size)


def one_listing(car):
    y0, y1 = car['year_from'], min(car['year_to'], CURRENT_YEAR)
    years = np.arange(y0, y1 + 1)
    # used market skews toward cars 3–10 years old
    ages = CURRENT_YEAR - years
    yw = np.exp(-((ages - 6) ** 2) / 60) + 0.15 + 0.012 * ages  # keep the old-car tail populated
    year = int(pick(years, yw))
    age = CURRENT_YEAR - year

    # ── what it has been used for: a taxi runs twice the distance and wears its seats out ──
    taxi_able = (car['body_type'] in ('Sedan', 'Hatchback') and car['assembly'] == 'Local'
                 and car['ref_price'] < 9_000_000 and age <= 15)
    p_taxi = 0.10 if taxi_able else 0.01
    p_rent = 0.06 if car['body_type'] in ('Sedan', 'SUV', 'MPV', 'Van') and car['assembly'] == 'Local' else 0.015
    usage = pick(list(USAGE), [1 - p_taxi - p_rent, p_rent, p_taxi])

    # ── mileage ──
    annual = RNG.lognormal(np.log(13000), 0.35)
    if usage == 'Taxi / ride-hailing':
        annual *= 1.9
    elif usage == 'Rent a car':
        annual *= 1.5
    if car['assembly'] == 'Imported':
        annual *= 0.8  # JDM imports arrive with low odometer readings
    if car['body_type'] in ('Van', 'Pickup'):
        annual *= 1.4
    mileage = int(max(0, annual * max(age, 0.15) + RNG.normal(0, 2000)))
    mileage = int(round(mileage, -2)) if mileage > 1000 else mileage

    # ── the inspection sheet ──
    # One hidden "how well was it kept" factor drives every section, exactly like a real
    # car: a cared-for example scores well everywhere.
    care = RNG.normal(0, 1)
    extra_km = (mileage - 13000 * max(age, 0.5)) / 100000

    sections = {}
    for key in SECTION_KEYS:
        base = typical_section(age, key) + care * 8 - extra_km * 5
        sections[key] = float(np.clip(round(base + RNG.normal(0, 9), 1), 5, 100))

    # One car in six has been in the wars — a smashed and repaired panel, a dead AC, a
    # tired interior. Real inspection sheets show scores as low as 14%, and without
    # cars like these in the data the model cannot price the ones people actually ask
    # it about.
    rough = RNG.random() < 0.17
    if rough:
        for key in ('exterior_pct', 'interior_pct', 'ac_pct', 'suspension_pct'):
            if RNG.random() < 0.7:
                sections[key] = float(np.clip(round(sections[key] - RNG.uniform(15, 55), 1), 5, 100))

    city = pick(list(CITIES), [v[0] for v in CITIES.values()])
    coastal = city in COASTAL
    # a flooded car: water in the wiring and the carpets, which no wash gets out
    flood = 'Yes' if RNG.random() < (0.03 if coastal else 0.01) else 'No'
    p_surface = float(np.clip(0.02 + age * 0.012, 0, 0.45)) * (1.6 if coastal else 1.0)
    p_heavy = float(np.clip(age * 0.004 - care * 0.005, 0, 0.2)) * (1.6 if coastal else 1.0)
    rust = pick(list(RUST), [max(1 - p_surface - p_heavy, 0.05), p_surface, p_heavy])
    wear = {'exterior_pct': {'Surface rust': -5, 'Heavy rust': -15}.get(rust, 0),
            'interior_pct': {'Rent a car': -5, 'Taxi / ride-hailing': -9}.get(usage, 0)
                            + (-10 if flood == 'Yes' else 0),
            'electrical_pct': -15 if flood == 'Yes' else 0}
    for key, points in wear.items():
        sections[key] = float(np.clip(sections[key] + points, 5, 100))

    # body-frame checklist: how many of the 16 points show accident repair
    p_hit = float(np.clip(0.004 + age * 0.0022 - care * 0.004 + (100 - sections['exterior_pct']) / 2200
                          + (0.25 if rough else 0), 0.001, 0.75))
    accident_points = int(RNG.binomial(ACCIDENT_POINTS_MAX, p_hit))

    paint_w = {
        'Total Genuine': max(6 - age * 0.45 + care * 1.5, 0.3),
        'Few Pieces Touchup': 4,
        'Partial Repaint': 1 + age * 0.15 + accident_points * 0.8,
        'Full Repaint': 0.1 + age * 0.06 + (accident_points >= 4) * 3,
    }
    paint = pick(list(paint_w), list(paint_w.values()))
    service = pick(list(SERVICE), [max(5 - age * 0.4 + care, 0.3), 4, 1 + age * 0.15])
    owners = pick(list(OWNERS), [max(6 - age * 0.5, 0.5), 3, 0.5 + age * 0.15, age * 0.08])
    overhauled = 'Yes' if RNG.random() < max(0, (age - 8) * 0.012 + mileage / 3_000_000) else 'No'
    # the three faults that frighten buyers most, more likely on a tired or rough car
    blow = 'Yes' if RNG.random() < np.clip(0.01 + age * 0.004 + (80 - sections['engine_pct']) / 900, 0, 0.3) else 'No'
    slipping = 'Yes' if (car['transmission'] == 'Automatic'
                         and RNG.random() < np.clip(0.004 + age * 0.003, 0, 0.15)) else 'No'
    errors = 'Yes' if RNG.random() < np.clip(0.02 + (90 - sections['electrical_pct']) / 600, 0, 0.35) else 'No'
    cng = 'Yes' if (car['fuel_type'] == 'Petrol' and car['engine_cc'] < 1600
                    and car['assembly'] == 'Local' and RNG.random() < max(0, 0.03 + (2014 - year) * 0.03)) else 'No'

    reg_w = {'Islamabad': 12, 'Lahore': 22, 'Karachi': 20, 'Punjab': 22, 'Sindh': 8, 'KPK': 6,
             'Balochistan': 2, 'Un-Registered': 0}
    if car['assembly'] == 'Imported' and age <= 3:
        reg_w['Un-Registered'] = 40
    if age == 0:
        reg_w['Un-Registered'] = 60
    registered_in = pick(list(reg_w), list(reg_w.values()))
    color = pick(list(COLORS), [v[0] for v in COLORS.values()])

    # paperwork: an open letter means the car was never transferred out of the last name on it
    documents = pick(list(DOCUMENTS), [1, 0.04 + age * 0.004, 0.07])
    modified = pick(list(MODIFIED), [0.85, 0.12, 0.03])
    under_warranty = car['assembly'] == 'Local' and car['is_current'] and age <= 3
    warranty = 'Yes' if under_warranty and RNG.random() < (0.9 if age <= 2 else 0.55) else 'No'
    token_tax = 'Pending' if RNG.random() < 0.05 + age * 0.004 else 'Paid up to date'
    keys = 'One key' if RNG.random() < 0.08 + age * 0.012 else 'Two keys'

    # ── price ──
    price = car['ref_price'] * retention(age, car['retention_class'])
    expected_km = 13000 * max(age, 0.5)
    # the odometer counts most on a newish car; on a 20-year-old one the condition
    # matters far more than the reading (which is often not the original one anyway)
    km_weight = 0.04 + 0.06 * np.exp(-age / 8)
    price *= np.exp(-km_weight * (mileage - expected_km) / 100000) * np.exp(-0.05 * mileage / 100000)

    # every section is measured against what is normal for a car of this age
    for key in SECTION_KEYS:
        price *= 1 + SECTION_WEIGHTS[key] * (sections[key] - typical_section(age, key)) / 10

    price *= max(1 - 0.025 * accident_points, 0.70)  # frame damage is the costliest flaw
    price *= PAINT[paint] * SERVICE[service] * OWNERS[owners]
    price *= 0.92 if overhauled == 'Yes' else 1.0
    price *= 0.85 if blow == 'Yes' else 1.0          # smoking engine — a rebuild is coming
    price *= 0.88 if slipping == 'Yes' else 1.0      # slipping gearbox
    price *= 0.96 if errors == 'Yes' else 1.0        # live fault codes
    price *= 0.97 if cng == 'Yes' else 1.0
    price *= USAGE[usage] * DOCUMENTS[documents] * RUST[rust] * MODIFIED[modified]
    price *= 0.80 if flood == 'Yes' else 1.0         # nobody trusts a flooded car's wiring
    price *= 1.02 if warranty == 'Yes' else 1.0
    price *= 0.985 if token_tax == 'Pending' else 1.0
    price *= 0.99 if keys == 'One key' else 1.0
    price *= CITIES[city][1] * REGISTRATIONS[registered_in] * COLORS[color][1]
    if car['transmission'] == 'Automatic' and not car['is_current'] and car['assembly'] == 'Local':
        price *= 1.03  # automatics carry a premium in local used market
    # Seller-to-seller variation: what is left once everything above is known. Before the
    # history and paperwork questions existed it was 5.5% and hid all of them; they now
    # explain most of it.
    price *= RNG.lognormal(0, 0.035)
    if age <= 1:
        # a zero-meter car still sells under the showroom price once it is second-hand
        price = min(price, car['ref_price'] * (0.98 if age == 0 else 0.94))
    price = int(round(price, -4))  # listings are quoted to the nearest 10,000

    return {
        'make': car['make'], 'model': car['model'], 'variant': car['variant'],
        'year': year, 'mileage': mileage, 'body_type': car['body_type'],
        'engine_cc': car['engine_cc'], 'fuel_type': car['fuel_type'],
        'transmission': car['transmission'], 'assembly': car['assembly'],
        'city': city, 'registered_in': registered_in, 'color': color, 'owners': owners,
        **{k: sections[k] for k in SECTION_KEYS},
        'accident_points': accident_points,
        'overall_rating': overall_rating(sections, accident_points),
        'paint_status': paint, 'service_history': service,
        'engine_overhauled': overhauled, 'cng_fitted': cng,
        'engine_blow': blow, 'gearbox_slipping': slipping, 'computer_errors': errors,
        'usage_type': usage, 'documents': documents, 'flood_damage': flood, 'rust': rust,
        'modified': modified, 'warranty': warranty, 'token_tax': token_tax, 'keys': keys,
        'price': price,
    }


def main(n_rows=150000):
    weights = np.array([c['pop'] for c in CATALOG], dtype=float)
    # every car in the catalog is listed at least three times, so the model has seen each one —
    # even a one-off import — and the rest of the market follows how common each car is
    floor = np.repeat(np.arange(len(CATALOG)), 3)
    idx = np.concatenate([floor, RNG.choice(len(CATALOG), size=max(n_rows - len(floor), 0),
                                            p=weights / weights.sum())])
    rows = [one_listing(CATALOG[i]) for i in idx]
    df = pd.DataFrame(rows)
    os.makedirs('data', exist_ok=True)
    df.to_csv('data/pk_used_cars.csv', index=False)
    print(f"Saved data/pk_used_cars.csv — {len(df):,} listings, {df['make'].nunique()} makes, "
          f"{df[['make', 'model']].drop_duplicates().shape[0]} models")
    print(f"Inspection: average overall rating {df['overall_rating'].mean():.1f}/10, "
          f"{(df['accident_points'] > 0).mean() * 100:.0f}% show frame repair on the checklist")


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 150000)
