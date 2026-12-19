"""
Pulling a price table onto the real market, cell by cell.

The model (times market_calibration's factor) gives every version of a car — or every bike —
a price for every model year. PakWheels listings say what sellers ask for some of those cells:
a whole model year, the versions with one engine and gearbox in a year, one version in a year.
Here each level's gap to the market becomes a correction:

  * a cell's gap counts in proportion to its listings, against a prior of PRIOR listings — one
    ad moves a price a little, thirty move it all the way;
  * neighbouring years lend a cell their gap (KERNEL), so a year with no ads of its own moves
    with the years around it instead of standing out;
  * the whole model first, then its engine/gearbox groups, then single versions, each level
    correcting what the one above left.

`clamp` then holds a group inside a band of its market median wherever 3+ listings back it,
so no cell the market has spoken on can stay far from it.
"""

import math

KERNEL = (1.0, 0.45, 0.2, 0.08)   # weight of the same year, ±1, ±2, ±3 years
PRIOR = 1.5                        # listings' worth of trust the model's own price keeps
CAP_N = 30                         # more listings than this add no more weight
MAX_GAP = math.log(2.2)            # a cell further off than this is ignored as a mismatch
MIN_BAND_N = 3                     # listings before a cell's band is enforced


def spread(cells, years):
    """cells {year: (log gap, listings)} -> {year: log correction} for every year asked."""
    out = {}
    for y in years:
        num = den = 0.0
        for d, k in enumerate(KERNEL):
            for yy in ({y} if d == 0 else {y - d, y + d}):
                if yy in cells:
                    g, n = cells[yy]
                    if abs(g) > MAX_GAP or n <= 0:
                        continue
                    w = k * min(n, CAP_N)
                    num += w * g
                    den += w
        out[y] = num / (den + PRIOR) if den else 0.0
    return out


def mean_price(prices, weights):
    """Weighted geometric mean — the price a group of versions sits at."""
    tw = sum(weights)
    return math.exp(sum(w * math.log(p) for p, w in zip(prices, weights)) / tw)


def band_factor(ours, market, band):
    """Multiplier bringing `ours` inside market x (1 ± band)."""
    lo, hi = market * (1 - band), market * (1 + band)
    return min(max(ours, lo), hi) / ours
