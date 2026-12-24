#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════╗
║          AIRLINE EMPIRE  ·  1900 – 2050              ║
║   Build your airline from biplane to hypersonic      ║
╚══════════════════════════════════════════════════════╝
"""
import os
import random
import sys
import time
import tkinter as tk
import traceback
from tkinter import messagebox, ttk

# Ensure local modules are importable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import guide
import saves
import story
from data import CITIES, CITY_DICT, get_aircraft
from engine import GameEngine, GameState, new_game, opening_outlook, starting_position
from map_widget import WorldMap
from panels import (EventsPanel, FinancePanel, FleetPanel, ResearchPanel, RivalsPanel,
                    RoutesPanel, confirm_send)
from ui_theme import *

APP_TITLE = 'Airline Empire  ·  1900 – 2050'
VERSION   = '2.0.1'

# ─────────────────────────────────────────────────────────────────────────────
# MAIN MENU SCREEN
# ─────────────────────────────────────────────────────────────────────────────
class MainMenuScreen(tk.Frame):
    def __init__(self, parent, on_new_game, on_load_game, on_quit, **kw):
        super().__init__(parent, bg=BG, **kw)
        self.on_new_game  = on_new_game
        self.on_load_game = on_load_game
        self.on_quit      = on_quit
        self._build()

    def _build(self):
        # Background canvas with animated sky
        self._canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        self._canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._canvas.bind('<Configure>', self._draw_bg)
        self.after(50, self._draw_bg)

        # Center container
        center = tk.Frame(self, bg='', bd=0)
        center.place(relx=0.5, rely=0.5, anchor='center')

        # Logo / title
        logo_frame = tk.Frame(center, bg=BG2, padx=40, pady=30,
                               relief='flat', bd=0)
        logo_frame.pack(pady=10)

        # Decorative banner
        tk.Label(logo_frame, text='✈  ✈  ✈',
                 fg=GOLD, bg=BG2, font=('Helvetica', 18)).pack()

        tk.Label(logo_frame, text='AIRLINE EMPIRE',
                 fg=WHITE, bg=BG2,
                 font=('Helvetica', 38, 'bold')).pack(pady=(6, 0))

        tk.Label(logo_frame, text='1900  ·  TO  ·  2050',
                 fg=ACCENT2, bg=BG2,
                 font=('Helvetica', 14, 'bold')).pack(pady=2)

        tk.Label(logo_frame,
                 text='Build your airline from a pioneer biplane\nto hypersonic jets and hydrogen giants.',
                 fg=TEXT2, bg=BG2,
                 font=('Helvetica', 11), justify='center').pack(pady=(12, 0))

        separator(logo_frame).pack(fill='x', pady=14)

        btns = tk.Frame(logo_frame, bg=BG2)
        btns.pack()
        self._make_btn(btns, '✈   NEW GAME', self.on_new_game, GOLD, BG, 24).pack(
            fill='x', pady=4)
        self._make_btn(btns, '📂   LOAD GAME', self.on_load_game, ACCENT, WHITE, 14).pack(
            fill='x', pady=4)
        self._make_btn(btns, '✖   QUIT', self.on_quit, '#2a1a1a', RED, 13).pack(
            fill='x', pady=4)

        tk.Label(logo_frame, text=f'v{VERSION}  —  Mind the rivals',
                 fg=MUTED, bg=BG2, font=('Helvetica', 8)).pack(pady=(14, 0))

    def _make_btn(self, parent, text, cmd, bg, fg, fs):
        return FlatButton(parent, text=text, command=cmd, bg=bg, fg=fg,
                         font=('Helvetica', fs, 'bold'), relief='flat', bd=0,
                         cursor='hand2', padx=30, pady=10,
                         activebackground=lerp_color(bg, WHITE, 0.2),
                         activeforeground=fg)

    def _draw_bg(self, event=None):
        c = self._canvas
        w = c.winfo_width() or 1400
        h = c.winfo_height() or 900
        c.delete('all')
        # Gradient sky
        steps = 30
        for i in range(steps):
            t = i / steps
            col = lerp_color('#040c1a', '#0d2a4a', t)
            y1 = int(i * h / steps)
            y2 = int((i+1) * h / steps)
            c.create_rectangle(0, y1, w, y2, fill=col, outline='')

        # Stars
        random.seed(42)
        for _ in range(200):
            sx = random.randint(0, w)
            sy = random.randint(0, int(h * 0.7))
            br = random.random()
            col = lerp_color('#1a3a60', WHITE, br * 0.7)
            r = 1 if br < 0.7 else 2
            c.create_oval(sx-r, sy-r, sx+r, sy+r, fill=col, outline='')

        # Horizon glow
        for i in range(20):
            t = i / 20
            col = lerp_color('#0a1e3a', '#1a4a7a', t)
            yh = int(h * 0.55 + i * 3)
            c.create_line(0, yh, w, yh, fill=col, width=3)

        # Silhouette of airplane
        self._draw_plane(c, w*0.15, h*0.35, scale=1.4)
        self._draw_plane(c, w*0.78, h*0.28, scale=0.8)
        self._draw_plane(c, w*0.52, h*0.18, scale=0.5)

    def _draw_plane(self, c, cx, cy, scale=1.0):
        s = scale
        col = '#1a3550'
        # Fuselage
        c.create_oval(cx-40*s, cy-6*s, cx+40*s, cy+6*s, fill=col, outline='')
        # Wings
        c.create_polygon(
            cx-5*s, cy,  cx+10*s, cy-3*s,
            cx+5*s, cy-20*s,  cx-20*s, cy,
            fill=col, outline='')
        c.create_polygon(
            cx-5*s, cy,  cx+10*s, cy+3*s,
            cx+5*s, cy+20*s,  cx-20*s, cy,
            fill=col, outline='')
        # Tail
        c.create_polygon(
            cx+30*s, cy,  cx+50*s, cy-12*s,
            cx+50*s, cy,
            fill=col, outline='')


# ─────────────────────────────────────────────────────────────────────────────
# SETUP SCREEN
# ─────────────────────────────────────────────────────────────────────────────
class SetupScreen(tk.Frame):
    def __init__(self, parent, on_start, on_back, **kw):
        super().__init__(parent, bg=BG, **kw)
        self.on_start = on_start
        self.on_back  = on_back
        self._build()

    def _build(self):
        FlatButton(self, text='← Back', command=self.on_back,
                  bg=BG2, fg=TEXT2, font=('Helvetica',10), relief='flat',
                  cursor='hand2', padx=10, pady=5).pack(anchor='nw', padx=10, pady=10)

        center = tk.Frame(self, bg=BG2, padx=40, pady=30)
        center.place(relx=0.5, rely=0.5, anchor='center')

        tk.Label(center, text='FOUND YOUR AIRLINE', fg=GOLD, bg=BG2,
                 font=('Helvetica', 22, 'bold')).pack(pady=(0, 20))

        fields = tk.Frame(center, bg=BG2)
        fields.pack()

        def row(lbl, widget_fn, row_i):
            tk.Label(fields, text=lbl, fg=TEXT2, bg=BG2,
                     font=('Helvetica', 11), width=18, anchor='e').grid(
                     row=row_i, column=0, padx=(0,10), pady=8, sticky='e')
            w = widget_fn(fields)
            w.grid(row=row_i, column=1, sticky='ew', pady=8)
            return w

        # Airline name
        self._name_var = tk.StringVar(value='Eagle Air')
        row('Airline Name:', lambda p: tk.Entry(p, textvariable=self._name_var,
            bg=BG3, fg=TEXT, font=('Helvetica',12), relief='flat',
            insertbackground=TEXT, width=22), 0)

        # Start year
        self._year_var = tk.IntVar(value=1960)
        yr_frame = lambda p: self._make_year_frame(p)
        row('Starting Year:', yr_frame, 1)

        # Hub city — show full names, store full string, extract code on start
        _hub_choices = sorted(
            [f'{c.code} — {c.name}, {c.country}' for c in CITIES]
        )
        _default_hub = next(
            (s for s in _hub_choices if s.startswith('JFK')), _hub_choices[0]
        )
        self._hub_var = tk.StringVar(value=_default_hub)
        hub_cb = lambda p: ttk.Combobox(p, textvariable=self._hub_var,
                                         values=_hub_choices,
                                         state='readonly', width=32,
                                         font=('Helvetica', 10))
        row('Hub Airport:', hub_cb, 2)

        # Difficulty
        self._diff_var = tk.StringVar(value='normal')
        diff_frame = lambda p: self._make_diff_frame(p)
        row('Difficulty:', diff_frame, 3)

        self._guide_var = tk.BooleanVar(value=True)
        tk.Checkbutton(center, text='Guide me through the first year', variable=self._guide_var,
                       bg=BG2, fg=TEXT, selectcolor=BG3, activebackground=BG2, activeforeground=WHITE,
                       font=('Helvetica', 11), highlightthickness=0, cursor='hand2').pack(pady=(8, 0))
        self._brief_lbl = tk.Label(center, text='', fg=TEXT, bg=BG2, font=('Helvetica', 10),
                                   justify='center', height=5, wraplength=500)
        self._brief_lbl.pack(pady=(8, 0))
        for var in (self._year_var, self._hub_var, self._diff_var):
            var.trace_add('write', self._update_brief)

        separator(center).pack(fill='x', pady=16)

        # Start button
        self._start_btn = FlatButton(center, text='✈   LAUNCH AIRLINE',
                  command=self._on_start_click,
                  bg=GOLD, fg=BG, font=('Helvetica',15,'bold'),
                  relief='flat', cursor='hand2', padx=30, pady=12,
                  activebackground='#f0c060', activeforeground=BG)
        self._start_btn.pack(fill='x')
        self._update_brief()

    def _make_year_frame(self, parent):
        f = tk.Frame(parent, bg=BG2)
        self._year_scale = tk.Scale(f, variable=self._year_var,
                                     from_=1903, to=2040, orient='horizontal',
                                     length=220, bg=BG2, fg=TEXT, troughcolor=BG3,
                                     highlightthickness=0, font=('Helvetica',9),
                                     activebackground=ACCENT, sliderrelief='flat')
        self._year_scale.pack(side='left')
        self._year_lbl = tk.Label(f, text='1960', fg=GOLD, bg=BG2,
                                   font=('Helvetica',13,'bold'), width=5)
        self._year_lbl.pack(side='left', padx=6)
        return f

    def _make_diff_frame(self, parent):
        f = tk.Frame(parent, bg=BG2)
        diffs = [('relaxed', 'Relaxed', GOLD), ('easy', 'Easy', GREEN), ('normal', 'Normal', ACCENT2),
                 ('hard', 'Hard', ORANGE), ('tycoon', 'Tycoon', RED)]
        for val, label, color in diffs:
            btn = tk.Radiobutton(f, text=label, variable=self._diff_var, value=val,
                                  bg=BG2, fg=color, activebackground=BG2,
                                  activeforeground=color,
                                  selectcolor=BG3, font=('Helvetica',10,'bold'),
                                  indicatoron=True, cursor='hand2')
            btn.pack(side='left', padx=6)
        return f

    def _hub_code(self):
        return self._hub_var.get()[:3]

    _DIFF_NOTES = {
        'relaxed': 'Relaxed: small rivals, milder crises, and you cannot go bankrupt.',
        'easy': 'Easy: smaller rivals, cheap loans and plenty of cash.',
        'normal': 'Normal: rivals at full size. Six months in the red ends the game.',
        'hard': 'Hard: bigger rivals, thinner margins, dearer loans.',
        'tycoon': 'Tycoon: one aircraft, pocket money and no mercy.',
    }

    def _update_brief(self, *_):
        """Say what this start really gives you before you commit to it."""
        year = self._year_var.get()
        self._year_lbl.config(text=str(year))
        ac, cash, reach = starting_position(self._hub_code(), year, self._diff_var.get())
        hub = CITY_DICT[self._hub_code()].name
        if reach == 0:
            self._brief_lbl.config(fg=RED, text=(
                f'In {year} no aircraft can reach another city from {hub}. '
                'Pick a later year or a less lonely hub.'))
        else:
            best = opening_outlook(self._hub_code(), year, self._diff_var.get())
            good = best and best['profit'] > 0
            tip = (f'Best first route: {CITY_DICT[best["dest"]].name}, about {short_money(best["profit"])} a month.'
                   if good else 'Too few people fly from here yet for any route to pay. Brave.')
            self._brief_lbl.config(fg=TEXT if good else ORANGE, text=(
                f'You start with one {ac.name}, {money_str(cash)} in cash '
                f'and {reach} {"city" if reach == 1 else "cities"} in range of {hub}.\n{tip}\n{self._DIFF_NOTES[self._diff_var.get()]}'))
        self._start_btn.config(state='normal' if reach else 'disabled')

    def _on_start_click(self):
        name = self._name_var.get().strip()
        if not name:
            messagebox.showwarning('Missing Name', 'Please enter an airline name.', parent=self)
            return
        self.on_start(name, self._hub_code(), self._year_var.get(), self._diff_var.get(),
                      self._guide_var.get())


# ─────────────────────────────────────────────────────────────────────────────
# GAME SCREEN
# ─────────────────────────────────────────────────────────────────────────────
# Game-speed levels: game-hours per real-second
#  0=paused, 1x=6h/s (1 day≈4s), 2x=24h/s (1 day=1s),
#  4x=96h/s (fast-forward), 8x=384h/s, 16x=960h/s (a year in 9 seconds)
_SPEED_GH = [0, 6, 24, 96, 384, 960]
_SPEED_LABELS = ['⏸', '1×', '2×', '4×', '8×', '16×']


class GameScreen(tk.Frame):
    def __init__(self, parent, state: GameState, engine: GameEngine, on_menu, **kw):
        super().__init__(parent, bg=BG, **kw)
        self.state  = state
        self.engine = engine
        self.on_menu = on_menu
        self._active_tab = 'map'
        # A guided game starts paused, so there is time to read the first step.
        fresh = state.guide and state.game_day == 0
        self._speed_idx = 0 if fresh else 1
        self._last_tick = time.time()
        self._loop_id   = None
        self._popup_open = False
        self._failures  = 0          # frames in a row that raised an error
        self._reported  = set()      # errors already printed
        self._resume_idx = 1         # speed that Space goes back to
        self._panel_tick = 0
        self._ticker = []            # (kind, text) waiting for their turn on screen
        self._ticker_until = 0.0
        self._step = None            # what the guide suggests now
        self._guide_day = -1e9       # game day and clock time of its last look
        self._guide_time = 0.0
        self._autosaved_year = state.year
        self._build()
        self.refresh_all()
        self._bind_keys()
        self._start_loop()

    def _build(self):
        # ── Top bar ──────────────────────────────────────────────────────────
        self._topbar = tk.Frame(self, bg=BG2, height=54)
        self._topbar.pack(fill='x', side='top')
        self._topbar.pack_propagate(False)
        self._build_topbar()

        # ── Bottom bar ───────────────────────────────────────────────────────
        self._botbar = tk.Frame(self, bg=BG, height=40)
        self._botbar.pack(fill='x', side='bottom')
        self._botbar.pack_propagate(False)
        self._build_botbar()

        # ── Main area ────────────────────────────────────────────────────────
        main = tk.Frame(self, bg=BG)
        main.pack(fill='both', expand=True, side='top')

        # Left sidebar
        self._sidebar = tk.Frame(main, bg=BG2, width=120)
        self._sidebar.pack(side='left', fill='y')
        self._sidebar.pack_propagate(False)
        self._build_sidebar()

        # Content area, with room for the guide above it
        right = tk.Frame(main, bg=BG2)
        right.pack(side='left', fill='both', expand=True)
        self._build_guide(right)
        self._content = tk.Frame(right, bg=BG2)
        self._content.pack(side='top', fill='both', expand=True)

        self._panels = {}
        self._build_panels()
        self._show_tab('map')

    # ── Top bar ───────────────────────────────────────────────────────────────
    def _build_topbar(self):
        tb = self._topbar

        # Airline name / logo
        left = tk.Frame(tb, bg=BG2)
        left.pack(side='left', padx=14, pady=6)

        self._airline_lbl = tk.Label(left, text='', fg=WHITE, bg=BG2,
                                      font=('Helvetica', 16, 'bold'))
        self._airline_lbl.pack(anchor='w')
        self._hub_lbl = tk.Label(left, text='', fg=TEXT2, bg=BG2,
                                  font=('Helvetica', 9))
        self._hub_lbl.pack(anchor='w')

        # Stats
        stats_frame = tk.Frame(tb, bg=BG2)
        stats_frame.pack(side='left', fill='y', padx=20)

        self._stat_lbls = {}
        for col, (label, key, fg) in enumerate([
            ('DATE',      'year',   ACCENT2),
            ('CASH',      'cash',   GOLD),
            ('PROFIT/MO', 'profit', GREEN),
            ('FLEET',     'fleet',  TEXT),
            ('ROUTES',    'routes', TEXT),
            ('WORLD RANK','rank',   GOLD),
            ('REPUTATION','rep',    GREEN),
            ('DEMAND',    'demand', TEXT),
            ('FUEL PRICE','fuel',   TEXT),
        ]):
            cell = tk.Frame(stats_frame, bg=BG2)
            cell.grid(row=0, column=col, padx=11)
            tk.Label(cell, text=label, fg=MUTED, bg=BG2,
                     font=('Helvetica',7,'bold')).pack()
            lbl = tk.Label(cell, text='—', fg=fg, bg=BG2,
                           font=('Helvetica',12,'bold'))
            lbl.pack()
            self._stat_lbls[key] = lbl

        # Right: buttons
        right = tk.Frame(tb, bg=BG2)
        right.pack(side='right', padx=10, pady=8)
        self._guide_btn = FlatButton(right, text='💡 Guide', command=self._toggle_guide,
                                     bg=BG3, fg=TEXT2, font=('Helvetica', 9), padx=8, pady=4)
        self._guide_btn.pack(side='left', padx=2)
        FlatButton(right, text='💾 Save', command=self._save,
                  bg=BG3, fg=TEXT2, font=('Helvetica',9), relief='flat',
                  cursor='hand2', padx=8, pady=4).pack(side='left', padx=2)
        FlatButton(right, text='🏠 Menu', command=self._leave,
                  bg=BG3, fg=TEXT2, font=('Helvetica',9), relief='flat',
                  cursor='hand2', padx=8, pady=4).pack(side='left', padx=2)

    def _update_topbar(self):
        s = self.state
        hub_city = CITY_DICT.get(s.hub_code)
        hub_name = f'{hub_city.name}, {hub_city.country}' if hub_city else s.hub_code
        self._airline_lbl.config(text=f'✈  {s.airline_name}')
        self._hub_lbl.config(text=f'Hub: {s.hub_code} · {hub_name}')

        self._stat_lbls['year'].config(text=s.date_str())
        self._stat_lbls['cash'].config(
            text=money_str(s.cash) if abs(s.cash) < 1e10 else short_money(s.cash),
            fg=GOLD if s.cash >= 0 else RED)
        last = s.finance_history[-1].profit if s.finance_history else 0.0
        self._stat_lbls['profit'].config(text=short_money(last), fg=GREEN if last >= 0 else RED)
        rivals = [r for r in s.rivals if r.status == 'active']
        rank = 1 + sum(1 for r in rivals if r.weekly_pax > s.weekly_pax)
        self._stat_lbls['rank'].config(text=f'{rank} of {len(rivals) + 1}')
        climate = self.engine.climate
        self._stat_lbls['demand'].config(
            text=f'{climate.world_demand*100:.0f}%',
            fg=RED if climate.world_demand < 0.85 else GREEN if climate.world_demand > 1.05 else TEXT)
        self._stat_lbls['fuel'].config(
            text=f'{climate.fuel*100:.0f}%',
            fg=RED if climate.fuel > 1.2 else GREEN if climate.fuel < 0.95 else TEXT)
        self._stat_lbls['fleet'].config(text=str(len(s.fleet)))
        self._stat_lbls['routes'].config(text=str(len(s.routes)))
        self._stat_lbls['rep'].config(
            text=f'{s.reputation:.0f}%',
            fg=GREEN if s.reputation >= 60 else (ORANGE if s.reputation >= 30 else RED))

    # ── Sidebar ───────────────────────────────────────────────────────────────
    def _build_sidebar(self):
        sb = self._sidebar
        tk.Label(sb, text='', bg=BG2, height=1).pack()

        nav_items = [
            ('map',      '🗺',  'Map'),
            ('fleet',    '✈',   'Fleet'),
            ('routes',   '↔',   'Routes'),
            ('rivals',   '🏁',  'Rivals'),
            ('finance',  '💰',  'Finance'),
            ('research', '🔬',  'Research'),
            ('events',   '📰',  'News'),
        ]
        self._nav_btns = {}
        for tab_id, icon, label in nav_items:
            btn = FlatButton(sb,
                text=f'{icon}\n{label}',
                command=lambda t=tab_id: self._show_tab(t),
                bg=BG2, fg=TEXT2,
                font=('Helvetica', 9, 'bold'),
                relief='flat', bd=0, cursor='hand2',
                padx=10, pady=10, width=9,
                activebackground=HOVER, activeforeground=WHITE)
            btn.pack(fill='x', pady=1, padx=4)
            self._nav_btns[tab_id] = btn

    def _show_tab(self, tab_id: str):
        self._active_tab = tab_id
        for tid, btn in self._nav_btns.items():
            if tid == tab_id:
                btn.config(bg=SEL, fg=GOLD)
            else:
                btn.config(bg=BG2, fg=TEXT2)

        for tid, panel in self._panels.items():
            if tid == tab_id:
                panel.pack(fill='both', expand=True)
            else:
                panel.pack_forget()

        self._refresh_panel(tab_id)

    def _refresh_panel(self, tab_id):
        panel = self._panels.get(tab_id)
        if panel and hasattr(panel, 'refresh'):
            panel.refresh()

    # ── Panels ────────────────────────────────────────────────────────────────
    def _build_panels(self):
        cont = self._content

        # Map panel
        map_outer = tk.Frame(cont, bg=BG2)
        self._map_widget = WorldMap(map_outer, game_state=self.state,
                                     on_city_click=self._on_map_city_click)
        self._map_widget.pack(fill='both', expand=True)
        tools = tk.Frame(map_outer, bg=BG2)
        tools.place(relx=1.0, x=-12, y=12, anchor='ne')
        for text, cmd in (('+', lambda: self._map_widget.zoom_centre(1.4)),
                          ('−', lambda: self._map_widget.zoom_centre(1 / 1.4)),
                          ('Whole world', self._map_widget.reset_view),
                          ('Rivals on/off', self._map_widget.toggle_rivals)):
            icon_btn(tools, text, cmd, color=BG3, fg=TEXT, font=F_SMALL, padx=9, pady=4).pack(
                side='left', padx=1, pady=1)
        self._panels['map'] = map_outer

        # Fleet panel
        fleet_panel = FleetPanel(cont, self.state, self.engine,
                                  refresh_cb=self.refresh_all)
        self._panels['fleet'] = fleet_panel

        # Routes panel
        routes_panel = RoutesPanel(cont, self.state, self.engine,
                                    on_map_refresh=self._refresh_map,
                                    refresh_cb=self.refresh_all)
        self._panels['routes'] = routes_panel

        # Finance panel
        self._panels['rivals'] = RivalsPanel(cont, self.state, self.engine,
                                             refresh_cb=self.refresh_all)
        finance_panel = FinancePanel(cont, self.state, self.engine, refresh_cb=self.refresh_all)
        self._panels['finance'] = finance_panel

        # Research panel
        research_panel = ResearchPanel(cont, self.state, self.engine,
                                        refresh_cb=self.refresh_all)
        self._panels['research'] = research_panel

        # Events panel
        events_panel = EventsPanel(cont, self.state)
        self._panels['events'] = events_panel

    def _on_map_city_click(self, city):
        """When user clicks a city on the map, show airport demand popup."""
        self._show_airport_popup(city)

    def _show_airport_popup(self, city):
        """Airport guide: what a chosen aircraft type would earn from here."""
        s, eng = self.state, self.engine
        popup = tk.Toplevel(self)
        popup.withdraw()
        popup.title(f'{city.name} Airport')
        popup.configure(bg=BG2)
        popup.transient(self.winfo_toplevel())

        tiers = {1: 'Mega Hub ★★★', 2: 'Major Hub ★★', 3: 'Regional ★'}
        tk.Label(popup, text=f'✈  {city.name}, {city.country}  ({city.code})',
                 fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(padx=16, pady=(12, 2))
        tk.Label(popup, text=f'{tiers.get(city.hub_tier, "—")}  ·  Population: {city.population_m:.1f}M',
                 fg=TEXT2, bg=BG2, font=F_SMALL).pack(padx=16, pady=(0, 6))

        # Types you own, parked ones first
        parked = {}
        for o in s.fleet:
            parked.setdefault(o.ac_id, 0)
            parked[o.ac_id] += o.assigned_route is None
        types = sorted(parked, key=lambda i: (-parked[i], -get_aircraft(i).year))
        labels = {f'{get_aircraft(i).name}  ({parked[i]} parked)': i for i in types}
        pick = tk.Frame(popup, bg=BG2)
        pick.pack(fill='x', padx=14)
        type_var = tk.StringVar(value=next(iter(labels), ''))
        if labels:
            tk.Label(pick, text='Show profit for:', fg=TEXT2, bg=BG2, font=F_SMALL).pack(side='left')
            box = ttk.Combobox(pick, textvariable=type_var, values=list(labels), width=38,
                               state='readonly', font=F_SMALL)
            box.pack(side='left', padx=6)
            box.bind('<<ComboboxSelected>>', lambda e: fill())

        btn_row = tk.Frame(popup, bg=BG2)
        btn_row.pack(side='bottom', pady=(4, 12))
        status_lbl = tk.Label(popup, text='Pick a destination. Profit is for one aircraft at the going rate.',
                              fg=TEXT2, bg=BG2, font=F_SMALL)
        status_lbl.pack(side='bottom', pady=(4, 0))

        frm = tk.Frame(popup, bg=BG2)
        frm.pack(fill='both', expand=True, padx=12, pady=6)
        cols = ('dest', 'dist', 'demand', 'rivals', 'profit', 'status')
        tree = ttk.Treeview(frm, columns=cols, show='headings', selectmode='browse', height=14)
        for col, hdr, w in [('dest', 'Destination', 190), ('dist', 'Distance', 85),
                            ('demand', 'Travellers/Day', 105), ('rivals', 'Rivals', 60),
                            ('profit', 'Profit/Mo', 95), ('status', 'Route', 80)]:
            tree.heading(col, text=hdr)
            tree.column(col, width=w, anchor='center')
        tree.column('dest', anchor='w')
        sb = ttk.Scrollbar(frm, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        tree.pack(side='left', fill='both', expand=True)

        def chosen_type():
            ac_id = labels.get(type_var.get())
            return get_aircraft(ac_id) if ac_id else None

        def fill():
            rows = []
            for d in eng.airport_demand_info(city.code, chosen_type()):
                profit = short_money(d['profit']) if d['profit'] is not None else (
                    'too far' if not d['in_range'] else '—')
                tag = ('open' if d['has_route'] else 'far' if not d['in_range'] else
                       'good' if (d['profit'] or 0) > 0 else 'none')
                rows.append((d['dest'], (d['dest_name'], f"{d['dist_km']:,.0f}km",
                                         f"{d['daily_demand']:,}", len(d['rivals']) or '—', profit,
                                         '✅ Open' if d['has_route'] else '—'), tag))
            sync_tree(tree, rows)
        for tag, color in (('open', ACCENT2), ('good', TEXT), ('none', TEXT2), ('far', MUTED)):
            tree.tag_configure(tag, foreground=color)
        fill()
        tree.selection_set(tree.get_children()[0])

        def open_route(assign):
            sel = tree.selection()
            if not sel:
                return
            dest = sel[0]
            route = next((r for r in s.routes if r.stops in ([city.code, dest], [dest, city.code])), None)
            if route is None:
                ok, msg = eng.open_route([city.code, dest])
                if not ok:
                    status_lbl.config(text=f'⚠ {msg}', fg=ORANGE)
                    return
                route = s.routes[-1]
            elif not assign:
                status_lbl.config(text='That route is already open', fg=ORANGE)
                return
            text = f'✅ Opened {city.name} to {CITY_DICT[dest].name}. It needs an aircraft.'
            if assign:
                ac = chosen_type()
                plane = next((o for o in s.fleet if ac and o.ac_id == ac.id and not o.assigned_route), None)
                if plane is None:
                    text = '⚠ The route is open, but none of these aircraft are parked. Buy one in Fleet.'
                else:
                    if confirm_send(popup, eng, route, [plane.serial]) == 0:
                        self.refresh_all()
                        fill()
                        return
                    ok, msg = eng.assign_aircraft(plane.serial, route.id)
                    text = (f'✅ {plane.name} now flies {city.name} to {CITY_DICT[dest].name}'
                            if ok else f'⚠ {msg}')
            status_lbl.config(text=text, fg=GREEN if text.startswith('✅') else ORANGE)
            self.refresh_all()
            fill()

        icon_btn(btn_row, '✈  Open Route and Send Aircraft', lambda: open_route(True),
                 color=GREEN, font=F_SMALL).pack(side='left', padx=4)
        icon_btn(btn_row, 'Open Route Only', lambda: open_route(False),
                 color=ACCENT, font=F_SMALL).pack(side='left', padx=4)
        icon_btn(btn_row, 'Close', popup.destroy, color='#3a3a3a', font=F_SMALL).pack(side='left', padx=4)
        tree.bind('<Double-Button-1>', lambda e: open_route(True) if tree.identify_row(e.y) else None)
        popup.bind('<<Cancel>>', lambda e: popup.destroy())
        show_dialog(popup, self, width=680, height=520)

    def _refresh_map(self):
        self._map_widget.refresh()

    # ── Bottom bar ────────────────────────────────────────────────────────────
    def _build_botbar(self):
        bb = self._botbar

        self._status_lbl = tk.Label(bb, text='', fg=TEXT2, bg=BG,
                                     font=('Helvetica', 9), anchor='w')
        self._status_lbl.pack(side='left', padx=12, fill='y')

        # Speed controls
        speed_frame = tk.Frame(bb, bg=BG)
        speed_frame.pack(side='right', padx=4, pady=5)
        tk.Label(speed_frame, text='SPACE pauses   SPEED:', fg=MUTED, bg=BG,
                 font=('Helvetica', 8)).pack(side='left', padx=(0, 3))
        self._speed_btns = []
        for i, lbl in enumerate(_SPEED_LABELS):
            btn = FlatButton(speed_frame, text=lbl,
                            command=lambda idx=i: self._set_speed(idx),
                            bg=BG3, fg=TEXT2,
                            font=('Helvetica', 10, 'bold'),
                            relief='flat', bd=0, cursor='hand2',
                            padx=9, pady=2,
                            activebackground=HOVER, activeforeground=WHITE)
            btn.pack(side='left', padx=1)
            self._speed_btns.append(btn)
        self._update_speed_btns()

    def _set_status(self, msg: str, color=TEXT2):
        self._status_lbl.config(text=msg, fg=color)

    # ── Guide ─────────────────────────────────────────────────────────────────
    def _build_guide(self, parent):
        self._guide_bar = tk.Frame(parent, bg=BG3, height=74, highlightthickness=1,
                                   highlightbackground=GOLD)
        self._guide_bar.pack_propagate(False)       # a fixed height, so the map never jumps
        hide = FlatButton(self._guide_bar, text='Turn Off', command=self._toggle_guide,
                          bg=BG3, fg=TEXT2, font=F_SMALL, padx=8, pady=5)
        hide.pack(side='right', padx=(0, 10))
        self._guide_do = FlatButton(self._guide_bar, text='', command=self._do_step, bg=GREEN,
                                    fg=WHITE, font=('Helvetica', 11, 'bold'), padx=16, pady=8)
        words = tk.Frame(self._guide_bar, bg=BG3)
        words.pack(side='left', fill='both', expand=True, padx=14, pady=7)
        self._guide_title = tk.Label(words, fg=GOLD, bg=BG3, font=('Helvetica', 11, 'bold'), anchor='w')
        self._guide_title.pack(fill='x')
        self._guide_text = tk.Label(words, fg=TEXT, bg=BG3, font=('Helvetica', 10), anchor='nw',
                                    justify='left')
        self._guide_text.pack(fill='both', expand=True)
        self._guide_text.bind('<Configure>', lambda e: self._guide_text.config(wraplength=max(200, e.width - 6)))

    def _toggle_guide(self):
        s = self.state
        young = s.game_day < guide.FIRST_YEAR_DAYS
        s.guide = '' if s.guide else ('year' if young else 'always')
        self._refresh_guide()

    def _refresh_guide(self):
        """Look at the airline again and show the step that helps most now."""
        on = bool(self.state.guide)
        self._guide_btn.config(fg=GOLD if on else TEXT2)
        self._guide_day, self._guide_time = self.state.game_day, time.time()
        if not on:
            self._step = None
            self._guide_bar.pack_forget()
            return
        step = self._step = guide.next_step(self.engine, self._speed_idx)
        self._guide_title.config(text=f'💡  {step.title}')
        self._guide_text.config(text=step.text)
        if step.button:
            self._guide_do.config(text=step.button)
            self._guide_do.pack(side='right', padx=10)
        else:
            self._guide_do.pack_forget()
        if not self._guide_bar.winfo_manager():
            self._guide_bar.pack(side='top', fill='x', padx=8, pady=(8, 0), before=self._content)

    def _do_step(self):
        step = self._step
        if not step:
            return
        if step.speed:
            self._set_speed(step.speed)
        if step.act:
            ok, msg = step.act()
            self._set_status(msg, GREEN if ok else ORANGE)
            self._ticker_until = time.time() + 3
        self.refresh_all()

    # ── Speed controls ────────────────────────────────────────────────────────
    def _set_speed(self, idx: int):
        if idx > 0:
            self._resume_idx = idx
        self._speed_idx = idx
        self._update_speed_btns()
        self._refresh_guide()

    def _bind_keys(self):
        """Space pauses, 1-5 set the speed, letters switch tabs."""
        top = self.winfo_toplevel()
        keys = {'<space>': lambda: self._set_speed(0 if self._speed_idx else self._resume_idx)}
        for i in range(1, len(_SPEED_GH)):
            keys[f'<Key-{i}>'] = lambda i=i: self._set_speed(i)
        for key, tab in (('m', 'map'), ('f', 'fleet'), ('r', 'routes'), ('v', 'rivals'),
                         ('b', 'finance'), ('t', 'research'), ('n', 'events')):
            keys[key] = lambda t=tab: self._show_tab(t)

        def guard(action):
            def run(event):
                # Not while a dialog is up or the player is typing. Tk hands over a
                # bare string for widgets it made itself, like a dropdown list.
                if isinstance(event.widget, str):
                    return None
                typing = isinstance(event.widget, (tk.Entry, tk.Spinbox, tk.Text, ttk.Combobox))
                if event.widget.winfo_toplevel() is top and not typing and not self._popup_open:
                    action()
                    return 'break'
                return None
            return run
        self._bound = [(seq, top.bind(seq, guard(action))) for seq, action in keys.items()]

    def _update_speed_btns(self):
        for i, btn in enumerate(self._speed_btns):
            if i == self._speed_idx:
                btn.config(bg=ACCENT, fg=WHITE)
            else:
                btn.config(bg=BG3, fg=TEXT2)

    # ── Real-time game loop ───────────────────────────────────────────────────
    def _start_loop(self):
        self._last_tick = time.time()
        self._game_loop()

    def _game_loop(self):
        """Run one frame and book the next, whatever happened in this one."""
        if not self.winfo_exists():
            return
        try:
            carry_on = self._frame()
            self._failures = 0
        except Exception:
            carry_on = self._frame_failed()
        if carry_on:
            self._loop_id = self.after(50, self._game_loop)

    def _frame_failed(self) -> bool:
        """Report an error without letting it stop the game clock for good.

        A one-off is shrugged off. If it keeps happening the game pauses, so that a
        broken frame cannot go on changing the airline, and the player can save.
        """
        try:
            if not self.winfo_exists():
                return False
        except tk.TclError:                 # the whole window is gone
            return False
        kind, error, trace = sys.exc_info()
        where = traceback.extract_tb(trace)[-1]
        if (kind, where.filename, where.lineno) not in self._reported:
            self._reported.add((kind, where.filename, where.lineno))
            self._root().report_callback_exception(kind, error, trace)
        self._popup_open = False
        self._failures += 1
        text = f'Something went wrong ({kind.__name__}). The game carries on; details are in the terminal.'
        if self._failures >= 3 and self._speed_idx:
            self._speed_idx = 0
            self._update_speed_btns()
            text = f'The game paused after an error ({kind.__name__}). Save now; details are in the terminal.'
        if self._failures <= 3:
            self._set_status(text, RED)
            self._ticker_until = time.time() + 15
        return True

    def _frame(self) -> bool:
        """Advance the clock and refresh the screen. False once this screen is done with."""
        now = time.time()
        dt_real = min(now - self._last_tick, 0.5)  # cap at 0.5s to avoid huge jumps
        self._last_tick = now

        # Hold the clock while a dialog is open, so nobody decides against the clock.
        held = self._popup_open or dialog_open(self)
        delta_hours = 0.0 if held else dt_real * _SPEED_GH[self._speed_idx]

        if delta_hours > 0:
            result = self.engine.tick(delta_hours)
            self._ticker += result['toasts']
            if result['bankrupt']:
                self._game_over()
                return False
            if result['events']:
                self._show_events_popup(result['events'])
            if self.state.pending_dilemma:
                self._show_dilemma()
            if self.state.year > 2050 and not self.state.finished:
                self._show_finale()
            if not self.winfo_exists():
                return False
            if self.state.year != self._autosaved_year:
                self._autosaved_year = self.state.year
                self._autosave()

            self._update_topbar()
            if self._active_tab == 'map':
                self._refresh_map()
            # Refresh the active panel every ~1s so data stays current.
            self._panel_tick += 1
            if self._panel_tick >= 20:
                self._panel_tick = 0
                self._refresh_panel(self._active_tab)
        self._run_ticker()
        # The guide looks again every game week, but never more than once a second.
        if (self.state.guide and self.state.game_day - self._guide_day >= 7
                and time.time() - self._guide_time > 1.0):
            self._refresh_guide()
        return True

    _TICKER_COLORS = {'warn': ORANGE, 'war': ORANGE, 'goal': GOLD, 'research': ACCENT2,
                      'rival': TEXT, 'market': TEXT}

    def _run_ticker(self):
        """Show queued news one line at a time, then fall back to the status line."""
        now = time.time()
        if self._ticker and now > self._ticker_until:
            # At high speed news outruns the reader: keep the latest few.
            del self._ticker[:-4]
            kind, text = self._ticker.pop(0)
            self._set_status(text, self._TICKER_COLORS.get(kind, TEXT))
            self._ticker_until = now + (4.0 if len(self._ticker) < 2 else 2.0)
        elif now > self._ticker_until:
            s = self.state
            self._set_status(f'In service: {sum(1 for o in s.fleet if o.assigned_route)} of {len(s.fleet)} aircraft  |  '
                             f'Pax carried: {pax_str(s.total_pax)}  |  '
                             f'Net worth: {short_money(s.net_worth)}')

    def _game_over(self):
        self._set_speed(0)
        self._popup_open = True
        s = self.state
        messagebox.showerror('RECEIVERSHIP',
            f'The banks have taken the keys. {s.airline_name} flew from {s.start_year} to {s.year} '
            f'and carried {pax_str(s.total_pax)} passengers.\n\nGame over.', parent=self)
        self.on_menu()

    def _show_finale(self):
        s = self.state
        s.finished = True
        self._popup_open = True
        rivals = [r for r in s.rivals if r.status == 'active']
        rank = 1 + sum(1 for r in rivals if r.weekly_pax > s.weekly_pax)
        messagebox.showinfo('2050',
            f'You have guided {s.airline_name} through aviation history!\n\n'
            f'Passengers carried: {pax_str(s.total_pax)}\n'
            f'Net worth: {money_str(s.net_worth)}\n'
            f'World rank: {rank} of {len(rivals) + 1}\n'
            f'Goals reached: {len(s.milestones_done)} of {len(story.MILESTONES)}\n\n'
            'You can keep flying for as long as you like.', parent=self)
        self._popup_open = False

    def _show_dilemma(self):
        """Put a decision on the desk. Closing the window does not make it go away."""
        d = story.DILEMMA_BY_ID.get(self.state.pending_dilemma)
        if not d:
            self.state.pending_dilemma = None
            return
        self._popup_open = True
        unit = self.engine.dilemma_unit()
        popup = tk.Toplevel(self)
        popup.withdraw()
        popup.title('A decision, please')
        popup.configure(bg=BG2)
        popup.transient(self.winfo_toplevel())
        popup.protocol('WM_DELETE_WINDOW', lambda: None)
        tk.Label(popup, text=d.title, fg=GOLD, bg=BG2, font=('Helvetica', 16, 'bold')).pack(pady=(18, 6))
        tk.Label(popup, text=d.text, fg=TEXT, bg=BG2, font=F_BODY, wraplength=460,
                 justify='left').pack(padx=24, pady=(0, 10))

        def choose(i):
            self.engine.resolve_dilemma(i)
            popup.destroy()

        for i, c in enumerate(d.choices):
            FlatButton(popup, text=c.label, command=lambda i=i: choose(i), bg=ACCENT, fg=WHITE,
                       font=('Helvetica', 11, 'bold'), padx=16, pady=7).pack(fill='x', padx=24, pady=(6, 0))
            tk.Label(popup, text=story.outcome_text(c, unit), fg=TEXT2, bg=BG2, font=F_SMALL,
                     wraplength=460).pack(padx=24, pady=(2, 4))
        tk.Frame(popup, bg=BG2, height=12).pack()
        show_dialog(popup, self)
        self.wait_window(popup)
        if self.winfo_exists():
            self._popup_open = False
            self.refresh_all()

    def _show_events_popup(self, events):
        self._popup_open = True
        prev_speed = self._speed_idx
        self._speed_idx = 0
        self._update_speed_btns()

        popup = tk.Toplevel(self)
        popup.withdraw()
        popup.title('Breaking News')
        popup.configure(bg=BG2)
        popup.transient(self.winfo_toplevel())

        tk.Label(popup, text='📰  BREAKING NEWS', fg=GOLD, bg=BG2,
                 font=('Helvetica', 16, 'bold')).pack(pady=(20, 10))
        for ev in events:
            tk.Label(popup, text=ev, fg=TEXT, bg=BG2, font=('Helvetica', 11), wraplength=460,
                     justify='center').pack(padx=30, pady=4)

        FlatButton(popup, text='Continue', command=popup.destroy,
                   bg=ACCENT, fg=WHITE, font=('Helvetica', 11, 'bold'),
                   padx=20, pady=6).pack(pady=16)
        popup.bind('<Return>', lambda e: popup.destroy())
        popup.bind('<space>', lambda e: popup.destroy())
        popup.bind('<<Cancel>>', lambda e: popup.destroy())
        show_dialog(popup, self)
        self.wait_window(popup)
        # However the window was closed, the clock goes back to where it was.
        if self.winfo_exists():
            self._speed_idx = prev_speed
            self._update_speed_btns()
            self._popup_open = False

    # ── Refresh ───────────────────────────────────────────────────────────────
    def refresh_all(self):
        self._refresh_guide()
        self._update_topbar()
        self._refresh_map()
        if self._active_tab != 'map':
            self._refresh_panel(self._active_tab)

    def destroy(self):
        if self._loop_id:
            self.after_cancel(self._loop_id)
        for seq, func in self._bound:
            self.winfo_toplevel().unbind(seq, func)
        super().destroy()

    # ── Save/Load ─────────────────────────────────────────────────────────────
    def _save(self):
        try:
            saves.save(self.state)
            self._set_status('Game saved.', GREEN)
            self._ticker_until = time.time() + 3
        except OSError as e:
            messagebox.showerror('Save Error', str(e), parent=self)

    def _autosave(self):
        try:
            saves.save(self.state, saves.AUTOSAVE_FILE)
        except OSError:
            pass                                # a full disk should not stop the game

    def _leave(self):
        self._autosave()
        self.on_menu()


# ─────────────────────────────────────────────────────────────────────────────
# APPLICATION ROOT
# ─────────────────────────────────────────────────────────────────────────────
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry('1400x860')
        self.minsize(1240, 700)
        self.configure(bg=BG)
        apply_theme(self)
        self.protocol('WM_DELETE_WINDOW', self._quit)

        try:
            self.iconbitmap('')  # clear default icon
        except Exception:
            pass

        self._current_screen = None
        self._state  = None
        self._engine = None

        self._show_menu()

    def _quit(self):
        if isinstance(self._current_screen, GameScreen):
            self._current_screen._autosave()
        self.quit()

    def _clear(self):
        if self._current_screen:
            self._current_screen.destroy()
            self._current_screen = None

    def _show_menu(self):
        self._clear()
        scr = MainMenuScreen(self,
                              on_new_game=self._show_setup,
                              on_load_game=self._load_game,
                              on_quit=self._quit)
        scr.pack(fill='both', expand=True)
        self._current_screen = scr

    def _show_setup(self):
        self._clear()
        scr = SetupScreen(self, on_start=self._start_game, on_back=self._show_menu)
        scr.pack(fill='both', expand=True)
        self._current_screen = scr

    def _start_game(self, name: str, hub: str, year: int, difficulty: str, guided: bool = False):
        self._state  = new_game(name, hub, year, difficulty, guide=guided)
        self._engine = GameEngine(self._state)
        self._show_game()

    def _show_game(self):
        self._clear()
        scr = GameScreen(self, self._state, self._engine, on_menu=self._show_menu)
        scr.pack(fill='both', expand=True)
        self._current_screen = scr

    def _load_game(self):
        found = saves.available()
        if not found:
            messagebox.showinfo('No Save', 'No saved game found.', parent=self)
        elif len(found) == 1:
            self._load_file(found[0]['path'])
        else:
            self._pick_save(found)

    def _pick_save(self, found):
        dlg = tk.Toplevel(self)
        dlg.withdraw()
        dlg.title('Load Game')
        dlg.configure(bg=BG2)
        dlg.transient(self)
        tk.Label(dlg, text='WHICH GAME?', fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(padx=40, pady=(16, 8))
        for info in found:
            kind = 'Autosave' if info['path'] == saves.AUTOSAVE_FILE else 'Your save'
            when = time.strftime('%d %b %H:%M', time.localtime(info['when']))
            text = (f'{kind}, {when}\n{info["name"]} in {info["year"]}: '
                    f'{info["fleet"]} aircraft, {short_money(info["cash"])}')
            icon_btn(dlg, text, lambda p=info['path']: (dlg.destroy(), self._load_file(p)),
                     color=ACCENT, justify='left').pack(fill='x', padx=20, pady=4)
        icon_btn(dlg, 'Cancel', dlg.destroy, color='#3a3a3a').pack(fill='x', padx=20, pady=(4, 16))
        dlg.bind('<<Cancel>>', lambda e: dlg.destroy())
        show_dialog(dlg, self)

    def _load_file(self, path):
        try:
            self._state = saves.load(path)
        except (OSError, ValueError, KeyError, TypeError) as e:
            messagebox.showerror('Load Error', f'Could not load save file:\n{e}', parent=self)
            return
        self._engine = GameEngine(self._state)
        self._show_game()


def main():
    app = App()
    app.mainloop()


if __name__ == '__main__':
    main()
