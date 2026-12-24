"""Game engine / state for Airline Empire"""
import math
import random
from dataclasses import dataclass, field, replace
from typing import List, Dict, Optional, Tuple

import economy
import rivals as rv
import story
from data import (Aircraft, CITIES, CITY_DICT, AIRCRAFT_DB,
                  city_distance, get_aircraft, in_range)
from economy import HISTORICAL_EVENTS

# ── Cabin class constants ──────────────────────────────────────────────────────
CABIN_MULTIPLIERS = {
    'economy':          1.0,
    'premium_economy':  1.6,
    'business':         3.5,
    'first':            7.0,
    'supersonic_first': 15.0,
}
# Fraction of total route demand that each class draws
CABIN_DEMAND_FRACTIONS = {
    'economy':          1.00,
    'premium_economy':  0.30,
    'business':         0.15,
    'first':            0.05,
    'supersonic_first': 0.02,
}
CABIN_DISPLAY_NAMES = {
    'economy':          'Economy',
    'premium_economy':  'Premium Economy',
    'business':         'Business Class',
    'first':            'First Class',
    'supersonic_first': 'Supersonic First',
}
# Physical space each seat class occupies relative to one economy seat.
# Upgrading to premium/business/first reduces total seat count.
CABIN_SEAT_SIZES = {
    'economy':          1.0,
    'premium_economy':  1.5,   # 100 eco → max 66 PE
    'business':         2.5,   # 100 eco → max 40 business
    'first':            4.0,   # 100 eco → max 25 first
    'supersonic_first': 5.0,
}

# ── Research projects ──────────────────────────────────────────────────────────
@dataclass
class ResearchProject:
    id: str
    name: str
    description: str
    cost_m: float        # cost in millions USD
    duration_days: int   # game days to complete
    era_min: int         # earliest year available
    effect_desc: str     # human-readable effect
    prerequisite: str = ''   # id of required completed research
    unlocks_cabin: str = ''  # cabin class this unlocks (if any)


RESEARCH_PROJECTS: List[ResearchProject] = [
    ResearchProject(
        id='night_beacons',
        name='Night Flying Beacons',
        description='A chain of lamps on hilltops, so that aircraft can keep going after sunset instead of waiting for the farmer to wake up.',
        cost_m=0.05, duration_days=120, era_min=1921,
        effect_desc='Aircraft spend 30% less time on the ground between flights',
    ),
    ResearchProject(
        id='cabin_crew',
        name='Cabin Crew Service',
        description='Hire trained attendants to serve coffee, calm nerves and pretend that the noise from the left engine is normal.',
        cost_m=0.15, duration_days=120, era_min=1930,
        effect_desc='Raises the reputation your airline settles at by 6 points',
    ),
    ResearchProject(
        id='premium_economy',
        name='Premium Economy Cabin',
        description='Introduce a comfortable premium economy section with extra legroom, better meals, and priority boarding.',
        cost_m=2.0, duration_days=90, era_min=1950,
        effect_desc='Unlocks Premium Economy seating (1.6× revenue per seat)',
        unlocks_cabin='premium_economy',
    ),
    ResearchProject(
        id='business_class',
        name='Business Class Service',
        description='Create a dedicated business class cabin with wider seats, lie-flat capability, and premium meal service.',
        cost_m=5.0, duration_days=180, era_min=1960,
        effect_desc='Unlocks Business Class seating (3.5× revenue per seat)',
        prerequisite='premium_economy',
        unlocks_cabin='business',
    ),
    ResearchProject(
        id='first_class',
        name='First Class Suites',
        description='Develop exclusive first class suites with private doors, gourmet dining, and luxury amenities.',
        cost_m=10.0, duration_days=270, era_min=1970,
        effect_desc='Unlocks First Class seating (7× revenue per seat)',
        prerequisite='business_class',
        unlocks_cabin='first',
    ),
    ResearchProject(
        id='fuel_efficiency',
        name='Fuel Efficiency Programme',
        description='Invest in fuel-saving procedures, winglet retrofits, and engine management optimisation.',
        cost_m=3.0, duration_days=120, era_min=1973,
        effect_desc='Reduces all aircraft operating costs by 20%',
    ),
    ResearchProject(
        id='budget_subsidiary',
        name='Budget Airline Subsidiary',
        description='Launch a low-cost carrier subsidiary to capture price-sensitive travellers. Streamlined operations, no-frills service.',
        cost_m=8.0, duration_days=180, era_min=1978,
        effect_desc='Lets aircraft fly budget: 35% cheaper tickets, 3× the passengers, 20% lower crew costs',
    ),
    ResearchProject(
        id='frequent_flyer',
        name='Frequent Flyer Programme',
        description='Build a loyalty rewards scheme to retain passengers and increase repeat bookings across your network.',
        cost_m=4.0, duration_days=90, era_min=1981,
        effect_desc='Increases passenger demand on all routes by 15%',
    ),
    ResearchProject(
        id='yield_management',
        name='Yield Management',
        description='A room full of analysts and a mainframe that never sleeps. Between them they always know what a seat is worth.',
        cost_m=6.0, duration_days=180, era_min=1985,
        effect_desc='Unlocks Auto-price: routes keep themselves at the most profitable fare',
    ),
    ResearchProject(
        id='advanced_materials',
        name='Advanced Composite Interiors',
        description='Retrofit fleet interiors with lightweight composite materials to cut maintenance costs and fuel burn.',
        cost_m=6.0, duration_days=150, era_min=1990,
        effect_desc='Reduces all aircraft operating costs by 10% and wear by 25%',
    ),
    ResearchProject(
        id='premium_ife',
        name='Premium In-Flight Entertainment',
        description='Install state-of-the-art IFE systems with personal screens, Wi-Fi, and curated content to justify premium fares.',
        cost_m=5.0, duration_days=120, era_min=2000,
        effect_desc='Increases Business and First Class revenue by 25%',
        prerequisite='business_class',
    ),
    ResearchProject(
        id='sustainable_aviation',
        name='Sustainable Aviation Initiative',
        description='Transition to sustainable aviation fuel and green operations to attract eco-conscious travellers and cut long-term costs.',
        cost_m=12.0, duration_days=365, era_min=2020,
        effect_desc='Reduces operating costs for SAF and hydrogen aircraft by 30%',
    ),
    ResearchProject(
        id='supersonic_lounge',
        name='Supersonic Premium Lounge',
        description='Design an ultra-exclusive supersonic first class experience — private suites, Michelin-star dining, and unrivalled speed.',
        cost_m=20.0, duration_days=365, era_min=2025,
        effect_desc='Unlocks Supersonic First Class (15× revenue per seat) for supersonic aircraft',
        prerequisite='first_class',
        unlocks_cabin='supersonic_first',
    ),
]

_MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
_MONTH_NAMES = ['Jan','Feb','Mar','Apr','May','Jun',
                'Jul','Aug','Sep','Oct','Nov','Dec']


SAVE_VERSION = 2
MAX_STEP_HOURS = 6.0          # longer ticks are cut up, so game speed never changes results
RECEIVERSHIP_DAYS = 180       # this long in the red and the banks take the keys
OVERHAUL_AT = 0.45            # auto-maintenance sends aircraft in at this condition
BUDGET_FARE, BUDGET_DEMAND, BUDGET_CREW = 0.65, 3.0, 0.80
ELITE_SHARE = 0.20            # how much of a route's demand will pay to go supersonic
_LOAN_RATE = {'relaxed': 0.04, 'easy': 0.05, 'normal': 0.08, 'hard': 0.10, 'tycoon': 0.12}
_REVENUE_SCALE = {'relaxed': 1.12, 'easy': 1.08, 'normal': 1.0, 'hard': 0.94, 'tycoon': 0.88}
_FEE_BY_TIER = {1: 6.0, 2: 4.0, 3: 2.5}   # airport charge per passenger, 2000 money


@dataclass
class OwnedAircraft:
    ac_id: str
    name: str
    serial: int          # unique number
    year_acquired: int
    hours_flown: int = 0
    condition: float = 1.0   # 0-1
    assigned_route: Optional[str] = None  # route id or None
    last_going: Optional[bool] = None    # direction of last completed flight
    cabin_config: Dict[str, int] = field(default_factory=dict)  # class → seat count
    is_budget: bool = False   # operates as budget-airline plane


@dataclass
class ActiveFlight:
    serial: int           # aircraft serial number
    route_id: str
    depart_day: float     # game_day when it departs (it may still be at the gate)
    arrive_day: float     # game_day when it lands
    revenue: float        # revenue (dollars) earned on arrival
    going: bool = True    # True = forward through stops, False = reverse
    airport_fees: float = 0.0  # take-off + landing charges (dollars)
    leg_index: int = 0    # which leg of the route (0-based in current direction)
    pax: int = 0
    seats: int = 0
    fuel_cost: float = 0.0


@dataclass
class Route:
    id: str                                           # "JFK-ORD-LHR"
    stops: List[str]                                  # ordered airport codes (2+)
    leg_distances: List[float]                        # km per leg
    ticket_price: float                               # whole trip, in today's dollars
    aircraft_ids: List[int] = field(default_factory=list)
    active: bool = True
    weekly_pax: int = 0
    last_revenue: float = 0.0
    demand_pool: List[float] = field(default_factory=list)        # per canonical leg
    demand_pool_budget: List[float] = field(default_factory=list)
    price_level: float = 1.0                          # relative to the going rate
    auto_price: bool = False
    # This month so far, and the last full month
    cur: Dict[str, float] = field(default_factory=dict)
    last: Dict[str, float] = field(default_factory=dict)

    @property
    def origin(self) -> str:
        return self.stops[0]

    @property
    def dest(self) -> str:
        return self.stops[-1]

    @property
    def num_legs(self) -> int:
        return len(self.stops) - 1

    @property
    def distance_km(self) -> float:
        return sum(self.leg_distances)

    def leg_pair(self, leg_idx: int, going: bool):
        """Return (from_code, to_code) for the given leg in given direction."""
        n = self.num_legs
        if going:
            return self.stops[leg_idx], self.stops[leg_idx + 1]
        else:
            i = n - 1 - leg_idx
            return self.stops[i + 1], self.stops[i]

    def canonical_leg(self, leg_idx: int, going: bool) -> int:
        """Index into leg_distances / demand_pool for this leg."""
        return leg_idx if going else (self.num_legs - 1 - leg_idx)

    def book(self, **amounts):
        """Add to this month's running totals."""
        for k, v in amounts.items():
            self.cur[k] = self.cur.get(k, 0.0) + v

    def stats(self) -> Optional[Dict[str, float]]:
        """Monthly revenue, cost, profit, pax and load; None until there is data."""
        src = self.cur if self.cur.get('days', 0) >= 10 or not self.last else self.last
        days = src.get('days', 0.0)
        if days < 3:
            return None
        k = 30.0 / days
        rev, cost = src.get('revenue', 0.0) * k, src.get('cost', 0.0) * k
        seats = src.get('seats', 0.0)
        return {'revenue': rev, 'cost': cost, 'profit': rev - cost,
                'pax': src.get('pax', 0.0) * k,
                'load': src.get('pax', 0.0) / seats if seats else 0.0}


@dataclass
class FinancialRecord:
    year: int
    month: int           # 1-12
    revenue: float
    costs: float
    profit: float
    cash_end: float


@dataclass
class GameState:
    airline_name: str = 'My Airline'
    hub_code: str = 'JFK'
    difficulty: str = 'normal'   # relaxed / easy / normal / hard / tycoon
    start_year: int = 1950
    year: int = 1950
    month: int = 1           # 1-12
    day: int = 1             # 1-31
    game_day: float = 0.0    # days elapsed since Jan 1 of start_year
    cash: float = 10_000_000.0  # exact USD
    reputation: float = 50.0 # 0-100
    total_pax: int = 0
    fleet: List[OwnedAircraft] = field(default_factory=list)
    routes: List[Route] = field(default_factory=list)
    active_flights: List[ActiveFlight] = field(default_factory=list)
    finance_history: List[FinancialRecord] = field(default_factory=list)
    events_log: List[str] = field(default_factory=list)
    unlocked_aircraft: List[str] = field(default_factory=list)
    _serial_counter: int = 1
    _triggered_events: List = field(default_factory=list)  # ints (years) + strings (warn keys)

    # Research system
    completed_research: List[str] = field(default_factory=list)
    active_research: Optional[str] = None   # id of current project
    research_progress_days: float = 0.0    # days elapsed on active project

    # Running totals (dollars)
    total_revenue: float = 0.0
    total_costs: float = 0.0

    # Current-period accumulators (reset each month, dollars)
    _period_revenue: float = 0.0
    _period_costs: float = 0.0

    # The world around the airline
    save_version: int = SAVE_VERSION
    rivals: List[rv.Rival] = field(default_factory=list)
    shocks: List[Dict] = field(default_factory=list)   # see economy.Climate
    loan: float = 0.0
    days_in_red: float = 0.0
    weekly_pax: int = 0
    cost_policy: float = 1.0                # lasting effect of past decisions on costs
    auto_overhaul: bool = True
    milestones_done: List[str] = field(default_factory=list)
    pending_dilemma: Optional[str] = None
    next_dilemma_day: float = 300.0
    dilemma_days: Dict[str, float] = field(default_factory=dict)
    guide: str = ''                         # '' off, 'year' first year only, 'always'
    finished: bool = False                  # the 2050 finale has been shown

    def __post_init__(self):
        self._owned_index: Dict[int, OwnedAircraft] = {}
        self._route_index: Dict[str, Route] = {}
        self.reindex()

    def reindex(self):
        """Call after changing `fleet` or `routes`."""
        self._owned_index = {o.serial: o for o in self.fleet}
        self._route_index = {r.id: r for r in self.routes}

    def _update_date(self):
        """Recompute year/month/day from game_day."""
        years_elapsed = int(self.game_day / 365.25)
        self.year = self.start_year + years_elapsed
        doy = self.game_day - years_elapsed * 365.25  # 0-based day within year
        acc = 0
        for m_idx, mdays in enumerate(_MONTH_DAYS):
            if doy < acc + mdays:
                self.month = m_idx + 1
                self.day = max(1, int(doy - acc) + 1)
                return
            acc += mdays
        self.month = 12
        self.day = 31

    def date_str(self) -> str:
        return f'{_MONTH_NAMES[self.month - 1]} {self.day:02d}, {self.year}'

    def next_serial(self) -> int:
        s = self._serial_counter
        self._serial_counter += 1
        return s

    def get_route(self, rid: str) -> Optional[Route]:
        return self._route_index.get(rid)

    def get_owned(self, serial: int) -> Optional[OwnedAircraft]:
        return self._owned_index.get(serial)

    def fleet_value(self) -> float:
        """Return total fleet value in dollars."""
        return sum(resale_value(o, self.year) for o in self.fleet)

    @property
    def net_worth(self) -> float:
        return self.cash + self.fleet_value() - self.loan


# ── Aircraft prices ───────────────────────────────────────────────────────────

def list_price(ac: Aircraft, year: int) -> int:
    """New price today: the launch price, carried forward with inflation."""
    drift = economy.price_index(max(year, ac.year)) / economy.price_index(ac.year)
    return int(ac.cost_m * 1_000_000 * drift)


def production_end(ac: Aircraft) -> int:
    """Last year a type can be bought new."""
    if ac.year < 1950:
        return ac.year + 15
    if ac.year < 1980:
        return ac.year + 22
    return ac.year + 32


def on_sale(ac: Aircraft, year: int) -> bool:
    return ac.year <= year <= production_end(ac)


def resale_value(owned: OwnedAircraft, year: int) -> float:
    ac = get_aircraft(owned.ac_id)
    if not ac:
        return 0.0
    age = year - owned.year_acquired
    return list_price(ac, year) * max(0.12, 0.9 - age * 0.045) * (0.3 + 0.7 * owned.condition)


class GameEngine:
    def __init__(self, state: GameState):
        self.state = state
        self._dirty = True
        self._calc_day = None
        self._toasts: List[Tuple[str, str]] = []
        self._alerts: List[str] = []
        self._recalc()

    # ── The day's conditions ─────────────────────────────────────────────────

    def touch(self):
        """Something the player changed affects demand or costs: recompute them."""
        self._dirty = True

    def _recalc(self):
        """Work out today's climate, demand per route leg and standing costs."""
        s = self.state
        self._dirty = False
        self._calc_day = int(s.game_day)
        self.climate = economy.Climate(s.shocks, s.game_day, s.year)
        self._demand: Dict[str, List[float]] = {}
        self._route_fixed: Dict[str, float] = {}
        self._parked_fixed = 0.0
        self._hub_routes = sum(1 for r in s.routes if r.aircraft_ids and s.hub_code in r.stops)
        for r in s.routes:
            self._demand[r.id] = [self.leg_demand(r.stops[i], r.stops[i + 1], r.price_level)
                                  for i in range(r.num_legs)]
            self._route_fixed[r.id] = 0.0
        for o in s.fleet:
            cost = self.fixed_cost(get_aircraft(o.ac_id), o.is_budget)
            if o.assigned_route in self._route_fixed:
                self._route_fixed[o.assigned_route] += cost
            else:
                self._parked_fixed += cost * economy.PARKED_SHARE
        idx = economy.price_index(s.year)
        self._overhead = (len(s.fleet) * 150 + len(s.routes) * 250) * idx * economy.era_demand(s.year)

    def _cost_mult(self, ac: Aircraft) -> float:
        done = self.state.completed_research
        m = self.state.cost_policy
        if 'fuel_efficiency' in done:
            m *= 0.80
        if 'advanced_materials' in done:
            m *= 0.90
        if 'sustainable_aviation' in done and ac.fuel_type in ('saf', 'hydrogen'):
            m *= 0.70
        return m

    def fixed_cost(self, ac: Aircraft, budget: bool = False) -> float:
        """Crew, maintenance and hangar, per day in service."""
        c = economy.fixed_cost_per_day(ac, self.state.year) * self._cost_mult(ac)
        return c * BUDGET_CREW if budget else c

    def fuel_cost(self, ac: Aircraft, dist_km: float) -> float:
        return (economy.leg_fuel_cost(ac, dist_km, self.state.year, self.climate.fuel)
                * self._cost_mult(ac))

    def monthly_cost(self, ac: Aircraft) -> float:
        """What a busy aircraft of this type really costs a month right now."""
        return (economy.monthly_running_cost(ac, self.state.year, self.climate.fuel)
                * self._cost_mult(ac))

    # ── Aircraft purchasing ──────────────────────────────────────────────────

    def can_buy(self, ac: Aircraft, count: int = 1) -> Tuple[bool, str]:
        if ac.year > self.state.year:
            return False, f"Not available until {ac.year}"
        if not on_sale(ac, self.state.year):
            return False, f"{ac.name} is no longer built"
        cost = list_price(ac, self.state.year) * count
        if cost > self.state.cash:
            return False, f"Need ${cost:,} (have ${int(self.state.cash):,})"
        return True, "OK"

    def _add_aircraft(self, ac: Aircraft, year_acquired: int, condition: float = 1.0) -> OwnedAircraft:
        owned = OwnedAircraft(
            ac_id=ac.id, name=ac.name, serial=self.state.next_serial(),
            year_acquired=year_acquired, condition=condition,
            cabin_config={'economy': ac.passengers},
        )
        self.state.fleet.append(owned)
        self.state._owned_index[owned.serial] = owned
        self.touch()
        return owned

    def buy_aircraft(self, ac: Aircraft, count: int = 1) -> Tuple[bool, str]:
        ok, msg = self.can_buy(ac, count)
        if not ok:
            return False, msg
        cost = list_price(ac, self.state.year) * count
        self.state.cash -= cost
        for _ in range(count):
            self._add_aircraft(ac, self.state.year)
        what = ac.name if count == 1 else f'{count} × {ac.name}'
        self._log(f"Purchased {what} for ${cost:,}")
        return True, f"Purchased {what}"

    def _drop_aircraft(self, owned: OwnedAircraft):
        """Take an aircraft off its route, out of the air and out of the fleet."""
        self._ground(owned)
        self.state.fleet.remove(owned)
        self.state._owned_index.pop(owned.serial, None)

    def sell_aircraft(self, serial: int) -> Tuple[bool, str]:
        owned = self.state.get_owned(serial)
        if not owned:
            return False, "Aircraft not found"
        sale_price = int(resale_value(owned, self.state.year))
        self.state.cash += sale_price
        self._drop_aircraft(owned)
        self._log(f"Sold {owned.name} for ${sale_price:,}")
        return True, f"Sold {owned.name} for ${sale_price:,}"

    def replacement_cost(self, serials: List[int], ac: Aircraft) -> float:
        """Net price of trading these aircraft in for new ones."""
        olds = [self.state.get_owned(n) for n in serials]
        return (list_price(ac, self.state.year) * len(serials)
                - sum(resale_value(o, self.state.year) for o in olds if o))

    def replace_aircraft(self, serials: List[int], ac: Aircraft) -> Tuple[bool, str]:
        """Trade aircraft in for a new type; each replacement keeps its route."""
        s = self.state
        if not on_sale(ac, s.year):
            return False, f"{ac.name} is not on sale"
        olds = [o for o in (s.get_owned(n) for n in serials) if o]
        if not olds:
            return False, "No aircraft selected"
        for o in olds:
            route = s.get_route(o.assigned_route) if o.assigned_route else None
            if route and not in_range(ac, max(route.leg_distances)):
                return False, (f"{ac.name} cannot fly {route.id}: its longest leg is "
                               f"{max(route.leg_distances):,.0f} km and the range is {ac.range_km:,} km")
        cost = self.replacement_cost([o.serial for o in olds], ac)
        if cost > s.cash:
            return False, f"Need ${int(cost):,} after trade-in (have ${int(s.cash):,})"
        s.cash -= cost
        for o in olds:
            rid, budget = o.assigned_route, o.is_budget
            self._drop_aircraft(o)
            new = self._add_aircraft(ac, s.year)
            new.is_budget = budget
            if rid:
                self.assign_aircraft(new.serial, rid)
        self._log(f"Replaced {len(olds)} aircraft with {ac.name}")
        return True, f"{len(olds)} aircraft replaced with {ac.name}"

    # ── Maintenance ──────────────────────────────────────────────────────────

    def overhaul_limit(self, owned: OwnedAircraft) -> float:
        """An old airframe never quite comes back as new."""
        return max(0.60, 1.0 - 0.015 * (self.state.year - owned.year_acquired))

    def overhaul_cost(self, owned: OwnedAircraft) -> float:
        gain = max(0.0, self.overhaul_limit(owned) - owned.condition)
        return list_price(get_aircraft(owned.ac_id), self.state.year) * 0.25 * gain

    def overhaul(self, serials: List[int]) -> Tuple[bool, str]:
        s = self.state
        todo = [o for o in (s.get_owned(n) for n in serials)
                if o and self.overhaul_limit(o) - o.condition > 0.01]
        if not todo:
            return False, "Nothing to overhaul: these aircraft are as good as they get"
        cost = sum(self.overhaul_cost(o) for o in todo)
        if cost > s.cash:
            return False, f"Need ${int(cost):,} (have ${int(s.cash):,})"
        for o in todo:
            self._overhaul_one(o)
        return True, f"Overhauled {len(todo)} aircraft for ${int(cost):,}"

    def _overhaul_one(self, owned: OwnedAircraft):
        self._spend(self.overhaul_cost(owned), self.state.get_route(owned.assigned_route or ''))
        owned.condition = self.overhaul_limit(owned)
        warn = f'warn_{owned.serial}'
        if warn in self.state._triggered_events:
            self.state._triggered_events.remove(warn)

    # ── Routes ───────────────────────────────────────────────────────────────

    def open_route(self, stops: List[str]) -> Tuple[bool, str]:
        if len(stops) < 2:
            return False, "Need at least 2 airports"
        if len(stops) != len(set(stops)):
            return False, "All stops must be distinct"
        if any(c not in CITY_DICT for c in stops):
            return False, "Unknown city code"
        rid = '-'.join(stops)
        if self.state.get_route(rid) or self.state.get_route('-'.join(reversed(stops))):
            return False, "Route already exists"
        legs = [city_distance(a, b) for a, b in zip(stops, stops[1:])]
        route = Route(id=rid, stops=list(stops), leg_distances=legs,
                      ticket_price=economy.market_fare(sum(legs), self.state.year))
        self.state.routes.append(route)
        self.state._route_index[rid] = route
        self.touch()
        stops_str = '→'.join(stops)
        self._log(f"Opened route {stops_str} ({sum(legs):.0f} km)")
        return True, f"Opened {stops_str}"

    def close_route(self, rid: str) -> Tuple[bool, str]:
        route = self.state.get_route(rid)
        if not route:
            return False, "Route not found"
        for serial in list(route.aircraft_ids):
            owned = self.state.get_owned(serial)
            if owned:
                self._ground(owned)
        self.state.active_flights = [
            f for f in self.state.active_flights if f.route_id != rid
        ]
        self.state.routes.remove(route)
        self.state._route_index.pop(rid, None)
        self.touch()
        return True, f"Closed route {rid}"

    def set_price(self, rid: str, ticket: float):
        """Set the whole-trip ticket price in today's dollars."""
        route = self.state.get_route(rid)
        going_rate = economy.market_fare(route.distance_km, self.state.year)
        route.price_level = max(0.2, min(5.0, ticket / going_rate))
        route.ticket_price = going_rate * route.price_level
        self.touch()

    def assign_aircraft(self, serial: int, rid: str) -> Tuple[bool, str]:
        owned = self.state.get_owned(serial)
        if not owned:
            return False, "Aircraft not found"
        route = self.state.get_route(rid)
        if not route:
            return False, "Route not found"
        ac = get_aircraft(owned.ac_id)
        max_leg = max(route.leg_distances)
        if ac and not in_range(ac, max_leg):
            return False, (f"{ac.name} range ({ac.range_km} km) is less than "
                           f"the longest leg ({max_leg:.0f} km)")
        if owned.assigned_route == rid:
            return True, f"{owned.name} already flies {rid}"
        self._ground(owned)
        owned.assigned_route = rid
        route.aircraft_ids.append(serial)
        self.touch()
        return True, f"Assigned {owned.name} to {rid}"

    def _ground(self, owned: OwnedAircraft):
        """Cancel an aircraft's flights and take it off its route."""
        route = self.state.get_route(owned.assigned_route) if owned.assigned_route else None
        if route and owned.serial in route.aircraft_ids:
            route.aircraft_ids.remove(owned.serial)
        self.state.active_flights = [
            f for f in self.state.active_flights if f.serial != owned.serial
        ]
        owned.assigned_route = None
        owned.last_going = None
        self.touch()

    def unassign_aircraft(self, serial: int) -> Tuple[bool, str]:
        owned = self.state.get_owned(serial)
        if not owned:
            return False, "Aircraft not found"
        if not owned.assigned_route:
            return False, "Not assigned to any route"
        self._ground(owned)
        return True, "Unassigned"

    # ── Bank ─────────────────────────────────────────────────────────────────

    def loan_rate(self) -> float:
        return _LOAN_RATE.get(self.state.difficulty, 0.08)

    def credit_limit(self) -> float:
        """The most the bank will have lent you at once."""
        s = self.state
        base = economy.workhorse(s.year).cost_m * 1e6
        return round(base * 1.5 + s.fleet_value() * 0.5, -2)

    def borrow(self, amount: float) -> Tuple[bool, str]:
        room = self.credit_limit() - self.state.loan
        amount = min(amount, room)
        if amount <= 0:
            return False, "The bank will not lend you any more. Buy aircraft to raise your limit."
        self.state.loan += amount
        self.state.cash += amount
        self._log(f"Borrowed ${int(amount):,}")
        return True, f"Borrowed ${int(amount):,}"

    def repay(self, amount: float) -> Tuple[bool, str]:
        amount = min(amount, self.state.loan, max(0.0, self.state.cash))
        if amount <= 0:
            return False, "Nothing to repay" if self.state.loan <= 0 else "No cash to repay with"
        self.state.loan -= amount
        self.state.cash -= amount
        self._log(f"Repaid ${int(amount):,}")
        return True, f"Repaid ${int(amount):,}"

    # ── Research ──────────────────────────────────────────────────────────────

    def unlocked_cabin_classes(self) -> List[str]:
        """Return list of cabin classes the player has unlocked."""
        classes = ['economy']
        for proj_id in self.state.completed_research:
            proj = next((p for p in RESEARCH_PROJECTS if p.id == proj_id), None)
            if proj and proj.unlocks_cabin:
                classes.append(proj.unlocks_cabin)
        return classes

    def start_research(self, project_id: str) -> Tuple[bool, str]:
        s = self.state
        if s.active_research:
            return False, "Already researching a project"
        proj = next((p for p in RESEARCH_PROJECTS if p.id == project_id), None)
        if not proj:
            return False, "Unknown project"
        if project_id in s.completed_research:
            return False, "Already researched"
        if proj.era_min > s.year:
            return False, f"Not available until {proj.era_min}"
        if proj.prerequisite and proj.prerequisite not in s.completed_research:
            prereq = next((p for p in RESEARCH_PROJECTS if p.id == proj.prerequisite), None)
            prereq_name = prereq.name if prereq else proj.prerequisite
            return False, f"Requires: {prereq_name}"
        cost = int(proj.cost_m * 1_000_000)
        if cost > s.cash:
            return False, f"Need ${cost:,} (have ${int(s.cash):,})"
        s.cash -= cost
        s.active_research = project_id
        s.research_progress_days = 0.0
        self._log(f"Started research — {proj.name}", '🔬 ')
        return True, f"Research started: {proj.name}"

    def cancel_research(self) -> Tuple[bool, str]:
        s = self.state
        if not s.active_research:
            return False, "No active research"
        proj = next((p for p in RESEARCH_PROJECTS if p.id == s.active_research), None)
        # Refund 50% of cost (no full refund — time already spent)
        if proj:
            refund = int(proj.cost_m * 1_000_000 * 0.5)
            s.cash += refund
            self._log(f"Cancelled research — {proj.name} (${refund:,} refunded)", '🔬 ')
        s.active_research = None
        s.research_progress_days = 0.0
        return True, "Research cancelled (50% refunded)"

    def configure_cabin(self, serial: int, config: Dict[str, int]) -> Tuple[bool, str]:
        """Set cabin configuration for an aircraft. config maps class→seats."""
        owned = self.state.get_owned(serial)
        if not owned:
            return False, "Aircraft not found"
        ac = get_aircraft(owned.ac_id)
        if not ac:
            return False, "Unknown aircraft type"
        total_seats = sum(v for v in config.values() if v > 0)
        if total_seats <= 0:
            return False, "Must have at least 1 seat"
        # Weighted check: premium classes take more physical space
        seat_units = sum(v * CABIN_SEAT_SIZES.get(k, 1.0)
                         for k, v in config.items() if v > 0)
        if seat_units > ac.passengers:
            return False, (f"Configuration exceeds aircraft space "
                           f"({seat_units:.1f} units > {ac.passengers} available)")
        # Validate classes are unlocked
        unlocked = self.unlocked_cabin_classes()
        for cls in config:
            if config[cls] > 0 and cls not in unlocked:
                return False, f"{CABIN_DISPLAY_NAMES.get(cls, cls)} not yet researched"
        owned.cabin_config = {k: v for k, v in config.items() if v > 0}
        return True, "Cabin configuration updated"

    def toggle_budget(self, serial: int) -> Tuple[bool, str]:
        """Toggle an aircraft between regular and budget airline operation."""
        if 'budget_subsidiary' not in self.state.completed_research:
            return False, "Research 'Budget Airline Subsidiary' first"
        owned = self.state.get_owned(serial)
        if not owned:
            return False, "Aircraft not found"
        owned.is_budget = not owned.is_budget
        self.touch()
        mode = "BUDGET" if owned.is_budget else "regular"
        return True, f"{owned.name} set to {mode} airline mode"

    # ── Demand and forecasts ─────────────────────────────────────────────────

    def _appeal(self, price_level: float) -> float:
        return economy.price_response(price_level) * (0.5 + self.state.reputation / 100)

    def market_share(self, a: str, b: str, price_level: float = 1.0) -> float:
        """Your slice of the travellers between two cities at this price."""
        mine = self._appeal(price_level)
        s = self.state
        return mine / (mine + rv.pressure(s.rivals, rv.pair_key(a, b), s.year, s.game_day))

    def leg_demand(self, a: str, b: str, price_level: float = 1.0) -> float:
        """Passengers a day, one way, who want to fly this leg with you."""
        s = self.state
        d = (economy.pair_base_demand(a, b) * economy.era_demand(s.year)
             * self.climate.demand(a, b) * self._appeal(price_level)
             * self.market_share(a, b, price_level))
        if s.hub_code in (a, b):                # connecting traffic through your hub
            d *= 1.1 + min(0.5, 0.04 * max(0, self._hub_routes - 1))
        if 'frequent_flyer' in s.completed_research:
            d *= 1.15
        return max(1.0, d)

    def _fill(self, ac: Aircraft, cabin: Dict[str, int], pool: float, fare: float,
              budget: bool) -> Tuple[int, int, float]:
        """Board one flight from `pool` waiting passengers: (pax, seats, revenue)."""
        s = self.state
        cabin = cabin or {'economy': ac.passengers}
        if ac.category == 'supersonic':
            pool *= ELITE_SHARE
            fare *= economy.speed_premium(ac)
        if budget:
            fare *= BUDGET_FARE
        ife = 1.25 if 'premium_ife' in s.completed_research else 1.0
        pax = seats_total = 0
        revenue = 0.0
        waiting = pool
        for cls in sorted(cabin, key=lambda c: -CABIN_MULTIPLIERS.get(c, 1.0)):
            seats = cabin[cls]
            if seats <= 0 or (cls == 'supersonic_first' and ac.category != 'supersonic'):
                continue
            takers = min(seats, int(min(waiting, pool * CABIN_DEMAND_FRACTIONS.get(cls, 1.0))))
            mult = CABIN_MULTIPLIERS.get(cls, 1.0)
            if cls in ('business', 'first', 'supersonic_first'):
                mult *= ife
            revenue += takers * fare * mult
            waiting -= takers
            pax += takers
            seats_total += seats
        return pax, seats_total, revenue * _REVENUE_SCALE.get(s.difficulty, 1.0)

    def _airport_fees(self, a: str, b: str, pax: int) -> float:
        rate = _FEE_BY_TIER[CITY_DICT[a].hub_tier] + _FEE_BY_TIER[CITY_DICT[b].hub_tier]
        return pax * rate * economy.price_index(self.state.year) * 0.5

    def _turnaround_days(self, ac: Aircraft) -> float:
        t = economy.turnaround_hours(ac)
        if 'night_beacons' in self.state.completed_research:
            t *= 0.7
        return t / 24.0

    def forecast(self, stops: List[str], planes: List[Tuple[Aircraft, Dict[str, int], bool]],
                 price_level: float) -> Dict[str, float]:
        """Steady-state month for a route flown by `planes` at `price_level`.

        planes holds (aircraft, cabin config, is_budget). Used for the price dialog,
        the airport guide and auto-pricing, with the same formulas as real flights.
        """
        s = self.state
        legs = list(zip(stops, stops[1:]))
        dists = [city_distance(a, b) for a, b in legs]
        # Flights a day over each leg, both directions together, per aircraft.
        rates = []
        for ac, _, _ in planes:
            hours = sum(economy.flight_hours(ac, d) + self._turnaround_days(ac) * 24 for d in dists)
            rates.append(24.0 / hours)
        revenue = cost = pax = seats = 0.0
        groups = {b: sum(r for r, p in zip(rates, planes) if p[2] == b) for b in (False, True)}
        for (a, b), dist in zip(legs, dists):
            fare = economy.market_fare(dist, s.year) * price_level
            demand = self.leg_demand(a, b, price_level) * 1.15    # return flights fill better
            for (ac, cabin, budget), rate in zip(planes, rates):
                pool = demand * (BUDGET_DEMAND if budget else 1.0) / groups[budget]
                p, n, r = self._fill(ac, cabin, pool, fare, budget)
                revenue += r * rate
                cost += rate * (self.fuel_cost(ac, dist) + self._airport_fees(a, b, p))
                pax += p * rate
                seats += n * rate
        cost += sum(self.fixed_cost(ac, budget) for ac, _, budget in planes)
        return {'revenue': revenue * 30, 'cost': cost * 30, 'profit': (revenue - cost) * 30,
                'pax': pax * 30, 'load': pax / seats if seats else 0.0}

    @staticmethod
    def _as_plane(o: OwnedAircraft) -> Tuple[Aircraft, Dict[str, int], bool]:
        return get_aircraft(o.ac_id), o.cabin_config, o.is_budget

    def route_planes(self, route: Route) -> List[Tuple[Aircraft, Dict[str, int], bool]]:
        found = (self.state.get_owned(n) for n in route.aircraft_ids)
        return [self._as_plane(o) for o in found if o]

    def best_price_level(self, stops: List[str], planes) -> float:
        """The fare level that earns most with these aircraft."""
        if not planes:
            return 1.0
        return max((0.4 + 0.05 * i for i in range(53)),
                   key=lambda lv: self.forecast(stops, planes, lv)['profit'])

    def airport_demand_info(self, city_code: str, ac: Optional[Aircraft] = None) -> List[Dict]:
        """What each city offers from here, best first.

        With an aircraft type, `profit` is the monthly profit one of them would make
        at the going rate (None if it is out of range).
        """
        if city_code not in CITY_DICT:
            return []
        s = self.state
        results = []
        for c2 in CITIES:
            if c2.code == city_code:
                continue
            dist = city_distance(city_code, c2.code)
            key = rv.pair_key(city_code, c2.code)
            reach = ac is None or in_range(ac, dist)
            profit = None
            if ac is not None and reach:
                profit = self.forecast([city_code, c2.code], [(ac, {}, False)], 1.0)['profit']
            results.append({
                'dest': c2.code,
                'dest_name': f'{c2.name}, {c2.country}',
                'dist_km': dist,
                'daily_demand': int(self.leg_demand(city_code, c2.code)),
                'rivals': [r.name for r in rv.on_pair(s.rivals, key)],
                'in_range': reach,
                'profit': profit,
                'has_route': any(city_code in r.stops and c2.code in r.stops for r in s.routes),
            })
        if ac is not None:
            results.sort(key=lambda x: (x['profit'] is None, -(x['profit'] or 0), -x['daily_demand']))
        else:
            results.sort(key=lambda x: -x['daily_demand'])
        return results

    def overfill(self, stops: List[str], serials: List[int]) -> Optional[Tuple[int, float]]:
        """Would sending these aircraft crowd the route?

        Returns (how many of them are worth sending, monthly loss from sending the
        rest too), or None if every one of them earns its keep.
        """
        s = self.state
        route = s.get_route('-'.join(stops))
        here = set(route.aircraft_ids) if route else set()
        new = [self._as_plane(s.get_owned(n)) for n in serials if n not in here]
        planes = self.route_planes(route) if route else []
        level = route.price_level if route else 1.0
        profits = [self.forecast(stops, planes, level)['profit'] if planes else 0.0]
        for plane in new:
            planes = planes + [plane]
            profits.append(self.forecast(stops, planes, level)['profit'])
        keep = max(range(len(profits)), key=lambda i: profits[i])
        loss = profits[keep] - profits[-1]
        if not new or keep == len(new) or loss < 0.02 * self.monthly_cost(new[-1][0]):
            return None
        return keep, loss

    # ── Rivals ────────────────────────────────────────────────────────────────

    def acquire_rival(self, rival_id: str) -> Tuple[bool, str]:
        """Buy a rival outright: its aircraft and routes become yours."""
        s = self.state
        r = next((x for x in s.rivals if x.id == rival_id), None)
        if not r or r.status != 'active':
            return False, "That airline is not for sale"
        price = rv.buyout_price(r, s.year)
        if price > s.cash:
            return False, f"Need ${int(price):,} (have ${int(s.cash):,})"
        s.cash -= price
        gained = 0
        for key, n in sorted(r.pairs.items()):
            stops = key.split('-')
            if r.hub == stops[1]:
                stops.reverse()
            route = s.get_route('-'.join(stops)) or s.get_route('-'.join(reversed(stops)))
            ac_id = rv.pick_acquired_type(s.year, city_distance(*stops))
            if ac_id is None:
                continue
            if route is None:
                self.open_route(stops)
                route = s.get_route('-'.join(stops))
            ac = get_aircraft(ac_id)
            for _ in range(n):
                o = self._add_aircraft(ac, max(ac.year, s.year - random.randint(1, 9)),
                                       random.uniform(0.6, 0.95))
                self.assign_aircraft(o.serial, route.id)
                gained += 1
        r.status, r.planes, r.weekly_pax = 'acquired', 0, 0
        r.pairs.clear()
        self.touch()
        self._log(f"Acquired {r.name} for ${int(price):,}: {gained} aircraft join the fleet", '🤝 ')
        return True, f"{r.name} is yours: {gained} aircraft and their routes"

    # ── Decisions ─────────────────────────────────────────────────────────────

    def dilemma_unit(self) -> float:
        """One 'aircraft' of dilemma money, scaled to the size of the airline."""
        s = self.state
        return economy.workhorse(s.year).cost_m * 1e6 * max(1.0, len(s.fleet) / 12)

    def resolve_dilemma(self, choice: int):
        s = self.state
        d = story.DILEMMA_BY_ID.get(s.pending_dilemma)
        s.pending_dilemma = None
        if not d:
            return
        c = d.choices[choice]
        c.apply(self, self.dilemma_unit())
        s.dilemma_days[d.id] = s.game_day
        self._log(f"{d.title}: {c.label}", '⚖ ')
        self.touch()

    # ── Flying ────────────────────────────────────────────────────────────────

    def _schedule_flight(self, owned: OwnedAircraft, route: Route,
                         going: bool = True, ready_day: float = None,
                         leg_index: int = 0):
        """Board passengers and schedule one leg for this aircraft."""
        s = self.state
        ac = get_aircraft(owned.ac_id)
        if not ac or not route:
            return
        from_code, to_code = route.leg_pair(leg_index, going)
        canonical = route.canonical_leg(leg_index, going)
        dist = route.leg_distances[canonical]
        depart = (s.game_day if ready_day is None else ready_day) + self._turnaround_days(ac)
        budget = owned.is_budget and 'budget_subsidiary' in s.completed_research

        pools = route.demand_pool_budget if budget else route.demand_pool
        waiting = pools[canonical]
        if not going:                           # homeward flights fill a little better
            waiting *= 1.3
        fare = economy.market_fare(dist, s.year) * route.price_level
        pax, seats, revenue = self._fill(ac, owned.cabin_config, waiting, fare, budget)
        pools[canonical] = max(0.0, pools[canonical] - pax)

        s.active_flights.append(ActiveFlight(
            serial=owned.serial, route_id=route.id, depart_day=depart,
            arrive_day=depart + economy.flight_hours(ac, dist) / 24.0,
            revenue=revenue, going=going, leg_index=leg_index, pax=pax, seats=seats,
            airport_fees=self._airport_fees(from_code, to_code, pax),
            fuel_cost=self.fuel_cost(ac, dist),
        ))

    def _land(self, flight: ActiveFlight):
        """Settle a finished flight, wear the aircraft and send it on its way."""
        s = self.state
        owned, route = s.get_owned(flight.serial), s.get_route(flight.route_id)
        s.cash += flight.revenue
        s.total_revenue += flight.revenue
        s._period_revenue += flight.revenue
        self._spend(flight.airport_fees + flight.fuel_cost, route)
        s.total_pax += flight.pax
        if not owned or not route:
            return
        route.book(revenue=flight.revenue, pax=flight.pax, seats=flight.seats)
        route.last_revenue = flight.revenue
        owned.last_going = flight.going

        hours = (flight.arrive_day - flight.depart_day) * 24
        owned.hours_flown += max(1, round(hours))
        wear = hours * random.uniform(0.9e-5, 1.7e-5)
        if s.year - owned.year_acquired > 15:
            wear *= 1.3
        if 'advanced_materials' in s.completed_research:
            wear *= 0.75
        owned.condition = max(0.0, owned.condition - wear)
        if owned.condition < OVERHAUL_AT and s.auto_overhaul:
            if self.overhaul_cost(owned) < s.cash:
                self._overhaul_one(owned)
        warn_key = f'warn_{owned.serial}'
        if owned.condition <= 0.10 and warn_key not in s._triggered_events:
            s._triggered_events.append(warn_key)
            self._toast('warn', f'{owned.name} on {route.id} is nearly worn out. Overhaul or sell it.')
        if owned.condition <= 0.0:
            scrap = int(list_price(get_aircraft(owned.ac_id), s.year) * 0.02)
            s.cash += scrap
            self._drop_aircraft(owned)
            self._toast('warn', f'{owned.name} on {route.id} wore out and was scrapped for ${scrap:,}.')
            return

        next_leg = flight.leg_index + 1
        if next_leg < route.num_legs:
            self._schedule_flight(owned, route, flight.going, flight.arrive_day, next_leg)
        else:
            self._schedule_flight(owned, route, not flight.going, flight.arrive_day, 0)

    def _spend(self, amount: float, route: Optional[Route] = None):
        s = self.state
        s.cash -= amount
        s.total_costs += amount
        s._period_costs += amount
        if route:
            route.book(cost=amount)

    # ── News ──────────────────────────────────────────────────────────────────

    def _log(self, text: str, icon: str = ''):
        self.state.events_log.append(f'{icon}{self.state.date_str()}: {text}')
        if len(self.state.events_log) > 600:
            del self.state.events_log[:100]

    def _toast(self, kind: str, text: str):
        """News for the ticker: logged, but the clock keeps running."""
        icons = {'warn': '⚠️ ', 'rival': '✈ ', 'war': '🔥 ', 'goal': '🏆 ',
                 'research': '🔬 ', 'market': '🛒 '}
        self._log(text, icons.get(kind, ''))
        self._toasts.append((kind, text))

    # ── Real-time tick ─────────────────────────────────────────────────────────

    def tick(self, delta_hours: float) -> Dict:
        """Advance game time by delta_hours. Called at ~20 FPS by the UI.

        Returns 'events' (history that should stop the clock), 'toasts' (kind, text)
        for the news ticker, 'dilemma' (an id waiting for an answer) and 'bankrupt'.
        """
        self._toasts, self._alerts = [], []
        s = self.state
        rev0, cost0, pax0 = s.total_revenue, s.total_costs, s.total_pax
        left = delta_hours
        while left > 1e-9:
            step = min(left, MAX_STEP_HOURS)
            self._step(step)
            left -= step
        return {
            'revenue': s.total_revenue - rev0,
            'costs': s.total_costs - cost0,
            'pax': s.total_pax - pax0,
            'events': self._alerts,
            'toasts': self._toasts,
            'dilemma': s.pending_dilemma,
            'bankrupt': s.days_in_red >= RECEIVERSHIP_DAYS and s.difficulty != 'relaxed',
            'cash': s.cash,
        }

    def _step(self, hours: float):
        s = self.state
        days = hours / 24.0
        old_year, old_month = s.year, s.month
        if self._dirty or self._calc_day != int(s.game_day):
            self._recalc()

        # Travellers turn up at the airport.
        budget_on = 'budget_subsidiary' in s.completed_research
        for route in s.routes:
            demand = self._demand[route.id]
            for pools, mult in ((route.demand_pool, 1.0), (route.demand_pool_budget, BUDGET_DEMAND)):
                while len(pools) < route.num_legs:
                    pools.append(demand[len(pools)] * mult * 0.5)
                if mult != 1.0 and not budget_on:
                    continue
                for i, daily in enumerate(demand):
                    pools[i] = min(daily * mult, max(0.0, pools[i]) + daily * mult * days)

        s.game_day += days
        s._update_date()

        # Landings. A chain of short hops can finish several times in one step.
        while True:
            arrived = [f for f in s.active_flights if f.arrive_day <= s.game_day]
            if not arrived:
                break
            s.active_flights = [f for f in s.active_flights if f.arrive_day > s.game_day]
            for flight in arrived:
                self._land(flight)
        if any(o.assigned_route and o.last_going is None for o in s.fleet):
            flying = {f.serial for f in s.active_flights}
            for o in s.fleet:
                if o.assigned_route and o.last_going is None and o.serial not in flying:
                    self._schedule_flight(o, s.get_route(o.assigned_route))

        # Standing costs.
        for route in s.routes:
            self._spend(self._route_fixed.get(route.id, 0.0) * days, route)
            if route.aircraft_ids:
                route.book(days=days)
        self._spend((self._parked_fixed + self._overhead
                     + s.loan * self.loan_rate() / 365.25) * days)

        self._drift_reputation(days)
        self._advance_research(days)
        self._watch_cash(days)
        if s.month != old_month or s.year != old_year:
            self._month_end(old_year, old_month)
        if s.year != old_year:
            self._new_year()

    def reputation_target(self) -> float:
        """Where reputation settles if nothing else happens."""
        s = self.state
        flying = [r for r in s.routes if r.aircraft_ids]
        if not flying:
            return 25.0
        fresh = sum(o.condition for o in s.fleet) / max(1, len(s.fleet))
        level = sum(r.price_level * len(r.aircraft_ids) for r in flying) / sum(
            len(r.aircraft_ids) for r in flying)
        target = 28 + 34 * fresh + min(22.0, 3.0 * math.sqrt(len(flying)))
        target -= 18 * max(0.0, level - 1.0)
        if 'cabin_crew' in s.completed_research:
            target += 6
        return max(5.0, min(100.0, target))

    def _drift_reputation(self, days: float):
        s = self.state
        s.reputation += (self.reputation_target() - s.reputation) * (1 - math.exp(-days / 300))

    def _advance_research(self, days: float):
        s = self.state
        if not s.active_research:
            return
        proj = next((p for p in RESEARCH_PROJECTS if p.id == s.active_research), None)
        if not proj:
            return
        s.research_progress_days += days
        if s.research_progress_days >= proj.duration_days:
            s.completed_research.append(s.active_research)
            s.active_research = None
            s.research_progress_days = 0.0
            self.touch()
            self._toast('research', f'Research complete: {proj.name}. {proj.effect_desc}.')

    def _watch_cash(self, days: float):
        s = self.state
        if s.cash >= 0:
            s.days_in_red = 0.0
            return
        if s.days_in_red == 0:
            ending = ('the state steps in and clears the overdraft' if s.difficulty == 'relaxed'
                      else 'the banks take over')
            self._alerts.append(
                f'{s.airline_name} is out of cash. You have {RECEIVERSHIP_DAYS} days to get back '
                f'above zero before {ending}. Sell or park aircraft, or borrow in Finance.')
        s.days_in_red += days
        if s.difficulty == 'relaxed' and s.days_in_red >= RECEIVERSHIP_DAYS:
            s.cash = economy.workhorse(s.year).cost_m * 1e6
            s.days_in_red = 0.0
            self._toast('goal', f'The state bails out {s.airline_name}: the overdraft is gone and '
                                f'you have ${int(s.cash):,} to start again.')

    def _month_end(self, year: int, month: int):
        s = self.state
        s.finance_history.append(FinancialRecord(
            year, month, s._period_revenue, s._period_costs,
            s._period_revenue - s._period_costs, s.cash))
        s._period_revenue = s._period_costs = 0.0

        weekly = 0.0
        for r in s.routes:
            if r.cur.get('days', 0) > 0:
                r.last = dict(r.cur)
                r.weekly_pax = int(r.cur.get('pax', 0.0) * 7 / r.cur['days'])
            else:
                r.last, r.weekly_pax = {}, 0
            r.cur = {}
            weekly += r.weekly_pax
            if r.auto_price and 'yield_management' in s.completed_research:
                r.price_level = self.best_price_level(r.stops, self.route_planes(r))
            r.ticket_price = economy.market_fare(r.distance_km, s.year) * r.price_level
        s.weekly_pax = int(weekly)

        share = {}
        for r in s.routes:
            if r.aircraft_ids:
                for a, b in zip(r.stops, r.stops[1:]):
                    share[rv.pair_key(a, b)] = self.market_share(a, b, r.price_level)
        biggest = max((r.weekly_pax for r in s.rivals if r.status == 'active'), default=0)
        strength = s.weekly_pax / max(1, biggest)
        world = economy.Climate([x for x in s.shocks if not x.get('own')], s.game_day, s.year)
        for kind, text in rv.monthly_turn(
                s.rivals, year=s.year, game_day=s.game_day, difficulty=s.difficulty,
                climate=world, player_share=share, player_strength=strength,
                player_hub=s.hub_code):
            self._toast(kind, text)

        for m in story.MILESTONES:
            if m.id in s.milestones_done:
                continue
            have, need = m.progress(s)
            if have >= need:
                s.milestones_done.append(m.id)
                prize = story.reward_cash(m, s.year)
                s.cash += prize
                s.reputation = min(100.0, s.reputation + 3)
                self._toast('goal', f'{m.title}! {m.hint}: done. Investors chip in ${int(prize):,}.')

        s.shocks = [x for x in s.shocks if s.game_day - x['day'] < x['days']]
        self._maybe_dilemma()
        self.touch()

    def _maybe_dilemma(self):
        s = self.state
        if s.pending_dilemma or s.game_day < s.next_dilemma_day:
            return
        ready = [d for d in story.DILEMMAS
                 if d.when(s) and s.game_day - s.dilemma_days.get(d.id, -1e9) > 365 * 12]
        s.next_dilemma_day = s.game_day + random.uniform(330, 760)
        if ready:
            s.pending_dilemma = random.choice(ready).id

    def _new_year(self):
        s = self.state
        for ev in history(s.difficulty):
            if ev.year == s.year and ev.year not in s._triggered_events:
                s._triggered_events.append(ev.year)
                s.shocks.append(event_shock(ev, s.game_day))
                s.events_log.append(f"📰 {s.year}: {ev.text}")
                self._alerts.append(f'{ev.text}\n{describe_event(ev)}')
        fresh = [a.name for a in AIRCRAFT_DB if a.year == s.year]
        if fresh:
            self._toast('market', f'New on the market: {", ".join(fresh)}.')


def history(difficulty: str) -> List:
    """The historical events, with the bad news halved on Relaxed."""
    if difficulty != 'relaxed':
        return HISTORICAL_EVENTS
    return [replace(ev, demand=ev.demand if ev.demand > 1 else (1 + ev.demand) / 2,
                    fuel=ev.fuel if ev.fuel < 1 else (1 + ev.fuel) / 2)
            for ev in HISTORICAL_EVENTS]


def event_shock(ev, day: float) -> Dict:
    return {'day': day, 'days': ev.days, 'demand': ev.demand, 'fuel': ev.fuel,
            'region': ev.region}


def describe_event(ev) -> str:
    """One line on what a historical event does to the business."""
    bits = []
    if ev.demand != 1.0:
        where = f' in {ev.region}' if ev.region else ''
        bits.append(f'Demand{where} {"up" if ev.demand > 1 else "down"} {abs(ev.demand - 1) * 100:.0f}%')
    if ev.fuel != 1.0:
        bits.append(f'fuel {"up" if ev.fuel > 1 else "down"} {abs(ev.fuel - 1) * 100:.0f}%')
    span = f'{ev.days} days' if ev.days < 60 else (
        f'{ev.days / 30:.0f} months' if ev.days < 700 else f'{ev.days / 365:.0f} years')
    line = ', '.join(bits)
    return f'{line[0].upper()}{line[1:]}, fading over about {span}.'


# ── Starting a game ───────────────────────────────────────────────────────────

_START_CASH = {'relaxed': 8.0, 'easy': 6.0, 'normal': 2.8, 'hard': 1.5, 'tycoon': 1.1}

_STARTERS = [
    (1920, 'benoist'), (1935, 'ford5at'), (1950, 'dc3'), (1960, 'dc6'), (1970, 'b707'),
    (1985, 'b737_200'), (2000, 'a320'), (2015, 'b737ng'), (2030, 'a320neo'), (9999, 'boeing_nma'),
]


def reachable_from(hub: str, ac: Aircraft) -> int:
    return sum(1 for c in CITIES if c.code != hub and in_range(ac, city_distance(hub, c.code)))


def starting_position(hub: str, year: int, difficulty: str) -> Tuple[Aircraft, int, int]:
    """(gift aircraft, starting cash, cities it can reach).

    Remote hubs get a longer-legged aircraft of the same era if the usual one
    could not reach at least three cities.
    """
    usual = get_aircraft(next(a for until, a in _STARTERS if year < until))
    pick = usual
    if reachable_from(hub, usual) < 3:
        options = [a for a in AIRCRAFT_DB
                   if on_sale(a, year) and a.category not in ('supersonic', 'future')
                   and list_price(a, year) <= 4 * list_price(usual, year)]
        options.append(usual)
        good = [a for a in options if reachable_from(hub, a) >= 3]
        # Smallest first: a big aircraft on a thin early route only burns money.
        if good:
            pick = min(good, key=lambda a: a.passengers)
        else:
            pick = max(options, key=lambda a: reachable_from(hub, a))
    cash = int(list_price(usual, year) * _START_CASH.get(difficulty, 2.8))
    return pick, cash, reachable_from(hub, pick)


def opening_outlook(hub: str, year: int, difficulty: str) -> Optional[Dict]:
    """The best first route from a hub, as airport_demand_info gives it."""
    s = new_game('', hub, year, difficulty)
    guide = GameEngine(s).airport_demand_info(hub, get_aircraft(s.fleet[0].ac_id))
    return guide[0] if guide[0]['profit'] is not None else None


def new_game(name: str, hub: str, start_year: int, difficulty: str,
             guide: bool = False) -> GameState:
    # Starting cash is a multiple of the starter aircraft's price, so 1903 pioneers
    # start small and 2000s operators get the capital their era demands.
    ac, cash, _ = starting_position(hub, start_year, difficulty)
    s = GameState(
        airline_name=name,
        hub_code=hub,
        difficulty=difficulty,
        start_year=start_year,
        year=start_year,
        cash=cash,
        reputation=45.0,
        guide='year' if guide else '',
        rivals=rv.make_roster(hub, start_year, difficulty),
    )
    # History already under way on day one (start in 1941 and there is a war on).
    for ev in history(difficulty):
        started = (ev.year - start_year) * 365.25
        if ev.year <= start_year:
            s._triggered_events.append(ev.year)
            if started + ev.days > 0:
                s.shocks.append(event_shock(ev, started))
    today = economy.Climate(s.shocks, 0.0, start_year)
    for r in s.rivals:
        if r.status == 'active':
            rv.operate(r, start_year, 0.0, today, {})
    s.fleet.append(OwnedAircraft(
        ac_id=ac.id, name=ac.name, serial=s.next_serial(), year_acquired=start_year,
        cabin_config={'economy': ac.passengers},
    ))
    s.reindex()
    s.events_log.append(f"🛫 {name} founded in {start_year} with hub at {hub}. Good luck!")
    return s
