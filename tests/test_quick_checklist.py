"""
The twenty questions fill in the full checklist, and the form (frontend/src/lib/quickmap.js)
and the server (quick_check.to_checklist) must fill it in exactly the same way — every item,
every panel, every frame point. This runs both over many answer sets and ages and compares.

It also checks that the filled-in checklist says what the answers said: an accident marks
frame points and panels, "smokes badly" fails the engine-blow check, and every section of
an ordinary car lands within a few points of normal for its age.

Run:  python tests/test_quick_checklist.py        (needs node)
"""

import json
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from inspection_items import catalogue as checklist_catalogue  # noqa: E402
import quick_check as qc  # noqa: E402

failures = []


def check(name, ok, detail=''):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{(': ' + detail) if detail else ''}")
    if not ok:
        failures.append(name)


def cases():
    rnd = random.Random(7)
    out = []
    for age in (0, 1, 3, 6, 9, 14, 20, 28, 40):
        out.append((age, dict(qc.DEFAULT_ANSWERS)))
        out.append((age, {k: o[0][0] for k, _, o, _ in qc.QUESTIONS}))
        out.append((age, {k: o[-1][0] for k, _, o, _ in qc.QUESTIONS}))
        for _ in range(12):
            out.append((age, {k: rnd.choice(o)[0] for k, _, o, _ in qc.QUESTIONS if rnd.random() < 0.6}))
    return out


def parity():
    runs = []
    for age, answers in cases():
        targets, extras = qc.to_sections(answers, age)
        py, _ = qc.to_checklist(answers, age)
        runs.append({'age': age, 'answers': answers, 'targets': targets,
                     'points': int(extras.get('accident_points', 0)), 'py': py})
    payload = {'checklist': checklist_catalogue(),
               'quick': {'questions': qc.catalogue(), **qc.wear_catalogue()}, 'runs': runs}
    script = f"""
import {{ answersToChecklist }} from '{os.path.join(ROOT, 'frontend', 'src', 'lib', 'quickmap.js')}';
import {{ readFileSync }} from 'node:fs';
const d = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const out = d.runs.map((r) => answersToChecklist(d.checklist, d.quick, r.answers, r.targets, r.points));
process.stdout.write(JSON.stringify(out));
"""
    with tempfile.TemporaryDirectory() as tmp:
        data, js = os.path.join(tmp, 'd.json'), os.path.join(tmp, 't.mjs')
        with open(data, 'w') as f:
            json.dump(payload, f)
        with open(js, 'w') as f:
            f.write(script)
        res = subprocess.run(['node', js, data], capture_output=True, text=True, timeout=120)
    check('node ran the form code', res.returncode == 0, res.stderr[-300:])
    if res.returncode:
        return
    js_out = json.loads(res.stdout)
    bad = [i for i, (r, j) in enumerate(zip(runs, js_out))
           if r['py']['items'] != j['items'] or r['py']['panels'] != j['panels'] or r['py']['frame'] != j['frame']]
    detail = ''
    if bad:
        r, j = runs[bad[0]], js_out[bad[0]]
        diff = {k: (r['py']['items'].get(k), j['items'].get(k)) for k in set(r['py']['items']) | set(j['items'])
                if r['py']['items'].get(k) != j['items'].get(k)}
        diff.update({'panel ' + k: (r['py']['panels'].get(k), j['panels'].get(k)) for k in r['py']['panels']
                     if r['py']['panels'].get(k) != j['panels'].get(k)})
        detail = f'{len(bad)} differ, first age {r["age"]}: {dict(list(diff.items())[:4])} answers {r["answers"]}'
    check(f'form and server fill the checklist identically ({len(runs)} answer sets)', not bad, detail)


def says_what_the_answers_said():
    worst = {k: o[-1][0] for k, _, o, _ in qc.QUESTIONS}
    c, extras = qc.to_checklist(worst, 8)
    check('a major accident marks 8 frame points', c['frame'].count('Repaired') == 8 == extras['accident_points'])
    check('"smokes badly" fails the engine-blow check', c['items']['engine_blow'] == 'Present')
    check('"slips" marks the gearbox slipping on the test drive', c['items']['td_gear_shifting'] == 'Slipping')
    check('warning lights show as computer errors', c['items']['computer_check'] == 'Errors Found')
    check('the AC not working shows on the AC items', c['items']['ac_operational'] == 'No')
    repaint, _ = qc.to_checklist({**qc.DEFAULT_ANSWERS, 'paint': 'The whole car repainted'}, 8)
    check('a full repaint marks every panel repainted',
          all(v == 'Repainted' for v in repaint['panels'].values()), str(set(repaint['panels'].values())))

    ordinary, extras = qc.to_checklist(qc.DEFAULT_ANSWERS, 8)
    check('an ordinary car has an untouched frame', ordinary['frame'].count('OK') == 16)
    check('an ordinary car passes the three deal-breakers',
          ordinary['items']['engine_blow'] == 'Not Present' and ordinary['items']['td_gear_shifting'] == 'Smooth'
          and ordinary['items']['computer_check'] != 'Errors Found')

    for age in (1, 5, 10, 15, 20):
        c, _ = qc.to_checklist(qc.DEFAULT_ANSWERS, age)
        got = qc.checklist_sections(c)
        want, _ = qc.to_sections(qc.DEFAULT_ANSWERS, age)
        off = {k: round(got[k] - want[k], 1) for k in want if abs(got[k] - want[k]) > 5}
        check(f'{age}-year-old ordinary car: every section within 5 points of normal', not off, str(off))


def main():
    print('The form and the server fill the checklist the same way')
    parity()
    print('\nThe checklist says what the answers said')
    says_what_the_answers_said()
    print('\n' + ('FAILED: ' + ', '.join(failures) if failures else 'The questions fill the checklist faithfully.'))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
