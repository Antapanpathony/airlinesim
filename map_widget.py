"""Interactive world map canvas widget"""
import math
import tkinter as tk
from typing import Callable, Dict, List, Optional, Tuple

import story
from data import CITIES, CITY_DICT
from ui_theme import *
from world_outline import INLAND_WATER, LAND as LAND_RINGS

RIVAL_LINES = 14            # busiest routes shown per rival
ARC_STEPS = 40


def _unit_vector(lat: float, lon: float) -> Tuple[float, float, float]:
    p, l = math.radians(lat), math.radians(lon)
    return math.cos(p) * math.cos(l), math.cos(p) * math.sin(l), math.sin(p)


def great_circle(a: str, b: str, steps: int = ARC_STEPS) -> List[Tuple[float, float]]:
    """(lon, lat) points along the shortest path between two airports."""
    c1, c2 = CITY_DICT[a], CITY_DICT[b]
    v1, v2 = _unit_vector(c1.lat, c1.lon), _unit_vector(c2.lat, c2.lon)
    omega = math.acos(max(-1.0, min(1.0, sum(p * q for p, q in zip(v1, v2)))))
    if omega < 1e-4:
        return [(c1.lon, c1.lat), (c2.lon, c2.lat)]
    s = math.sin(omega)
    out = []
    for i in range(steps + 1):
        t = i / steps
        k1, k2 = math.sin((1 - t) * omega) / s, math.sin(t * omega) / s
        x, y, z = (k1 * p + k2 * q for p, q in zip(v1, v2))
        out.append((math.degrees(math.atan2(y, x)), math.degrees(math.asin(max(-1.0, min(1.0, z))))))
    return out


class WorldMap(tk.Canvas):
    """Zoomable, pannable world map with cities, routes and aircraft in flight.

    Drawn in three layers so that the 20-times-a-second part stays cheap:
      base   coastlines and grid, redrawn only when the view moves
      net    routes, rivals, cities and the goals card, when any of them change
      flight aircraft, every frame
    """

    def __init__(self, parent, game_state=None, on_city_click: Optional[Callable] = None, **kw):
        super().__init__(parent, bg=OCEAN, highlightthickness=0, **kw)
        self.game_state = game_state
        self.on_city_click = on_city_click
        self.show_rivals = True

        self._drag_start = None
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._zoom = 1.0
        self._hover_city: Optional[str] = None
        self._net_sig = None
        self._arcs: Dict[Tuple[str, str], List[Tuple[float, float]]] = {}

        self.bind('<Configure>', lambda e: self.after_idle(self.redraw))
        self.bind('<ButtonPress-1>', self._on_press)
        self.bind('<B1-Motion>', self._on_drag)
        self.bind('<ButtonRelease-1>', self._on_release)
        self.bind('<MouseWheel>', self._on_scroll)
        self.bind('<Button-4>', lambda e: self._zoom_at(e.x, e.y, 1.15))
        self.bind('<Button-5>', lambda e: self._zoom_at(e.x, e.y, 1 / 1.15))
        self.bind('<Motion>', self._on_motion)
        self.bind('<Leave>', lambda e: self._set_hover(None))

    # ── coordinate transforms ─────────────────────────────────────────────────

    def _view(self) -> Tuple[float, float, float, float]:
        """(kx, ox, ky, oy) so that x = lon*kx + ox and y = lat*ky + oy."""
        w = max(self.winfo_width(), 200)
        h = max(self.winfo_height(), 120)
        z = self._zoom
        kx, ky = w / 360 * z, -h / 180 * z
        return kx, w / 2 + self._pan_x, ky, h / 2 + self._pan_y

    def _ll_to_canvas(self, lat: float, lon: float) -> Tuple[float, float]:
        kx, ox, ky, oy = self._view()
        return lon * kx + ox, lat * ky + oy

    def _arc(self, a: str, b: str) -> List[Tuple[float, float]]:
        arc = self._arcs.get((a, b))
        if arc is None:
            arc = self._arcs[(a, b)] = great_circle(a, b)
        return arc

    # ── drawing ───────────────────────────────────────────────────────────────

    def redraw(self):
        """Redraw everything (after a pan, zoom or resize)."""
        self.delete('all')
        self._draw_base()
        self._net_sig = None
        self.refresh()

    def refresh(self):
        """Bring routes and aircraft up to date."""
        sig = self._signature()
        if sig != self._net_sig:
            self._net_sig = sig
            self.delete('net')
            self._draw_rivals()
            self._draw_routes()
            self._draw_cities()
            self._draw_goals()
        self.delete('flight')
        self._draw_flights()

    def _signature(self):
        s = self.game_state
        if not s:
            return self._hover_city
        # The month stands in for slow changes: profit colours, rivals, goals.
        return (self._hover_city, self.show_rivals, s.year, s.month, len(s.milestones_done),
                tuple((r.id, bool(r.aircraft_ids)) for r in s.routes))

    def _draw_base(self):
        w, h = self.winfo_width(), self.winfo_height()
        kx, ox, ky, oy = self._view()
        for lon in range(-180, 181, 30):
            x = lon * kx + ox
            self.create_line(x, 90 * ky + oy, x, -90 * ky + oy, fill='#0c2238')
        for lat in range(-60, 91, 30):
            y = lat * ky + oy
            self.create_line(-180 * kx + ox, y, 180 * kx + ox, y,
                             fill='#153550' if lat == 0 else '#0c2238')
        for rings, fill, line in ((LAND_RINGS, LAND, LAND2), (INLAND_WATER, OCEAN, LAND2)):
            for ring in rings:
                pts = [v * ky + oy if i & 1 else v * kx + ox for i, v in enumerate(ring)]
                xs, ys = pts[::2], pts[1::2]
                if max(xs) < 0 or min(xs) > w or max(ys) < 0 or min(ys) > h:
                    continue
                self.create_polygon(pts, fill=fill, outline=line)

    def _draw_arc(self, a: str, b: str, **kw):
        """Draw a great circle, split where it crosses the edge of the map."""
        kx, ox, ky, oy = self._view()
        runs: List[List[float]] = [[]]
        last = None
        for lon, lat in self._arc(a, b):
            if last is not None and abs(lon - last) > 180:
                runs.append([])
            runs[-1] += [lon * kx + ox, lat * ky + oy]
            last = lon
        for run in runs:
            if len(run) >= 4:
                self.create_line(*run, tags='net', **kw)

    def _draw_rivals(self):
        s = self.game_state
        if not s or not self.show_rivals:
            return
        for r in s.rivals:
            if r.status != 'active':
                continue
            busiest = sorted(r.pairs, key=lambda k: -r.pairs[k])[:RIVAL_LINES]
            for key in busiest:
                a, b = key.split('-')
                self._draw_arc(a, b, fill=lerp_color(OCEAN, r.color, 0.38), width=1)

    def _draw_routes(self):
        if not self.game_state:
            return
        for route in self.game_state.routes:
            flown = bool(route.aircraft_ids)
            stats = route.stats() if flown else None
            if not flown:
                color, width = ROUTE_C, 1
            else:
                color = RED if stats and stats['profit'] < 0 else ROUTE_A
                width = 2 if len(route.aircraft_ids) < 5 else 3
            kw = {'dash': (6, 4)} if not flown else {}
            for i in range(route.num_legs):
                self._draw_arc(route.stops[i], route.stops[i + 1], fill=color, width=width, **kw)

    def _draw_cities(self):
        s = self.game_state
        hub = s.hub_code if s else None
        served = {c for r in s.routes for c in r.stops} if s else set()
        rival_hubs = {r.hub: r for r in s.rivals if r.status == 'active'} if s and self.show_rivals else {}
        placed: List[Tuple[float, float]] = []

        # Most important first, so that they win the space for labels.
        def rank(c):
            return (c.code != self._hover_city, c.code != hub, c.code not in served, c.hub_tier)
        for city in sorted(CITIES, key=rank):
            x, y = self._ll_to_canvas(city.lat, city.lon)
            is_hub, is_hover = city.code == hub, city.code == self._hover_city
            if is_hub:
                r, fill, outline, ow = 7, GOLD, '#fff8e0', 2
                self.create_oval(x - 12, y - 12, x + 12, y + 12, outline='#8a6420', width=2, tags='net')
            elif city.code in served:
                r, fill, outline, ow = 5, ACCENT2, WHITE, 1
            elif city.code in rival_hubs:
                r, fill, outline, ow = 4, rival_hubs[city.code].color, OCEAN, 1
            else:
                r, fill, outline, ow = 3, TEXT2, MUTED, 1
            if is_hover:
                r, outline, ow = r + 2, WHITE, 2
            self.create_oval(x - r, y - r, x + r, y + r, fill=fill, outline=outline,
                             width=ow, tags='net')
            big = self._zoom >= 2 or city.hub_tier == 1
            if is_hub or is_hover or city.code in served or big:
                crowded = any(abs(x - px) < 30 and abs(y - py) < 13 for px, py in placed)
                if crowded and not (is_hub or is_hover):
                    continue
                placed.append((x, y))
                color = GOLD if is_hub else (WHITE if is_hover or city.code in served else TEXT2)
                text = f'{city.name} ({city.code})' if is_hover else city.code
                self.create_text(x, y - r - 3, text=text, fill=color, anchor='s', tags='net',
                                 font=('Helvetica', 9, 'bold' if is_hub or is_hover else 'normal'))

    def _draw_goals(self):
        """The next milestones, bottom left, so there is always something to aim for."""
        s = self.game_state
        h = self.winfo_height()
        goals = story.next_milestones(s) if s else []
        if not goals or h < 300:
            return
        height = 30 + 34 * len(goals)
        x0, y0 = 12, h - height - 12
        self.create_rectangle(x0, y0, x0 + 268, y0 + height, fill=BG2, outline=BORDER, tags='net')
        self.create_text(x0 + 12, y0 + 9, text='NEXT GOALS', fill=GOLD, anchor='nw',
                         font=('Helvetica', 9, 'bold'), tags='net')
        for i, m in enumerate(goals):
            y = y0 + 28 + i * 34
            have, need = m.progress(s)
            frac = max(0.0, min(1.0, have / need))
            self.create_text(x0 + 12, y, text=m.hint, fill=TEXT, anchor='nw',
                             font=('Helvetica', 9), tags='net')
            self.create_rectangle(x0 + 12, y + 18, x0 + 200, y + 23, fill=BG, outline='', tags='net')
            if frac > 0:
                self.create_rectangle(x0 + 12, y + 18, x0 + 12 + 188 * frac, y + 23,
                                      fill=GREEN, outline='', tags='net')
            self.create_text(x0 + 256, y + 20, text='+' + short_money(story.reward_cash(m, s.year)),
                             fill=GOLD, anchor='e', font=('Helvetica', 8), tags='net')

    def _draw_flights(self):
        """Draw each aircraft along its route, pointing the way it is going."""
        s = self.game_state
        if not s:
            return
        kx, ox, ky, oy = self._view()
        size = 7 if len(s.active_flights) < 120 else 5
        for f in s.active_flights:
            span = f.arrive_day - f.depart_day
            if span <= 0 or s.game_day < f.depart_day:
                continue                            # still boarding
            route = s.get_route(f.route_id)
            if not route:
                continue
            a, b = route.leg_pair(f.leg_index, f.going)
            arc = self._arc(a, b)
            pos = min(1.0, (s.game_day - f.depart_day) / span) * (len(arc) - 1)
            i = min(int(pos), len(arc) - 2)
            (lon1, lat1), (lon2, lat2) = arc[i], arc[i + 1]
            if abs(lon2 - lon1) > 180:              # crossing the date line
                lon2 += 360 if lon2 < lon1 else -360
            t = pos - i
            x = (lon1 + (lon2 - lon1) * t) * kx + ox
            y = (lat1 + (lat2 - lat1) * t) * ky + oy
            dx, dy = (lon2 - lon1) * kx, (lat2 - lat1) * ky
            d = math.hypot(dx, dy) or 1.0
            c, n = dx / d * size, dy / d * size
            shape = []
            for px, py in _PLANE_SHAPE:
                shape += [x + px * c - py * n, y + px * n + py * c]
            self.create_polygon(shape, fill=GOLD, outline=BG, tags='flight')

    # ── interaction ───────────────────────────────────────────────────────────

    def _on_press(self, event):
        self._drag_start = (event.x, event.y, self._pan_x, self._pan_y)

    def _on_drag(self, event):
        if self._drag_start:
            sx, sy, spx, spy = self._drag_start
            self._pan_x = spx + (event.x - sx)
            self._pan_y = spy + (event.y - sy)
            self.redraw()

    def _on_release(self, event):
        if self._drag_start:
            sx, sy = self._drag_start[:2]
            if math.hypot(event.x - sx, event.y - sy) < 5:      # a click, not a drag
                city = self._city_near(event.x, event.y)
                if city and self.on_city_click:
                    self._drag_start = None
                    self.on_city_click(city)
        self._drag_start = None

    def _city_near(self, x: float, y: float):
        best, best_dist = None, 15
        for city in CITIES:
            cx, cy = self._ll_to_canvas(city.lat, city.lon)
            d = math.hypot(x - cx, y - cy)
            if d < best_dist:
                best, best_dist = city, d
        return best

    def _on_motion(self, event):
        city = self._city_near(event.x, event.y)
        self._set_hover(city.code if city else None)

    def _set_hover(self, code: Optional[str]):
        if code != self._hover_city:
            self._hover_city = code
            self.config(cursor='hand2' if code else '')
            self.refresh()

    def _on_scroll(self, event):
        self._zoom_at(event.x, event.y, 1.15 if event.delta > 0 else 1 / 1.15)

    def _zoom_at(self, mx, my, factor):
        """Zoom, keeping the point under the mouse where it is."""
        new = max(1.0, min(10.0, self._zoom * factor))
        factor = new / self._zoom
        if factor == 1.0:
            return
        cx, cy = self.winfo_width() / 2, self.winfo_height() / 2
        self._pan_x = (self._pan_x - mx + cx) * factor + mx - cx
        self._pan_y = (self._pan_y - my + cy) * factor + my - cy
        self._zoom = new
        self.redraw()

    def zoom_centre(self, factor):
        self._zoom_at(self.winfo_width() / 2, self.winfo_height() / 2, factor)

    def reset_view(self):
        self._pan_x = self._pan_y = 0.0
        self._zoom = 1.0
        self.redraw()

    def toggle_rivals(self):
        self.show_rivals = not self.show_rivals
        self.refresh()


# Nose along +x; one unit is the drawing size.
_PLANE_SHAPE = [(1.2, 0), (0.7, 0.2), (0.25, 0.2), (-0.35, 1.05), (-0.6, 1.05), (-0.25, 0.2),
                (-0.8, 0.16), (-1.1, 0.5), (-1.25, 0.5), (-1.1, 0), (-1.25, -0.5), (-1.1, -0.5),
                (-0.8, -0.16), (-0.25, -0.2), (-0.6, -1.05), (-0.35, -1.05), (0.25, -0.2), (0.7, -0.2)]
