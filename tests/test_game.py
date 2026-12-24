"""Headless checks of the simulation. Run with: python3 -m unittest discover tests"""
import dataclasses
import json
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import rivals as rv
import saves
import story
from data import AIRCRAFT_DB, CITIES, CITY_REGION, get_aircraft
from engine import (RECEIVERSHIP_DAYS, GameEngine, new_game, on_sale,
                    starting_position)


def fly(year=1960, hub='JFK', dest='ORD', difficulty='normal', rivals=True):
    random.seed(1)
    s = new_game('Test Air', hub, year, difficulty)
    if not rivals:
        s.rivals = []
    s.next_dilemma_day = 1e9
    e = GameEngine(s)
    if dest:
        e.open_route([hub, dest])
        e.assign_aircraft(s.fleet[0].serial, f'{hub}-{dest}')
    return s, e


def run(e, days, step=6.0):
    for _ in range(round(days * 24 / step)):
        e.tick(step)


class Flying(unittest.TestCase):
    def test_reassigned_aircraft_keeps_flying(self):
        s, e = fly()
        run(e, 5)
        e.open_route(['JFK', 'LHR'])
        e.assign_aircraft(1, 'JFK-LHR')
        before = s.total_pax
        run(e, 10)
        self.assertGreater(s.total_pax, before)
        self.assertEqual(s.active_flights[0].route_id, 'JFK-LHR')

    def test_unassign_then_assign_again(self):
        s, e = fly()
        run(e, 5)
        e.unassign_aircraft(1)
        run(e, 5)
        self.assertEqual(s.active_flights, [])
        e.assign_aircraft(1, 'JFK-ORD')
        run(e, 5)
        self.assertEqual(len(s.active_flights), 1)

    def test_multi_stop_route_flies_every_leg(self):
        s, e = fly(dest=None)
        e.open_route(['JFK', 'LHR', 'CAI'])
        e.assign_aircraft(1, 'JFK-LHR-CAI')
        seen = set()
        for _ in range(200):
            e.tick(3)
            seen |= {(f.leg_index, f.going) for f in s.active_flights}
        self.assertEqual(seen, {(0, True), (1, True), (0, False), (1, False)})

    def test_result_does_not_depend_on_game_speed(self):
        worth, rep = [], []
        for step in (0.3, 6.0, 48.0):
            s, e = fly()
            run(e, 120, step)
            worth.append(s.total_revenue)
            rep.append(s.reputation)
        self.assertLess(max(worth) / min(worth), 1.05)
        self.assertLess(max(rep) - min(rep), 1.0)


class Money(unittest.TestCase):
    def test_price_gouging_empties_the_aircraft(self):
        profit = {}
        for level in (1.0, 5.0):
            s, e = fly()
            r = s.routes[0]
            e.set_price(r.id, r.ticket_price * level)
            run(e, 90)
            profit[level] = r.stats()['profit']
        self.assertGreater(profit[1.0], 0)
        self.assertLess(profit[5.0], profit[1.0])

    def test_forecast_matches_what_happens(self):
        s, e = fly(rivals=False)
        guess = e.forecast(['JFK', 'ORD'], e.route_planes(s.routes[0]), 1.0)
        run(e, 91)
        real = s.routes[0].stats()
        self.assertAlmostEqual(real['revenue'] / guess['revenue'], 1.0, delta=0.1)
        self.assertAlmostEqual(real['cost'] / guess['cost'], 1.0, delta=0.1)

    def test_every_airliner_can_make_money_when_new(self):
        for ac in AIRCRAFT_DB:
            s = new_game('T', 'JFK', min(2050, ac.year), 'normal')
            s.rivals, s.shocks = [], []
            best = max(d['profit'] for d in GameEngine(s).airport_demand_info('JFK', ac)
                       if d['profit'] is not None)
            self.assertGreater(best, 0, ac.name)

    def test_shown_running_cost_is_what_is_charged(self):
        s, e = fly(year=2010, dest='LHR')
        ac = get_aircraft(s.fleet[0].ac_id)
        run(e, 91)
        self.assertAlmostEqual(s.routes[0].stats()['cost'] / e.monthly_cost(ac), 1.0, delta=0.25)

    def test_loans(self):
        s, e = fly()
        cash, room = s.cash, e.credit_limit()
        self.assertTrue(e.borrow(1e15)[0])
        self.assertAlmostEqual(s.cash, cash + room, delta=1)
        self.assertFalse(e.borrow(1)[0])
        worth = s.net_worth
        self.assertTrue(e.repay(1e15)[0])
        self.assertAlmostEqual(s.net_worth, worth, delta=1)
        self.assertEqual(s.loan, 0)

    def test_receivership_after_long_in_the_red(self):
        s, e = fly(dest=None)
        s.cash = -1e9
        first = e.tick(24)
        self.assertTrue(first['events'])
        self.assertFalse(first['bankrupt'])
        run(e, RECEIVERSHIP_DAYS)
        self.assertTrue(e.tick(1)['bankrupt'])

    def test_replacing_keeps_the_route(self):
        s, e = fly(year=1970)
        s.cash = 1e9
        ok, msg = e.replace_aircraft([1], get_aircraft('b747_100'))
        self.assertTrue(ok, msg)
        self.assertEqual([o.ac_id for o in s.fleet], ['b747_100'])
        self.assertEqual(s.fleet[0].assigned_route, 'JFK-ORD')
        self.assertEqual(s.routes[0].aircraft_ids, [s.fleet[0].serial])

    def test_auto_maintenance_keeps_aircraft_alive(self):
        s, e = fly()
        run(e, 365 * 12, 48)
        self.assertEqual(len(s.fleet), 1)
        self.assertGreater(s.fleet[0].condition, 0.4)


class World(unittest.TestCase):
    def test_history_moves_demand_and_fuel(self):
        s, e = fly(year=1972)
        run(e, 400, 48)
        self.assertGreater(e.climate.fuel, 2.0)
        self.assertLess(e.climate.world_demand, 0.85)
        s, e = fly(year=2019)
        run(e, 400, 48)
        self.assertLess(e.climate.world_demand, 0.2)
        run(e, 365 * 4, 48)
        self.assertGreater(e.climate.world_demand, 0.95)

    def test_starting_mid_war_there_is_a_war_on(self):
        self.assertLess(GameEngine(new_game('T', 'JFK', 1941, 'normal')).climate.world_demand, 0.6)

    def test_rivals_take_a_share(self):
        s, e = fly(hub='LHR', dest='JFK')
        s.rivals[0].pairs = {'JFK-LHR': 6}
        e.touch()
        e.tick(1)
        self.assertLess(e.market_share('LHR', 'JFK'), 0.9)
        self.assertGreater(e.market_share('LHR', 'JFK', 0.7), e.market_share('LHR', 'JFK', 1.3))

    def test_buying_a_rival_brings_its_aircraft(self):
        s, e = fly()
        r = next(x for x in s.rivals if x.status == 'active')
        planes, fleet = r.planes, len(s.fleet)
        s.cash = rv.buyout_price(r, s.year) + 1
        ok, msg = e.acquire_rival(r.id)
        self.assertTrue(ok, msg)
        self.assertEqual(len(s.fleet), fleet + planes)
        self.assertTrue(all(o.assigned_route for o in s.fleet))
        run(e, 30)

    def test_somebody_is_always_building_aircraft(self):
        for year in range(1914, 2051):
            self.assertTrue([a for a in AIRCRAFT_DB if on_sale(a, year)], year)

    def test_every_choice_can_be_made(self):
        for d in story.DILEMMAS:
            for i in range(len(d.choices)):
                s, e = fly()
                s.pending_dilemma = d.id
                self.assertNotIn(' aircraft', story.outcome_text(d.choices[i], 1e6))
                e.resolve_dilemma(i)
                run(e, 3)
                self.assertIsNone(s.pending_dilemma)

    def test_every_hub_has_a_way_to_start_by_1950(self):
        for c in CITIES:
            self.assertIn(c.code, CITY_REGION)
            for year in (1950, 1975, 2000, 2025, 2040):
                self.assertGreaterEqual(starting_position(c.code, year, 'normal')[2], 3, (c.code, year))


class Saves(unittest.TestCase):
    def test_round_trip(self):
        s, e = fly()
        run(e, 200, 24)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'x.json')
            saves.save(s, path)
            back = saves.load(path)
        self.assertEqual(dataclasses.asdict(back), dataclasses.asdict(s))
        run(GameEngine(back), 30)

    def _v1(self, **changes):
        d = {'airline_name': 'Old', 'hub_code': 'JFK', 'difficulty': 'normal', 'start_year': 1914,
             'year': 1915, 'month': 1, 'day': 5, 'game_day': 370.0, 'cash': 9000.0, 'reputation': 50.0,
             'fleet': [{'ac_id': 'benoist', 'name': 'Benoist XIV', 'serial': 1, 'year_acquired': 1914,
                        'hours_flown': 10, 'condition': 0.9, 'assigned_route': 'JFK-ORD', 'last_going': True,
                        'cabin_config': {'economy': 2}, 'is_budget': False}],
             'routes': [{'id': 'JFK-ORD', 'stops': ['JFK', 'ORD'], 'leg_distances': [1190.0],
                         'ticket_price': 222.0, 'aircraft_ids': [1], 'demand_pool': [5.0]}],
             'active_flights': [], 'finance_history': [], '_serial_counter': 2,
             '_triggered_events': [1914]}
        d.update(changes)
        return json.loads(json.dumps(d))

    def test_a_poor_airline_does_not_load_as_a_billionaire(self):
        self.assertEqual(saves.from_dict(self._v1()).cash, 9000.0)
        self.assertEqual(saves.from_dict(self._v1(cash=-50000.0)).cash, -50000.0)

    def test_first_format_in_millions_still_loads(self):
        d = self._v1(cash=12.5, active_flights=[{'serial': 1, 'revenue_m': 0.1}])
        self.assertEqual(saves.from_dict(d).cash, 12_500_000)

    def test_old_save_joins_the_new_world(self):
        s = saves.from_dict(self._v1())
        self.assertTrue(s.rivals)
        self.assertAlmostEqual(s.routes[0].price_level, 1.0, delta=0.05)
        e = GameEngine(s)
        self.assertLess(e.climate.world_demand, 0.7)        # 1915: there is a war on
        run(e, 30)
        self.assertGreater(s.total_pax, 0)


if __name__ == '__main__':
    unittest.main()
