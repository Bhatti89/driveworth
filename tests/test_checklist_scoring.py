"""
Checks that filling in the checklist scores each section the way a real CarSure sheet
does, using figures taken from actual reports.

Run:  python tests/test_checklist_scoring.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from inspection_items import DEFAULTS, PANELS, section_score  # noqa: E402

failures = []


def check(name, got, want, tolerance=1.0):
    ok = got is not None and abs(got - want) <= tolerance
    print(f"  {'PASS' if ok else 'FAIL'}  {name}: computed {got}, sheet says {want}")
    if not ok:
        failures.append(name)


def main():
    full = dict(DEFAULTS)

    # A 2021 Yaris: two discs with slight linings out of five brake items -> 84%
    check('Yaris brakes', section_score('brakes_pct', {
        **full, 'front_right_disc': 'Slight Linings', 'front_left_disc': 'Slight Linings'}), 84)

    # Same car, suspension: both front bushes need replacement out of 19 items -> 95%
    check('Yaris suspension', section_score('suspension_pct', {
        **full, 'front_right_bush': 'Need Replacement', 'front_left_bush': 'Need Replacement'}), 95, 1.5)

    # Its AC heats badly: four healthy items and one at 0.2 -> 84%
    check('Yaris AC', section_score('ac_pct', {
        'ac_fitted': 'Yes', 'ac_operational': 'Yes', 'blower': 'Excellent Air Throw',
        'cooling': 'Excellent', 'heating': 'Moderate or Not Working'}), 84)

    # Tyres score on tread: 5.2 / 5.2 / 5.4 / 5.4 mm of a new 8 mm tyre -> 66%
    check('Yaris tyres (mm)', section_score('tyres_pct', {
        'tyre_fr': 5.2, 'tyre_fl': 5.2, 'tyre_rr': 5.4, 'tyre_rl': 5.4}), 66)

    # An older sheet gives remaining life directly: 85 / 85 / 69 / 69 -> 77%
    check('Hilux tyres (%)', section_score('tyres_pct', {
        'tyre_fr': 85, 'tyre_fl': 85, 'tyre_rr': 69, 'tyre_rl': 69}), 77)

    # A perfect sheet is 100%, and every panel dented drags Exterior & Body down
    clean_panels = {f'panel_{key}': 'Genuine' for key, _ in PANELS}
    check('clean exterior', section_score('exterior_pct', {**full, **clean_panels}), 100)
    dented = {f'panel_{key}': 'Dent with scratch' for key, _ in PANELS}
    exterior = section_score('exterior_pct', {**full, **dented})
    ok = exterior is not None and 45 <= exterior <= 65
    print(f"  {'PASS' if ok else 'FAIL'}  dented exterior: {exterior} (expected between 45 and 65)")
    if not ok:
        failures.append('dented exterior')

    print('\n' + ('FAILED: ' + ', '.join(failures) if failures else 'Checklist scoring matches the sheets.'))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
