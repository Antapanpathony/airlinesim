"""Milestones to chase and dilemmas that land on the chairman's desk."""
import re
from dataclasses import dataclass
from typing import Callable, List, Tuple

import economy
from data import CITY_REGION, get_aircraft


# ── Milestones ────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Milestone:
    id: str
    title: str
    hint: str
    reward: float                       # in units of "one ordinary aircraft of the day"
    progress: Callable                  # state -> (have, need)


def _regions(s):
    return {CITY_REGION[c] for r in s.routes if r.aircraft_ids for c in r.stops}


def _rank(s):
    return 1 + sum(1 for r in s.rivals if r.status == 'active' and r.weekly_pax > s.weekly_pax)


def _has_category(s, *cats):
    return int(any(get_aircraft(o.ac_id).category in cats and o.assigned_route for o in s.fleet))


MILESTONES: List[Milestone] = [
    Milestone('first_flight', 'Wheels up', 'Open a route and put an aircraft on it', 0.3,
              lambda s: (sum(1 for r in s.routes if r.aircraft_ids), 1)),
    Milestone('five_routes', 'A real network', 'Fly 5 routes at once', 0.6,
              lambda s: (sum(1 for r in s.routes if r.aircraft_ids), 5)),
    Milestone('fleet_10', 'Double digits', 'Own 10 aircraft', 0.8,
              lambda s: (len(s.fleet), 10)),
    Milestone('hub_8', 'Fortress hub', 'Fly 8 routes that touch your hub', 1.0,
              lambda s: (sum(1 for r in s.routes if r.aircraft_ids and s.hub_code in r.stops), 8)),
    Milestone('pax_1m', 'One in a million', 'Carry 1 million passengers', 1.5,
              lambda s: (s.total_pax, 1_000_000)),
    Milestone('jet', 'Jet set', 'Fly a jet', 1.0,
              lambda s: (int(any(get_aircraft(o.ac_id).fuel_type == 'jet' and o.assigned_route
                                 for o in s.fleet)), 1)),
    Milestone('regions_4', 'Four corners', 'Serve 4 world regions', 1.5,
              lambda s: (len(_regions(s)), 4)),
    Milestone('fleet_50', 'Heavy metal', 'Own 50 aircraft', 2.5,
              lambda s: (len(s.fleet), 50)),
    Milestone('top_3', 'On the podium', 'Reach the top 3 by weekly passengers', 2.0,
              lambda s: (int(_rank(s) <= 3 and s.weekly_pax > 0), 1)),
    Milestone('buyout', 'Hostile skies', 'Buy out a rival', 3.0,
              lambda s: (sum(1 for r in s.rivals if r.status == 'acquired'), 1)),
    Milestone('regions_7', 'Every horizon', 'Serve all 7 world regions', 4.0,
              lambda s: (len(_regions(s)), 7)),
    Milestone('number_1', 'Flag carrier', 'Become the biggest airline in the world', 5.0,
              lambda s: (int(_rank(s) == 1 and s.weekly_pax > 0), 1)),
    Milestone('supersonic', 'Faster than sound', 'Fly a supersonic aircraft', 3.0,
              lambda s: (_has_category(s, 'supersonic'), 1)),
    Milestone('billion', 'Three commas', 'Reach a net worth of $1 billion', 3.0,
              lambda s: (max(0, s.net_worth), 1_000_000_000)),
    Milestone('pax_100m', 'Moving nations', 'Carry 100 million passengers', 6.0,
              lambda s: (s.total_pax, 100_000_000)),
    Milestone('hundred_billion', 'Too big to land', 'Reach a net worth of $100 billion', 10.0,
              lambda s: (max(0, s.net_worth), 100_000_000_000)),
    Milestone('monopoly', 'Last airline standing', 'Buy or outlive every rival, with at least 3 gone', 20.0,
              lambda s: (0 if any(r.status == 'active' for r in s.rivals) else
                         sum(1 for r in s.rivals if r.status in ('acquired', 'bust')), 3)),
]


def reward_cash(m: Milestone, year: int) -> float:
    return round(m.reward * economy.workhorse(year).cost_m * 1e6, -2)


def outcome_text(choice: 'Choice', unit: float) -> str:
    """Spell the stakes out in dollars instead of aircraft."""
    return re.sub(r'(\d+(?:\.\d+)?) aircraft',
                  lambda m: f'${float(m.group(1)) * unit:,.0f}', choice.outcome)


def next_milestones(state, n: int = 3) -> List[Milestone]:
    return [m for m in MILESTONES if m.id not in state.milestones_done][:n]


# ── Dilemmas ──────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Choice:
    label: str
    outcome: str
    apply: Callable                     # (engine, unit) -> None; unit is one aircraft's price


@dataclass(frozen=True)
class Dilemma:
    id: str
    title: str
    text: str
    choices: Tuple[Choice, ...]
    when: Callable = lambda s: True


def _cash(mult):
    def f(e, unit):
        e.state.cash += mult * unit
    return f


def _rep(points):
    def f(e, unit):
        e.state.reputation = max(0.0, min(100.0, e.state.reputation + points))
    return f


def _shock(demand, days, fuel=1.0, region=''):
    def f(e, unit):
        e.state.shocks.append({'day': e.state.game_day, 'days': days, 'demand': demand,
                               'fuel': fuel, 'region': region, 'own': True})
    return f


def _costs(mult):
    def f(e, unit):
        e.state.cost_policy = max(0.80, min(1.30, e.state.cost_policy * mult))
    return f


def _all(*fs):
    def f(e, unit):
        for g in fs:
            g(e, unit)
    return f


def _wear(points):
    def f(e, unit):
        for o in e.state.fleet:
            o.condition = max(0.05, min(1.0, o.condition + points))
    return f


# Money is in units of one ordinary aircraft, scaled to the size of the airline by
# the engine, so that a choice still matters when the fleet is 200 strong.
DILEMMAS: List[Dilemma] = [
    Dilemma('pilots', 'Pilots want a raise',
            'The pilots\' union says your crews are the worst paid in the business. '
            'They will walk out on Friday unless you improve the contract.',
            (Choice('Pay them', 'Running costs up 3% for good, reputation +4.',
                    _all(_costs(1.03), _rep(4))),
             Choice('Call their bluff', 'A 25-day strike halves your bookings, reputation -5.',
                    _all(_shock(0.5, 25), _rep(-5)))),
            lambda s: len(s.fleet) >= 5 and s.year >= 1935),
    Dilemma('film', 'Lights, camera, turbulence',
            'A film studio wants to borrow an aircraft for a disaster movie. In it, '
            'your airline crashes. Twice.',
            (Choice('Take the money', 'A fee worth 0.3 aircraft, reputation -4.',
                    _all(_cash(0.3), _rep(-4))),
             Choice('Demand a happy ending', 'No fee, but the heroic captain is yours: reputation +5.',
                    _rep(5))),
            lambda s: s.year >= 1930),
    Dilemma('inspection', 'A hairline crack',
            'An engineer has found a crack in a wing spar. It may be nothing. '
            'It may be on every aircraft you own.',
            (Choice('Ground and inspect', 'Costs 0.4 aircraft, and the whole fleet comes back 15% fresher.',
                    _all(_cash(-0.4), _wear(0.15))),
             Choice('Schedule it for later', 'Free today. The fleet wears 12% and reputation drops 3.',
                    _all(_wear(-0.12), _rep(-3)))),
            lambda s: len(s.fleet) >= 4),
    Dilemma('fuel_deal', 'A man with a tanker',
            'A trader offers to lock in cheap fuel for a year, cash up front.',
            (Choice('Sign the contract', 'Costs 0.35 aircraft. Fuel is 35% cheaper for a year.',
                    _all(_cash(-0.35), _shock(1.0, 365, fuel=0.65))),
             Choice('Buy at the pump', 'Nothing changes.', _cash(0))),
            lambda s: len(s.fleet) >= 5 and s.year >= 1925),
    Dilemma('games', 'The games are coming',
            'A host city wants an official airline for the summer games. '
            'The logo is hideous. The exposure is enormous.',
            (Choice('Sponsor the games', 'Costs 0.5 aircraft. Your demand is up 25% for a year.',
                    _all(_cash(-0.5), _shock(1.25, 365))),
             Choice('Watch from the sofa', 'Nothing changes.', _cash(0))),
            lambda s: s.year >= 1948 and len(s.routes) >= 4),
    Dilemma('celebrity', 'Do you know who I am?',
            'A famous passenger was removed from one of your flights for insisting '
            'their peacock had a boarding pass. The press is outside.',
            (Choice('Apologise in public', 'Costs 0.1 aircraft in free flights, reputation +2.',
                    _all(_cash(-0.1), _rep(2))),
             Choice('Back the crew', 'Three weeks of bad headlines, but costs fall 1% as staff stay.',
                    _all(_rep(-4), _costs(0.99)))),
            lambda s: s.year >= 1950),
    Dilemma('charter', 'Quiet cargo',
            'A government you have never heard of needs aircraft for a month, '
            'no questions asked. They pay in advance.',
            (Choice('Ask no questions', 'A fee worth 0.8 aircraft, reputation -8.',
                    _all(_cash(0.8), _rep(-8))),
             Choice('Ask questions', 'They hang up. Reputation +3 when the story breaks.', _rep(3))),
            lambda s: len(s.fleet) >= 6),
    Dilemma('meals', 'The olive memo',
            'Catering can save a fortune by removing one olive from every salad. '
            'Then the salad. Then the tray.',
            (Choice('Cut the olives', 'Running costs down 3% for good, reputation -5.',
                    _all(_costs(0.97), _rep(-5))),
             Choice('Double the olives', 'Running costs up 1% for good, reputation +6.',
                    _all(_costs(1.01), _rep(6)))),
            lambda s: s.year >= 1950 and len(s.fleet) >= 4),
    Dilemma('computer', 'The reservation machine',
            'The new booking computer fills a whole floor and hums ominously. '
            'Your staff prefer index cards.',
            (Choice('Switch it on', 'Costs 0.5 aircraft, running costs down 4% for good.',
                    _all(_cash(-0.5), _costs(0.96))),
             Choice('Keep the cards', 'Nothing changes. The cards are very pretty.', _cash(0))),
            lambda s: 1960 <= s.year <= 1995 and len(s.fleet) >= 5),
    Dilemma('livery', 'A fresh coat of paint',
            'A design agency has a bold new look for the fleet. It is, they explain, '
            '"beige, but brave".',
            (Choice('Repaint everything', 'Costs 0.3 aircraft, reputation +8.',
                    _all(_cash(-0.3), _rep(8))),
             Choice('Keep the old livery', 'Nothing changes.', _cash(0))),
            lambda s: len(s.fleet) >= 6),
]
DILEMMA_BY_ID = {d.id: d for d in DILEMMAS}
