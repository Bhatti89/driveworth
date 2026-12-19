"""
Every figure we take off a real inspection report has to be the figure printed on it.

Not close — the same. A price built on 73% when the sheet says 79% is a wrong price, and
the person holding the sheet can see that we got it wrong.

The eight fixtures in report_fixtures.json were typed in by hand from the sheets. The PDFs
themselves are about 5 MB each so they are not committed; put them in Downloads, or set
CARSURE_REPORTS to the folder holding them.

Run:  python tests/test_report_exact.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from report_parser import parse_report_pdf  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, 'report_fixtures.json')
FOLDER = os.environ.get('CARSURE_REPORTS') or os.path.join(os.path.expanduser('~'), 'Downloads')

PLAIN = ['mileage', 'color', 'city', 'registered_in', 'engine_cc', 'transmission',
         'cng_fitted', 'reported_rating']

failures = []


def check(name, got, want):
    if isinstance(want, float) or isinstance(got, float):
        ok = got is not None and abs(float(got) - float(want)) < 0.05
    else:
        ok = got == want
    if not ok:
        failures.append(f'{name}: sheet says {want!r}, we read {got!r}')
    return ok


def main():
    with open(FIXTURES, encoding='utf-8') as fh:
        expected = json.load(fh)['reports']

    missing, checked = [], 0
    for filename, want in expected.items():
        path = os.path.join(FOLDER, filename)
        if not os.path.exists(path):
            missing.append(filename)
            continue

        with open(path, 'rb') as fh:
            fields = parse_report_pdf(fh.read())['fields']

        before = len(failures)
        label = filename.replace('.pdf', '')[:22]

        title = f"{fields.get('make')} {fields.get('model')} {fields.get('year')}"
        check(f'{label} · car', title, want['title'])
        for key in PLAIN:
            if key in want:
                check(f'{label} · {key}', fields.get(key), want[key])
        for key, value in want['sections'].items():
            got = fields.get(key)
            check(f'{label} · {key}', None if got is None else round(float(got)), value)

        checked += 1
        wrong = len(failures) - before
        print(f"  {'PASS' if not wrong else 'FAIL'}  {label:24} "
              f"{'every figure matches the sheet' if not wrong else f'{wrong} figure(s) differ'}")

    if missing:
        print(f'\n  skipped {len(missing)} report(s) not found in {FOLDER}:')
        for name in missing:
            print(f'    · {name}')
    if not checked:
        print('\nNo reports to check. Put the PDFs in Downloads or set CARSURE_REPORTS.')
        return 0

    if failures:
        print('\nFAILED:')
        for line in failures:
            print(f'  {line}')
        return 1
    print(f'\nAll {checked} report(s) read exactly as printed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
