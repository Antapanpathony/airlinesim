"""The world economy: fares, demand, fuel, running costs and historical shocks.

Everything here is a pure function of the year (plus the shocks in force), so the
engine, the rival airlines and the UI forecasts all work from the same numbers.
"""
import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Tuple

from data import AIRCRAFT_DB, CITY_DICT, CITY_REGION, Aircraft, city_distance, get_aircraft


def _curve(points: List[Tuple[float, float]], x: float) -> float:
    """Piecewise-linear interpolation, flat beyond both ends."""
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


# ── Fares and price level ─────────────────────────────────────────────────────

# Prices relative to 2000. Aircraft prices in data.py are already in period money,
# so fares have to be too: a 1914 ticket cannot cost what a 2000 one does.
_PRICE_INDEX = [(1903, 0.05), (1914, 0.06), (1930, 0.13), (1940, 0.15), (1950, 0.22),
                (1960, 0.32), (1970, 0.42), (1980, 0.72), (1990, 0.90), (2000, 1.00),
                (2020, 1.20), (2050, 1.60)]


def price_index(year: float) -> float:
    return _curve(_PRICE_INDEX, year)


def base_fare(dist_km: float) -> float:
    """Going rate for a one-way economy seat, in 2000 money."""
    return min(80.0 + 0.12 * dist_km, 2200.0)


def market_fare(dist_km: float, year: float) -> float:
    return base_fare(dist_km) * price_index(year)


def speed_premium(ac: Aircraft) -> float:
    """Supersonic passengers pay for the time they save."""
    if ac.category != 'supersonic':
        return 1.0
    return min(6.0, (ac.speed_kmh / 900.0) ** 0.9)


def price_response(level: float) -> float:
    """Demand multiplier when tickets cost `level` times the going rate."""
    return math.exp(-1.3 * (level - 1.0))


# ── Demand ────────────────────────────────────────────────────────────────────

# How many people fly at all, relative to 1996 or so.
_ERA_DEMAND = [(1903, 0.002), (1914, 0.004), (1925, 0.010), (1935, 0.025), (1945, 0.06),
               (1955, 0.15), (1965, 0.32), (1975, 0.52), (1985, 0.72), (1995, 0.98),
               (2005, 1.25), (2015, 1.60), (2030, 2.20), (2050, 3.20)]


def era_demand(year: float) -> float:
    return _curve(_ERA_DEMAND, year)


@lru_cache(maxsize=None)
def pair_base_demand(a: str, b: str) -> float:
    """Daily one-way passengers between two cities, before era and events."""
    if a not in CITY_DICT or b not in CITY_DICT or a == b:
        return 0.0
    c1, c2 = CITY_DICT[a], CITY_DICT[b]
    dist = city_distance(a, b)
    pop_factor = math.sqrt(c1.population_m * c2.population_m)
    # Demand peaks around 600-3000 km: short hops lose to trains and roads,
    # very long routes have fewer travellers per city pair.
    if dist < 150:
        dist_factor = dist / 150 * 0.15
    elif dist < 600:
        dist_factor = 0.15 + (dist - 150) / 450 * 0.65
    elif dist < 3000:
        dist_factor = 0.8 + (dist - 600) / 2400 * 0.2
    else:
        dist_factor = max(0.35, 1.0 - (dist - 3000) / 15000)
    hub_bonus = 1.4 if (c1.hub_tier == 1 or c2.hub_tier == 1) else 1.0
    return pop_factor * dist_factor * hub_bonus * 420.0


# ── Aircraft running costs ────────────────────────────────────────────────────

FIXED_SHARE = 0.45          # crew, maintenance, hangar: paid whether or not it flies
PARKED_SHARE = 0.40         # of the fixed cost, for aircraft with no route
CLIMB_KM = 300              # each take-off burns as much as this much extra cruise
_TURNAROUND_H = {'pioneer': 0.7, 'regional': 0.6, 'narrow': 0.9,
                 'wide': 1.8, 'supersonic': 1.5, 'future': 1.0}

# Share of a full aircraft's ticket income that it costs to run, by design year.
_BREAK_EVEN = [(1903, 0.60), (1930, 0.58), (1945, 0.56), (1958, 0.57), (1965, 0.54),
               (1975, 0.52), (1985, 0.49), (2000, 0.47), (2010, 0.44), (2025, 0.41),
               (2035, 0.38), (2050, 0.35)]


def turnaround_hours(ac: Aircraft) -> float:
    return _TURNAROUND_H.get(ac.category, 1.0)


def flight_hours(ac: Aircraft, dist_km: float) -> float:
    return dist_km / max(1, ac.speed_kmh) + 0.5


def legs_per_day(ac: Aircraft, dist_km: float) -> float:
    return 24.0 / (flight_hours(ac, dist_km) + turnaround_hours(ac))


@lru_cache(maxsize=None)
def _cost_character(ac_id: str) -> float:
    """How thirsty a type is next to its contemporaries, from its data sheet."""
    ac = get_aircraft(ac_id)
    peers = sorted(p.monthly_cost_k / p.passengers for p in AIRCRAFT_DB
                   if abs(p.year - ac.year) <= 12 and p.category != 'supersonic')
    if not peers:
        return 1.0
    median = peers[len(peers) // 2]
    ratio = (ac.monthly_cost_k / ac.passengers) / median
    return max(0.7, min(1.5, ratio)) ** 0.25


@lru_cache(maxsize=None)
def _reference_costs(ac_id: str) -> Tuple[float, float]:
    """(fixed cost per day, fuel cost per km), both in 2000 money.

    Costs are set from what the type can earn on its natural stage length, so a
    new design is always worth having when it is flown full on a sensible route.
    """
    ac = get_aircraft(ac_id)
    reach = ac.range_km if ac.range_km > 0 else 12000
    stage = min(max(reach * 0.6, min(500, reach)), 6000)
    income = (ac.passengers * base_fare(stage) * speed_premium(ac)
              * legs_per_day(ac, stage))
    share = _curve(_BREAK_EVEN, ac.year) * _cost_character(ac_id)
    if ac.category == 'supersonic':
        share += 0.08
    total = income * share
    km_per_day = legs_per_day(ac, stage) * (stage + CLIMB_KM)
    return total * FIXED_SHARE, total * (1 - FIXED_SHARE) / km_per_day


def obsolescence(ac: Aircraft, year: float) -> float:
    """Old designs get dearer to keep flying: spares, noise rules, thirsty engines."""
    return 1.0 + min(0.6, max(0.0, year - ac.year - 15) * 0.012)


def fixed_cost_per_day(ac: Aircraft, year: float) -> float:
    return _reference_costs(ac.id)[0] * price_index(year) * obsolescence(ac, year)


def fuel_cost_per_km(ac: Aircraft, year: float, fuel_index: float = 1.0) -> float:
    burn = _reference_costs(ac.id)[1] * price_index(year) * obsolescence(ac, year)
    if ac.fuel_type in ('jet', 'avgas'):
        burn *= fuel_index
    return burn


def leg_fuel_cost(ac: Aircraft, dist_km: float, year: float, fuel_index: float = 1.0) -> float:
    return (dist_km + CLIMB_KM) * fuel_cost_per_km(ac, year, fuel_index)


def monthly_running_cost(ac: Aircraft, year: float, fuel_index: float = 1.0) -> float:
    """What one busy aircraft costs a month. This is what the market shows."""
    reach = ac.range_km if ac.range_km > 0 else 12000
    stage = min(max(reach * 0.6, min(500, reach)), 6000)
    return 30.0 * (fixed_cost_per_day(ac, year)
                   + leg_fuel_cost(ac, stage, year, fuel_index) * legs_per_day(ac, stage))


# ── History ───────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class HistoricalEvent:
    year: int
    text: str
    demand: float = 1.0        # demand multiplier at its worst (or best)
    fuel: float = 1.0          # fuel price multiplier at its worst
    days: int = 365            # how long before the world is back to normal
    region: str = ''           # empty = worldwide


HISTORICAL_EVENTS: List[HistoricalEvent] = [
    HistoricalEvent(1914, "World War I begins. Passenger flights severely limited.", 0.55, 1.2, 1400),
    HistoricalEvent(1918, "WWI ends. Surplus military aircraft flood the market.", 1.25, 1.0, 500),
    HistoricalEvent(1929, "Wall Street Crash. Passenger numbers plummet.", 0.55, 0.9, 1200),
    HistoricalEvent(1933, "New Deal boosts US aviation infrastructure.", 1.25, 1.0, 700, 'North America'),
    HistoricalEvent(1939, "World War II erupts. International routes suspended.", 0.45, 1.4, 2100),
    HistoricalEvent(1945, "WWII ends. Pent-up travel demand explodes.", 1.5, 1.0, 900),
    HistoricalEvent(1952, "de Havilland Comet enters service — the jet age begins!", 1.15, 1.0, 500),
    HistoricalEvent(1958, "Boeing 707 transforms transatlantic travel forever.", 1.2, 1.0, 700),
    HistoricalEvent(1969, "Boeing 747 'Jumbo Jet' revolutionises mass air travel.", 1.2, 1.0, 700),
    HistoricalEvent(1973, "Oil Crisis: fuel costs triple. Airlines struggle.", 0.80, 2.4, 800),
    HistoricalEvent(1976, "Concorde enters service — supersonic travel for the elite.", 1.08, 1.0, 400),
    HistoricalEvent(1978, "US Airline Deregulation Act. New competition surges.", 1.2, 1.0, 700, 'North America'),
    HistoricalEvent(1979, "Second oil shock. Fuel costs spike again.", 0.88, 2.0, 800),
    HistoricalEvent(1991, "Gulf War. Air travel drops sharply.", 0.75, 1.5, 400),
    HistoricalEvent(2001, "9/11 attacks. Security costs soar, passenger confidence crashes.", 0.55, 1.0, 700),
    HistoricalEvent(2003, "SARS epidemic. Asia-Pacific routes devastated.", 0.40, 1.0, 280, 'Asia'),
    HistoricalEvent(2008, "Global Financial Crisis. Business travel collapses.", 0.70, 1.5, 700),
    HistoricalEvent(2010, "Eyjafjallajökull eruption closes European airspace.", 0.15, 1.0, 30, 'Europe'),
    HistoricalEvent(2020, "COVID-19 pandemic. Global aviation enters freefall.", 0.12, 0.7, 800),
    HistoricalEvent(2022, "Aviation recovery — pent-up demand returns stronger than ever.", 1.25, 1.3, 500),
    HistoricalEvent(2029, "Boom Overture enters service — supersonic returns!", 1.1, 1.0, 500),
    HistoricalEvent(2035, "Hydrogen-powered airliners certified — green era begins.", 1.15, 1.0, 700),
    HistoricalEvent(2050, "Suborbital point-to-point flights become commercially viable.", 1.3, 1.0, 700),
]


def _fade(peak: float, elapsed: float, days: float) -> float:
    """Full effect for the first half, then a straight line back to 1."""
    if elapsed < 0 or elapsed >= days:
        return 1.0
    hold = days * 0.5
    if elapsed <= hold:
        return peak
    return peak + (1.0 - peak) * (elapsed - hold) / (days - hold)


class Climate:
    """Demand and fuel conditions on one day, from the shocks in force.

    `shocks` is a list of plain dicts so that it saves straight to JSON:
    {'day', 'days', 'demand', 'fuel', 'region'}, plus 'own' for effects that only
    touch the player's airline; those hold steady and then simply end.
    """

    def __init__(self, shocks: List[Dict], game_day: float, year: float):
        self.world_demand = 1.0
        self.fuel = 1.0
        self.regions: Dict[str, float] = {}
        for s in shocks:
            elapsed = game_day - s['day']
            if s.get('own'):
                live = 0 <= elapsed < s['days']
                d, f = (s['demand'], s['fuel']) if live else (1.0, 1.0)
            else:
                d = _fade(s['demand'], elapsed, s['days'])
                f = _fade(s['fuel'], elapsed, s['days'])
            if s.get('region'):
                self.regions[s['region']] = self.regions.get(s['region'], 1.0) * d
            else:
                self.world_demand *= d
            self.fuel *= f
        # Carbon pricing slowly bites on fossil fuel from the 2020s.
        self.fuel *= _curve([(2024, 1.0), (2050, 1.7)], year)

    def demand(self, a: str, b: str) -> float:
        m = self.world_demand
        if self.regions:
            ra, rb = CITY_REGION[a], CITY_REGION[b]
            m *= self.regions.get(ra, 1.0)
            if rb != ra:
                m *= self.regions.get(rb, 1.0)
        return m


@lru_cache(maxsize=None)
def workhorse(year: int) -> Aircraft:
    """The ordinary mid-size airliner of a given year, used to size the rivals."""
    pool = [a for a in AIRCRAFT_DB
            if a.year <= year and a.category in ('pioneer', 'regional', 'narrow')
            and a.fuel_type in ('jet', 'avgas') and a.passengers > 1]
    if not pool:
        return get_aircraft('benoist')
    recent = [a for a in pool if a.year >= max(p.year for p in pool) - 12]
    recent.sort(key=lambda a: a.passengers)
    return recent[len(recent) // 2]
