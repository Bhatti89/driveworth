"""
The Japanese auction sheet has to behave the way the grading scale says it does.

There is no sample sheet committed here — the grades are a published scale, not a document
we parse — so these check the arithmetic instead: a better grade is always worth more, the
damage codes only ever subtract, an R grade carries frame-repair points, and the interior
letter lands exactly where the scale puts it.

Run:  python tests/test_auction_sheet.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from auction_sheet import (DAMAGE_BY_CODE, INTERIOR_BY_NAME, MARK_BY_NAME, OVERALL_GRADES,
                           catalogue, sections_from_grade)  # noqa: E402
from valuation import SECTION_KEYS  # noqa: E402

failures = []


def check(name, ok, detail=''):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{(': ' + detail) if detail else ''}")
    if not ok:
        failures.append(name)


def better_grades_are_worth_more():
    # the clean scale, best first — R/RA/0 are accident grades and sit outside it
    clean = ['S', '6', '5', '4.5', '4', '3.5', '3', '2', '1']
    age = 8
    body = [sections_from_grade(g, 'B', [], age)[0]['exterior_pct'] for g in clean]
    falling = all(a >= b for a, b in zip(body, body[1:]))
    check('a better grade never scores the body lower', falling, ' → '.join(f'{v:g}' for v in body))

    mech = [sections_from_grade(g, 'B', [], age)[0]['engine_pct'] for g in clean]
    check('and never scores the mechanicals lower either',
          all(a >= b for a, b in zip(mech, mech[1:])), ' → '.join(f'{v:g}' for v in mech))


def accident_grades_carry_points():
    for grade, want in (('R', 6), ('RA', 3), ('0', 5), ('4', 0), ('5', 0)):
        _, points = sections_from_grade(grade, 'B', [], 8)
        check(f'grade {grade} carries {want} frame point(s)', points == want, str(points))

    r_body = sections_from_grade('R', 'B', [], 8)[0]['exterior_pct']
    ok_body = sections_from_grade('4', 'B', [], 8)[0]['exterior_pct']
    check('an R grade scores the body well below a 4', r_body < ok_body - 25,
          f'R={r_body:g} vs 4={ok_body:g}')


def the_interior_letter_is_taken_at_face_value():
    for letter, want in INTERIOR_BY_NAME.items():
        got = sections_from_grade('4', letter, [], 8)[0]['interior_pct']
        check(f'interior {letter} scores {want}', abs(got - want) < 0.05, str(got))


def damage_codes_only_subtract():
    clean = sections_from_grade('4', 'B', [], 8)[0]['exterior_pct']
    for code, (cost, _) in DAMAGE_BY_CODE.items():
        got = sections_from_grade('4', 'B', [code], 8)[0]['exterior_pct']
        expected = max(5.0, clean - cost)
        check(f'{code} takes off {cost:g}', abs(got - expected) < 0.05, f'{clean:g} → {got:g}')

    # A3 + U2 + XX + S1 = 5 + 4 + 8 + 4 = 21 points off
    marks = ['A3', 'U2', 'XX', 'S1']
    together = sum(DAMAGE_BY_CODE[c][0] for c in marks)
    many = sections_from_grade('4', 'B', marks, 8)[0]['exterior_pct']
    check('several marks stack up', abs(many - (clean - together)) < 0.05,
          f'{clean:g} − {together:g} → {many:g}')
    check('and can never go below 5%',
          sections_from_grade('3', 'B', ['S3'] * 12, 8)[0]['exterior_pct'] >= 5)


def every_section_is_filled_in():
    sections, _ = sections_from_grade('4', 'B', [], 8)
    missing = [k for k in SECTION_KEYS if k not in sections]
    check('all eight sections come out', not missing, str(missing))
    out_of_range = {k: v for k, v in sections.items() if not 5 <= v <= 100}
    check('and all are percentages', not out_of_range, str(out_of_range))


def the_form_gets_what_it_needs():
    cat = catalogue()
    check('every grade is offered', len(cat['grades']) == len(OVERALL_GRADES))
    check('each grade carries the numbers the form mirrors',
          all({'exterior', 'care', 'accident_points'} <= set(g) for g in cat['grades']))
    check('each interior letter carries its percentage',
          all('pct' in i for i in cat['interior']))
    check('the defaults are real options',
          cat['defaults']['grade'] in {g['value'] for g in cat['grades']}
          and cat['defaults']['interior'] in {i['value'] for i in cat['interior']})


def a_starred_meter_is_a_warning():
    for mark in ('*', '**', '***', 'replaced'):
        _, warning = MARK_BY_NAME[mark]
        check(f'mark "{mark}" warns the buyer', bool(warning))
    check('an unmarked meter says nothing', MARK_BY_NAME[''][1] is None)


def main():
    print('The grading scale behaves like a scale')
    better_grades_are_worth_more()
    accident_grades_carry_points()
    print('\nThe sheet\'s own letters and codes are taken at face value')
    the_interior_letter_is_taken_at_face_value()
    damage_codes_only_subtract()
    every_section_is_filled_in()
    print('\nThe form and the odometer marks')
    the_form_gets_what_it_needs()
    a_starred_meter_is_a_warning()

    print('\n' + ('FAILED: ' + ', '.join(failures) if failures
                  else 'The auction sheet reads the way the scale says it should.'))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
