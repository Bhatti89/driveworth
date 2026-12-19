"""
Two things a price alone does not give you.

**Red flags.** A Pakistani buyer's real risk is not paying ten percent too much — it is a
wound-back odometer, a repaired chassis sold as accident-free, or a battery about to cost
more than the car. Those show up as contradictions between the numbers someone has just
typed in, and a contradiction can be checked without seeing the car.

**What to say.** Every valuation already knows, to the rupee, what each fault took off the
price. That is exactly the argument to make across the bonnet, so we write it out: the
opening offer, the points to raise in order of how much they are worth, and the points
the other side will raise back. Nobody hands a Pakistani buyer their own script.
"""

from valuation import SECTION_LABELS, typical_mileage, typical_section

CURRENT_YEAR = 2026

# How far a figure has to stray from normal before it is worth mentioning at all.
LOW_KM_PER_YEAR = 5_000
HIGH_KM_PER_YEAR = 32_000
EV_BATTERY_AGE = 8


def _level(value, warn, serious):
    return 'serious' if value >= serious else 'warning' if value >= warn else 'note'


def red_flags(row, car, price, auction=None):
    """Contradictions and risks visible in the figures themselves."""
    age = max(CURRENT_YEAR - row['year'], 0)
    flags = []
    add = lambda level, title, text: flags.append({'level': level, 'title': title, 'text': text})

    # ── what the Japanese inspector wrote about the odometer ──
    #
    # This is the most valuable line on an auction sheet and the one Pakistani buyers are
    # almost never shown. A starred meter is a wound-back meter until proven otherwise.
    if auction:
        from auction_sheet import GRADE_BY_NAME, MARK_BY_NAME
        mark = (auction.get('mileage_mark') or '').strip()
        if mark:
            label, warning = MARK_BY_NAME.get(mark, (None, None))
            if warning:
                add('serious' if mark in ('**', '***') else 'warning',
                    f'The auction sheet marks the odometer: {label}', warning)
        grade = auction.get('grade')
        if grade in ('R', 'RA', '0'):
            spec = GRADE_BY_NAME[grade]
            add('serious', f'Auction grade {grade} — accident history',
                f"The Japanese inspector graded this car {grade}: "
                f"{'structural repair with panels replaced in Japan' if grade == 'R' else 'accident repair'}. "
                f"Pakistani sellers often do not mention the grade at all. Ask to see the sheet "
                f"yourself rather than a photocopy, and have the chassis number verified — forged "
                f"sheets with the grade changed are common here.")

    # ── the odometer ──
    if age >= 3:
        per_year = row['mileage'] / age
        normal = typical_mileage(age, car['body_type'], car['assembly']) / age
        if per_year < LOW_KM_PER_YEAR:
            add('serious', 'This mileage is too low for the age',
                f"{row['mileage']:,} km over {age} years is about {per_year:,.0f} km a year, against "
                f"{normal:,.0f} km for a car this age. Meter tampering is the single most common fraud "
                f"in the Pakistani used market. Ask for service invoices that show the reading over "
                f"time, and check the wear on the pedals, steering and driver's seat against the number.")
        elif per_year > HIGH_KM_PER_YEAR:
            add('warning', 'This car has been worked hard',
                f"About {per_year:,.0f} km a year — roughly {per_year / normal:.1f}× normal. Often a "
                f"company or ride-hailing car. Not a fault in itself, but the engine, suspension and "
                f"clutch have done a great deal more work than the year suggests.")

    # ── the story does not hold together ──
    if row['accident_points'] >= 1 and row['paint_status'] == 'Total Genuine':
        add('serious', 'Repaired frame, but the paint is called original',
            f"{row['accident_points']} frame point(s) are marked repaired while the paint is listed as "
            f"totally genuine. A chassis is not straightened without the panels coming off. One of the "
            f"two claims is wrong — settle which before you talk money.")

    if row['accident_points'] >= 5:
        add('serious', 'Major structural repair',
            f"{row['accident_points']} of 16 frame points have been worked on. Cars in this condition "
            f"are hard to resell at any price and can track badly at speed. Have it checked on a "
            f"chassis alignment jig before buying.")

    if row['engine_overhauled'] == 'Yes' and age <= 6:
        add('warning', 'Engine already opened, and the car is young',
            f"An overhaul at {age} years is early. Either the car was badly neglected or it was run on "
            f"poor fuel or CNG. Ask what failed and who did the work.")

    if row['owners'] == '1st Owner' and age >= 15:
        add('note', 'One owner after all these years',
            'Genuine single-owner cars this old exist and are usually the good ones — but the claim is '
            'worth checking against the registration book, not just the seller.')

    if row['cng_fitted'] == 'Yes':
        add('warning', 'CNG kit fitted',
            'A retro-fitted kit costs roughly 10–15% at resale, and the cylinder has its own expiry and '
            'hydro-test date. Check the cylinder date, and whether the head has been worked on.')

    # ── things that will cost money soon ──
    if car['fuel_type'] == 'Electric' and age >= EV_BATTERY_AGE:
        add('serious', 'The battery is the real question',
            f"At {age} years a replacement pack can cost a large share of the car's value, and there is "
            f"no reliable local supply chain. Insist on a state-of-health reading before paying.")
    elif car['fuel_type'] == 'Hybrid' and age >= 12:
        add('warning', 'Hybrid battery nearing its end',
            f"At {age} years the traction battery is usually on borrowed time. Reconditioned packs are "
            f"available in Pakistan, but budget for one.")

    if car['assembly'] == 'Imported' and age >= 10:
        add('note', 'Imported car, parts take longer',
            'Body panels and trim for grey imports are ordered rather than stocked. Mechanical parts are '
            'usually fine; a damaged bumper or headlamp is the expensive surprise.')

    # ── history and paperwork ──
    if row.get('flood_damage') == 'Yes':
        add('serious', 'Flood-damaged car',
            'Water in the wiring and under the carpets keeps causing electrical faults for years. '
            'Have an auto-electrician check the looms and the ECU before paying anything.')
    if row.get('documents') == 'Open letter':
        add('serious', 'Open letter — not in the seller\'s name',
            'The car was never transferred to the person selling it. Verify the chain of sale at the '
            'excise office and get the transfer done in your name the same day you pay.')
    elif row.get('documents') == 'Duplicate file / papers missing':
        add('warning', 'Duplicate file',
            'A lost original file is sometimes innocent and sometimes hides a theft or a bank lien. '
            'Check the registration and any finance record with the excise office.')
    if row.get('usage_type') == 'Taxi / ride-hailing':
        add('warning', 'Ex-taxi',
            'Ride-hailing cars run twice the normal distance and idle for hours. Expect worn '
            'suspension, seats and clutch even when the meter looks fine.')
    if row.get('rust') == 'Heavy rust':
        add('warning', 'Heavy rust',
            'Rust through the floor or the sills is structural and expensive to cut out properly.')
    if row.get('token_tax') == 'Pending':
        add('note', 'Token tax pending',
            'Unpaid token tax, with its penalty, becomes the buyer\'s bill at transfer. Take it off the price.')

    # ── condition far below what the age explains ──
    worst = sorted(SECTION_LABELS, key=lambda k: row[k] - typical_section(age, k))[:2]
    for key in worst:
        gap = typical_section(age, key) - row[key]
        if gap >= 22:
            add(_level(gap, 22, 38), f'{SECTION_LABELS[key]} is well below normal',
                f"{row[key]:.0f}% against about {typical_section(age, key):.0f}% for a {age}-year-old car "
                f"— {gap:.0f} points adrift. Get a quote for putting it right before agreeing a price; "
                f"that quote is your discount.")

    order = {'serious': 0, 'warning': 1, 'note': 2}
    flags.sort(key=lambda f: order[f['level']])
    return flags


def _reads_as(factor, value):
    """A breakdown value written the way a person would say it out loud."""
    if factor == 'mileage':
        return f'{int(value):,} km'
    if factor == 'accident_points':
        n = int(value)
        return 'no repaired frame points' if n == 0 else f"{n} repaired frame point{'s' if n > 1 else ''}"
    if isinstance(value, (int, float)):
        return f'{value:.0f}%'
    return str(value)


def _compare(factor, label, mine, usual):
    """This car set against a normal one, in a sentence that reads aloud properly."""
    if factor == 'mileage':
        return f'It has done {mine} where a typical one has done {usual}.'
    if factor == 'accident_points':
        usual = 'none' if usual.startswith('no ') else usual
        return f'It has {mine} where a typical one has {usual}.'
    if mine.endswith('%'):
        return f'Its {label.lower()} is {mine} where a typical one is {usual}.'
    return f'Its {label.lower()} is {mine}, against {usual} on a typical one.'


def negotiation(result, asking=None):
    """The argument to make, in the order the money says to make it."""
    price = result['price']
    low, high = result['range']['low'], result['range']['high']
    car = result['car']

    against = [b for b in result['breakdown'] if b['impact'] < 0]
    favour = [b for b in result['breakdown'] if b['impact'] > 0]

    # Open below the fair range, but not so low that the seller stops talking. A fifth of
    # the way down from the low end is roughly where Pakistani deals actually start.
    opening = int(round(low - (price - low) * 0.20, -3))
    target = int(round((low + price) / 2, -3))
    walk_away = int(round(high, -3))

    lines = []
    for b in against[:5]:
        mine, usual = _reads_as(b['factor'], b['value']), _reads_as(b['factor'], b['typical'])
        lines.append({
            'weight': int(abs(round(b['impact'], -3))),
            'label': b['label'],
            'point': f"{b['label']} — {mine}",
            'say': f"{_compare(b['factor'], b['label'], mine, usual)} "
                   f"On its own that is about Rs {abs(b['impact']):,.0f} off.",
        })
    counters = [{
        'label': b['label'],
        'point': f"{b['label']} — {_reads_as(b['factor'], b['value'])}",
        'say': f"They will point at the {b['label'].lower()} — and fairly, at "
               f"{_reads_as(b['factor'], b['value'])} it is worth about Rs {b['impact']:,.0f} more "
               f"than average.",
    } for b in favour[:3]]

    total_against = sum(l['weight'] for l in lines)
    if asking:
        gap = asking - price
        if gap > (high - price):
            stance = ('strong', 'You are holding the stronger hand',
                      f"They are asking Rs {gap:,.0f} above our estimate, which is outside the range "
                      f"cars like this actually sell in. Say so plainly and name your number.")
        elif gap > 0:
            stance = ('even', 'Fairly priced — negotiate on the faults',
                      f"The asking price is Rs {gap:,.0f} above our estimate but still inside the normal "
                      f"range. Your leverage is the condition, not the price.")
        else:
            stance = ('weak', 'This is already a good price',
                      f"They are asking Rs {abs(gap):,.0f} below our estimate. Push too hard and you may "
                      f"lose it. Check why it is cheap — then move.")
    else:
        stance = ('even', 'Open low, settle in the middle',
                  f"Cars like this change hands between Rs {low:,.0f} and Rs {high:,.0f}.")

    return {
        'opening_offer': opening,
        'target': target,
        'walk_away': walk_away,
        'stance': {'code': stance[0], 'title': stance[1], 'text': stance[2]},
        'lines': lines,
        'counters': counters,
        'total_against': int(round(total_against, -3)),
        'script': _script(car, opening, target, lines),
    }


def _script(car, opening, target, lines):
    """The opening sentence, ready to be read out."""
    if not lines:
        return (f"“The car looks well kept. I am ready at Rs {opening:,} today.”  — a clean "
                f"car of this age leaves little to argue with, so expect to meet near Rs {target:,}.")

    names = [l['label'].lower() for l in lines[:2]]
    subject = names[0] if len(names) == 1 else f'{names[0]} and the {names[1]}'
    verb = 'is' if len(names) == 1 else 'are'
    return (f"“I have been through the {car['make']} {car['model']} carefully. The {subject} {verb} "
            f"not what I would expect on a {car['year']}. Going on that, I can offer Rs {opening:,}.”"
            f"  — then let them counter, and settle around Rs {target:,}.")
