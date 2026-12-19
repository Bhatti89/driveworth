"""
The full PakWheels CarSure checklist: every line item, its options, and what each
option scores.

A CarSure sheet prints a percentage per section, and that percentage is the average of
the section's own line items — a Yaris with two "Slight Linings" discs out of five brake
items prints 84%, and (0.6 + 0.6 + 1 + 1 + 1) / 5 is exactly 0.84. This file encodes
that: fill in the items and the section scores follow.

Exterior & Body also counts the body diagram, so panels are scored here too.
"""

# (key, label, [(option, score), ...])  — the first option is the healthy default
ENGINE = [
    # a CarSure sheet notes the oil's colour but does not mark the section down for it
    ('engine_oil_level', 'Engine Oil Level', [('Complete and Clean', 1.0), ('Black', 1.0),
                                              ('Incomplete', 0.5), ('Sludge / Milky', 0.0)]),
    ('engine_oil_leakage', 'Engine Oil Leakage', [('No Leakage', 1.0), ('Seepage', 0.6), ('Leakage', 0.2)]),
    ('transmission_oil_level', 'Transmission Oil Level', [('Complete and Clean', 1.0),
                                                          ('Not in a good Condition, Burning Smell', 0.3),
                                                          ('Incomplete', 0.5)]),
    ('transmission_oil_leakage', 'Transmission Oil Leakage', [('No Leakage', 1.0), ('Seepage', 0.6), ('Leakage', 0.2)]),
    ('brake_oil_level', 'Brake Oil Level', [('Complete and Clean', 1.0), ('Incomplete', 0.5), ('Dirty', 0.6)]),
    ('brake_oil_leakage', 'Brake Oil Leakage', [('No Leakage', 1.0), ('Leakage', 0.2)]),
    ('coolant_leakage', 'Coolant Leakage', [('No Leakage', 1.0), ('Seepage', 0.6), ('Leakage', 0.2)]),
    ('power_steering_oil', 'Power Steering Oil Level', [('Complete and Clean', 1.0), ('Incomplete', 0.5),
                                                        ('Not Applicable', 1.0)]),
    ('differential_oil_leakage', 'Differential Oil Leakage', [('No Leakage', 1.0), ('Leakage', 0.2),
                                                              ('Not Applicable', 1.0)]),
    ('belts_fan', 'Belts (Fan)', [('Ok', 1.0), ('Cracked', 0.5), ('Needs Replacement', 0.2)]),
    ('belts_ac', 'Belts (AC)', [('Ok', 1.0), ('Cracked', 0.5), ('Needs Replacement', 0.2), ('Not Applicable', 1.0)]),
    ('wiring_harness', 'Wires (Wiring Harness)', [('Ok', 1.0), ('Taped / Patched', 0.5), ('Damaged', 0.2)]),
    ('tappet_noise', 'Engine Valve Tappet Noise', [('No Noise', 1.0), ('Slight Noise', 0.6), ('Noisy', 0.2)]),
    ('engine_blow', 'Engine Blow (Manual Check)', [('Not Present', 1.0), ('Slight', 0.4), ('Present', 0.0)]),
    ('engine_noise', 'Engine Noise', [('No Noise', 1.0), ('Slight Noise', 0.6), ('Noisy', 0.2)]),
    ('engine_vibration', 'Engine Vibration', [('No Vibration', 1.0), ('Slight Vibration', 0.6), ('Vibrating', 0.2)]),
    ('cold_start', 'Cold Start', [('Ok', 1.0), ('Delayed', 0.5), ('Hard Start', 0.2)]),
    ('engine_mounts', 'Engine Mounts', [('Ok', 1.0), ('Worn', 0.5), ('Damaged', 0.2)]),
    ('pulleys', 'Pulleys (Main, Adjuster)', [('Ok', 1.0), ('Noisy', 0.5), ('Damaged', 0.2)]),
    ('gear_mounts', 'Gear Mounts', [('Ok', 1.0), ('Worn', 0.5), ('Damaged', 0.2)]),
    ('hoses', 'Hoses', [('Ok', 1.0), ('Aged', 0.6), ('Leaking', 0.2)]),
    ('exhaust_sound', 'Exhaust Sound', [('Ok', 1.0), ('Loud', 0.5), ('Blowing', 0.2)]),
    ('exhaust_joints', 'Exhaust Joints', [('Ok', 1.0), ('Leaking', 0.4)]),
    ('radiator', 'Radiator', [('Ok', 1.0), ('Leaking', 0.3), ('Choked', 0.4)]),
    ('suction_fan', 'Suction Fan', [('Working', 1.0), ('Noisy', 0.6), ('Not Working', 0.0)]),
    ('starter_operation', 'Starter Operation', [('Ok', 1.0), ('Weak', 0.5), ('Not Working', 0.0)]),
]

BRAKES = [
    ('front_right_disc', 'Front Right Disc', [('Smooth', 1.0), ('Slight Linings', 0.6), ('Rusted / Scored', 0.3)]),
    ('front_left_disc', 'Front Left Disc', [('Smooth', 1.0), ('Slight Linings', 0.6), ('Rusted / Scored', 0.3)]),
    ('front_right_pad', 'Front Right Brake Pad', [('More than 50%', 1.0), ('Less than 50%', 0.5), ('Needs Replacement', 0.2)]),
    ('front_left_pad', 'Front Left Brake Pad', [('More than 50%', 1.0), ('Less than 50%', 0.5), ('Needs Replacement', 0.2)]),
    ('parking_brake', 'Parking / Hand Brake', [('Ok', 1.0), ('Abnormal Operation', 0.4), ('Not Working', 0.0)]),
]

SUSPENSION = [
    ('steering_wheel_play', 'Steering Wheel Play', [('Ok', 1.0), ('Slight Play', 0.6), ('Excessive Play', 0.2)]),
    ('right_ball_joint', 'Right Ball Joint', [('Ok', 1.0), ('Play', 0.4), ('Needs Replacement', 0.2)]),
    ('left_ball_joint', 'Left Ball Joint', [('Ok', 1.0), ('Play', 0.4), ('Needs Replacement', 0.2)]),
    ('right_z_link', 'Right Z Links', [('Ok', 1.0), ('Noisy', 0.6), ('Needs Replacement', 0.2)]),
    ('left_z_link', 'Left Z Links', [('Ok', 1.0), ('Noisy', 0.6), ('Needs Replacement', 0.2)]),
    ('right_tie_rod', 'Right Tie Rod End', [('Ok', 1.0), ('Play', 0.4), ('Needs Replacement', 0.2)]),
    ('left_tie_rod', 'Left Tie Rod End', [('Ok', 1.0), ('Play', 0.4), ('Needs Replacement', 0.2)]),
    ('right_rack_end', 'Right Rack End', [('Ok', 1.0), ('Hit Impact or Play', 0.4), ('Needs Replacement', 0.2)]),
    ('left_rack_end', 'Left Rack End', [('Ok', 1.0), ('Hit Impact or Play', 0.4), ('Needs Replacement', 0.2)]),
    ('front_right_boot', 'Front Right Boots', [('Ok', 1.0), ('Torn', 0.4)]),
    ('front_left_boot', 'Front Left Boots', [('Ok', 1.0), ('Torn', 0.4)]),
    ('front_right_bush', 'Front Right Bushes', [('Ok', 1.0), ('Damaged', 0.5), ('Need Replacement', 0.6)]),
    ('front_left_bush', 'Front Left Bushes', [('Ok', 1.0), ('Damaged', 0.5), ('Need Replacement', 0.6)]),
    ('front_right_shock', 'Front Right Shock', [('Ok', 1.0), ('Leaking', 0.4), ('Needs Replacement', 0.2)]),
    ('front_left_shock', 'Front Left Shock', [('Ok', 1.0), ('Leaking', 0.4), ('Needs Replacement', 0.2)]),
    ('rear_right_bush', 'Rear Right Bushes', [('No Damage Found', 1.0), ('Damage', 0.5), ('Need Replacement', 0.6)]),
    ('rear_left_bush', 'Rear Left Bushes', [('No Damage Found', 1.0), ('Damage', 0.5), ('Need Replacement', 0.6)]),
    ('rear_right_shock', 'Rear Right Shock', [('Ok', 1.0), ('Leaking', 0.4), ('Needs Replacement', 0.2)]),
    ('rear_left_shock', 'Rear Left Shock', [('Ok', 1.0), ('Leaking', 0.4), ('Needs Replacement', 0.2)]),
]

INTERIOR = [
    ('steering_wheel_condition', 'Steering Wheel Condition', [('Ok', 1.0), ('Scratched', 0.6), ('Worn / Torn', 0.3)]),
    ('steering_wheel_buttons', 'Steering Wheel Buttons', [('Working', 1.0), ('Partially Working', 0.5),
                                                          ('Not Working', 0.0), ('Not Applicable', 1.0)]),
    ('horn', 'Horn', [('Working', 1.0), ('Weak', 0.5), ('Not Working', 0.0)]),
    ('lights_lever', 'Lights Lever / Switch', [('Working', 1.0), ('Partially Working', 0.5), ('Not Working', 0.0)]),
    ('wiper_lever', 'Wiper / Washer Lever', [('Working', 1.0), ('Partially Working', 0.5), ('Not Working', 0.0)]),
    ('right_side_mirror', 'Right Side Mirror', [('Working', 1.0), ('Manual', 0.8), ('Not Working', 0.0)]),
    ('left_side_mirror', 'Left Side Mirror', [('Working', 1.0), ('Manual', 0.8), ('Not Working', 0.0)]),
    ('rear_view_mirror', 'Rear View Mirror Dimmer', [('Showing Reflection', 1.0), ('Hazy', 0.5), ('Broken', 0.0)]),
    ('right_recliner', 'Right Seat Adjuster Recliner', [('Working', 1.0), ('Hard', 0.5), ('Not Working', 0.0)]),
    ('left_recliner', 'Left Seat Adjuster Recliner', [('Working', 1.0), ('Hard', 0.5), ('Not Working', 0.0)]),
    ('right_seat_track', 'Right Seat Adjuster Track', [('Working', 1.0), ('Hard', 0.5), ('Not Working', 0.0)]),
    ('left_seat_track', 'Left Seat Adjuster Track', [('Working', 1.0), ('Hard', 0.5), ('Not Working', 0.0)]),
    ('right_seat_belt', 'Right Seat Belt', [('Working', 1.0), ('Slow Retract', 0.6), ('Not Working', 0.0)]),
    ('left_seat_belt', 'Left Seat Belt', [('Working', 1.0), ('Slow Retract', 0.6), ('Not Working', 0.0)]),
    ('rear_seat_belts', 'Rear Seat Belts', [('Working', 1.0), ('Missing', 0.3), ('Not Working', 0.0)]),
    ('glove_box', 'Glove Box', [('Working', 1.0), ('Broken', 0.4)]),
    ('window_front_right', 'Front Right Power Window / Lever', [('Working Properly', 1.0), ('Slow', 0.6), ('Not Working', 0.0)]),
    ('window_front_left', 'Front Left Power Window / Lever', [('Working Properly', 1.0), ('Slow', 0.6), ('Not Working', 0.0)]),
    ('window_rear_right', 'Rear Right Power Window / Lever', [('Working Properly', 1.0), ('Slow', 0.6), ('Not Working', 0.0)]),
    ('window_rear_left', 'Rear Left Power Window / Lever', [('Working Properly', 1.0), ('Slow', 0.6), ('Not Working', 0.0)]),
    ('auto_lock', 'Auto Lock Button', [('Working', 1.0), ('Not Working', 0.0), ('Not Applicable', 1.0)]),
    ('window_safety_lock', 'Window Safety Lock', [('Working', 1.0), ('Not Working', 0.0)]),
    ('interior_lighting', 'Interior Lightings', [('Working', 1.0), ('Partially Working', 0.5), ('Not Working', 0.0)]),
    ('dash_ac', 'Dash Controls - A/C', [('Working', 1.0), ('Partially Working', 0.5), ('Not Working', 0.0)]),
    ('dash_defog', 'Dash Controls - De-Fog', [('Working', 1.0), ('Not Working', 0.0), ('Not Applicable', 1.0)]),
    ('dash_hazard', 'Dash Controls - Hazard Lights', [('Working', 1.0), ('Not Working', 0.0)]),
    ('dash_others', 'Dash Controls - Others', [('Working', 1.0), ('Partially Working', 0.5), ('Not Working', 0.0)]),
    ('audio_video', 'Audio / Video', [('Working', 1.0), ('Partially Working', 0.5), ('Not Working', 0.0),
                                      ('Not Available', 0.7)]),
    ('rear_camera', 'Rear View Camera', [('Working', 1.0), ('Not Working', 0.0), ('Not Available', 0.8)]),
    ('cigarette_lighter', 'Cigarette Lighter', [('Working', 1.0), ('Not Working', 0.0), ('Not Available', 0.9)]),
    ('trunk_release', 'Trunk Release Lever / Button', [('Working', 1.0), ('Not Working', 0.0)]),
    ('fuel_cap_release', 'Fuel Cap Release Lever / Button', [('Working', 1.0), ('Not Working', 0.0)]),
    ('bonnet_release', 'Bonnet Release Lever / Button', [('Working', 1.0), ('Not Working', 0.0)]),
    ('roof_poshish', 'Roof Poshish', [('Perfect', 1.0), ('Dirty', 0.6), ('Damaged', 0.3), ('Sagging', 0.2)]),
    ('floor_mat', 'Floor Mat', [('Perfect', 1.0), ('Dirty', 0.6), ('Damaged', 0.3)]),
    ('front_right_seat_poshish', 'Front Right Seat Poshish', [('Perfect', 1.0), ('Dirty', 0.6), ('Damaged', 0.3),
                                                              ('Not Checked due to Market Cover', 0.8)]),
    ('front_left_seat_poshish', 'Front Left Seat Poshish', [('Perfect', 1.0), ('Dirty', 0.6), ('Damaged', 0.3),
                                                            ('Not Checked due to Market Cover', 0.8)]),
    ('rear_seat_poshish', 'Rear Seat Poshish', [('Perfect', 1.0), ('Dirty', 0.6), ('Damaged', 0.3),
                                                ('Not Checked due to Market Cover', 0.8)]),
    ('dashboard_condition', 'Dashboard Condition', [('Perfect', 1.0), ('Scratched', 0.6), ('Cracked', 0.2)]),
    ('spare_tire', 'Spare Tire', [('Present', 1.0), ('Not Present', 0.0)]),
    ('tools', 'Tools', [('Complete', 1.0), ('Incomplete', 0.5), ('Not Present', 0.0)]),
    ('jack', 'Jack', [('Present', 1.0), ('Not Present or Not Working', 0.0)]),
]

AC_HEATER = [
    ('ac_fitted', 'AC Fitted', [('Yes', 1.0), ('No', 0.0)]),
    ('ac_operational', 'AC Operational', [('Yes', 1.0), ('No', 0.0)]),
    ('blower', 'Blower', [('Excellent Air Throw', 1.0), ('Moderate Air Throw', 0.6), ('Not Working', 0.0)]),
    ('condenser', 'Condenser', [('Ok', 1.0), ('Bent Fins', 0.6), ('Leaking', 0.2)]),
    ('compressor', 'Compressor Operation', [('Ok', 1.0), ('Noisy', 0.5), ('Not Working', 0.0)]),
    ('cooling', 'Cooling', [('Excellent', 1.0), ('Moderate', 0.5), ('Not Working', 0.0)]),
    ('heating', 'Heating', [('Excellent', 1.0), ('Moderate or Not Working', 0.2)]),
]

ELECTRICAL = [
    ('computer_check', 'Computer Check up / Malfunction Check', [('No Error', 1.0), ('Minor Errors', 0.5),
                                                                 ('Errors Found', 0.0)]),
    ('emission_light', 'Engine Emission Warning Light', [('Not Present', 1.0), ('Present', 0.0)]),
    ('battery_light', 'Battery Warning Light', [('Not Present', 1.0), ('Present', 0.0)]),
    ('oil_pressure_light', 'Oil Pressure Low Warning Light', [('Not Present', 1.0), ('Present', 0.0)]),
    ('temperature_light', 'Temperature Warning Light', [('Not Present', 1.0), ('Present', 0.0)]),
    ('airbag_light', 'Air Bag Warning Light', [('Not Present', 1.0), ('Present', 0.0)]),
    ('abs_light', 'ABS Warning Light', [('Not Present', 1.0), ('Present', 0.0)]),
    ('power_steering_light', 'Power Steering Warning Light', [('Not Present', 1.0), ('Present', 0.0)]),
    ('battery_voltage', 'Battery Voltage', [('12 V or above', 1.0), ('Below 12 V', 0.4)]),
    ('battery_terminals', 'Terminals Condition', [('Ok', 1.0), ('Corroded', 0.5)]),
    ('charging', 'Charging', [('Ok', 1.0), ('Weak', 0.4), ('Not Charging', 0.0)]),
    ('alternator', 'Alternator Operation', [('Ok', 1.0), ('Noisy', 0.5), ('Not Working', 0.0)]),
    ('gauges', 'Gauges', [('Working', 1.0), ('Partially Working', 0.5), ('Not Working', 0.0)]),
]

EXTERIOR = [
    ('trunk_lock', 'Trunk Lock', [('Ok', 1.0), ('Not Working', 0.0)]),
    ('front_windshield', 'Front Windshield Condition', [('Ok', 1.0), ('Scratches', 0.7), ('Chip', 0.5),
                                                        ('Cracked', 0.1), ('Replaced', 0.6)]),
    ('rear_windshield', 'Rear Windshield Condition', [('Ok', 1.0), ('Scratches', 0.7), ('Chip', 0.5),
                                                      ('Cracked', 0.1), ('Replaced', 0.6)]),
    ('window_glass_fr', 'Front Right Door Window', [('Ok', 1.0), ('Scratches', 0.7), ('Cracked', 0.2)]),
    ('window_glass_fl', 'Front Left Door Window', [('Ok', 1.0), ('Scratches', 0.7), ('Cracked', 0.2)]),
    ('window_glass_rr', 'Rear Right Door Window', [('Ok', 1.0), ('Scratches', 0.7), ('Cracked', 0.2)]),
    ('window_glass_rl', 'Rear Left Door Window', [('Ok', 1.0), ('Scratches', 0.7), ('Cracked', 0.2)]),
    ('windscreen_wiper', 'Windscreen Wiper', [('Cleaning Properly', 1.0), ('Not Cleaning Properly', 0.4),
                                              ('Not Working', 0.0)]),
    ('right_headlight_working', 'Right Headlight (Working)', [('Working', 1.0), ('Not Working', 0.0)]),
    ('left_headlight_working', 'Left Headlight (Working)', [('Working', 1.0), ('Not Working', 0.0)]),
    ('right_headlight_condition', 'Right Headlight (Condition)', [('Perfect', 1.0), ('Foggy', 0.6),
                                                                  ('Scratches', 0.7), ('Cracked or Broken', 0.2)]),
    ('left_headlight_condition', 'Left Headlight (Condition)', [('Perfect', 1.0), ('Foggy', 0.6),
                                                                ('Scratches', 0.7), ('Cracked or Broken', 0.2)]),
    ('right_taillight_working', 'Right Taillight (Working)', [('Working', 1.0), ('Not Working', 0.0)]),
    ('left_taillight_working', 'Left Taillight (Working)', [('Working', 1.0), ('Not Working', 0.0)]),
    ('right_taillight_condition', 'Right Taillight (Condition)', [('Perfect', 1.0), ('Foggy', 0.6),
                                                                  ('Cracked or Broken', 0.2)]),
    ('left_taillight_condition', 'Left Taillight (Condition)', [('Perfect', 1.0), ('Foggy', 0.6),
                                                                ('Cracked or Broken', 0.2)]),
    ('fog_lights', 'Fog Lights', [('Working', 1.0), ('Not Working', 0.3), ('Not Available', 0.9)]),
    ('number_plate_lights', 'Number Plate Lights', [('Working', 1.0), ('Not Working', 0.4)]),
    ('reverse_light', 'Reverse Light', [('Working', 1.0), ('Not Working', 0.3)]),
    ('wiper_rubbers', 'Windscreen Wiper Rubbers', [('Ok', 1.0), ('Cracked or Damaged', 0.4)]),
]

# Tyres are the one section a sheet scores on a measurement: the remaining tread of the
# four road wheels, as a share of a new tyre. A Yaris with 5.2/5.2/5.4/5.4 mm prints 66%,
# and 5.3 ÷ 8 is exactly that. Rims and caps are recorded but not scored.
TYRE_WHEELS = [
    ('tyre_fr', 'Front Right Tyre'), ('tyre_fl', 'Front Left Tyre'),
    ('tyre_rr', 'Rear Right Tyre'), ('tyre_rl', 'Rear Left Tyre'),
]
NEW_TYRE_MM = 8.0

TYRES_EXTRA = [
    ('spare_tyre_tread', 'Spare Tyre', [('Present', 1.0), ('Not Present', 0.0)]),
    ('rims', 'Rims', [('Alloy', 1.0), ('Steel with caps', 1.0), ('Steel', 1.0), ('Damaged', 1.0)]),
    ('wheel_caps', 'Wheel Caps', [('Present', 1.0), ('Missing', 1.0), ('Not Applicable', 1.0)]),
]
TYRES = TYRES_EXTRA

TEST_DRIVE = [
    ('td_engine_noise', 'Engine Noise (While Driving)', [('No Noise', 1.0), ('Slight Noise', 0.6), ('Noisy', 0.2)]),
    ('td_engine_pick', 'Engine Pick', [('Ok', 1.0), ('Weak', 0.4)]),
    ('td_gear_shifting', 'Gear Shifting', [('Smooth', 1.0), ('Jerky', 0.4), ('Slipping', 0.0)]),
    ('td_drive_shaft', 'Drive Shaft Noise', [('No Noise', 1.0), ('Noise', 0.4)]),
    ('td_differential', 'Differential Noise', [('No Noise', 1.0), ('Noise', 0.4)]),
    ('td_brake_pedal', 'Brake Pedal Operation', [('Timely Response', 1.0), ('Delayed Response', 0.4)]),
    ('td_abs', 'ABS Operation', [('Timely Response', 1.0), ('Delayed Response', 0.4), ('Not Available', 0.9)]),
    ('td_front_suspension', 'Front Suspension (While Driving)', [('No Noise', 1.0), ('Noise', 0.4)]),
    ('td_rear_suspension', 'Rear Suspension (While Driving)', [('No Noise', 1.0), ('Noise', 0.4)]),
    ('td_steering', 'Steering Operation (While Driving)', [('Smooth', 1.0), ('Hard', 0.4), ('Noisy', 0.5)]),
    ('td_alignment', 'Steering Wheel Alignment', [('Centered', 1.0), ('Not Centered', 0.5)]),
    ('td_ac', 'AC Operation (While Driving)', [('Perfect', 1.0), ('Unsatisfactory', 0.4)]),
    ('td_heater', 'Heater Operation (While Driving)', [('Perfect', 1.0), ('Unsatisfactory', 0.4)]),
    ('td_speedometer', 'Speedometer (While Driving)', [('Working', 1.0), ('Not Working', 0.0)]),
]

# section key -> (title, groups of items)
SECTIONS = {
    'engine_pct': ('Engine / transmission / clutch', ENGINE),
    'brakes_pct': ('Brakes', BRAKES),
    'suspension_pct': ('Suspension / steering', SUSPENSION),
    'interior_pct': ('Interior', INTERIOR),
    'ac_pct': ('AC / heater', AC_HEATER),
    'electrical_pct': ('Electrical & electronics', ELECTRICAL),
    'exterior_pct': ('Exterior & body', EXTERIOR),
    'tyres_pct': ('Tyres', TYRES),
}

# tyre life in percent, one per road wheel (100 = new)
TYRE_DEFAULT = 70

# The body diagram: every panel a CarSure sheet marks up, and what a mark costs it.
PANELS = [
    ('bonnet', 'Bonnet'), ('roof', 'Roof'), ('boot', 'Boot / tailgate'),
    ('front_bumper', 'Front bumper'), ('rear_bumper', 'Rear bumper'),
    ('front_right_fender', 'Front right fender'), ('front_left_fender', 'Front left fender'),
    ('front_right_door', 'Front right door'), ('front_left_door', 'Front left door'),
    ('rear_right_door', 'Rear right door'), ('rear_left_door', 'Rear left door'),
    ('rear_right_fender', 'Rear right fender'), ('rear_left_fender', 'Rear left fender'),
    ('right_pillar', 'Right pillars / sill'), ('left_pillar', 'Left pillars / sill'),
]

PANEL_CONDITIONS = [
    ('Genuine', 1.0),                 # untouched original paint
    ('Minor scratches / dents', 0.8),
    ('Paint marked', 0.7),            # "P" on the sheet
    ('Scratch', 0.6),                 # A2
    ('Big scratch', 0.45),            # A3
    ('Dent', 0.45),                   # U2
    ('Dent with scratch', 0.3),       # B2
    ('Big dent with scratch', 0.15),  # B3
    ('Repainted', 0.35),
    ('Replaced', 0.25),
]

FRAME_VERDICTS = [('OK', 1.0), ('Repaired', 0.0), ('Replaced', 0.0), ('Need Repair', 0.0)]

# the 16 points a CarSure sheet checks on the body frame
FRAME_POINT_LABELS = [
    'Radiator Core Support', 'Right Strut Tower Apron', 'Left Strut Tower Apron',
    'Right Front Rail', 'Left Front Rail', 'Cowl Panel Firewall', 'Right A Pillar',
    'Left A Pillar', 'Right B Pillar', 'Left B Pillar', 'Right C Pillar', 'Left C Pillar',
    'Boot Floor', 'Boot Lock Pillar', 'Front Sub Frame', 'Rear Sub Frame',
]

ITEM_SCORES = {key: dict(options) for section in SECTIONS.values() for key, _, options in section[1]}
ITEM_SCORES.update({key: dict(options) for key, _, options in TEST_DRIVE})
ITEM_LABELS = {key: label for section in SECTIONS.values() for key, label, _ in section[1]}
ITEM_LABELS.update({key: label for key, label, _ in TEST_DRIVE})
PANEL_SCORES = dict(PANEL_CONDITIONS)
DEFAULTS = {key: options[0][0] for section in SECTIONS.values() for key, _, options in section[1]}
DEFAULTS.update({key: options[0][0] for key, _, options in TEST_DRIVE})


def tyre_life(values, key):
    """Remaining life of one tyre in percent, however the sheet expressed it."""
    value = values.get(key)
    if value in (None, ''):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    if value <= NEW_TYRE_MM + 0.5:            # written in millimetres of tread
        value = value / NEW_TYRE_MM * 100
    return max(0.0, min(100.0, value))


def section_score(section_key, values, fill_defaults=False):
    """The percentage a CarSure sheet prints for one section: the mean of its items.

    `fill_defaults` is for a form the user is filling in, where every item has an answer
    even if they have not touched it. When reading someone's sheet it stays off, so an
    item that sheet does not list is not averaged in as if it were perfect.
    """
    if fill_defaults:
        values = {**DEFAULTS, **{f'panel_{k}': 'Genuine' for k, _ in PANELS}, **values}
    if section_key == 'tyres_pct':
        lives = [tyre_life(values, key) for key, _ in TYRE_WHEELS]
        lives = [life for life in lives if life is not None]
        return round(sum(lives) / len(lives), 1) if lives else None

    # only the items actually answered count — a sheet that does not list "Condenser"
    # must not have it averaged in as if it were perfect
    items = SECTIONS[section_key][1]
    scores = [ITEM_SCORES[key].get(values[key]) for key, _, _ in items if key in values]
    scores = [s for s in scores if s is not None]

    if section_key == 'exterior_pct':
        # the body diagram is most of this section's score on a real sheet
        panels = [PANEL_SCORES.get(values[f'panel_{key}']) for key, _ in PANELS
                  if f'panel_{key}' in values]
        panels = [p for p in panels if p is not None]
        if panels:
            weight = 2.2                       # a marked panel counts for more than a light bulb
            scores = scores + panels * 0 + [p for p in panels for _ in range(1)]
            total = ((sum(scores[:len(scores) - len(panels)]) + sum(panels) * weight)
                     / (len(scores) - len(panels) + len(panels) * weight))
            return round(total * 100, 1)

    if not scores:
        return None
    total = sum(scores) / len(scores)

    return round(total * 100, 1)


ANSWERED_SHARE_NEEDED = 0.4   # a half-filled checklist should not speak for a section


def answered_share(section_key, values):
    """How much of a section the user (or the sheet) actually answered."""
    if section_key == 'tyres_pct':
        return sum(1 for key, _ in TYRE_WHEELS if values.get(key) not in (None, '')) / len(TYRE_WHEELS)
    items = SECTIONS[section_key][1]
    answered = sum(1 for key, _, _ in items if key in values)
    total = len(items)
    if section_key == 'exterior_pct':
        answered += sum(1 for key, _ in PANELS if f'panel_{key}' in values)
        total += len(PANELS)
    return answered / total if total else 0.0


def all_section_scores(values, fill_defaults=False):
    """Every section percentage the answers are complete enough to support."""
    scores = {}
    for key in SECTIONS:
        if fill_defaults and answered_share(key, values) < ANSWERED_SHARE_NEEDED:
            scores[key] = None          # too little answered — leave it to the age default
            continue
        scores[key] = section_score(key, values, fill_defaults)
    return scores


def item_count(section_key):
    if section_key == 'tyres_pct':
        return len(TYRE_WHEELS)
    extra = len(PANELS) if section_key == 'exterior_pct' else 0
    return len(SECTIONS[section_key][1]) + extra


def catalogue():
    """The whole checklist, shaped for the API and the form."""
    return {
        'sections': [{
            'key': key,
            'title': title,
            'items': [{'key': item, 'label': label,
                       'options': [{'value': o, 'score': sc} for o, sc in options]}
                      for item, label, options in items],
        } for key, (title, items) in SECTIONS.items()],
        'test_drive': [{'key': key, 'label': label,
                        'options': [{'value': o, 'score': sc} for o, sc in options]}
                       for key, label, options in TEST_DRIVE],
        'tyres': [{'key': key, 'label': label} for key, label in TYRE_WHEELS],
        'panels': [{'key': key, 'label': label} for key, label in PANELS],
        'panel_conditions': [{'value': c, 'score': sc} for c, sc in PANEL_CONDITIONS],
        'frame_verdicts': [{'value': v, 'score': sc} for v, sc in FRAME_VERDICTS],
        'frame_points': FRAME_POINT_LABELS,
        'panel_weight': 2.2,
        'answered_share_needed': ANSWERED_SHARE_NEEDED,
        'new_tyre_mm': NEW_TYRE_MM,
        'defaults': DEFAULTS,
    }
