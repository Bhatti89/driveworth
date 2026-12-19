"""
Reads a PakWheels CarSure inspection report (PDF) and turns it into valuation inputs.

The report prints everything the valuation needs: the car, its mileage, the eight
section scores and the 16-point body-frame checklist. This module pulls those out so a
seller or buyer holding the sheet can get a price without retyping it.

Nothing here talks to PakWheels — it only reads a PDF the user already has.
"""

import io
import os
import re
import subprocess
import tempfile
from collections import Counter

from inspection_items import ITEM_SCORES, SECTIONS as ITEM_SECTIONS, TEST_DRIVE, TYRE_WHEELS
from pk_catalog import CATALOG, CITY_PROVINCE, CURRENT_YEAR

OCR_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ocr_windows.ps1')
OCR_PAGES = 8      # summary, frame checklist and the detail pages (photos come after)
OCR_DPI = 200

# section on the sheet -> our column
MISSING_SECTIONS = ("Couldn't read {n} section score(s) — they were left at the average "
                    "for this car's age.")

SECTION_PATTERNS = [
    ('engine_pct', r'Engine\s*/\s*Transmission\s*/\s*Clutch'),
    ('brakes_pct', r'Brakes'),
    ('suspension_pct', r'Suspension\s*/\s*Steering'),
    ('interior_pct', r'Interior'),
    ('ac_pct', r'Ac\s*/\s*Heater'),
    ('electrical_pct', r'Electrical\s*&\s*Electronics'),
    ('exterior_pct', r'Exterior\s*&\s*Body'),
    ('tyres_pct', r'Tyres'),
]

# The 16 points of the body-frame checklist, and the words reports use for a clean one.
FRAME_POINTS = [
    'Radiator Core Support', 'Right Strut Tower Apron', 'Left Strut Tower Apron',
    'Right Front Rail', 'Left Front Rail', 'Cowl Panel Firewall', 'Right A Pillar',
    'Left A Pillar', 'Right B Pillar', 'Left B Pillar', 'Right C Pillar', 'Left C Pillar',
    'Boot Floor', 'Boot Lock Pillar', 'Front Sub Frame', 'Rear Sub Frame',
]
FRAME_CLEAN = ('ok', 'non-accidented', 'nonaccidented', 'original', 'genuine')

FUEL_WORDS = {'petrol': 'Petrol', 'diesel': 'Diesel', 'hybrid': 'Hybrid', 'electric': 'Electric',
              'cng': 'Petrol', 'lpg': 'Petrol', 'phev': 'PHEV'}

# Every city the catalog knows, matched however the sheet writes it. The names come from
# pk_catalog so there is one list to keep up to date, not two.
CITY_ALIASES = {name.lower(): name for name in CITY_PROVINCE}
CITY_ALIASES.update({
    'shaheed benazirabad': 'Nawabshah', 'benazirabad': 'Nawabshah',
    'saidu sharif': 'Mingora', 'swat': 'Mingora', 'mingora swat': 'Mingora',
    'd.i. khan': 'Dera Ismail Khan', 'di khan': 'Dera Ismail Khan', 'dikhan': 'Dera Ismail Khan',
    'd.g. khan': 'Dera Ghazi Khan', 'dg khan': 'Dera Ghazi Khan', 'dgkhan': 'Dera Ghazi Khan',
    'rym khan': 'Rahim Yar Khan', 'r.y. khan': 'Rahim Yar Khan', 'ry khan': 'Rahim Yar Khan',
    'wah': 'Wah Cantt', 'wah cantonment': 'Wah Cantt',
    'islamabad capital territory': 'Islamabad', 'isb': 'Islamabad',
    'pindi': 'Rawalpindi', 'khi': 'Karachi', 'lhr': 'Lahore',
    'mirpur ajk': 'Mirpur (AJK)', 'mirpur azad kashmir': 'Mirpur (AJK)', 'mirpur': 'Mirpur (AJK)',
    'nawab shah': 'Nawabshah', 'tando allah yar': 'Tando Allahyar',
    'hub chowki': 'Hub', 'gwadur': 'Gwadar', 'quetta city': 'Quetta',
})

# Where the plate was issued. A sheet may name a province, a territory or a city.
REGIONS = {
    'punjab': 'Punjab', 'sindh': 'Sindh', 'kpk': 'KPK', 'kp': 'KPK',
    'khyber pakhtunkhwa': 'KPK', 'khyber pakhtoonkhwa': 'KPK', 'nwfp': 'KPK',
    'balochistan': 'Balochistan', 'baluchistan': 'Balochistan',
    'islamabad': 'Islamabad', 'islamabad capital territory': 'Islamabad', 'ict': 'Islamabad',
    'lahore': 'Lahore', 'karachi': 'Karachi',
    'ajk': 'AJK', 'azad kashmir': 'AJK', 'azad jammu & kashmir': 'AJK',
    'azad jammu and kashmir': 'AJK', 'kashmir': 'AJK',
    'gilgit-baltistan': 'Gilgit-Baltistan', 'gilgit baltistan': 'Gilgit-Baltistan',
    'gb': 'Gilgit-Baltistan', 'northern areas': 'Gilgit-Baltistan',
    'un-registered': 'Un-Registered', 'unregistered': 'Un-Registered',
    'un registered': 'Un-Registered', 'not registered': 'Un-Registered',
}

# Lahore and Karachi plates are worth naming on their own; everywhere else falls back to
# the province the city sits in.
REGION_OF_CITY = {name: (name if name in ('Islamabad', 'Lahore', 'Karachi') else province)
                  for name, province in CITY_PROVINCE.items()}


def pdf_to_text(data):
    """Extract the text layer of a PDF given as bytes."""
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return '\n'.join(page.extract_text() or '' for page in reader.pages)


def _num(pattern, text, cast=int):
    m = re.search(pattern, text, re.IGNORECASE)
    return cast(m.group(1).replace(',', '')) if m else None


# Makes as they may be written on a report -> the name used in our catalog
MAKE_ALIASES = {
    'kia': 'KIA', 'mercedes': 'Mercedes Benz', 'mercedes-benz': 'Mercedes Benz',
    'mercedesbenz': 'Mercedes Benz', 'land': 'Land Rover', 'landrover': 'Land Rover',
    'range': 'Land Rover', 'mg': 'MG', 'byd': 'BYD', 'faw': 'FAW', 'dfsk': 'DFSK',
    'baic': 'BAIC', 'gwm': 'Haval', 'great': 'Haval', 'gm': 'Changan',
}
CATALOG_MAKES = {c['make'].lower(): c['make'] for c in CATALOG}


def _tokens(text):
    return [t for t in re.split(r'[^A-Za-z0-9.]+', (text or '').lower()) if t]


def _known_make(word, following=''):
    """Resolve a word (plus what follows, for two-word makes) to a catalog make."""
    word = (word or '').lower().strip('.,')
    if word in CATALOG_MAKES:
        return CATALOG_MAKES[word]
    pair = f"{word} {(following or '').split()[0].lower()}" if following else ''
    if pair in CATALOG_MAKES:
        return CATALOG_MAKES[pair]
    return MAKE_ALIASES.get(word)


def find_title(text):
    """Find the car in the report, whichever way round its title is written.

    Real reports use both "2014 Toyota Hilux" and "Toyota Yaris 2021", and the model
    year is sometimes only in a "Model Year" field. Returns (year, make, rest_of_title)
    where the rest still holds the model and usually the variant.
    """
    head = text[:6000]
    best = None
    for m in re.finditer(r'\b([A-Za-z][A-Za-z\-]{1,14})\b', head):
        word, after = m.group(1), head[m.end():m.end() + 70]
        make = _known_make(word, after.strip())
        if not make:
            continue
        rest = after
        if make.count(' ') and rest.strip():          # two-word make swallowed a word
            rest = ' '.join(rest.strip().split()[1:])

        rest_full = rest.split('\n')[0].strip()
        year, before = None, head[max(0, m.start() - 8):m.start()]
        year_before = re.search(r'\b(19[5-9]\d|20[0-4]\d)\s*$', before)
        year_after = re.search(r'\b(19[5-9]\d|20[0-4]\d)\b', rest_full[:60])
        if year_before:
            year = int(year_before.group(1))
        elif year_after:
            year = int(year_after.group(1))
            rest = rest_full[:year_after.start()]      # the model sits between make and year
        else:
            rest = rest_full

        score = 100 - m.start() / 60 + (12 if year else 0) + (6 if rest.strip() else 0)
        if best is None or score > best[0]:
            best = (score, year, make, rest.strip(), rest_full)

    if best is None:
        return (None, None, None, None)
    _, year, make, rest, rest_full = best
    if year is None:                                   # some reports only print "Model Year"
        m = re.search(r'Model Year\s*[:\n ]*\b(19[5-9]\d|20[0-4]\d)\b', text, re.IGNORECASE)
        year = int(m.group(1)) if m else None
    return year, make, rest, rest_full


def match_model(make, text):
    """Best catalog model for this make given the words after it in the title."""
    words = _tokens(text)
    if not words:
        return None
    best, best_score = None, 0
    for model in {c['model'] for c in CATALOG if c['make'] == make}:
        parts = _tokens(model)
        hits = sum(1 for p in parts if p in words)
        if not hits:
            continue
        score = hits / len(parts) * 10 + hits * 2
        if words[:len(parts)] == parts:      # the title starts with this model name
            score += 5
        if score > best_score:
            best, best_score = model, score
    return best if best_score >= 5 else None


def match_car(make, model, year, engine_cc=None, fuel=None, transmission=None, title_rest=''):
    """Find the catalog variant that best fits what the report says."""
    if not make or not model:
        return None
    words = _tokens(title_rest)
    best, best_score = None, -1e9
    for car in CATALOG:
        if car['make'] != make or car['model'] != model:
            continue
        score = 0.0
        if year and car['year_from'] <= year <= car['year_to']:
            score += 8
        elif year:
            score -= abs(year - min(max(year, car['year_from']), car['year_to'])) * 2
        variant_parts = _tokens(car['variant'])
        if variant_parts and words:
            hits = sum(1 for p in variant_parts if p in words)
            score += hits / len(variant_parts) * 6 + hits
        if engine_cc:
            score += max(0, 4 - abs(car['engine_cc'] - engine_cc) / 250)
        if fuel and car['fuel_type'] == fuel:
            score += 2
        if transmission and car['transmission'] == transmission:
            score += 2
        score += car['pop'] / 200
        if score > best_score:
            best, best_score = car, score
    return best


def frame_points(text):
    """How many of the 16 body-frame points show repair.

    Reports word this three ways — "Non-Accidented"/"Accidented", "OK"/"Need Repair",
    and "Repaired"/"Replaced" — and OCR turns "OK" into "0K", so the verdict is read
    by keyword rather than by exact wording. The checklist percentage is the fallback
    when the individual lines cannot be found.
    """
    checked, hits = 0, 0
    for point in FRAME_POINTS:
        m = re.search(re.escape(point) + r'[^A-Za-z0-9]{0,4}([A-Za-z0-9][A-Za-z0-9\- ]{0,24})',
                      text, re.IGNORECASE)
        if not m:
            continue
        verdict = m.group(1).strip().lower().splitlines()[0]
        verdict = re.sub(r'^[o0]\s+', '', verdict)      # a tick box read as a stray "O"
        checked += 1
        damaged = any(word in verdict for word in
                      ('repair', 'replace', 'damag', 'weld', 'rust', 'bent'))
        clean = verdict.startswith(('ok', '0k')) or 'non-accident' in verdict or 'nonaccident' in verdict
        if damaged or not clean:
            hits += 1
    if checked >= 8:
        return hits

    pct = re.search(r'Body Frame Accident Checklist\s*(\d{1,3})\s*%', text, re.IGNORECASE)
    if pct:
        return int(round((100 - int(pct.group(1))) / 100 * len(FRAME_POINTS)))
    return None


def clean_text(text):
    """Normalise a PDF's text: icon glyphs, odd spaces and runs of blanks."""
    text = re.sub(r'[-]', ' ', text)   # checkbox/tick glyphs from the report's font
    text = text.replace('\xa0', ' ').replace('​', '')
    return re.sub(r'[ \t]+', ' ', text)


def parse_items(text):
    """Read every line item on the sheet — the whole checklist, not just the totals."""
    found = {}
    every_item = ([(k, l, o) for _, items in ITEM_SECTIONS.values() for k, l, o in items]
                  + list(TEST_DRIVE))
    for key, label, options in every_item:
        pattern = r'\s*'.join(re.escape(word) for word in label.split())
        m = re.search(pattern + r'[^A-Za-z0-9]{0,4}([A-Za-z0-9][^\n]{0,45})', text, re.IGNORECASE)
        if not m:
            continue
        said = ' '.join(m.group(1).split()).lower()
        for option, _ in options:
            if said.startswith(option.lower()[:14]):
                found[key] = option
                break

    # the four road tyres are given as tread depth or as remaining life
    for key, label in TYRE_WHEELS:
        m = re.search(re.escape(label) + r'[^0-9]{0,12}([\d.]+)\s*(mm|%)', text, re.IGNORECASE)
        if m:
            found[key] = float(m.group(1))
    return found


def parse_report_text(text):
    """Pull valuation inputs out of the text of a CarSure report."""
    flat = clean_text(text)
    out, warnings = {}, []

    # the report title, e.g. "2019 Toyota Corolla Altis Grande CVT-i 1.8"
    year, make, title_rest, title_full = find_title(flat)
    model = match_model(make, title_rest) if make else None
    if make and model is None and title_full != title_rest:
        # models whose name is a number ("Peugeot 2008") look like the year — try again
        model = match_model(make, title_full)
        if model is not None:
            title_rest = title_full
            spare = [int(y) for y in re.findall(r'\b(19[5-9]\d|20[0-4]\d)\b', title_full)
                     if str(y) not in model]
            year = spare[-1] if spare else None
    if year:
        out['year'] = year

    # On a text PDF the value follows its label. On a scanned one, OCR puts the labels
    # on one line and their values on the next, so each field also has a plain fallback
    # that looks for the value's own shape anywhere on the page.
    out['mileage'] = _num(r'Mileage\s*[:\n ]*([\d,]+)\s*km', flat) or _num(r'\b([\d,]{3,9})\s*km\b', flat)
    engine_cc = (_num(r'Engine Capacity\s*[:\n ]*([\d,]+)\s*cc', flat)
                 or _num(r'\b(\d{3,4})\s*cc\b', flat))

    fuel_m = (re.search(r'Fuel Type\s*[:\n ]*([A-Za-z]+)', flat, re.IGNORECASE)
              or re.search(r'\b(Petrol|Diesel|Hybrid|Electric|CNG|LPG)\b', flat, re.IGNORECASE))
    fuel = FUEL_WORDS.get(fuel_m.group(1).lower()) if fuel_m else None

    trans_m = (re.search(r'Transmission Type\s*[:\n ]*([A-Za-z]+)', flat, re.IGNORECASE)
               or re.search(r'\b(Automatic|Manual)\b', flat, re.IGNORECASE))
    transmission = trans_m.group(1).title() if trans_m else None
    if transmission not in ('Automatic', 'Manual'):
        transmission = None

    # keep what the sheet printed, so the review screen can show it back unchanged
    if engine_cc:
        out['engine_cc'] = engine_cc
    if fuel:
        out['fuel_type'] = fuel
    if transmission:
        out['transmission'] = transmission
    if fuel_m and fuel_m.group(1).lower() in ('cng', 'lpg'):
        out['cng_fitted'] = 'Yes'                        # the sheet says it runs on gas

    colour_words = ((('White', ('white', 'pearl white')), ('Black', ('black',)), ('Silver', ('silver',)),
                     ('Grey', ('grey', 'gray', 'graphite', 'gunmetal')), ('Blue', ('blue',)),
                     ('Red', ('red', 'scarlet')), ('Maroon', ('maroon', 'burgundy')),
                     ('Green', ('green',)), ('Gold', ('gold', 'bronze', 'beige')),
                     ('Brown', ('brown', 'coffee'))))
    colour = re.search(r'\bColou?r\b[^A-Za-z]{0,3}([A-Za-z ]{3,40})', flat, re.IGNORECASE)
    # the value follows the label on a text PDF; on a scanned one it sits a line below,
    # so fall back to the car-details block at the top of the report
    for haystack in ((colour.group(1).lower(),) if colour else ()) + (flat[:1800].lower(),):
        for name, keys in colour_words:
            if any(re.search(r'\b' + k + r'\b', haystack) for k in keys):
                out['color'] = name
                break
        if 'color' in out:
            break

    registered = re.search(r'Registered City\s*[:\n ]*([A-Za-z ]+)', flat, re.IGNORECASE)
    location = re.search(r'\bLocation\s*[:\n ]*([A-Za-z ]+)', flat, re.IGNORECASE)
    for hit in (registered, location):
        if not hit:
            continue
        said = hit.group(1).strip().lower().splitlines()[0].strip()
        name = CITY_ALIASES.get(said)
        if name and 'city' not in out:
            out['city'] = name
            out.setdefault('registered_in', REGION_OF_CITY.get(name, 'Punjab'))
        elif said in REGIONS and hit is registered:      # the sheet names a province instead
            out['registered_in'] = REGIONS[said]

    if 'city' not in out:                                # OCR splits the label from its value
        for alias, name in CITY_ALIASES.items():
            if re.search(r'\b' + alias + r'\b', flat, re.IGNORECASE):
                out['city'] = name
                out.setdefault('registered_in', REGION_OF_CITY.get(name, 'Punjab'))
                break
    if 'registered_in' not in out:
        for alias, region in REGIONS.items():
            if re.search(r'\b' + alias + r'\b', flat, re.IGNORECASE):
                out['registered_in'] = region
                break

    # section scores, e.g. "Suspension/Steering 80%"
    for key, pattern in SECTION_PATTERNS:
        m = re.search(pattern + r'[^\d%]{0,40}?(\d{1,3})\s*%', flat, re.IGNORECASE)
        if m:
            value = int(m.group(1))
            if 0 <= value <= 100:
                out[key] = value
    missing = [k for k, _ in SECTION_PATTERNS if k not in out]
    if missing:
        # Measuring the bars usually recovers these; parse_report_pdf drops this line again
        # once it has. It only survives when there are no bars to measure either.
        warnings.append(MISSING_SECTIONS.format(n=len(missing)))

    points = frame_points(flat)
    if points is not None:
        out['accident_points'] = points

    items = parse_items(flat)
    if items:
        out['items'] = items
    if out.get('accident_points') is None:
        out.pop('accident_points', None)
        warnings.append("Couldn't read the body-frame checklist — set it yourself if the report shows repairs.")

    rating = re.search(r'Overall Rating\s*:?\s*(\d+(?:\.\d)?)\s*/\s*10', flat, re.IGNORECASE)
    if rating:
        out['reported_rating'] = float(rating.group(1))

    inspected = re.search(r'Inspection Date\s*[:\n ]*([0-9]{1,2} [A-Za-z]{3,9} [0-9]{4})', flat)
    if inspected:
        out['inspection_date'] = inspected.group(1)
        year_of = int(inspected.group(1)[-4:])
        if CURRENT_YEAR - year_of >= 2:
            warnings.append(f'This report is from {year_of}; the car has aged since it was inspected.')

    car = match_car(make, model, year, engine_cc, fuel, transmission, title_rest)
    if car:
        out['make'], out['model'], out['variant'] = car['make'], car['model'], car['variant']
        if out.get('year'):
            out['year'] = max(car['year_from'], min(out['year'], min(car['year_to'], CURRENT_YEAR)))
    else:
        # Never guess: leave the car alone so the page keeps whatever the user picked.
        out.pop('year', None)
        found = f'Read "{make} {title_rest}".' if make else ''
        warnings.append(f"{found} Couldn't match this car to our catalog, so the model you picked was kept — "
                        f"check it before reading the price.".strip())

    if out.get('color') and out['color'] not in (
            'White', 'Black', 'Silver', 'Grey', 'Beige', 'Blue', 'Red', 'Maroon', 'Green', 'Gold', 'Brown'):
        out.pop('color')

    return {'fields': out, 'warnings': warnings, 'matched': bool(car)}


class UnreadablePdf(Exception):
    """Nothing could be read out of the PDF, by text layer or by OCR."""


def ocr_words(image_path):
    """Run the image through the OCR engine built into Windows."""
    result = subprocess.run(
        ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', OCR_SCRIPT,
         '-Path', os.path.abspath(image_path)],
        capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or 'OCR failed').strip().splitlines()[-1])
    words = []
    for line in result.stdout.splitlines():
        parts = line.split('\t')
        if len(parts) == 3:
            try:
                words.append((float(parts[0]), float(parts[1]), parts[2]))
            except ValueError:
                continue
    return words


def words_to_lines(words, row_height=18):
    """Rebuild the page's lines from word positions.

    A report prints its labels in one column and the percentages in another, so
    reading order alone would separate "EXTERIOR & BODY" from its "14%".
    """
    rows = {}
    for x, y, text in words:
        rows.setdefault(round(y / row_height), []).append((x, text))
    return [' '.join(text for _, text in sorted(row)) for _, row in sorted(rows.items())]


# ── the summary percentages, measured rather than read ────────────────────────────────
#
# A CarSure summary prints each section as a grey track with a coloured bar drawn over it,
# and both are ordinary rectangles inside the PDF. The digits beside them are small and
# grey, which is exactly what OCR is worst at — on one real report it read none of "90%",
# "74%" or "80%", and turned "79%" into "790/6". The bars have no such problem: the
# percentage is the coloured width over the track width, and the track is the same length
# every time. So we measure the bar and use the OCR'd digits only to confirm it.

BAR_GRID = ['engine_pct', 'brakes_pct', 'suspension_pct', 'interior_pct',
            'ac_pct', 'electrical_pct', 'exterior_pct', 'tyres_pct']
BAR_AGREEMENT = 2.0        # how far a read percentage may sit from the measured one


def _is_grey(colour):
    return colour is not None and max(colour) - min(colour) < 0.09 and min(colour) > 0.55


def summary_bars(data):
    """Measure the eight summary bars. Returns {section: percent} or {} if not found."""
    try:
        import pymupdf
        doc = pymupdf.open(stream=data, filetype='pdf')
    except Exception:                                    # noqa: BLE001 — never block a parse
        return {}

    for page in doc[:2]:
        try:
            boxes = [(g['rect'], g.get('fill')) for g in page.get_drawings()
                     if g.get('fill') and 1.5 < g['rect'].height < 11 and g['rect'].width > 2]
        except Exception:                                # noqa: BLE001
            continue
        full = [b for b in boxes if b[0].width > 20]
        if not full:
            continue
        track = Counter(round(r.width, 1) for r, _ in full).most_common(1)[0][0]
        slots = sorted({(round(r.y0, 1), round(r.x0, 1)) for r, _ in full
                        if abs(r.width - track) < 1.5})
        if len(slots) != len(BAR_GRID):
            continue

        percents = {}
        for key, (sy, sx) in zip(BAR_GRID, slots):
            filled = 0.0
            for rect, colour in boxes:                   # the coloured bar shares its origin
                if abs(rect.y0 - sy) < 1.5 and abs(rect.x0 - sx) < 0.8 and not _is_grey(colour):
                    filled = max(filled, rect.width)
            percents[key] = round(filled / track * 100, 2)
        return percents
    return {}


# ── the car-details grid, read by column ──────────────────────────────────────────────
#
# The details block is a four-column table. OCR flattens it to a row of labels followed by
# a row of values, so "Color Location Registered City / Golden Lahore Karachi" loses which
# value belongs to which label. Matching them by where they sit on the page keeps it.

GRID_LABELS = ['Customer/Dealer Name', 'Engine Capacity', 'Mileage', 'Transmission Type',
               'Inspection Date', 'Chassis No', 'Engine No', 'Registration No',
               'Fuel Type', 'Color', 'Colour', 'Location', 'Registered City']


def _rows_with_x(words, row_height=18):
    rows = {}
    for x, y, text in words:
        rows.setdefault(round(y / row_height), []).append((x, text))
    return [sorted(row) for _, row in sorted(rows.items())]


def detail_grid(words):
    """Pair each label in the car-details block with the value printed under it."""
    rows = _rows_with_x(words)
    wanted = {re.sub(r'[^a-z]', '', label.lower()): label for label in GRID_LABELS}
    found = {}

    for index, row in enumerate(rows):
        spans = []                                      # (label, x_start) for this row
        for start in range(len(row)):
            for length in (1, 2, 3):
                if start + length > len(row):
                    break
                phrase = re.sub(r'[^a-z]', '', ''.join(t for _, t in row[start:start + length]).lower())
                if phrase in wanted:
                    spans.append((row[start][0], wanted[phrase]))
                    break
        if len(spans) < 2 or index + 1 >= len(rows):
            continue

        spans.sort()
        for x, text in rows[index + 1]:
            # A value belongs to the column it starts in, so a two-word colour like
            # "Attitude Black" stays whole instead of half of it drifting into Location.
            left = [s for s in spans if s[0] <= x + 12]
            owner = left[-1] if left else spans[0]
            if abs(owner[0] - x) > 200:
                continue
            found.setdefault(owner[1], []).append((x, text))

    return {label: ' '.join(t for _, t in sorted(parts)).strip()
            for label, parts in found.items()}


# ── colours, as the sheets actually write them ────────────────────────────────────────
# Real reports print the manufacturer's own name: "Nardo Gray pearl", "Golden",
# "Super White", "Crystal Black Silica". The specific words are checked before the
# generic finishes, so "pearl" never turns a grey car white.
COLOUR_WORDS = [
    ('Black', ('black', 'obsidian', 'onyx')),
    ('Silver', ('silver', 'sterling', 'platinum')),
    ('Grey', ('grey', 'gray', 'nardo', 'graphite', 'gunmetal', 'titanium', 'magnetic', 'steel')),
    ('Maroon', ('maroon', 'burgundy', 'wine')),
    ('Red', ('red', 'scarlet', 'ruby')),
    ('Blue', ('blue', 'azure', 'navy')),
    ('Green', ('green', 'olive', 'emerald')),
    ('Gold', ('gold', 'golden', 'bronze', 'beige', 'champagne', 'sand', 'khaki')),
    ('Brown', ('brown', 'coffee', 'mocha', 'chocolate')),
    ('White', ('white', 'alpine', 'ivory')),
]


def match_colour(text):
    """The catalog colour a printed colour name belongs to."""
    if not text:
        return None
    lowered = text.lower()
    for name, keys in COLOUR_WORDS:
        if any(re.search(r'\b' + key, lowered) for key in keys):
            return name
    return None


def pdf_page_words(data, pages=2):
    """Word positions straight from a PDF that does have a text layer.

    The details block is a table in both kinds of report, so both are read the same way
    rather than trusting the order the text happens to come out in.
    """
    try:
        import pymupdf
        doc = pymupdf.open(stream=data, filetype='pdf')
    except Exception:                                    # noqa: BLE001
        return []
    out = []
    for page in doc[:pages]:
        try:
            words = page.get_text('words')
        except Exception:                                # noqa: BLE001
            words = []
        out.append([(w[0], w[1], clean_text(w[4])) for w in words if w[4].strip()])
    return out


def ocr_page_words(data, pages=OCR_PAGES, dpi=OCR_DPI):
    """OCR each page and keep where every word sat, so columns can be read as columns."""
    import pymupdf

    doc = pymupdf.open(stream=data, filetype='pdf')
    out = []
    with tempfile.TemporaryDirectory() as folder:
        for index, page in enumerate(doc[:pages]):
            image = os.path.join(folder, f'page{index}.png')
            page.get_pixmap(dpi=dpi).save(image)
            out.append(ocr_words(image))
    return out


def ocr_pdf(data, pages=OCR_PAGES, dpi=OCR_DPI):
    """Read a report whose PDF draws its text as shapes, by rendering and OCR'ing it."""
    lines = []
    for words in ocr_page_words(data, pages, dpi):
        lines.extend(words_to_lines(words))
    return '\n'.join(lines)


GRID_FIELDS = [
    ('Mileage', 'mileage', lambda v: _first_int(v)),
    ('Engine Capacity', 'engine_cc', lambda v: _first_int(v)),
    ('Transmission Type', 'transmission',
     lambda v: v.title() if v.title() in ('Automatic', 'Manual') else None),
    ('Fuel Type', 'fuel_type', lambda v: FUEL_WORDS.get(v.strip().split()[0].lower() if v.strip() else '')),
    ('Color', 'color', match_colour),
    ('Colour', 'color', match_colour),
    ('Location', 'city', lambda v: CITY_ALIASES.get(v.strip().lower())),
    ('Registered City', 'registered_in',
     lambda v: REGIONS.get(v.strip().lower()) or REGION_OF_CITY.get(CITY_ALIASES.get(v.strip().lower()))),
]


def _first_int(value):
    digits = re.search(r'([\d,]{2,9})', value or '')
    return int(digits.group(1).replace(',', '')) if digits else None


def apply_grid(fields, grid, warnings):
    """Overwrite whatever the flat text guessed with what the grid actually pairs up."""
    for label, key, convert in GRID_FIELDS:
        raw = grid.get(label)
        if not raw:
            continue
        try:
            value = convert(raw)
        except Exception:                                # noqa: BLE001 — a bad cell is not fatal
            value = None
        if value is None:
            if key in ('color', 'registered_in', 'city'):
                warnings.append(f'The report gives {label} as "{raw}", which is not one we '
                                f'recognise — check that field before trusting the price.')
            continue
        fields[key] = value
        if key == 'fuel_type' and raw.strip().split()[0].lower() in ('cng', 'lpg'):
            fields['cng_fitted'] = 'Yes'


def apply_bars(fields, bars, warnings):
    """Use the measured bars, and keep a read percentage only when the two agree."""
    for key, measured in bars.items():
        printed = fields.get(key)
        if printed is not None and abs(printed - measured) <= BAR_AGREEMENT:
            continue                                     # OCR read the printed figure correctly
        if printed is not None:
            warnings.append(f'{SECTION_LABELS_SHORT.get(key, key)} read as {printed:g}% but the '
                            f'bar on the sheet measures {round(measured)}% — using the bar.')
        fields[key] = float(round(measured))


SECTION_LABELS_SHORT = {
    'engine_pct': 'Engine', 'brakes_pct': 'Brakes', 'suspension_pct': 'Suspension',
    'interior_pct': 'Interior', 'ac_pct': 'AC', 'electrical_pct': 'Electrical',
    'exterior_pct': 'Exterior', 'tyres_pct': 'Tyres',
}


def parse_report_pdf(data):
    """Read a CarSure report: from its text layer, or by OCR when it has none."""
    text = pdf_to_text(data)
    scanned = len(text.strip()) < 200
    page_words = []
    if scanned:
        try:
            page_words = ocr_page_words(data)
            text = '\n'.join(line for words in page_words for line in words_to_lines(words))
        except Exception as e:
            raise UnreadablePdf(
                "This PDF has no text in it and it couldn't be read as an image either "
                f'({e}). Download the report straight from PakWheels, or type the figures '
                'in by hand.') from e
        if len(text.strip()) < 200:
            raise UnreadablePdf(
                "Nothing could be read from this PDF. Make sure it is the inspection report "
                "itself, or type the figures in by hand.")

    result = parse_report_text(text)

    # Two readings the flat text cannot give us: the details block read as the table it
    # is, and the summary percentages measured off their own bars.
    if not page_words:
        page_words = pdf_page_words(data)
    for words in page_words[:2]:
        grid = detail_grid(words)
        if grid:
            apply_grid(result['fields'], grid, result['warnings'])
            break
    apply_bars(result['fields'], summary_bars(data), result['warnings'])

    # the bars usually supply whatever the digits would not give up
    if all(key in result['fields'] for key, _ in SECTION_PATTERNS):
        result['warnings'] = [w for w in result['warnings']
                              if not w.startswith("Couldn't read")]

    if scanned:
        result['source'] = 'ocr'
        result['warnings'].insert(0, 'This PDF had no text in it, so the wording was read from '
                                     'the page image. The percentages were measured off the '
                                     'bars themselves, so those are exact.')
    return result
