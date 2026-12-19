"""
The Japanese auction sheet, turned into a price.

Every JDM import in Pakistan arrives with one of these: the grading slip written by the
inspector at the Japanese auction before the car was shipped. It carries an overall grade
(S, 5, 4.5, 4, 3.5, 3, R…), a letter for the interior, and a diagram of the body marked
with codes — A2 for a scratch, U1 for a thumb-sized dent, XX for a panel already replaced.

Four services in Pakistan will *verify* that sheet for you: they pull it from the Japanese
auction database by chassis number and translate it. Not one of them tells you what the
grade is worth in rupees. That is the whole point of this file.

The sheet grades the body and the interior. It does not test the engine, the gearbox or
the air conditioning — the car was never driven for it. So the mechanical sections are set
to what is normal for a car of that age, nudged by the overall grade, because a car kept
well enough to earn a 5 has usually been serviced well enough too. We say so in the app
rather than pretending the sheet knows more than it does.

Sources for the code meanings: the grading scales published by the Japanese auction houses
and the guides Pakistani importers use (PakWheels, JPSheet, AAA Japan).
"""

from valuation import SECTION_KEYS, typical_section

# ── the overall grade ─────────────────────────────────────────────────────────────────
#
# exterior: what the body is worth as a percentage, before the damage map is read
# care:     how far the mechanical sections sit above or below normal for the age — a car
#           graded 5 has usually been looked after; one graded 3 has usually not
# points:   frame-repair points, on the same 16-point scale a CarSure sheet uses
OVERALL_GRADES = [
    ('S',   dict(exterior=98, care=+8,  points=0),
     'Showroom condition, usually under 10,000 km'),
    ('6',   dict(exterior=96, care=+7,  points=0),
     'As new — no faults found'),
    ('5',   dict(exterior=94, care=+6,  points=0),
     'Excellent. No faults worth listing'),
    ('4.5', dict(exterior=88, care=+4,  points=0),
     'Clean, with one or two small blemishes'),
    ('4',   dict(exterior=80, care=+1,  points=0),
     'Good. Light marks and small scratches from normal use'),
    ('3.5', dict(exterior=68, care=-4,  points=0),
     'Several blemishes, perhaps small dents'),
    ('3',   dict(exterior=55, care=-9,  points=0),
     'Clearly worn. Needs work'),
    ('2',   dict(exterior=40, care=-16, points=1),
     'Poor — heavy damage or corrosion'),
    ('1',   dict(exterior=30, care=-22, points=2),
     'Very poor, or heavily modified'),
    ('RA',  dict(exterior=52, care=-5,  points=3),
     'Light accident repair, or an airbag was deployed'),
    ('R',   dict(exterior=42, care=-8,  points=6),
     'Accident history with structural repair — panels replaced in Japan'),
    ('0',   dict(exterior=35, care=-12, points=5),
     'Replaced body, or written off and rebuilt'),
]
GRADE_BY_NAME = {name: values for name, values, _ in OVERALL_GRADES}

# ── the interior letter ───────────────────────────────────────────────────────────────
INTERIOR_GRADES = [
    ('A', 95, 'Like new — no stains, no wear'),
    ('B', 85, 'Light wear and a few small marks'),
    ('C', 70, 'Noticeable stains, wear or small damage'),
    ('D', 52, 'Heavy staining, torn trim, or a smell'),
    ('E', 38, 'Severely worn throughout'),
]
INTERIOR_BY_NAME = dict((name, pct) for name, pct, _ in INTERIOR_GRADES)

# ── the body diagram ──────────────────────────────────────────────────────────────────
#
# Each mark on the car outline is a letter for the kind of damage and a number for how
# bad. The deductions below come off the exterior percentage the grade started at.
DAMAGE_CODES = [
    ('A1', 1.0, 'Light surface scratch'),
    ('A2', 2.5, 'Scratch'),
    ('A3', 5.0, 'Deep scratch — needs repainting'),
    ('A4', 8.0, 'Severe scratching'),
    ('U1', 2.0, 'Dent the size of a thumb'),
    ('U2', 4.0, 'Dent the size of a palm'),
    ('U3', 7.0, 'Large dent'),
    ('U4', 10.0, 'Very large dent'),
    ('B1', 2.5, 'Small dent with a scratch'),
    ('B2', 5.0, 'Dent with a scratch'),
    ('B3', 8.0, 'Large dent with a scratch'),
    ('W1', 3.0, 'Panel repaired — barely visible'),
    ('W2', 6.0, 'Panel repaired — slight waviness'),
    ('W3', 9.0, 'Panel repaired badly — clearly wavy'),
    ('S1', 4.0, 'Surface rust'),
    ('S2', 8.0, 'Rust eating in'),
    ('S3', 15.0, 'Rust right through the panel'),
    ('C1', 5.0, 'Corrosion'),
    ('C2', 10.0, 'Heavy corrosion'),
    ('X', 12.0, 'Damaged beyond repair — panel must be replaced'),
    ('XX', 8.0, 'Panel has already been replaced'),
    ('G', 2.0, 'Chip or crack in the glass'),
    ('Z', 3.0, 'Cracked or broken part'),
    ('P', 3.0, 'Paint fault'),
    ('Y', 3.0, 'Tear or hole'),
]
DAMAGE_BY_CODE = {code: (cost, label) for code, cost, label in DAMAGE_CODES}

# ── the mileage mark ──────────────────────────────────────────────────────────────────
#
# Japanese inspectors star the odometer when they do not believe it. Pakistani buyers
# almost never have this explained to them, and it is the single most valuable thing on
# the sheet: a starred meter is a wound-back meter until proven otherwise.
MILEAGE_MARKS = [
    ('', 'The inspector accepted the reading', None),
    ('*', 'Reading could not be verified',
     'The Japanese inspector could not confirm this odometer. Treat the mileage as unknown.'),
    ('**', 'Reading looks too low for the car',
     'The inspector flagged the reading as implausibly low for the car’s age and wear.'),
    ('***', 'Tampering suspected',
     'The Japanese inspector suspected the odometer had been wound back. This is the most '
     'serious mark on the sheet — price the car as if the mileage is unknown.'),
    ('replaced', 'Meter was replaced',
     'The odometer was changed at some point, so the reading does not cover the whole life '
     'of the car.'),
]
MARK_BY_NAME = {name: (label, warning) for name, label, warning in MILEAGE_MARKS}


def sections_from_grade(grade, interior, damages, age):
    """Turn a sheet's grades into the eight section percentages we price from.

    `damages` is a list of codes read off the body diagram, e.g. ['A2', 'U1', 'XX'].
    """
    spec = GRADE_BY_NAME.get(grade)
    if spec is None:
        raise ValueError(f'Unknown auction grade: {grade}')

    exterior = float(spec['exterior'])
    for code in damages or ():
        cost, _ = DAMAGE_BY_CODE.get(str(code).upper(), (0.0, ''))
        exterior -= cost

    sections = {}
    for key in SECTION_KEYS:
        if key == 'exterior_pct':
            sections[key] = exterior
        elif key == 'interior_pct':
            # the sheet states this outright; fall back to the overall grade if it is blank
            sections[key] = INTERIOR_BY_NAME.get(interior, typical_section(age, key) + spec['care'])
        else:
            # the car was never driven for the sheet, so these are what is normal for the
            # age, moved by however well the car has evidently been kept
            sections[key] = typical_section(age, key) + spec['care']
        sections[key] = round(min(100.0, max(5.0, sections[key])), 1)

    return sections, int(spec['points'])


def catalogue():
    """Everything the form needs to let someone read their own sheet into the app."""
    # exterior/care/pct go out too, so the form can show the effect as the grade is picked
    # instead of waiting for the server — the same arithmetic, mirrored in AuctionSheet.jsx
    return {
        'grades': [{'value': name, 'note': note, 'accident_points': values['points'],
                    'exterior': values['exterior'], 'care': values['care']}
                   for name, values, note in OVERALL_GRADES],
        'interior': [{'value': name, 'note': note, 'pct': pct} for name, pct, note in INTERIOR_GRADES],
        'damages': [{'value': code, 'note': label, 'cost': cost} for code, cost, label in DAMAGE_CODES],
        'mileage_marks': [{'value': name, 'note': label} for name, label, _ in MILEAGE_MARKS],
        'defaults': {'grade': '4', 'interior': 'B', 'mileage_mark': ''},
    }
