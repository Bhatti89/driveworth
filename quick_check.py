"""
The short inspection, for people who do not have a CarSure report.

Most sellers have never had their car inspected. They do know whether it has been in an
accident, whether the AC cools, whether the gearbox slips, whether it ran as a taxi and
whether the file is complete. These twenty questions ask only what an owner can answer
honestly, and translate the answers into the same section percentages the full checklist
produces — plus the history and paperwork no inspection sheet records.

Every answer is worth so many points above or below what is *normal for a car of that age*,
so "the engine is fine" on a fifteen-year-old car does not mean "as new". The answer worth
zero points is the ordinary one, and it is the one the form starts on: a form nobody has
touched values an ordinary car, which is exactly what the sliders and the checklist do.
"""

import math

from valuation import SECTION_KEYS, typical_section

# (key, question, [(answer, {section: points off normal}, flags)], index of the ordinary answer)
QUESTIONS = [
    ('accident', 'Has the car ever been in an accident?', [
        ('Never — completely original', {}, {'accident_points': 0}),
        ('A small bump, panel work only', {'exterior_pct': -12}, {'accident_points': 0}),
        ('One proper accident, repaired', {'exterior_pct': -24}, {'accident_points': 3}),
        ('A major accident — frame repaired', {'exterior_pct': -38}, {'accident_points': 8}),
    ], 0),
    ('paint', 'How is the paint?', [
        ('All original, never repainted', {'exterior_pct': +8}, {'paint_status': 'Total Genuine'}),
        ('One or two touched-up spots', {}, {'paint_status': 'Few Pieces Touchup'}),
        ('A few panels repainted', {'exterior_pct': -14}, {'paint_status': 'Partial Repaint'}),
        ('The whole car repainted', {'exterior_pct': -24}, {'paint_status': 'Full Repaint'}),
    ], 1),
    ('body_marks', 'Dents and scratches on the body?', [
        ('None worth mentioning', {'exterior_pct': +6}, {}),
        ('A few light scratches', {}, {}),
        ('Several dents and scratches', {'exterior_pct': -14}, {}),
        ('Badly marked all round', {'exterior_pct': -28}, {}),
    ], 1),
    ('engine', 'How does the engine run?', [
        ('Starts instantly — no noise, no smoke', {'engine_pct': +8}, {}),
        ('Runs fine, small noises', {}, {}),
        ('Noisy, or smokes a little', {'engine_pct': -16}, {}),
        ('Smokes badly or needs work', {'engine_pct': -32}, {'engine_blow': 'Yes'}),
    ], 1),
    ('gearbox', 'How does the gear change feel?', [
        ('Smooth', {}, {}),
        ('A slight jerk when shifting', {'engine_pct': -9}, {}),
        ('Jerks badly, or slips', {'engine_pct': -20}, {'gearbox_slipping': 'Yes'}),
    ], 0),
    ('ac', 'How well does the AC cool?', [
        ('Cools like new', {'ac_pct': +8}, {}),
        ('Cools well enough', {}, {}),
        ('Weak — barely cools', {'ac_pct': -25}, {}),
        ('Not working', {'ac_pct': -55}, {}),
    ], 1),
    ('suspension', 'Any noise from the suspension or steering?', [
        ('Quiet and tight', {'suspension_pct': +8}, {}),
        ('Small noises over bumps', {}, {}),
        ('Noisy — needs work', {'suspension_pct': -20}, {}),
    ], 1),
    ('brakes', 'How are the brakes?', [
        ('Stop smoothly, no noise', {'brakes_pct': +6}, {}),
        ('Fine, but a little noise', {}, {}),
        ('Soft pedal, or need work', {'brakes_pct': -22}, {}),
    ], 1),
    ('interior', 'How is the interior?', [
        ('Like new', {'interior_pct': +8}, {}),
        ('Normal wear for its age', {}, {}),
        ('Worn seats or broken switches', {'interior_pct': -14}, {}),
        ('Rough — torn poshish, things not working', {'interior_pct': -28}, {}),
    ], 1),
    ('electrical', 'Do the electricals work — lights, windows, dashboard?', [
        ('Everything works', {}, {}),
        ('One or two small faults', {'electrical_pct': -14}, {}),
        ('Several faults, or a warning light is on', {'electrical_pct': -30}, {'computer_errors': 'Yes'}),
    ], 0),
    ('tyres', 'How much life is left in the tyres?', [
        ('Almost new', {'tyres_pct': +25}, {}),
        ('About half', {}, {}),
        ('Nearly finished — need changing', {'tyres_pct': -30}, {}),
    ], 1),
    ('oil_leak', 'Any oil leaking under the engine?', [
        ('Completely dry', {'engine_pct': +4}, {}),
        ('A little seepage', {}, {}),
        ('Leaks — drops on the floor', {'engine_pct': -14}, {}),
    ], 1),
    # ── what no inspection sheet records: history and paperwork ──
    ('usage', 'What has the car been used for?', [
        ('Private family car', {}, {'usage_type': 'Private'}),
        ('Rent a car', {'interior_pct': -6}, {'usage_type': 'Rent a car'}),
        ('Taxi / Careem / InDrive', {'interior_pct': -10}, {'usage_type': 'Taxi / ride-hailing'}),
    ], 0),
    ('documents', 'Is the original file complete?', [
        ('Complete original file, in the seller\'s name', {}, {'documents': 'Complete original file'}),
        ('Duplicate file, or some papers missing', {}, {'documents': 'Duplicate file / papers missing'}),
        ('Open letter — not transferred yet', {}, {'documents': 'Open letter'}),
    ], 0),
    ('flood', 'Has the car ever been in flood water?', [
        ('Never', {}, {'flood_damage': 'No'}),
        ('Yes — water came inside', {'electrical_pct': -18, 'interior_pct': -12}, {'flood_damage': 'Yes'}),
    ], 0),
    ('rust', 'Any rust on the body or underneath?', [
        ('None', {}, {'rust': 'None'}),
        ('A little surface rust', {'exterior_pct': -6}, {'rust': 'Surface rust'}),
        ('Heavy rust — holes or bubbling', {'exterior_pct': -18}, {'rust': 'Heavy rust'}),
    ], 0),
    ('modified', 'Has it been modified?', [
        ('Completely stock', {}, {'modified': 'Stock'}),
        ('Small changes — alloys, lights', {}, {'modified': 'Minor (alloys, lights)'}),
        ('Heavily modified — engine, suspension, body kit', {'suspension_pct': -6}, {'modified': 'Heavily modified'}),
    ], 0),
    ('warranty', 'Is it still under company warranty?', [
        ('Yes — warranty still running', {}, {'warranty': 'Yes'}),
        ('No, or it has expired', {}, {'warranty': 'No'}),
    ], 1),
    ('token_tax', 'Is the token tax paid?', [
        ('Paid up to date', {}, {'token_tax': 'Paid up to date'}),
        ('Pending — some years unpaid', {}, {'token_tax': 'Pending'}),
    ], 0),
    ('keys', 'How many keys come with it?', [
        ('Both original keys', {}, {'keys': 'Two keys'}),
        ('Only one key', {}, {'keys': 'One key'}),
    ], 0),
]

DEFAULT_ANSWERS = {key: options[default][0] for key, _, options, default in QUESTIONS}


def to_sections(answers, age):
    """What each section scores given the answers — normal for the age, plus or minus what
    each answer is worth — and the flags that go with them."""
    deltas = {key: 0.0 for key in SECTION_KEYS}
    extras = {}
    for key, _, options, default in QUESTIONS:
        chosen = answers.get(key, options[default][0])
        for answer, effect, flags in options:
            if answer == chosen:
                for section, points in effect.items():
                    deltas[section] += points
                extras.update(flags)
                break

    sections = {}
    for key in SECTION_KEYS:
        base = typical_section(age, key)
        sections[key] = round(min(100.0, max(5.0, base + deltas[key])), 1)
    return sections, extras


def catalogue():
    """The questions, shaped for the form — effects included, so the form can show the
    rating move as the answers are given instead of waiting for the server."""
    return [{
        'key': key, 'question': question, 'default': options[default][0], 'covers': COVERS.get(key),
        'options': [{'value': answer, 'effect': effect, 'flags': flags, 'items': ITEM_EFFECTS[key][i]}
                    for i, (answer, effect, flags) in enumerate(options)],
    } for key, question, options, default in QUESTIONS]


def wear_catalogue():
    """The wear order and frame order, so the form fills the checklist the same way."""
    return {'wear': {k: [list(s) for s in v] for k, v in FULL_WEAR.items()}, 'frame_order': FRAME_ORDER,
            'panels': ALL_PANELS}


# ── From twenty answers to a filled-in checklist ──────────────────────────────────────
#
# Every answer also says something about the line items of the full CarSure checklist:
# "smokes badly" means the engine-blow check fails and the exhaust blows, "a few panels
# repainted" marks those panels on the body diagram, "one proper accident" marks frame
# points. Those items are set outright. The rest of each section is then worn down, in the
# order parts really wear on Pakistani roads, until the section scores what the answers
# say it should — normal for the car's age, plus or minus what each answer is worth.
#
# Items move in steps, and a very old or very rough car cannot always be worn down to the
# exact figure, so the form remembers each section's small remainder (target minus what the
# items score) and keeps adding it while the checklist is open. Switching from the questions
# to the full checklist therefore never moves the price by itself; changing an item moves
# its section by exactly what that item is worth on a real sheet.

P = 'panel:'   # body-diagram panels travel in the same dict as the line items
PANEL_WEIGHT = 2.2

ALL_PANELS = ['bonnet', 'roof', 'boot', 'front_bumper', 'rear_bumper', 'front_right_fender',
              'front_left_fender', 'front_right_door', 'front_left_door', 'rear_right_door',
              'rear_left_door', 'rear_right_fender', 'rear_left_fender', 'right_pillar', 'left_pillar']

# (question key) -> one dict per answer, in the same order as QUESTIONS. The best answer
# pins the items it vouches for as healthy, so the wear-down below leaves them alone.
ITEM_EFFECTS = {
    'accident': [
        {},
        {P + 'front_bumper': 'Repainted', P + 'front_right_fender': 'Dent with scratch'},
        {P + 'bonnet': 'Replaced', P + 'front_bumper': 'Replaced', P + 'front_right_fender': 'Repainted',
         P + 'front_left_fender': 'Repainted', 'right_headlight_condition': 'Scratches'},
        {P + 'bonnet': 'Replaced', P + 'front_bumper': 'Replaced', P + 'front_right_fender': 'Replaced',
         P + 'front_left_fender': 'Replaced', P + 'front_right_door': 'Repainted', P + 'right_pillar': 'Repainted',
         'front_windshield': 'Replaced', 'right_headlight_condition': 'Cracked or Broken',
         'td_alignment': 'Not Centered'},
    ],
    'paint': [
        {},
        {P + 'front_bumper': 'Paint marked', P + 'rear_bumper': 'Paint marked'},
        {P + 'front_bumper': 'Repainted', P + 'rear_bumper': 'Repainted', P + 'front_right_door': 'Repainted',
         P + 'rear_right_fender': 'Repainted'},
        {P + k: 'Repainted' for k in ALL_PANELS},
    ],
    'body_marks': [
        {P + k: 'Genuine' for k in ALL_PANELS},     # "no marks" vouches for every panel
        {P + 'front_left_door': 'Minor scratches / dents', P + 'rear_left_door': 'Minor scratches / dents'},
        {P + 'front_left_door': 'Dent', P + 'rear_left_door': 'Scratch', P + 'rear_bumper': 'Dent with scratch',
         P + 'boot': 'Scratch', P + 'front_right_door': 'Scratch', 'front_windshield': 'Scratches'},
        {P + 'front_left_door': 'Big dent with scratch', P + 'rear_left_door': 'Dent with scratch',
         P + 'rear_bumper': 'Big dent with scratch', P + 'boot': 'Big scratch', P + 'front_right_door': 'Dent with scratch',
         P + 'rear_right_door': 'Big scratch', P + 'roof': 'Scratch', P + 'rear_right_fender': 'Dent',
         'front_windshield': 'Chip', 'left_taillight_condition': 'Cracked or Broken'},
    ],
    'engine': [
        {'engine_noise': 'No Noise', 'tappet_noise': 'No Noise', 'engine_vibration': 'No Vibration',
         'cold_start': 'Ok', 'exhaust_sound': 'Ok', 'starter_operation': 'Ok',
         'td_engine_noise': 'No Noise', 'td_engine_pick': 'Ok'},
        {'tappet_noise': 'Slight Noise'},
        {'engine_noise': 'Slight Noise', 'tappet_noise': 'Noisy', 'exhaust_sound': 'Loud',
         'td_engine_noise': 'Slight Noise'},
        {'engine_blow': 'Present', 'engine_noise': 'Noisy', 'tappet_noise': 'Noisy',
         'engine_vibration': 'Slight Vibration', 'exhaust_sound': 'Blowing', 'cold_start': 'Delayed',
         'td_engine_noise': 'Noisy', 'td_engine_pick': 'Weak'},
    ],
    'gearbox': [
        {'td_gear_shifting': 'Smooth', 'gear_mounts': 'Ok'},
        {'td_gear_shifting': 'Jerky', 'gear_mounts': 'Worn'},
        {'td_gear_shifting': 'Slipping', 'gear_mounts': 'Worn',
         'transmission_oil_level': 'Not in a good Condition, Burning Smell'},
    ],
    'ac': [
        {'ac_operational': 'Yes', 'cooling': 'Excellent', 'blower': 'Excellent Air Throw', 'compressor': 'Ok',
         'td_ac': 'Perfect'},
        {},
        {'cooling': 'Moderate', 'blower': 'Moderate Air Throw', 'dash_ac': 'Partially Working',
         'td_ac': 'Unsatisfactory'},
        {'ac_operational': 'No', 'cooling': 'Not Working', 'compressor': 'Not Working',
         'td_ac': 'Unsatisfactory'},
    ],
    'suspension': [
        {'steering_wheel_play': 'Ok', 'td_front_suspension': 'No Noise', 'td_rear_suspension': 'No Noise',
         'td_steering': 'Smooth'},
        {'right_z_link': 'Noisy', 'left_z_link': 'Noisy'},
        {'front_right_shock': 'Leaking', 'front_left_shock': 'Leaking', 'right_ball_joint': 'Play',
         'left_ball_joint': 'Play', 'steering_wheel_play': 'Slight Play', 'td_front_suspension': 'Noise',
         'td_rear_suspension': 'Noise', 'td_steering': 'Noisy'},
    ],
    'brakes': [
        {'front_right_disc': 'Smooth', 'front_left_disc': 'Smooth', 'td_brake_pedal': 'Timely Response'},
        {},
        {'front_right_pad': 'Needs Replacement', 'front_left_pad': 'Needs Replacement',
         'td_brake_pedal': 'Delayed Response'},
    ],
    'interior': [
        {'front_right_seat_poshish': 'Perfect', 'front_left_seat_poshish': 'Perfect', 'rear_seat_poshish': 'Perfect',
         'roof_poshish': 'Perfect', 'dashboard_condition': 'Perfect', 'steering_wheel_condition': 'Ok'},
        {},
        {'front_left_seat_poshish': 'Damaged', 'front_right_seat_poshish': 'Dirty', 'dash_others': 'Partially Working',
         'glove_box': 'Broken', 'steering_wheel_condition': 'Scratched'},
        {'front_right_seat_poshish': 'Damaged', 'front_left_seat_poshish': 'Damaged', 'rear_seat_poshish': 'Damaged',
         'roof_poshish': 'Sagging', 'floor_mat': 'Damaged', 'dashboard_condition': 'Cracked',
         'dash_others': 'Not Working', 'steering_wheel_condition': 'Worn / Torn'},
    ],
    'electrical': [
        {'computer_check': 'No Error', 'gauges': 'Working', 'window_front_right': 'Working Properly',
         'window_front_left': 'Working Properly', 'right_headlight_working': 'Working',
         'left_headlight_working': 'Working'},
        {'window_rear_left': 'Not Working', 'battery_terminals': 'Corroded'},
        {'computer_check': 'Errors Found', 'emission_light': 'Present', 'gauges': 'Partially Working',
         'window_rear_left': 'Not Working', 'window_rear_right': 'Not Working'},
    ],
    'tyres': [{}, {}, {}],            # the tread itself is set from the section score below
    'oil_leak': [
        {'engine_oil_leakage': 'No Leakage', 'transmission_oil_leakage': 'No Leakage',
         'coolant_leakage': 'No Leakage'},
        {'engine_oil_leakage': 'Seepage'},
        {'engine_oil_leakage': 'Leakage', 'transmission_oil_leakage': 'Seepage'},
    ],
    'usage': [
        {},
        {'floor_mat': 'Dirty', 'rear_seat_poshish': 'Dirty'},
        {'rear_seat_poshish': 'Damaged', 'floor_mat': 'Damaged', 'roof_poshish': 'Dirty'},
    ],
    'documents': [{}, {}, {}],
    'flood': [
        {},
        {'wiring_harness': 'Taped / Patched', 'battery_terminals': 'Corroded', 'floor_mat': 'Damaged',
         'roof_poshish': 'Damaged'},
    ],
    'rust': [{}, {}, {}],
    'modified': [{}, {}, {}],
    'warranty': [{}, {}],
    'token_tax': [{}, {}],
    'keys': [{}, {}],
}

# Which part of the full checklist each question stands in for, shown under the question.
COVERS = {
    'accident': 'Body-frame checklist (16 points) and the damaged panels',
    'paint': 'Body diagram — every panel\'s paint',
    'body_marks': 'Body diagram, glass and lights',
    'engine': 'Engine noise, tappets, vibration, cold start, exhaust, engine blow, pick-up',
    'gearbox': 'Gear shifting, gear mounts, transmission oil',
    'ac': 'Compressor, blower, condenser, cooling, heating',
    'suspension': 'Shocks, bushes, ball joints, links, tie rods, steering play',
    'brakes': 'Discs, pads, hand brake, pedal response',
    'interior': 'Seat and roof poshish, dashboard, steering wheel, switches, mats',
    'electrical': 'Warning lights, computer scan, battery, gauges, power windows, lights',
    'tyres': 'Tread left on all four tyres',
    'oil_leak': 'Engine, gearbox and coolant leaks, hoses, radiator',
    'usage': 'Seats, mats and wear from hard use',
    'flood': 'Wiring, battery terminals, carpets and roof',
    'rust': 'Body and underside',
}

# The order parts wear, section by section: light wear across the car first, then the
# heavier faults. None of these is one of the three faults a buyer walks away over
# (engine blow, a slipping gearbox, computer errors) — only an answer can set those.
WEAR = {
    'engine_pct': [
        ('hoses', 'Aged'), ('belts_fan', 'Cracked'), ('engine_oil_leakage', 'Seepage'), ('tappet_noise', 'Slight Noise'),
        ('engine_mounts', 'Worn'), ('belts_ac', 'Cracked'), ('exhaust_sound', 'Loud'), ('gear_mounts', 'Worn'),
        ('engine_noise', 'Slight Noise'), ('coolant_leakage', 'Seepage'), ('engine_vibration', 'Slight Vibration'),
        ('pulleys', 'Noisy'), ('transmission_oil_leakage', 'Seepage'), ('wiring_harness', 'Taped / Patched'),
        ('brake_oil_level', 'Dirty'), ('cold_start', 'Delayed'), ('radiator', 'Choked'), ('suction_fan', 'Noisy'),
        ('starter_operation', 'Weak'), ('exhaust_joints', 'Leaking'), ('engine_oil_level', 'Incomplete'),
        ('power_steering_oil', 'Incomplete'), ('transmission_oil_level', 'Incomplete'),
        ('engine_oil_leakage', 'Leakage'), ('tappet_noise', 'Noisy'), ('engine_mounts', 'Damaged'),
        ('hoses', 'Leaking'), ('engine_noise', 'Noisy'), ('exhaust_sound', 'Blowing'), ('belts_fan', 'Needs Replacement'),
        ('engine_vibration', 'Vibrating'), ('coolant_leakage', 'Leakage'), ('cold_start', 'Hard Start'),
        ('gear_mounts', 'Damaged'), ('radiator', 'Leaking'), ('pulleys', 'Damaged'), ('wiring_harness', 'Damaged'),
        ('transmission_oil_leakage', 'Leakage'), ('belts_ac', 'Needs Replacement'),
    ],
    'brakes_pct': [
        ('front_right_disc', 'Slight Linings'), ('front_left_disc', 'Slight Linings'),
        ('front_right_pad', 'Less than 50%'), ('front_left_pad', 'Less than 50%'),
        ('parking_brake', 'Abnormal Operation'), ('front_right_disc', 'Rusted / Scored'),
        ('front_left_disc', 'Rusted / Scored'), ('front_right_pad', 'Needs Replacement'),
        ('front_left_pad', 'Needs Replacement'), ('parking_brake', 'Not Working'),
    ],
    'suspension_pct': [
        ('right_z_link', 'Noisy'), ('left_z_link', 'Noisy'), ('steering_wheel_play', 'Slight Play'),
        ('front_right_bush', 'Need Replacement'), ('front_left_bush', 'Need Replacement'),
        ('rear_right_bush', 'Need Replacement'), ('rear_left_bush', 'Need Replacement'),
        ('front_right_boot', 'Torn'), ('front_left_boot', 'Torn'), ('front_right_shock', 'Leaking'),
        ('front_left_shock', 'Leaking'), ('right_ball_joint', 'Play'), ('left_ball_joint', 'Play'),
        ('right_tie_rod', 'Play'), ('left_tie_rod', 'Play'), ('rear_right_shock', 'Leaking'),
        ('rear_left_shock', 'Leaking'), ('right_rack_end', 'Hit Impact or Play'), ('left_rack_end', 'Hit Impact or Play'),
        ('front_right_shock', 'Needs Replacement'), ('front_left_shock', 'Needs Replacement'),
        ('right_z_link', 'Needs Replacement'), ('left_z_link', 'Needs Replacement'),
        ('right_ball_joint', 'Needs Replacement'), ('left_ball_joint', 'Needs Replacement'),
        ('rear_right_shock', 'Needs Replacement'), ('rear_left_shock', 'Needs Replacement'),
        ('right_tie_rod', 'Needs Replacement'), ('left_tie_rod', 'Needs Replacement'),
        ('steering_wheel_play', 'Excessive Play'),
    ],
    'interior_pct': [
        ('floor_mat', 'Dirty'), ('roof_poshish', 'Dirty'), ('front_right_seat_poshish', 'Dirty'),
        ('front_left_seat_poshish', 'Dirty'), ('rear_seat_poshish', 'Dirty'), ('steering_wheel_condition', 'Scratched'),
        ('dashboard_condition', 'Scratched'), ('tools', 'Incomplete'), ('rear_view_mirror', 'Hazy'),
        ('right_seat_belt', 'Slow Retract'), ('left_seat_belt', 'Slow Retract'), ('glove_box', 'Broken'),
        ('window_rear_left', 'Slow'), ('window_rear_right', 'Slow'), ('right_recliner', 'Hard'),
        ('left_recliner', 'Hard'), ('right_seat_track', 'Hard'), ('left_seat_track', 'Hard'), ('horn', 'Weak'),
        ('interior_lighting', 'Partially Working'), ('audio_video', 'Partially Working'),
        ('dash_others', 'Partially Working'), ('steering_wheel_buttons', 'Partially Working'),
        ('window_front_left', 'Slow'), ('window_front_right', 'Slow'), ('cigarette_lighter', 'Not Working'),
        ('floor_mat', 'Damaged'), ('front_left_seat_poshish', 'Damaged'), ('front_right_seat_poshish', 'Damaged'),
        ('rear_seat_poshish', 'Damaged'), ('roof_poshish', 'Sagging'), ('steering_wheel_condition', 'Worn / Torn'),
        ('dashboard_condition', 'Cracked'), ('rear_seat_belts', 'Missing'), ('tools', 'Not Present'),
        ('jack', 'Not Present or Not Working'), ('interior_lighting', 'Not Working'), ('rear_view_mirror', 'Broken'),
        ('window_rear_left', 'Not Working'), ('window_rear_right', 'Not Working'), ('audio_video', 'Not Working'),
        ('right_recliner', 'Not Working'), ('left_recliner', 'Not Working'), ('horn', 'Not Working'),
        ('dash_others', 'Not Working'), ('glove_box', 'Broken'), ('trunk_release', 'Not Working'),
        ('fuel_cap_release', 'Not Working'), ('spare_tire', 'Not Present'),
    ],
    'ac_pct': [
        ('heating', 'Moderate or Not Working'), ('blower', 'Moderate Air Throw'), ('condenser', 'Bent Fins'),
        ('cooling', 'Moderate'), ('compressor', 'Noisy'), ('condenser', 'Leaking'), ('blower', 'Not Working'),
        ('compressor', 'Not Working'), ('cooling', 'Not Working'), ('ac_operational', 'No'),
    ],
    'electrical_pct': [
        ('battery_terminals', 'Corroded'), ('gauges', 'Partially Working'), ('alternator', 'Noisy'),
        ('battery_voltage', 'Below 12 V'), ('computer_check', 'Minor Errors'), ('charging', 'Weak'),
        ('airbag_light', 'Present'), ('abs_light', 'Present'), ('battery_light', 'Present'),
        ('gauges', 'Not Working'), ('emission_light', 'Present'), ('alternator', 'Not Working'),
        ('charging', 'Not Charging'), ('power_steering_light', 'Present'),
    ],
    'exterior_pct': [
        ('wiper_rubbers', 'Cracked or Damaged'), ('front_windshield', 'Scratches'),
        ('right_headlight_condition', 'Foggy'), ('left_headlight_condition', 'Foggy'),
        (P + 'front_bumper', 'Minor scratches / dents'), (P + 'rear_bumper', 'Minor scratches / dents'),
        ('number_plate_lights', 'Not Working'), ('right_taillight_condition', 'Foggy'),
        ('left_taillight_condition', 'Foggy'), (P + 'front_left_door', 'Minor scratches / dents'),
        (P + 'rear_right_door', 'Minor scratches / dents'), ('windscreen_wiper', 'Not Cleaning Properly'),
        ('fog_lights', 'Not Working'), (P + 'front_right_door', 'Minor scratches / dents'),
        (P + 'rear_left_door', 'Minor scratches / dents'), ('rear_windshield', 'Scratches'),
        ('window_glass_fr', 'Scratches'), ('window_glass_fl', 'Scratches'), (P + 'boot', 'Minor scratches / dents'),
        (P + 'bonnet', 'Minor scratches / dents'), ('window_glass_rr', 'Scratches'), ('window_glass_rl', 'Scratches'),
        (P + 'front_bumper', 'Scratch'), (P + 'rear_bumper', 'Scratch'), (P + 'front_right_fender', 'Minor scratches / dents'),
        (P + 'front_left_fender', 'Minor scratches / dents'), (P + 'rear_right_fender', 'Minor scratches / dents'),
        (P + 'rear_left_fender', 'Minor scratches / dents'), ('front_windshield', 'Chip'), ('reverse_light', 'Not Working'),
        (P + 'front_left_door', 'Dent'), (P + 'rear_right_door', 'Dent'), (P + 'boot', 'Scratch'),
        (P + 'front_right_door', 'Scratch'), (P + 'rear_left_door', 'Scratch'), (P + 'bonnet', 'Scratch'),
        (P + 'rear_bumper', 'Dent with scratch'), (P + 'front_bumper', 'Dent with scratch'),
        ('right_headlight_condition', 'Cracked or Broken'), ('left_taillight_condition', 'Cracked or Broken'),
        (P + 'roof', 'Scratch'), (P + 'front_right_fender', 'Dent'), (P + 'rear_left_fender', 'Dent'),
        ('trunk_lock', 'Not Working'), ('front_windshield', 'Cracked'),
        (P + 'front_left_door', 'Big dent with scratch'), (P + 'rear_right_door', 'Big dent with scratch'),
    ],
}

# Past the hand-ordered steps, a very old or very rough car can wear any remaining item
# down to its worst reading — except the faults only an answer may claim.
NEVER_WORN = {('engine_blow', None), ('computer_check', 'Errors Found'), ('ac_fitted', None),
              ('starter_operation', 'Not Working')}


def _full_wear():
    from inspection_items import PANEL_CONDITIONS, SECTIONS
    out = {}
    for key, (_, items) in SECTIONS.items():
        steps = []
        for item, _, options in items:
            if (item, None) in NEVER_WORN:
                continue
            for option, score in sorted(options[1:], key=lambda o: -o[1]):
                if (item, option) in NEVER_WORN or option.startswith('Not Applicable') or score >= 1:
                    continue
                if (item, option) not in steps:
                    steps.append((item, option))
        if key == 'exterior_pct':
            for option, score in sorted(PANEL_CONDITIONS[1:], key=lambda o: -o[1]):
                if option in ('Repainted', 'Replaced', 'Paint marked'):
                    continue                # paint and replaced panels are the paint and accident answers' to say
                for panel in ALL_PANELS:
                    if (P + panel, option) not in steps:
                        steps.append((P + panel, option))
        # mild faults spread across the car before any one part is written off
        tail = sorted((st for st in steps if st not in WEAR.get(key, [])), key=lambda st: -_option_score(*st))
        out[key] = list(WEAR.get(key, [])) + tail
    return out


# Frame points a repaired accident usually touches, the front of the car first.
FRAME_ORDER = [0, 3, 1, 4, 2, 5, 14, 6, 7, 8, 9, 12, 13, 10, 11, 15]



def _option_score(item, value):
    from inspection_items import ITEM_SCORES, PANEL_SCORES
    return PANEL_SCORES.get(value) if item.startswith(P) else ITEM_SCORES.get(item, {}).get(value)


def _merged_effects(answers):
    """The items the answers set outright. Where two answers touch the same item, the
    worse reading wins — a car that 'never had an accident' but 'was fully repainted'
    still has repainted panels."""
    set_items = {}
    for key, _, options, default in QUESTIONS:
        chosen = answers.get(key, options[default][0])
        idx = next((i for i, o in enumerate(options) if o[0] == chosen), default)
        for item, value in ITEM_EFFECTS[key][idx].items():
            if item in set_items and _option_score(item, set_items[item]) <= _option_score(item, value):
                continue
            set_items[item] = value
    return set_items


def _section(values, key):
    """A section's score from the items, unrounded — the form runs the very same sum, so
    both sides take exactly the same steps."""
    from inspection_items import PANEL_SCORES, SECTIONS
    scores = [_option_score(item, values[item]) for item, _, _ in SECTIONS[key][1]]
    if key == 'exterior_pct':
        panels = [PANEL_SCORES[values[P + k]] for k in ALL_PANELS]
        return (_plain_sum(scores) + _plain_sum(panels) * PANEL_WEIGHT) / (len(scores) + len(panels) * PANEL_WEIGHT) * 100
    return _plain_sum(scores) / len(scores) * 100


def _plain_sum(values):
    """Left to right, like JavaScript's reduce — Python 3.12's sum() compensates for
    rounding, and the two would otherwise disagree in the last bit on a tie."""
    total = 0.0
    for v in values:
        total += v
    return total


def to_checklist(answers, age):
    """The twenty answers as a fully filled-in checklist — items, panels, frame and tyres —
    worn down until every section scores what the answers say it should."""
    from inspection_items import DEFAULTS, NEW_TYRE_MM, SECTIONS, TYRE_WHEELS
    targets, extras = to_sections(answers, age)
    locked = _merged_effects(answers)
    values = {**DEFAULTS, **{P + k: 'Genuine' for k in ALL_PANELS}, **locked}

    for key in SECTIONS:
        if key == 'tyres_pct':
            continue
        target = targets[key]
        current = _section(values, key)
        for item, option in FULL_WEAR.get(key, []):
            if current <= target:
                break
            if item in locked:
                continue
            old = values[item]
            if _option_score(item, option) >= _option_score(item, old):
                continue                      # already worn at least this far
            values[item] = option
            after = _section(values, key)
            # take the step only if it lands nearer the target than standing still
            if abs(after - target) < abs(current - target):
                current = after
            else:
                values[item] = old

    # a sheet scores tyres on the tread left, in millimetres of a new tyre's
    tread = math.floor(targets['tyres_pct'] * NEW_TYRE_MM / 100 * 10 + 0.5) / 10
    for key, _ in TYRE_WHEELS:
        values[key] = tread

    frame = ['OK'] * 16
    for i in FRAME_ORDER[:int(extras.get('accident_points', 0))]:
        frame[i] = 'Repaired'

    return {'items': {k: v for k, v in values.items() if not k.startswith(P)},
            'panels': {k[len(P):]: v for k, v in values.items() if k.startswith(P)},
            'frame': frame}, extras


def checklist_sections(checklist):
    """Score a filled-in checklist exactly the way the full form does."""
    from inspection_items import SECTIONS, section_score
    flat = {**checklist['items'], **{f'panel_{k}': v for k, v in checklist['panels'].items()}}
    return {key: section_score(key, flat) for key in SECTIONS}


FULL_WEAR = _full_wear()
