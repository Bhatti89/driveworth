"""
Checks the CarSure report parser: a real report's text, and every car in the catalog
written the way reports title them.

Run:  python tests/test_report_parser.py
"""

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pk_catalog import CATALOG, CURRENT_YEAR  # noqa: E402
from report_parser import parse_report_text  # noqa: E402
from valuation import overall_rating  # noqa: E402

SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'carsure_sample.txt')

EXPECTED = {
    'year': 2014, 'make': 'Toyota', 'model': 'Hilux', 'variant': 'Vigo Champ G',
    'mileage': 61239, 'color': 'White', 'city': 'Karachi',
    'engine_pct': 100, 'brakes_pct': 95, 'suspension_pct': 80, 'interior_pct': 93,
    'ac_pct': 92, 'electrical_pct': 100, 'exterior_pct': 35, 'tyres_pct': 78,
    'accident_points': 0, 'reported_rating': 7.7,
}


def every_car_in_the_catalog(body):
    """Reports title cars both ways round — "2014 Toyota Hilux" and "Toyota Yaris 2021"."""
    misses = []
    for car in CATALOG:
        year = min(car['year_to'], CURRENT_YEAR)
        for title in (f"{year} {car['make']} {car['model']} {car['variant']}",
                      f"{car['make']} {car['model']} {year}"):
            fields = parse_report_text(title + '\n' + body)['fields']
            if (fields.get('make'), fields.get('model'), fields.get('year')) != (car['make'], car['model'], year):
                misses.append(f"{title} -> {fields.get('make')} {fields.get('model')} {fields.get('year')}")
    return misses


def main():
    text = io.open(SAMPLE, encoding='utf-8').read()
    result = parse_report_text(text)
    fields = result['fields']
    failures = []

    for key, want in EXPECTED.items():
        got = fields.get(key)
        if got != want:
            failures.append(f'  {key}: expected {want!r}, got {got!r}')

    # the rating we compute from the sections should land on the one the sheet prints
    computed = overall_rating({k: fields[k] for k in
                               ('engine_pct', 'exterior_pct', 'suspension_pct', 'interior_pct',
                                'brakes_pct', 'ac_pct', 'electrical_pct', 'tyres_pct')},
                              fields.get('accident_points', 0))
    if abs(computed - fields['reported_rating']) > 0.5:
        failures.append(f'  overall rating: computed {computed}, sheet says {fields["reported_rating"]}')

    misses = every_car_in_the_catalog(text.split('\n', 1)[1])
    if misses:
        failures.append(f'{len(misses)} of {len(CATALOG) * 2} catalog titles not recognised: ' + '; '.join(misses[:5]))

    if failures:
        print('FAILED:')
        print('\n'.join(failures))
        return 1
    print(f'PASSED — read {len(fields)} fields from the report; '
          f'rating {computed}/10 vs {fields["reported_rating"]}/10 printed on the sheet; '
          f'all {len(CATALOG) * 2} catalog titles recognised')
    return 0


if __name__ == '__main__':
    sys.exit(main())
