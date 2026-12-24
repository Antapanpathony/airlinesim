"""The guide: looks at the airline and suggests the one move that helps most now.

It reads the live game rather than following a script, so it copes with whatever
the player has done so far, and it can be switched on in any year. Each step
carries an `act` that performs the move with the same engine calls the panels use.
"""
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

from data import AIRCRAFT_DB, CITY_DICT, Aircraft, get_aircraft, in_range
from engine import RESEARCH_PROJECTS, GameEngine, list_price, on_sale
from ui_theme import short_money

FIRST_YEAR_DAYS = 365
SPEND_SHARE = 0.6           # most of the cash in hand to spend in one go
BATCH = 5                   # most aircraft suggested in one go


@dataclass
class Step:
    id: str
    title: str
    text: str
    button: str = ''
    act: Optional[Callable[[], Tuple[bool, str]]] = None
    speed: int = 0          # for the screen: game speed to switch to when pressed


def _city(code: str) -> str:
    return CITY_DICT[code].name


def _far_end(stops: List[str], hub: str) -> str:
    return _city(stops[0] if stops[-1] == hub else stops[-1])


def homes(e: GameEngine, ac: Aircraft, cabin=None, budget=False) -> List[Tuple[float, List[str]]]:
    """(extra monthly profit, stops) for one more `ac`, best first.

    Covers new routes from the hub and one more aircraft on each route already
    open. A route already flown has to be clearly better to beat a new one.
    """
    s = e.state
    plane = (ac, cabin or {}, budget)
    found = [(d['profit'], d['profit'], [s.hub_code, d['dest']])
             for d in e.airport_demand_info(s.hub_code, ac)
             if d['profit'] is not None and not d['has_route']]
    for r in s.routes:
        if in_range(ac, max(r.leg_distances)):
            now = e.route_planes(r)
            before = e.forecast(r.stops, now, r.price_level)['profit'] if now else 0.0
            gain = e.forecast(r.stops, now + [plane], r.price_level)['profit'] - before
            found.append((gain * (0.85 if now else 1.0), gain, r.stops))
    found.sort(key=lambda x: -x[0])
    return [(gain, stops) for _, gain, stops in found if gain > 0]


def _send(e: GameEngine, serial: int, stops: List[str]) -> Tuple[bool, str]:
    rid = '-'.join(stops)
    if not e.state.get_route(rid):
        ok, msg = e.open_route(stops)
        if not ok:
            return ok, msg
    return e.assign_aircraft(serial, rid)


def spare_cash(e: GameEngine) -> float:
    """What can be spent while keeping a month's bills back for a rainy day."""
    s = e.state
    bills = sum(e.monthly_cost(get_aircraft(o.ac_id)) for o in s.fleet if o.assigned_route)
    return max(0.0, min(s.cash * SPEND_SHARE, s.cash - bills))


def _best_buy(e: GameEngine, budget: float):
    """(aircraft, its homes) with the quickest payback within `budget`."""
    year = e.state.year
    types = [a for a in AIRCRAFT_DB
             if on_sale(a, year) and a.passengers > 1 and a.category != 'supersonic'
             and list_price(a, year) <= budget]
    # Forecasts are slow, so only look closely at the likeliest few.
    types.sort(key=lambda a: -a.passengers * a.speed_kmh / list_price(a, year))
    best = None
    for ac in types[:6]:
        options = homes(e, ac)
        if options:
            months = list_price(ac, year) / options[0][0]
            if best is None or months < best[0]:
                best = (months, ac, options)
    return best


def next_step(e: GameEngine, speed: int = 0) -> Step:
    """The most useful thing to do now. `speed` is the current game speed, 0 = paused."""
    s = e.state
    if s.guide == 'year' and s.game_day >= FIRST_YEAR_DAYS:
        flown = sum(1 for r in s.routes if r.aircraft_ids)
        return Step('graduate', 'That was your first year',
                    f'You fly {len(s.fleet)} aircraft on {flown} routes and are worth '
                    f'{short_money(s.net_worth)}. Spread out, keep cash in hand, and you will be fine.',
                    'Keep Guiding Me', lambda: _keep(e))
    for look in (_first_flight, _in_the_red, _parked, _start_clock, _losing, _crisis, _buy,
                 _fares, _research):
        step = look(e, speed)
        if step:
            return step
    return _wait(e, speed)


def _keep(e: GameEngine) -> Tuple[bool, str]:
    e.state.guide = 'always'
    return True, 'The guide stays. Turn it off whenever you like.'


def _first_flight(e, speed):
    s = e.state
    if any(r.aircraft_ids for r in s.routes) or not s.fleet or s.game_day > FIRST_YEAR_DAYS:
        return None
    o = s.fleet[0]
    options = homes(e, get_aircraft(o.ac_id), o.cabin_config, o.is_budget)
    if not options:
        return None
    gain, stops = options[0]
    where = _far_end(stops, s.hub_code)
    return Step('first_flight', 'Send your first aircraft',
                f'Your {o.name} earns nothing on the ground. {where} is its best route from '
                f'{_city(s.hub_code)}: about {short_money(gain)} profit a month.',
                f'Fly to {where}', lambda: _send(e, o.serial, stops))


def _start_clock(e, speed):
    if speed == 0:
        return Step('start_clock', 'Let time run',
                    'The clock is paused. Money comes in as your aircraft land. '
                    'Space pauses again at any moment.', 'Start the Clock', speed=3)
    return None


def _in_the_red(e, speed):
    s = e.state
    if s.cash >= 0:
        return None
    room = e.credit_limit() - s.loan
    need = -s.cash + max(0.0, -_monthly_profit(s)) * 3 + e.credit_limit() * 0.1
    if room > 0:
        amount = min(room, need)
        return Step('borrow', 'You are out of cash',
                    f'A loan of {short_money(amount)} buys time while the next steps cut your losses. '
                    f'It costs {e.loan_rate()*100:.0f}% a year.',
                    f'Borrow {short_money(amount)}', lambda: e.borrow(amount))
    if s.fleet:
        o = min(s.fleet, key=lambda x: (x.assigned_route is not None, x.condition))
        return Step('sell', 'You are out of cash and credit',
                    f'Selling an aircraft is the quickest way back. Your oldest {o.name} is the one to lose.',
                    f'Sell One {o.name}', lambda: e.sell_aircraft(o.serial))
    return None


def _monthly_profit(s) -> float:
    return s.finance_history[-1].profit if s.finance_history else 0.0


def _parked(e, speed):
    s = e.state
    for ac_id in {o.ac_id: None for o in s.fleet if not o.assigned_route}:
        waiting = [o for o in s.fleet if o.ac_id == ac_id and not o.assigned_route]
        o = waiting[0]
        options = homes(e, get_aircraft(ac_id), o.cabin_config, o.is_budget)
        # Flying has to beat the bill for leaving it parked by a fair margin.
        if options and options[0][0] > e.monthly_cost(get_aircraft(ac_id)) * 0.05:
            gain, stops = options[0]
            where = _far_end(stops, s.hub_code)
            more = f' {len(waiting) - 1} more will still be waiting.' if len(waiting) > 1 else ''
            return Step('parked', 'You have an aircraft standing idle',
                        f'{where} would earn this {o.name} about {short_money(gain)} a month.{more}',
                        f'Fly to {where}', lambda: _send(e, o.serial, stops))
    return None


def _losing(e, speed):
    """An aircraft that costs its route more than it brings in."""
    s = e.state
    for r in sorted(s.routes, key=lambda r: (r.stats() or {'profit': 0})['profit']):
        stats = r.stats()
        if not r.aircraft_ids or not stats or stats['profit'] >= 0:
            continue
        planes = e.route_planes(r)
        now = e.forecast(r.stops, planes, r.price_level)['profit']
        level = e.best_price_level(r.stops, planes)
        fixed = e.forecast(r.stops, planes, level)['profit']
        if fixed > 0 and fixed > now and abs(level - r.price_level) >= 0.05:
            return _fare_step(e, r, level, fixed - now, f'{r.id} is losing money')
        less = e.forecast(r.stops, planes[:-1], r.price_level)['profit'] if len(planes) > 1 else 0.0
        if less - now > 0.05 * e.monthly_cost(planes[-1][0]):
            many = len(planes) > 1
            why = (f'{len(planes)} aircraft are sharing too few passengers.' if many
                   else 'It cannot fill even one aircraft right now.')
            return Step('losing', f'{r.id} is losing money',
                        f'{why} Taking one off saves about {short_money(less - now)} a month.',
                        'Take One Off', lambda: e.unassign_aircraft(r.aircraft_ids[-1]))
    return None


def _crisis(e, speed):
    if e.climate.world_demand >= 0.75:
        return None
    best = _best_buy(e, spare_cash(e))
    if best and best[0] <= 12:              # small early airlines can grow through a war
        return None
    return Step('crisis', 'Sit tight: people have stopped flying',
                f'World demand is at {e.climate.world_demand*100:.0f}%. This passes. Keep your cash, buy '
                'nothing, and let the guide park what loses money.', *_faster(speed))


def _buy(e, speed):
    s = e.state
    spare = spare_cash(e)
    best = _best_buy(e, spare)
    if not best:
        return None
    months, ac, options = best
    if months > 36:
        return None
    price = list_price(ac, s.year)
    # Each aircraft in the batch gets a route of its own.
    good = [stops for gain, stops in options if price / gain <= months * 1.6]
    n = max(1, min(BATCH, int(spare // price), len(good)))
    places = good[:n]

    def act():
        ok, msg = e.buy_aircraft(ac, n)
        if not ok:
            return ok, msg
        for o, stops in zip(s.fleet[-n:], places):
            ok, msg = _send(e, o.serial, stops)
            if not ok:
                return ok, msg
        return True, f'{n} × {ac.name} on the way'

    names = [_far_end(p, s.hub_code) for p in places]
    where = names[0] if n == 1 else f'{", ".join(names[:-1])} and {names[-1]}'
    if len(s.fleet) < 4:
        why = 'Give each aircraft its own route: two on one route share the same passengers.'
    else:
        why = f'You keep {short_money(s.cash - price * n)} for a rainy day.'
    return Step('buy', 'Grow the fleet' if n == 1 else f'Grow the fleet by {n}',
                f'A {ac.name} costs {short_money(price)} and pays for itself in about '
                f'{max(1, round(months))} month{"s" if round(months) > 1 else ""}. '
                f'Next stop: {where}. {why}',
                'Buy It and Send It' if n == 1 else f'Buy {n} and Send Them', act)


def _fare_step(e, r, level, gain, title):
    way = 'Raise' if level > r.price_level else 'Cut'
    ticket = r.ticket_price * level / r.price_level

    def act():
        e.set_price(r.id, ticket)
        return True, f'{r.id} now costs ${ticket:,.0f}'
    return Step('fare', title,
                f'{"Its aircraft are full, so passengers will pay more" if way == "Raise" else "Cheaper tickets will fill more seats"}. '
                f'A ${ticket:,.0f} ticket should earn about {short_money(gain)} more a month.',
                f'{way} the Fare', act)


def _fares(e, speed):
    s = e.state
    best = None
    for r in s.routes:
        stats = r.stats()
        # Only the clear cases: full aircraft, or half-empty ones.
        if not r.aircraft_ids or r.auto_price or not stats or 0.6 < stats['load'] < 0.96:
            continue
        planes = e.route_planes(r)
        now = e.forecast(r.stops, planes, r.price_level)['profit']
        level = e.best_price_level(r.stops, planes)
        gain = e.forecast(r.stops, planes, level)['profit'] - now
        if abs(level - r.price_level) >= 0.1 and gain > 0.08 * abs(now) and (not best or gain > best[2]):
            best = (r, level, gain)
    if best:
        r, level, gain = best
        return _fare_step(e, r, level, gain, f'{r.id} is priced wrong')
    return None


def _research(e, speed):
    s = e.state
    if s.active_research:
        return None
    for p in RESEARCH_PROJECTS:
        if (p.id in s.completed_research or p.era_min > s.year
                or (p.prerequisite and p.prerequisite not in s.completed_research)
                or p.cost_m * 1e6 > s.cash * 0.15):
            continue
        return Step('research', 'You can afford some research',
                    f'{p.name}: {p.effect_desc}. Costs {short_money(p.cost_m * 1e6)}.',
                    'Start Research', lambda p=p: e.start_research(p.id))
    return None


def _faster(speed) -> Tuple[str, None, int]:
    return ('Speed Up', None, 4) if speed < 4 else ('', None, 0)


def _wait(e, speed):
    s = e.state
    types = [a for a in AIRCRAFT_DB if on_sale(a, s.year) and a.passengers > 1
             and a.category != 'supersonic' and list_price(a, s.year) > s.cash * SPEND_SHARE]
    if types and len(s.fleet) < 6:
        goal = min(list_price(a, s.year) for a in types) / SPEND_SHARE
        text = (f'Nothing needs you. With about {short_money(goal)} in hand there is another aircraft '
                'worth a look.')
    else:
        text = 'Nothing needs you. Your aircraft are busy and the money is coming in.'
    return Step('wait', 'All is well', text, *_faster(speed))
