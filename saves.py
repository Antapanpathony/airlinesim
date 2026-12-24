"""Saving and loading, with upgrades for files written by older versions."""
import dataclasses
import json
import os
from typing import List, Optional

import economy
import rivals as rv
from data import get_aircraft
from engine import (HISTORICAL_EVENTS, SAVE_VERSION, ActiveFlight, FinancialRecord, GameState,
                    OwnedAircraft, Route, event_shock)

HERE = os.path.dirname(os.path.abspath(__file__))
SAVE_FILE = os.path.join(HERE, 'save.json')
AUTOSAVE_FILE = os.path.join(HERE, 'autosave.json')


def save(state: GameState, path: Optional[str] = None):
    """Write to a temporary file first, so a crash cannot eat the old save."""
    path = path or SAVE_FILE
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(dataclasses.asdict(state), f)
    os.replace(tmp, path)


def load(path: str) -> GameState:
    with open(path, encoding='utf-8') as f:
        return from_dict(json.load(f))


def summary(path: str) -> Optional[dict]:
    """Airline, year and cash for the load screen; None if there is no usable save."""
    try:
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
        return {'path': path, 'name': d['airline_name'], 'year': d['year'],
                'cash': d['cash'] * (1_000_000 if _in_millions(d) else 1),
                'fleet': len(d.get('fleet', [])), 'when': os.path.getmtime(path)}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def available() -> List[dict]:
    found = [summary(p) for p in (SAVE_FILE, AUTOSAVE_FILE)]
    return sorted((s for s in found if s), key=lambda s: -s['when'])


def _known(cls, raw: dict) -> dict:
    """Drop keys this version does not know, so a stray field cannot block a load."""
    names = {f.name for f in dataclasses.fields(cls)}
    return {k: v for k, v in raw.items() if k in names}


def _in_millions(d: dict) -> bool:
    """The very first saves counted cash in millions; every later one is in dollars.

    A small balance alone proves nothing: a 1914 airline can honestly be down to
    its last $9,000, and any airline can be overdrawn.
    """
    if d.get('save_version'):
        return False
    if any('revenue_m' in f for f in d.get('active_flights', [])):
        return True
    return 'difficulty' not in d and 0 <= d.get('cash', 0) < 10_000


def from_dict(d: dict) -> GameState:
    d = json.loads(json.dumps(d))           # work on a copy
    version = d.get('save_version', 1)

    if _in_millions(d):
        for key in ('cash', 'total_revenue', 'total_costs', '_period_revenue', '_period_costs'):
            d[key] = d.get(key, 0) * 1_000_000
        for h in d.get('finance_history', []):
            for key in ('revenue', 'costs', 'profit', 'cash_end'):
                h[key] = h.get(key, 0) * 1_000_000
    for h in d.get('finance_history', []):
        if 'quarter' in h:
            h['month'] = h.pop('quarter')

    for r in d.get('routes', []):
        if 'stops' not in r:
            r['stops'] = [r.pop('origin'), r.pop('dest')]
            r['leg_distances'] = [r.pop('distance_km', 0.0)]
        for pool in ('demand_pool', 'demand_pool_budget'):
            if isinstance(r.get(pool), (int, float)):
                r[pool] = [float(r[pool])]
    for o in d.get('fleet', []):
        if not o.get('cabin_config'):
            ac = get_aircraft(o.get('ac_id', ''))
            o['cabin_config'] = {'economy': ac.passengers if ac else 100}

    d['fleet'] = [OwnedAircraft(**_known(OwnedAircraft, o)) for o in d.get('fleet', [])]
    d['routes'] = [Route(**_known(Route, r)) for r in d.get('routes', [])]
    d['active_flights'] = [] if version < 2 else [
        ActiveFlight(**_known(ActiveFlight, f)) for f in d.get('active_flights', [])]
    d['finance_history'] = [FinancialRecord(**_known(FinancialRecord, h))
                            for h in d.get('finance_history', [])]
    d['rivals'] = [rv.Rival(**_known(rv.Rival, r)) for r in d.get('rivals', [])]
    state = GameState(**_known(GameState, d))
    if version < 2:
        _upgrade_from_v1(state)
    state.save_version = SAVE_VERSION
    return state


def _upgrade_from_v1(s: GameState):
    """Drop a version 1 airline into a world with period fares, rivals and events."""
    for r in s.routes:
        # Old fares ignored inflation and never affected demand. Keep the player's
        # intent (cheap or dear), within what passengers will now put up with.
        level = r.ticket_price / economy.base_fare(max(1.0, r.distance_km))
        r.price_level = max(0.6, min(1.5, level))
        r.ticket_price = economy.market_fare(r.distance_km, s.year) * r.price_level
        r.demand_pool, r.demand_pool_budget = [], []
    for o in s.fleet:
        o.last_going = None
    s.rivals = rv.make_roster(s.hub_code, s.year, s.difficulty)
    for ev in HISTORICAL_EVENTS:
        started = (ev.year - s.start_year) * 365.25
        if ev.year <= s.year and started + ev.days > s.game_day:
            s.shocks.append(event_shock(ev, started))
    s.next_dilemma_day = s.game_day + 300
