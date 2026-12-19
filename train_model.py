"""
Car Price Predictor (Pakistan) — model training.

Compares Ridge, Random Forest and Histogram Gradient Boosting with 5-fold
cross-validation on log(price) and keeps the one with the lowest average error in
rupees (MAE). It then trains 10th/90th percentile models for the price range and
writes market statistics for the dashboard.

Run:  python train_model.py
Outputs: models/price_model.joblib, models/metadata.json
"""

import json
import os
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, r2_score
from sklearn.model_selection import KFold, cross_validate, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from pk_catalog import CATALOG, CURRENT_YEAR
import valuation
from valuation import (CATEGORICAL, HISTORY_KEYS, NUMERIC, FEATURES, SECTION_KEYS, SECTION_WEIGHTS, TYPICAL_PATH,
                       RelativeToNewPrice, mileage_class, prepare, typical_mileage, typical_profile,
                       typical_section)

DATA = 'data/pk_used_cars.csv'


# `model` and `variant` both have more distinct values than HistGradientBoosting accepts
# as a category (it allows 255; the catalog has 600+ models and 700+ variants). Both are
# encoded as a number ordered by the car's new price instead, so a split on "everything
# cheaper than a Cultus" is one cut rather than four hundred. The ordering comes from the
# catalog's own price list, never from the target, so it leaks nothing.
PRICE_ORDERED = ['model', 'variant']


def _price_order(column):
    """Every value of that column, cheapest car first."""
    cheapest = {}
    for c in CATALOG:   # a name can appear under several cars — rank it by its cheapest
        key = c[column]
        cheapest[key] = min(cheapest.get(key, c['ref_price']), c['ref_price'])
    return sorted(cheapest, key=lambda v: (cheapest[v], v))


PRICE_ORDERS = {col: _price_order(col) for col in PRICE_ORDERED}
OTHER_CATEGORICAL = [c for c in CATEGORICAL if c not in PRICE_ORDERED]
CATEGORICAL_MASK = ([False] * len(PRICE_ORDERED) + [True] * len(OTHER_CATEGORICAL)
                    + [False] * len(NUMERIC))


def ordinal():
    return ColumnTransformer(
        [(col, OrdinalEncoder(categories=[PRICE_ORDERS[col]], handle_unknown='use_encoded_value',
                              unknown_value=-1), [col]) for col in PRICE_ORDERED]
        + [('cat', OrdinalEncoder(handle_unknown='use_encoded_value', unknown_value=-1), OTHER_CATEGORICAL),
           ('num', 'passthrough', NUMERIC)])


def log_target(estimator):
    return RelativeToNewPrice(estimator)


def hgb(**kw):
    # Tuned on a hold-out split: deeper trees and a slower learning rate over more rounds
    # took the error from 3.39% to 3.27% (see README, "Accuracy").
    return make_pipeline(ordinal(), HistGradientBoostingRegressor(
        max_iter=6000, learning_rate=0.03, max_leaf_nodes=31, min_samples_leaf=30,
        l2_regularization=1.0, early_stopping=False, categorical_features=CATEGORICAL_MASK,
        random_state=42, **kw))


def candidates():
    ridge = make_pipeline(ColumnTransformer([
        ('cat', OneHotEncoder(handle_unknown='ignore'), CATEGORICAL),
        ('num', StandardScaler(), NUMERIC),
    ]), Ridge(alpha=1.0))
    forest = make_pipeline(ordinal(), RandomForestRegressor(
        n_estimators=200, max_features=0.5, min_samples_leaf=2, n_jobs=-1, random_state=42))
    return {
        'Ridge Regression': log_target(ridge),
        'Random Forest': log_target(forest),
        'Gradient Boosting': log_target(hgb()),
    }


def smooth_curve(frame, value_col, how='median', span=2, max_age=45):
    """Median (or mode) of a column per car age, smoothed over neighbouring ages."""
    curve = {}
    for age in range(max_age + 1):
        window = frame[(frame['age'] >= age - span) & (frame['age'] <= age + span)]
        if len(window) < 15:
            window = frame[(frame['age'] >= age - span * 3) & (frame['age'] <= age + span * 3)]
        if len(window) < 5:
            continue
        values = window[value_col]
        curve[str(age)] = (round(float(values.median()), 1) if how == 'median'
                           else values.mode().iloc[0])
    return curve


def measure_typical(raw):
    """What a typical car of each age looks like — measured, not assumed.

    The form's starting values and the "average condition" baseline come from here, so
    a valuation with nothing filled in lands on what that car really sells for.
    """
    frame = raw.assign(age=CURRENT_YEAR - raw['year'])
    frame['mileage_class'] = [mileage_class(b, a) for b, a in zip(frame['body_type'], frame['assembly'])]

    profile = {key: smooth_curve(frame, key, how='mode')
               for key in ('owners', 'paint_status', 'service_history', 'engine_overhauled', 'cng_fitted',
                           *HISTORY_KEYS)}
    profile['accident_points'] = {k: int(round(v)) for k, v in
                                  smooth_curve(frame, 'accident_points').items()}

    return {
        'measured_at': time.strftime('%Y-%m-%d'),
        'listings': int(len(frame)),
        'mileage': {cls: {k: int(round(v, -3)) for k, v in
                          smooth_curve(frame[frame['mileage_class'] == cls], 'mileage').items()}
                    for cls in frame['mileage_class'].unique()},
        'sections': {key: smooth_curve(frame, key) for key in SECTION_KEYS},
        'profile': profile,
    }


def calibrate_typical(raw, model, measured, max_age=45, start_offsets=None):
    """Nudge the typical-condition curve until it prices the median car correctly.

    For every (variant, year) with enough listings we value a car with nothing filled
    in and compare it with what those listings actually sold for. One point on every
    section moves the price by about `pts_per_point`, so the gap converts straight
    into a section offset.
    """
    valuation._measured = {**measured, 'section_offset': dict(start_offsets or {})}
    frame = raw.assign(age=CURRENT_YEAR - raw['year'])
    groups = frame.groupby(['make', 'model', 'variant', 'year']).filter(lambda g: len(g) >= 15)
    keys = groups.groupby(['make', 'model', 'variant', 'year', 'body_type', 'assembly',
                           'engine_cc', 'fuel_type', 'transmission']).agg(
        n=('price', 'size'), median_price=('price', 'median'), age=('age', 'first')).reset_index()

    rows = []
    for k in keys.itertuples(index=False):
        age = int(k.age)
        rows.append({
            'make': k.make, 'model': k.model, 'variant': k.variant, 'year': int(k.year),
            'body_type': k.body_type, 'engine_cc': int(k.engine_cc), 'fuel_type': k.fuel_type,
            'transmission': k.transmission, 'assembly': k.assembly,
            'mileage': typical_mileage(age, k.body_type, k.assembly),
            **{s: typical_section(age, s) for s in SECTION_KEYS},
            **typical_profile(age),
        })
    preds = model.predict(prepare(pd.DataFrame(rows)))
    keys['ratio'] = preds / keys['median_price']

    pts_per_point = sum(SECTION_WEIGHTS.values()) / 10      # price move per point on every section
    offsets = {}
    for age in range(max_age + 1):
        window = keys[(keys['age'] >= age - 3) & (keys['age'] <= age + 3)]
        if len(window) < 8:
            window = keys[(keys['age'] >= age - 8) & (keys['age'] <= age + 8)]
        if len(window) < 5:
            continue
        gap = float(np.log(window['ratio'].median()))        # + means we price too high
        already = (start_offsets or {}).get(str(age), 0)
        offsets[str(age)] = round(float(np.clip(already + gap / pts_per_point, -5, 25)), 1)

    gap_now = float(np.median(np.abs(keys['ratio'] - 1))) * 100
    return offsets, gap_now


def within(y_true, y_pred, pct):
    return float(np.mean(np.abs(y_pred - y_true) / y_true <= pct))


def main():
    t0 = time.time()
    raw = pd.read_csv(DATA, keep_default_na=False)  # 'None' is a real value (no accident)
    X, y = prepare(raw), raw['price'].astype(float)
    print(f"Loaded {len(raw):,} listings  ({raw['make'].nunique()} makes, {raw['model'].nunique()} models)")

    X_train, X_test, y_train, y_test, raw_train, raw_test = train_test_split(
        X, y, raw, test_size=0.15, random_state=42)

    # ── 1. model selection with 5-fold CV on the training split ──
    cv = KFold(n_splits=5, shuffle=True, random_state=42)
    comparison = []
    print('\n5-fold cross-validation')
    for name, est in candidates().items():
        s = cross_validate(est, X_train, y_train, cv=cv, n_jobs=1,
                           scoring={'r2': 'r2', 'mae': 'neg_mean_absolute_error',
                                    'mape': 'neg_mean_absolute_percentage_error'})
        row = {'name': name, 'r2': round(s['test_r2'].mean(), 4),
               'r2_std': round(s['test_r2'].std(), 4),
               'mae': round(-s['test_mae'].mean()), 'mape': round(-s['test_mape'].mean() * 100, 2)}
        row['accuracy'] = round(100 - row['mape'], 2)
        comparison.append(row)
        print(f"  {name:20s} R²={row['r2']:.4f} ±{row['r2_std']:.4f}   MAE=Rs {row['mae']:,}   MAPE={row['mape']}%")

    # Selected on MAE — the average error in rupees, which is what a seller actually
    # feels. (MAPE is reported too; on this data the two can disagree by a hair.)
    best = min(comparison, key=lambda r: r['mae'])
    print(f"\nBest by MAE: {best['name']}")

    # ── 2. fit on train, evaluate once on the untouched hold-out ──
    model = candidates()[best['name']].fit(X_train, y_train)
    pred = model.predict(X_test)
    holdout = {
        'r2': round(r2_score(y_test, pred), 4),
        'mae': round(mean_absolute_error(y_test, pred)),
        'mape': round(mean_absolute_percentage_error(y_test, pred) * 100, 2),
        'within_5': round(within(y_test.values, pred, 0.05) * 100, 1),
        'within_10': round(within(y_test.values, pred, 0.10) * 100, 1),
        'within_15': round(within(y_test.values, pred, 0.15) * 100, 1),
        'n': int(len(y_test)),
    }
    # "accuracy" as people mean it: how close the price is on average (100% − MAPE)
    holdout['accuracy'] = round(100 - holdout['mape'], 2)
    print(f"Hold-out: R²={holdout['r2']}  MAE=Rs {holdout['mae']:,}  MAPE={holdout['mape']}%  "
          f"accuracy {holdout['accuracy']}%  within ±10%: {holdout['within_10']}%")

    # ── 3. price range: 10th / 90th percentile models ──
    q_low = log_target(hgb(loss='quantile', quantile=0.10)).fit(X_train, y_train)
    q_high = log_target(hgb(loss='quantile', quantile=0.90)).fit(X_train, y_train)
    # Quantile models are usually too narrow, so widen them (in log space, around the
    # point prediction) by the factor that makes 80% of hold-out prices fall inside.
    c, lo, hi, yt = np.log(pred), np.log(q_low.predict(X_test)), np.log(q_high.predict(X_test)), np.log(y_test.values)
    lo, hi = np.minimum(lo, c - 0.01), np.maximum(hi, c + 0.01)
    need = np.where(yt < c, (c - yt) / (c - lo), (yt - c) / (hi - c))
    range_scale = float(np.quantile(need, 0.80))
    raw_cov = float(np.mean(need <= 1)) * 100
    coverage = round(float(np.mean(need <= range_scale)) * 100, 1)
    print(f"80% range: raw coverage {raw_cov:.1f}% → scale ×{range_scale:.2f} → {coverage}%")

    # ── 4. which inputs matter most (permutation importance, hold-out sample) ──
    sample = X_test.sample(min(2500, len(X_test)), random_state=0)
    imp = permutation_importance(model, sample, y_test.loc[sample.index], n_repeats=3,
                                 random_state=0, scoring='neg_mean_absolute_percentage_error', n_jobs=1)
    importance = sorted(({'feature': f, 'importance': round(float(v), 5)}
                         for f, v in zip(FEATURES, imp.importances_mean)), key=lambda r: -r['importance'])

    # ── 5. refit everything on all data for serving ──
    model = candidates()[best['name']].fit(X, y)
    q_low = log_target(hgb(loss='quantile', quantile=0.10)).fit(X, y)
    q_high = log_target(hgb(loss='quantile', quantile=0.90)).fit(X, y)
    os.makedirs('models', exist_ok=True)
    joblib.dump({'model': model, 'q_low': q_low, 'q_high': q_high, 'range_scale': range_scale,
                 'features': FEATURES},
                'models/price_model.joblib', compress=3)

    measured = measure_typical(raw)
    # two passes: the first offset moves the prices, so measure again and top it up
    offsets, gap = calibrate_typical(raw, model, measured)
    print(f'   Typical-car calibration: median gap {gap:.1f}% → ', end='')
    offsets, gap = calibrate_typical(raw, model, measured, start_offsets=offsets)
    print(f'{gap:.1f}% → ', end='')
    offsets, gap = calibrate_typical(raw, model, measured, start_offsets=offsets)
    print(f'{gap:.1f}%  (offsets {min(offsets.values()):.1f}–{max(offsets.values()):.1f} points)')
    measured['section_offset'] = offsets
    valuation._measured = measured
    with open(TYPICAL_PATH, 'w', encoding='utf-8') as f:
        json.dump(measured, f, indent=1)
    print('   Saved models/typical_profile.json (what a typical car of each age looks like)')

    meta = build_metadata(raw, best, comparison, holdout, coverage, importance)
    with open('models/metadata.json', 'w', encoding='utf-8') as f:
        json.dump(meta, f, indent=1)
    print(f"\nSaved models/price_model.joblib and models/metadata.json  ({time.time() - t0:.0f}s)")


def build_metadata(raw, best, comparison, holdout, coverage, importance):
    ref = {(c['make'], c['model'], c['variant']): c['ref_price'] for c in CATALOG}
    raw = raw.assign(age=CURRENT_YEAR - raw['year'],
                     retained=raw['price'] / [ref[k] for k in zip(raw['make'], raw['model'], raw['variant'])])

    makes = []
    for make, g in raw.groupby('make'):
        mid = g[g['age'].between(3, 7)]
        makes.append({'make': make, 'listings': int(len(g)), 'median_price': int(g['price'].median()),
                      'models': int(g['model'].nunique()),
                      'retention_5y': round(float(mid['retained'].median()) * 100, 1) if len(mid) >= 20 else None})

    models = []
    for (make, model), g in raw.groupby(['make', 'model']):
        mid = g[g['age'].between(4, 6)]
        models.append({'make': make, 'model': model, 'listings': int(len(g)),
                       'median_price': int(g['price'].median()),
                       'retention_5y': round(float(mid['retained'].median()) * 100, 1) if len(mid) >= 15 else None})

    by_year = raw.groupby('year')['price'].agg(['median', 'count']).reset_index()
    cities = raw.groupby('city').agg(listings=('price', 'size'), median_price=('price', 'median'),
                                     retained=('retained', 'median')).reset_index()
    cities['index'] = (cities['retained'] / raw['retained'].median() * 100).round(1)

    return {
        'model_name': best['name'],
        'trained_at': time.strftime('%Y-%m-%d'),
        'metrics': {'cv': best, 'holdout': holdout, 'range_coverage': coverage},
        'comparison': comparison,
        'importance': importance,
        'dataset': {
            'listings': int(len(raw)), 'makes': int(raw['make'].nunique()),
            'models': int(raw[['make', 'model']].drop_duplicates().shape[0]),
            'variants': int(raw[['make', 'model', 'variant']].drop_duplicates().shape[0]),
            'cities': int(raw['city'].nunique()),
            'median_price': int(raw['price'].median()), 'avg_mileage': int(raw['mileage'].mean()),
            'year_min': int(raw['year'].min()), 'year_max': int(raw['year'].max()),
        },
        'makes': sorted(makes, key=lambda m: -m['listings']),
        'models': sorted(models, key=lambda m: -m['listings']),
        'by_year': [{'year': int(r.year), 'median_price': int(r['median']), 'listings': int(r['count'])}
                    for _, r in by_year.iterrows()],
        'cities': [{'city': r.city, 'listings': int(r.listings), 'median_price': int(r.median_price),
                    'index': float(r['index'])} for _, r in cities.sort_values('listings', ascending=False).iterrows()],
        'fuel': raw['fuel_type'].value_counts().to_dict(),
        'body': raw['body_type'].value_counts().to_dict(),
        'transmission': raw['transmission'].value_counts().to_dict(),
        'assembly': raw['assembly'].value_counts().to_dict(),
    }


if __name__ == '__main__':
    main()
