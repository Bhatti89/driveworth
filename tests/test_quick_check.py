"""
Checks the two things the no-report path has to get right:

  1. leaving the questions alone must value an ordinary car of that age — the same car the
     sliders and the checklist start on, so the three modes never disagree on a fresh form;
  2. every worse answer must lower the price, and every better one raise it.

And that a reported real price corrects the model slowly: one figure barely moves it, a
settled body of them moves it a lot, and a typo moves it not at all.

Run:  python tests/test_quick_check.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import market_feedback  # noqa: E402
from quick_check import DEFAULT_ANSWERS, QUESTIONS, to_sections  # noqa: E402
from valuation import SECTION_KEYS, typical_section  # noqa: E402

failures = []


def check(name, ok, detail=''):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{(': ' + detail) if detail else ''}")
    if not ok:
        failures.append(name)


def untouched_form_is_an_ordinary_car():
    for age in (1, 4, 9, 16, 28):
        sections, extras = to_sections(DEFAULT_ANSWERS, age)
        typical = {k: typical_section(age, k) for k in SECTION_KEYS}
        off = {k: round(sections[k] - typical[k], 1) for k in SECTION_KEYS if abs(sections[k] - typical[k]) > 0.05}
        check(f'{age}-year-old car starts at typical', not off, str(off) if off else '')
        check(f'{age}-year-old car starts unmarked', extras.get('accident_points') == 0)


def answers_move_the_right_way():
    age = 7
    base, _ = to_sections(DEFAULT_ANSWERS, age)
    for key, question, options, default in QUESTIONS:
        scores = []
        for answer, _, _ in options:
            sections, _ = to_sections({**DEFAULT_ANSWERS, key: answer}, age)
            # how far this answer moved the sections it touches, in total
            scores.append(round(sum(sections[k] - base[k] for k in SECTION_KEYS), 1))
        falling = all(a >= b for a, b in zip(scores, scores[1:]))
        check(f'"{question[:38]}" gets worse downward', falling, str(scores))
        check(f'  its ordinary answer is worth nothing', abs(scores[default]) < 0.05, str(scores[default]))


def the_worst_car_is_worth_least():
    age = 7
    best = {k: o[0][0] for k, _, o, _ in QUESTIONS}
    worst = {k: o[-1][0] for k, _, o, _ in QUESTIONS}
    b, _ = to_sections(best, age)
    n, _ = to_sections(DEFAULT_ANSWERS, age)
    w, extras = to_sections(worst, age)
    total = lambda s: sum(s.values())
    check('best > ordinary > worst', total(b) > total(n) > total(w),
          f'{total(b):.0f} > {total(n):.0f} > {total(w):.0f}')
    check('the worst car flags its faults',
          extras.get('engine_blow') == 'Yes' and extras.get('gearbox_slipping') == 'Yes'
          and extras.get('accident_points', 0) >= 5)


def reported_prices_correct_slowly(tmp_csv):
    market_feedback.PRICES_CSV = tmp_csv
    market_feedback.ADJUST_JSON = tmp_csv.replace('.csv', '.json')
    entry = {'kind': 'Sold', 'make': 'Suzuki', 'model': 'Alto', 'variant': 'VXL AGS Upgraded',
             'year': 2021, 'mileage': 45000, 'city': 'Lahore', 'estimate': 2_000_000}

    factors = []
    for _ in range(12):
        market_feedback.record({**entry, 'price': 2_240_000})      # really sells 12% higher
        market_feedback.build_adjustments()
        factors.append(market_feedback.adjustment_for('Suzuki', 'Alto')['factor'])

    check('one report changes almost nothing', factors[0] == 1.0, f'{factors[0]}')
    check('the correction only ever grows', all(a <= b for a, b in zip(factors, factors[1:])), str(factors[:4]))
    check('it closes most of the gap in the end', 1.06 < factors[-1] < 1.12, f'{factors[-1]}')
    check('it never overshoots the truth', factors[-1] <= 1.12)

    before = market_feedback.adjustment_for('Suzuki', 'Alto')['factor']
    market_feedback.record({**entry, 'price': 200_000})            # a typo: a tenth of the value
    market_feedback.build_adjustments()
    check('a typo is thrown out', market_feedback.adjustment_for('Suzuki', 'Alto')['factor'] == before)

    check('a model nobody reported is untouched',
          market_feedback.adjustment_for('Toyota', 'Corolla')['factor'] == 1.0)


def main():
    import tempfile
    print('An untouched form values an ordinary car')
    untouched_form_is_an_ordinary_car()
    print('\nEvery answer moves the price the way it should')
    answers_move_the_right_way()
    the_worst_car_is_worth_least()
    print('\nReal prices people report correct the model slowly')
    with tempfile.TemporaryDirectory() as tmp:
        reported_prices_correct_slowly(os.path.join(tmp, 'prices.csv'))

    print('\n' + ('FAILED: ' + ', '.join(failures) if failures else 'The no-report path holds up.'))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
