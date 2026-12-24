"""Computer-run airlines that compete for the same passengers.

A rival is deliberately abstract: a number of aircraft spread over city pairs, a
price level and a bank balance. Once a month it earns or loses money from the same
demand, fuel and price curves the player lives with, then buys, expands, picks a
fight or goes under. Fares and capacity on a shared city pair feed straight into
the player's market share (see `pressure`).
"""
import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import economy
from data import CITIES, CITY_DICT, city_distance, in_range


def pair_key(a: str, b: str) -> str:
    return f'{a}-{b}' if a < b else f'{b}-{a}'


@dataclass
class Rival:
    id: str
    name: str
    hub: str
    color: str
    price_level: float            # its everyday fares, relative to the going rate
    quality: float                # 0-1, what passengers think of it
    founded: int
    cash: float = 0.0
    planes: int = 0
    pairs: Dict[str, int] = field(default_factory=dict)       # pair -> aircraft on it
    war_until: Dict[str, float] = field(default_factory=dict)  # pair -> game day a fare war ends
    last_profit: float = 0.0
    weekly_pax: int = 0
    status: str = 'waiting'       # waiting / active / bust / acquired


# name, hub, colour, everyday fares, quality, founding year
_ROSTER = [
    ('liberty',   'Liberty Airways',     'ORD', '#e07a5f', 1.00, 0.55, 1914),
    ('albion',    'Albion Skyways',      'LHR', '#c77dff', 1.10, 0.65, 1919),
    ('rhein',     'Rheinflug',           'FRA', '#f2cc8f', 1.05, 0.65, 1926),
    ('estrela',   'Estrela do Sul',      'GRU', '#90be6d', 0.95, 0.45, 1930),
    ('cygnet',    'Black Swan Airlines', 'SYD', '#ff8fab', 1.00, 0.60, 1934),
    ('sakura',    'Hayabusa Air Lines',  'NRT', '#ff5d73', 1.08, 0.70, 1951),
    ('straits',   'Merlion Pacific',     'SIN', '#ffd166', 1.12, 0.80, 1966),
    ('zip',       'ZipJet',              'DFW', '#ff9f1c', 0.72, 0.35, 1978),
    ('dhow',      'Golden Dhow',         'DXB', '#d4a373', 1.02, 0.80, 1986),
    ('bolt',      'Bolt Budget Air',     'AMS', '#4cc9f0', 0.68, 0.30, 1996),
]
_SPARE_HUBS = {'ORD': 'ATL', 'LHR': 'MAD', 'FRA': 'MUC', 'GRU': 'EZE', 'SYD': 'MEL',
               'NRT': 'ICN', 'SIN': 'KUL', 'DFW': 'SEA', 'DXB': 'DOH', 'AMS': 'CPH'}

# Newcomers who turn up when the field thins out.
_CHALLENGERS = [
    ('Phoenix International', '#e76f51', 0.98, 0.55), ('Corsair Lines', '#a8dadc', 0.90, 0.50),
    ('Aurora Air', '#80ed99', 1.05, 0.70), ('Paper Plane', '#f8f9fa', 0.75, 0.40),
    ('Condor & Sons', '#bc6c25', 1.00, 0.50), ('Stratoline', '#9d4edd', 1.15, 0.75),
    ('Penny Wings', '#ffca3a', 0.70, 0.30), ('Northern Star', '#8ecae6', 1.02, 0.60),
]

_AGGRESSION = {'relaxed': 0.4, 'easy': 0.65, 'normal': 1.0, 'hard': 1.25, 'tycoon': 1.5}


def make_roster(player_hub: str, start_year: int, difficulty: str) -> List[Rival]:
    out = []
    for rid, name, hub, color, price, quality, founded in _ROSTER:
        if hub == player_hub:
            hub = _SPARE_HUBS[hub]
        r = Rival(rid, name, hub, color, price, quality, founded)
        if founded <= start_year:
            _found(r, start_year, difficulty, head_start=min(12, start_year - founded))
        out.append(r)
    return out


def _maybe_challenger(rivals: List[Rival], year: int, difficulty: str,
                      player_hub: str) -> Optional[Rival]:
    """Empty skies attract new money: about one start-up every five years."""
    if (sum(r.status == 'active' for r in rivals) >= 4
            or not any(r.status in ('bust', 'acquired') for r in rivals)
            or random.random() > 0.016):
        return None
    used = {r.name for r in rivals}
    spare = [c for c in _CHALLENGERS if c[0] not in used]
    if not spare:
        return None
    name, color, price, quality = random.choice(spare)
    taken = {r.hub for r in rivals if r.status == 'active'} | {player_hub}
    hub = random.choice([c.code for c in CITIES if c.hub_tier <= 2 and c.code not in taken])
    r = Rival(f'new{len(rivals)}', name, hub, color, price, quality, year)
    _found(r, year, difficulty, head_start=4)
    rivals.append(r)
    return r


def fleet_cap(year: int, difficulty: str) -> int:
    """No rival grows past this, so the skies stay winnable."""
    base = economy._curve([(1914, 4), (1930, 14), (1950, 35), (1970, 80),
                           (1990, 120), (2010, 160), (2050, 200)], year)
    return max(2, int(base * _AGGRESSION.get(difficulty, 1.0)))


def _found(r: Rival, year: int, difficulty: str, head_start: int):
    r.status = 'active'
    size = max(2, int(fleet_cap(year, difficulty) * (0.15 + 0.03 * head_start)
                      * random.uniform(0.7, 1.25)))
    r.cash = economy.workhorse(year).cost_m * 1e6 * 2
    for _ in range(size):
        r.planes += 1
        _place(r, year, player_pairs={})


def _seats_per_day(year: int, dist: float) -> float:
    ac = economy.workhorse(year)
    # Rivals put bigger aircraft on long routes than the workhorse of the day.
    seats = ac.passengers * (1.8 if dist > 4000 and year >= 1970 else 1.0)
    return seats * economy.legs_per_day(ac, dist)


def _reach_km(year: int) -> float:
    return economy._curve([(1914, 1500), (1930, 2200), (1945, 5500), (1960, 9000),
                           (1975, 13000), (2000, 16000)], year)


def _place(r: Rival, year: int, player_pairs: Dict[str, float]):
    """Put one more aircraft where it will do the most good."""
    best, best_score = None, 0.0
    reach = _reach_km(year)
    era = economy.era_demand(year)
    spokes = [r.hub]
    if len(r.pairs) >= 6:                       # mature carriers open a second base
        second = max(r.pairs, key=r.pairs.get).replace(r.hub, '').strip('-')[:3]
        if second != r.hub:
            spokes.append(second)
    for base in spokes:
        for c in CITIES:
            if c.code == base:
                continue
            dist = city_distance(base, c.code)
            if dist > reach or dist < 250:
                continue
            key = pair_key(base, c.code)
            demand = economy.pair_base_demand(base, c.code) * era
            served = r.pairs.get(key, 0) * _seats_per_day(year, dist)
            unmet = demand * 0.6 - served
            if unmet <= 0:
                continue
            score = math.sqrt(unmet) * economy.base_fare(dist) ** 0.5
            if key in player_pairs:
                score *= 1.35                   # a proven market draws company
            score *= random.uniform(0.75, 1.25)
            if score > best_score:
                best, best_score = key, score
    if best is None:
        best = max(r.pairs, key=r.pairs.get) if r.pairs else None
        if best is None:                        # nowhere in range: hop to the nearest city
            near = min((c for c in CITIES if c.code != r.hub),
                       key=lambda c: city_distance(r.hub, c.code))
            best = pair_key(r.hub, near.code)
    r.pairs[best] = r.pairs.get(best, 0) + 1


def price_on(r: Rival, key: str, game_day: float) -> float:
    level = r.price_level
    if r.war_until.get(key, -1.0) > game_day:
        level *= 0.72
    return level


def _capacity_ratio(r: Rival, key: str, year: int) -> float:
    a, b = key.split('-')
    demand = max(1.0, economy.pair_base_demand(a, b) * economy.era_demand(year))
    supply = r.pairs.get(key, 0) * _seats_per_day(year, city_distance(a, b))
    return min(1.3, supply / demand)


def pressure(rivals: List[Rival], key: str, year: int, game_day: float) -> float:
    """Combined pull of the rivals on a city pair; the player's own is about 1."""
    total = 0.0
    for r in rivals:
        if r.status == 'active' and key in r.pairs:
            total += (_capacity_ratio(r, key, year) * (0.5 + r.quality)
                      * economy.price_response(price_on(r, key, game_day)))
    return total


def on_pair(rivals: List[Rival], key: str) -> List[Rival]:
    return [r for r in rivals if r.status == 'active' and key in r.pairs]


def buyout_price(r: Rival, year: int) -> float:
    plane = economy.workhorse(year).cost_m * 1e6
    assets = r.planes * plane * 0.8
    goodwill = max(assets * 0.25, r.last_profit * 18)
    return max(plane, assets + goodwill + max(0.0, r.cash))


def valuation(r: Rival, year: int) -> float:
    return r.planes * economy.workhorse(year).cost_m * 1e6 * 0.8 + r.cash


def operate(r: Rival, year: int, game_day: float, climate: 'economy.Climate',
            player_share: Dict[str, float]):
    """Work out a month's passengers and profit from the shared economy."""
    profit = pax = 0.0
    for key, n in r.pairs.items():
        a, b = key.split('-')
        dist = city_distance(a, b)
        seats = n * _seats_per_day(year, dist)
        demand = economy.pair_base_demand(a, b) * economy.era_demand(year) * climate.demand(a, b)
        demand *= 1.0 - player_share.get(key, 0.0) * 0.8
        level = price_on(r, key, game_day)
        carried = min(seats * 0.88, demand * (0.5 + r.quality) * economy.price_response(level))
        fare = economy.market_fare(dist, year)
        running = (seats * fare * (0.40 + 0.11 * climate.fuel)
                   * (0.80 if r.price_level < 0.8 else 1.0))
        profit += (carried * fare * level - running) * 30.0
        pax += carried
    r.last_profit = profit
    r.weekly_pax = int(pax * 7)


def monthly_turn(rivals: List[Rival], *, year: int, game_day: float, difficulty: str,
                 climate: 'economy.Climate', player_share: Dict[str, float],
                 player_strength: float, player_hub: str = '') -> List[Tuple[str, str]]:
    """Advance every rival by one month.

    player_share maps each pair the player flies to the player's share of it.
    Returns (kind, text) news items; kind is 'rival' or 'war'.
    """
    news: List[Tuple[str, str]] = []
    plane_cost = economy.workhorse(year).cost_m * 1e6
    aggression = _AGGRESSION.get(difficulty, 1.0)
    cap = fleet_cap(year, difficulty)

    for r in rivals:
        if r.status == 'waiting':
            if year >= r.founded:
                _found(r, year, difficulty, head_start=2)
                news.append(('rival', f'{r.name} takes to the skies from {CITY_DICT[r.hub].name}.'))
            continue
        if r.status != 'active':
            continue

        operate(r, year, game_day, climate, player_share)
        r.cash += r.last_profit

        # In trouble: shed aircraft, and fold if there is nothing left to shed.
        if r.cash < 0 and r.planes > 1:
            worst = min(r.pairs, key=lambda k: economy.pair_base_demand(*k.split('-')) / r.pairs[k])
            r.pairs[worst] -= 1
            r.planes -= 1
            r.cash += plane_cost * 0.5
            if r.pairs[worst] <= 0:
                del r.pairs[worst]
                r.war_until.pop(worst, None)
        elif r.cash < -plane_cost * 2:
            r.status = 'bust'
            r.pairs.clear()
            r.planes = 0
            news.append(('rival', f'{r.name} has collapsed. Its routes are up for grabs.'))
            continue

        # Growing: spend spare cash on aircraft.
        bought = 0
        while (r.cash > plane_cost * 2.5 and r.planes < cap
               and bought < max(1, r.planes // 15)):
            r.cash -= plane_cost
            r.planes += 1
            bought += 1
            before = set(r.pairs)
            _place(r, year, player_share)
            for key in sorted(set(r.pairs) - before):
                if key in player_share:
                    news.append(('rival', f'{r.name} starts flying {key}, one of your routes.'))
        r.cash = min(r.cash, plane_cost * 40)

        # Picking a fight: cut fares where the player is dominant.
        r.war_until = {k: d for k, d in r.war_until.items() if d > game_day}
        if not r.war_until and r.cash > plane_cost and player_strength > 0.3:
            targets = [k for k in r.pairs if player_share.get(k, 0.0) > 0.55]
            if targets and random.random() < 0.035 * aggression:
                key = random.choice(targets)
                r.war_until[key] = game_day + random.randint(150, 330)
                news.append(('war', f'Fare war! {r.name} slashes prices on {key}.'))
    new = _maybe_challenger(rivals, year, difficulty, player_hub)
    if new:
        news.append(('rival', f'A new airline: {new.name} sets up in {CITY_DICT[new.hub].name}.'))
    return news


def pick_acquired_type(year: int, dist: float) -> Optional[str]:
    """Which aircraft a taken-over rival was flying on a route of this length."""
    from data import AIRCRAFT_DB
    ok = [a for a in AIRCRAFT_DB
          if a.year <= year - 2 and a.passengers > 1 and in_range(a, dist)
          and a.category not in ('supersonic', 'future')]
    if not ok:
        return None
    work = economy.workhorse(year)
    return min(ok, key=lambda a: (year - a.year) * 0.05 + abs(math.log(a.cost_m / work.cost_m))).id
