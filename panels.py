"""Game panels: Fleet, Routes, Rivals, Finance, Events, Research"""
import tkinter as tk
from tkinter import ttk, messagebox

import economy
import rivals as rv
from data import AIRCRAFT_DB, CITY_DICT, CITIES, get_aircraft, in_range
from engine import (GameEngine, HISTORICAL_EVENTS, RESEARCH_PROJECTS, CABIN_MULTIPLIERS,
                    CABIN_DISPLAY_NAMES, CABIN_SEAT_SIZES, list_price, on_sale,
                    production_end, resale_value)
from ui_theme import *

def confirm_send(parent, engine: GameEngine, route, serials) -> int:
    """How many of these aircraft to send to `route`.

    Asks only when the route is too thin for all of them; otherwise everyone goes.
    """
    crowd = engine.overfill(route.stops, serials)
    if crowd is None:
        return len(serials)
    keep, loss = crowd
    n, here = len(serials), len(route.aircraft_ids)
    answer = [0]
    dlg = tk.Toplevel(parent)
    dlg.withdraw()
    dlg.title('Too Many Aircraft')
    dlg.configure(bg=BG2)
    dlg.transient(parent.winfo_toplevel())
    if here + keep == 0:
        text = (f'{route.id} has too few passengers for even one of these aircraft. '
                f'It would lose about {short_money(loss)} a month.')
    else:
        room = here + keep
        now = '' if here == 0 else f' {here} {"is" if here == 1 else "are"} flying it now.'
        text = (f'{route.id} has passengers for about {room} aircraft like this.{now} '
                f'Sending {n} would cost you about '
                f'{short_money(loss)} a month, because they would share the same passengers.')
    tk.Label(dlg, text='⚠  That route is about to be overfilled', fg=ORANGE, bg=BG2,
             font=F_SUBHEAD).pack(padx=24, pady=(16, 6))
    tk.Label(dlg, text=text + '\n\nA route of its own usually earns an aircraft more.', fg=TEXT, bg=BG2,
             font=F_BODY, wraplength=430, justify='left').pack(padx=24, pady=(0, 10))

    def pick(k):
        answer[0] = k
        dlg.destroy()

    row = tk.Frame(dlg, bg=BG2)
    row.pack(pady=(0, 16))
    if keep:
        icon_btn(row, f'Send Only {keep}', lambda: pick(keep), color=GREEN, font=F_SMALL).pack(side='left', padx=4)
    icon_btn(row, 'Send Anyway' if n == 1 else f'Send All {n}', lambda: pick(n),
             color='#5a1a1a', font=F_SMALL).pack(side='left', padx=4)
    icon_btn(row, 'Keep Parked' if n == 1 else 'Cancel', dlg.destroy, color='#3a3a3a',
             font=F_SMALL).pack(side='left', padx=4)
    dlg.bind('<<Cancel>>', lambda e: dlg.destroy())
    show_dialog(dlg, parent)
    dlg.wait_window()
    return answer[0]


# ─────────────────────────────────────────────────────────────────────────────
# FLEET PANEL
# ─────────────────────────────────────────────────────────────────────────────
class FleetPanel(tk.Frame):
    def __init__(self, parent, state, engine: GameEngine, refresh_cb=None, **kw):
        super().__init__(parent, bg=BG2, **kw)
        self.state = state
        self.engine = engine
        self.refresh_cb = refresh_cb
        self._hidden_aircraft: set = set()   # aircraft ids hidden from the market
        self._show_hidden = False
        self._selected_ac = None
        self._build()

    def _build(self):
        # Left: owned aircraft (packed LAST so expand=True doesn't steal space from fixed-width right panels)
        left = tk.Frame(self, bg=BG2)

        tk.Label(left, text='YOUR FLEET', fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(
            anchor='w', padx=12, pady=(10, 4))

        cols = ('name','type','cabin','range','condition','route','age')
        self._fleet_tree = ttk.Treeview(left, columns=cols, show='headings',
                                         selectmode='extended', style='Treeview')
        hdrs = [('name','Aircraft',150),('type','Class',58),
                ('cabin','Cabin Layout',98),('range','Range',72),
                ('condition','Cond.',46),('route','Route',82),('age','Age',34)]
        for col, hdr, w in hdrs:
            self._fleet_tree.heading(col, text=hdr)
            self._fleet_tree.column(col, width=w, anchor='center')
        self._fleet_tree.column('name', anchor='w')

        # Buttons must be packed with side='bottom' BEFORE the tree claims all space
        rows = tk.Frame(left, bg=BG2)
        rows.pack(side='bottom', fill='x', padx=8, pady=4)
        for actions in (
            [('✈  Assign to Route', self._assign_route, ACCENT),
             ('⬛  Take off Route', self._remove_route, '#1a3050'),
             ('🪑  Cabin', self._configure_cabin, '#1a4a2a'),
             ('💛  Budget', self._toggle_budget, '#4a3a00')],
            [('🔧  Overhaul', self._overhaul, '#1a4a2a'),
             ('🔁  Replace with Market Pick', self._replace, ACCENT),
             ('💰  Sell', self._sell_aircraft, '#5a1a1a'),
             ('☑  Select Same Type', self._select_same, '#1a3050')],
        ):
            row = tk.Frame(rows, bg=BG2)
            row.pack(fill='x', pady=1)
            for text, cmd, color in actions:
                icon_btn(row, text, cmd, color=color, font=F_SMALL, padx=9).pack(side='left', padx=2)
        self._auto_btn = icon_btn(rows, '', self._toggle_auto, color=BG3, font=F_SMALL, padx=9)
        self._auto_btn.pack(anchor='w', padx=2, pady=(3, 0))
        tk.Label(rows, text='Shift-click or Ctrl-click to pick several aircraft at once.',
                 fg=MUTED, bg=BG2, font=F_SMALL).pack(anchor='w', padx=2)

        sb = ttk.Scrollbar(left, orient='vertical', command=self._fleet_tree.yview)
        self._fleet_tree.configure(yscrollcommand=sb.set)
        self._fleet_tree.pack(side='left', fill='both', expand=True, padx=(8,0), pady=4)
        sb.pack(side='left', fill='y', pady=4)

        # Detail card (packed first so it anchors to the far right)
        self._detail = tk.Frame(self, bg=BG3, width=220)
        self._detail.pack(side='right', fill='y', padx=(2,8), pady=8)
        self._detail.pack_propagate(False)
        self._detail_lbl = tk.Label(self._detail, text='Select an aircraft\nto view details',
                                     fg=TEXT2, bg=BG3, font=F_SMALL, justify='left',
                                     wraplength=200)
        self._detail_lbl.pack(padx=10, pady=10, anchor='nw')
        self._buy_btns = {}
        buy_row = tk.Frame(self._detail, bg=BG3)
        buy_row.pack(padx=8, pady=4, fill='x')
        for n in (1, 5, 20):
            b = icon_btn(buy_row, f'Buy {n}', lambda n=n: self._buy_aircraft(n),
                         color=GREEN, font=F_SMALL, padx=6)
            b.pack(side='left', expand=True, fill='x', padx=2)
            self._buy_btns[n] = b
        self._update_buy_btns()

        # Right: marketplace (packed before left so it claims its fixed width first)
        right = tk.Frame(self, bg=BG2, width=492)
        right.pack(side='right', fill='both', padx=(2, 0))
        right.pack_propagate(False)

        tk.Label(right, text='AIRCRAFT MARKET', fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(
            anchor='w', padx=12, pady=(10, 2))

        # Filter row
        filt = tk.Frame(right, bg=BG2)
        filt.pack(fill='x', padx=8, pady=2)
        tk.Label(filt, text='Class:', fg=TEXT2, bg=BG2, font=F_SMALL).pack(side='left')
        self._cat_var = tk.StringVar(value='All')
        cats = ttk.Combobox(filt, textvariable=self._cat_var, width=12,
                             values=['All','pioneer','regional','narrow','wide','supersonic','future'],
                             state='readonly', font=F_SMALL)
        cats.pack(side='left', padx=4)
        cats.bind('<<ComboboxSelected>>', lambda e: self._populate_market())
        self._hide_btn = icon_btn(filt, '🙈 Hide', self._hide_selected,
                                  color='#3a3a3a', font=F_SMALL, padx=6, pady=2)
        self._hide_btn.pack(side='left', padx=(8, 2))
        self._show_hidden_btn = icon_btn(filt, 'Show Hidden', self._toggle_show_hidden,
                                         color=MUTED, font=F_SMALL, padx=6, pady=2)
        self._show_hidden_btn.pack(side='left', padx=2)

        cols2 = ('name','year','pax','range','speed','cost')
        self._market_tree = ttk.Treeview(right, columns=cols2, show='headings',
                                          selectmode='browse', style='Treeview')
        hdrs2 = [('name','Aircraft',160),('year','Avail.',45),
                 ('pax','Seats',45),('range','Range',75),
                 ('speed','Speed',75),('cost','Cost',65)]
        for col, hdr, w in hdrs2:
            self._market_tree.heading(col, text=hdr)
            self._market_tree.column(col, width=w, anchor='center')
        self._market_tree.column('name', anchor='w')
        self._market_tree.bind('<<TreeviewSelect>>', self._on_market_select)
        for button in ('<Button-2>', '<Button-3>'):      # macOS calls the right button 2
            self._market_tree.bind(button, self._on_market_right_click)

        sb2 = ttk.Scrollbar(right, orient='vertical', command=self._market_tree.yview)
        self._market_tree.configure(yscrollcommand=sb2.set)
        self._market_tree.pack(side='left', fill='both', expand=True, padx=(8,0), pady=4)
        sb2.pack(side='left', fill='y', pady=4)

        # Pack left LAST so expand=True only consumes remaining space after right panels claimed theirs
        left.pack(side='left', fill='both', expand=True, padx=(0, 2))

        self.refresh()

    def refresh(self):
        self._populate_fleet()
        self._populate_market()
        self._show_details()
        on = self.state.auto_overhaul
        self._auto_btn.config(text=f'🔧  Auto-maintenance: {"ON" if on else "OFF"}',
                              fg=GREEN if on else TEXT2)

    def _populate_fleet(self):
        _short = {'economy': 'E', 'premium_economy': 'P', 'business': 'B',
                  'first': 'F', 'supersonic_first': 'S'}
        rows = []
        for owned in self.state.fleet:
            ac = get_aircraft(owned.ac_id)
            # Cabin layout summary: e.g. "💛 E320 / B24 / F8" (💛 = budget mode)
            cabin = owned.cabin_config or {'economy': ac.passengers}
            cabin_str = ' / '.join(f'{_short.get(cls, "?")}{seats}'
                                   for cls, seats in cabin.items() if seats > 0) or '—'
            if owned.is_budget:
                cabin_str = '💛 ' + cabin_str
            tag = ('idle' if not owned.assigned_route else
                   'good' if owned.condition > 0.4 else 'warn' if owned.condition > 0.2 else 'bad')
            rows.append((owned.serial, (
                owned.name, ac.category, cabin_str,
                f'{ac.range_km:,}km' if ac.range_km > 0 else 'Orbital',
                f'{owned.condition*100:.0f}%', owned.assigned_route or 'parked',
                self.state.year - owned.year_acquired), tag))
        sync_tree(self._fleet_tree, rows)
        self._fleet_tree.tag_configure('good', foreground=TEXT)
        self._fleet_tree.tag_configure('idle', foreground=GOLD)
        self._fleet_tree.tag_configure('warn', foreground=ORANGE)
        self._fleet_tree.tag_configure('bad',  foreground=RED)

    def _hide_selected(self):
        sel = self._market_tree.selection()
        if sel:
            self._hidden_aircraft.add(sel[0])
            self._populate_market()

    def _toggle_show_hidden(self):
        self._show_hidden = not self._show_hidden
        self._show_hidden_btn.config(
            text='Hide Hidden' if self._show_hidden else 'Show Hidden',
            bg=ACCENT if self._show_hidden else MUTED)
        self._populate_market()

    def _on_market_right_click(self, event):
        row = self._market_tree.identify_row(event.y)
        if not row:
            return
        self._market_tree.selection_set(row)
        menu = tk.Menu(self, tearoff=0, bg=BG2, fg=TEXT,
                       activebackground=SEL, activeforeground=WHITE)
        if row in self._hidden_aircraft:
            menu.add_command(label='Unhide aircraft',
                             command=lambda: (self._hidden_aircraft.discard(row),
                                              self._populate_market()))
        else:
            menu.add_command(label='Hide aircraft',
                             command=lambda: (self._hidden_aircraft.add(row),
                                              self._populate_market()))
        menu.tk_popup(event.x_root, event.y_root)

    def _populate_market(self):
        cat_filter = self._cat_var.get()
        year = self.state.year
        rows = []
        for ac in sorted(AIRCRAFT_DB, key=lambda a: (a.year > year, a.year if a.year > year else -a.year)):
            if cat_filter != 'All' and ac.category != cat_filter:
                continue
            # Out of production, or too far off to plan for
            if production_end(ac) < year or ac.year > year + 12:
                continue
            hidden = ac.id in self._hidden_aircraft
            if hidden and not self._show_hidden:
                continue
            avail = ac.year <= year
            price = list_price(ac, year)
            tag = ('hidden' if hidden else 'future' if not avail else
                   'avail' if price <= self.state.cash else 'dear')
            speed_str = f'M{ac.speed_kmh/1225:.1f}' if ac.speed_kmh > 1200 else f'{ac.speed_kmh}km/h'
            rows.append((ac.id, (
                ac.name, '✓' if avail else ac.year, ac.passengers,
                f'{ac.range_km:,}km' if ac.range_km > 0 else 'Orbital',
                speed_str, short_money(price)), tag))
        sync_tree(self._market_tree, rows)
        self._market_tree.tag_configure('avail',  foreground=TEXT)
        self._market_tree.tag_configure('dear',   foreground='#b0705f')
        self._market_tree.tag_configure('future', foreground=MUTED)
        self._market_tree.tag_configure('hidden', foreground='#5a3a5a')

    def _on_market_select(self, event):
        sel = self._market_tree.selection()
        if sel:
            self._selected_ac = get_aircraft(sel[0])
            self._best_for = None
            self._show_details()

    def _show_details(self):
        ac = self._selected_ac
        self._update_buy_btns()
        if not ac:
            return
        year = self.state.year
        avail = ac.year <= year
        fuel_icons = {'jet':'⛽','avgas':'🛢','hydrogen':'💧','electric':'⚡','saf':'🌱','methane':'🔥'}
        fuel_icon = fuel_icons.get(ac.fuel_type, '⛽')
        speed_str = f'Mach {ac.speed_kmh/1225:.1f}' if ac.speed_kmh > 1200 else f'{ac.speed_kmh} km/h'
        range_str = 'Suborbital' if ac.range_km <= 0 else f'{ac.range_km:,} km'
        status = '✅ On sale' if avail else f'🔒 Available {ac.year}'
        # The forecast is the slow part, so only redo it once a month.
        stamp = (ac.id, year, self.state.month)
        if getattr(self, '_best_for', None) != stamp:
            self._best_for = stamp
            best = self.engine.airport_demand_info(self.state.hub_code, ac)[0] if avail else None
            self._best_text = ''
            if best and best['profit'] is not None:
                self._best_text = (f'\n📈  Best from {self.state.hub_code}: {best["dest"]}\n'
                                   f'     about {short_money(best["profit"])}/month\n')
        details = (
            f'{ac.name}\n{"─" * 18}\n'
            f'🏭  {ac.manufacturer}\n'
            f'📅  {ac.year} · {status}\n\n'
            f'👥  {ac.passengers} passengers\n'
            f'📏  {range_str}\n'
            f'💨  {speed_str}\n'
            f'{fuel_icon}  {ac.fuel_type.title()} propulsion\n\n'
            f'💰  {money_str(list_price(ac, max(year, ac.year)))}\n'
            f'🔧  {short_money(self.engine.monthly_cost(ac))}/month to run\n'
            f'{self._best_text}\n'
            f'📖  {ac.notes}'
        )
        self._detail_lbl.config(text=details, fg=TEXT if avail else MUTED)

    def _update_buy_btns(self):
        for n, btn in self._buy_btns.items():
            ok = bool(self._selected_ac) and self.engine.can_buy(self._selected_ac, n)[0]
            btn.config(state='normal' if ok else 'disabled')

    def _changed(self):
        """Something here changed: let the rest of the screen catch up."""
        if self.refresh_cb:
            self.refresh_cb()
        self.refresh()

    def _buy_aircraft(self, count: int = 1):
        ac = self._selected_ac
        if not ac:
            return
        # Skip confirmation dialog up to Normal difficulty
        if self.state.difficulty not in ('relaxed', 'easy', 'normal'):
            cost = list_price(ac, self.state.year) * count
            if not messagebox.askyesno('Confirm Purchase',
                    f'Purchase {count} × {ac.name}?\n\n'
                    f'  Cost: {money_str(cost)}\n'
                    f'  Cash after: {money_str(self.state.cash - cost)}\n'
                    f'  To run: {money_str(self.engine.monthly_cost(ac) * count)} a month',
                    parent=self):
                return
        ok, msg = self.engine.buy_aircraft(ac, count)
        if not ok:
            messagebox.showerror('Cannot Purchase', msg, parent=self)
            return
        self._changed()
        # Leave the new aircraft selected, ready for "Assign to Route"
        new = [str(o.serial) for o in self.state.fleet[-count:]]
        self._fleet_tree.selection_set(new)
        self._fleet_tree.see(new[-1])
        # If premium cabins are unlocked, offer to fit them out right away
        if len(self.engine.unlocked_cabin_classes()) > 1:
            self._configure_cabin()

    def _get_selected_serials(self):
        sel = self._fleet_tree.selection()
        if not sel:
            messagebox.showwarning('Select Aircraft', 'Select an aircraft from your fleet.', parent=self)
        return [int(i) for i in sel]

    def _select_same(self):
        types = {self.state.get_owned(n).ac_id for n in self._get_selected_serials()}
        self._fleet_tree.selection_set(
            [str(o.serial) for o in self.state.fleet if o.ac_id in types])

    def _toggle_auto(self):
        self.state.auto_overhaul = not self.state.auto_overhaul
        self.refresh()

    def _overhaul(self):
        serials = self._get_selected_serials()
        if not serials:
            return
        cost = sum(self.engine.overhaul_cost(self.state.get_owned(n)) for n in serials)
        if cost > 0 and not messagebox.askyesno(
                'Overhaul', f'Overhaul {len(serials)} aircraft for {money_str(cost)}?', parent=self):
            return
        ok, msg = self.engine.overhaul(serials)
        if not ok:
            messagebox.showwarning('Overhaul', msg, parent=self)
        self._changed()

    def _replace(self):
        serials = self._get_selected_serials()
        if not serials:
            return
        ac = self._selected_ac
        if not ac or not on_sale(ac, self.state.year):
            messagebox.showinfo('Pick a Type', 'Click the new aircraft type in the market first.', parent=self)
            return
        cost = self.engine.replacement_cost(serials, ac)
        if not messagebox.askyesno('Replace Aircraft',
                f'Trade in {len(serials)} aircraft for {len(serials)} × {ac.name}?\n\n'
                f'Net cost: {money_str(cost)}\nEach new aircraft takes over the old one\'s route.',
                parent=self):
            return
        ok, msg = self.engine.replace_aircraft(serials, ac)
        if not ok:
            messagebox.showerror('Cannot Replace', msg, parent=self)
        self._changed()

    def _assign_route(self):
        serials = self._get_selected_serials()
        if not serials:
            return
        if not self.state.routes:
            messagebox.showinfo('No Routes', 'Open a route first: click a city on the map, or use the Routes tab.', parent=self)
            return
        planes = [self.state.get_owned(n) for n in serials]
        reach = [get_aircraft(o.ac_id) for o in planes]

        # What each route would gain from one more of the first selected type
        def gain(r):
            now = self.engine.route_planes(r)
            level = r.price_level
            extra = [(reach[0], planes[0].cabin_config, planes[0].is_budget)] * len(planes)
            before = self.engine.forecast(r.stops, now, level)['profit'] if now else 0.0
            return self.engine.forecast(r.stops, now + extra, level)['profit'] - before

        options = []
        for r in self.state.routes:
            if all(in_range(ac, max(r.leg_distances)) for ac in reach):
                options.append((gain(r), r))
        if not options:
            messagebox.showinfo('Out of Range', 'None of your routes is within range of every aircraft you picked.', parent=self)
            return
        options.sort(key=lambda x: -x[0])

        dlg = tk.Toplevel(self)
        dlg.withdraw()
        dlg.title('Assign Route')
        dlg.configure(bg=BG2)
        dlg.transient(self.winfo_toplevel())
        tk.Label(dlg, text=f'Send {len(serials)} aircraft to which route? Best first.',
                 fg=TEXT, bg=BG2, font=F_SMALL).pack(padx=12, pady=(10, 4), anchor='w')
        lb = tk.Listbox(dlg, bg=BG3, fg=TEXT, selectbackground=ACCENT, font=F_SMALL, width=56,
                        height=min(len(options), 14), activestyle='none', exportselection=0,
                        highlightthickness=0, relief='flat')
        for g, r in options:
            sign = '+' if g >= 0 else ''
            lb.insert('end', f'{r.id}   {r.distance_km:,.0f} km   {len(r.aircraft_ids)} flying   '
                             f'{sign}{short_money(g)}/month')
        lb.pack(padx=12, pady=4, fill='x')
        lb.selection_set(0)

        def on_assign(_=None):
            sel = lb.curselection()
            dlg.destroy()
            if sel:
                route = options[sel[0]][1]
                rid = route.id
                for n in serials[:confirm_send(self, self.engine, route, serials)]:
                    ok, msg = self.engine.assign_aircraft(n, rid)
                    if not ok:
                        messagebox.showerror('Cannot Assign', msg, parent=self)
                        break
                self._changed()

        lb.bind('<Double-Button-1>', on_assign)
        lb.bind('<Return>', on_assign)
        btn_row = tk.Frame(dlg, bg=BG2)
        btn_row.pack(pady=8)
        icon_btn(btn_row, 'Assign', on_assign, color=ACCENT, font=F_SMALL).pack(side='left', padx=4)
        icon_btn(btn_row, 'Cancel', dlg.destroy, color='#3a3a3a', font=F_SMALL).pack(side='left', padx=4)
        dlg.bind('<<Cancel>>', lambda e: dlg.destroy())
        show_dialog(dlg, self)
        lb.focus_set()

    def _remove_route(self):
        for n in self._get_selected_serials():
            self.engine.unassign_aircraft(n)
        self._changed()

    def _toggle_budget(self):
        for n in self._get_selected_serials():
            ok, msg = self.engine.toggle_budget(n)
            if not ok:
                messagebox.showwarning('Budget Mode', msg, parent=self)
                break
        self._changed()

    def _sell_aircraft(self):
        serials = self._get_selected_serials()
        if not serials:
            return
        total = sum(resale_value(self.state.get_owned(n), self.state.year) for n in serials)
        if not messagebox.askyesno('Confirm Sale',
                f'Sell {len(serials)} aircraft for {money_str(total)}?', parent=self):
            return
        for n in serials:
            self.engine.sell_aircraft(n)
        self._changed()

    def _configure_cabin(self):
        serials = self._get_selected_serials()
        if not serials:
            return
        if len({self.state.get_owned(n).ac_id for n in serials}) > 1:
            messagebox.showinfo('One Type at a Time', 'Pick aircraft of a single type to fit them out together.', parent=self)
            return
        owned = self.state.get_owned(serials[0])
        ac = get_aircraft(owned.ac_id)

        unlocked = self.engine.unlocked_cabin_classes()
        capacity = ac.passengers
        current = owned.cabin_config or {'economy': capacity}

        dlg = tk.Toplevel(self)
        dlg.withdraw()
        dlg.title(f'Cabin Configuration — {owned.name}')
        dlg.configure(bg=BG2)
        dlg.transient(self.winfo_toplevel())
        dlg.resizable(False, False)

        tk.Label(dlg, text=f'Configure cabin for {len(serials)} × {owned.name}',
                 fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(padx=16, pady=(12, 2))
        tk.Label(dlg,
                 text=f'Aircraft has {capacity} seat-units of space.\n'
                      f'PE=1.5×, Business=2.5×, First=4× the space of Economy.',
                 fg=TEXT2, bg=BG2, font=F_SMALL, justify='left').pack(padx=16, pady=(0, 8))

        # Class rows
        _class_order = ['economy', 'premium_economy', 'business', 'first', 'supersonic_first']
        _class_colors = {
            'economy': TEXT2,
            'premium_economy': ACCENT2,
            'business': GOLD,
            'first': '#d4a0e8',
            'supersonic_first': RED,
        }
        vars_map: dict = {}

        grid = tk.Frame(dlg, bg=BG2)
        grid.pack(padx=16, pady=4, fill='x')

        header_cols = ['Cabin Class', 'Seats', 'Revenue Mult.', 'Status']
        for c, h in enumerate(header_cols):
            tk.Label(grid, text=h, fg=MUTED, bg=BG2, font=F_SMALL).grid(
                row=0, column=c, padx=8, pady=2, sticky='w')

        for row_i, cls in enumerate(_class_order, start=1):
            is_unlocked = cls in unlocked
            is_supersonic_only = cls == 'supersonic_first'
            is_applicable = is_unlocked and (not is_supersonic_only or ac.category == 'supersonic')

            color = _class_colors.get(cls, TEXT)
            name = CABIN_DISPLAY_NAMES.get(cls, cls)
            mult = CABIN_MULTIPLIERS.get(cls, 1.0)

            tk.Label(grid, text=name, fg=color if is_applicable else MUTED,
                     bg=BG2, font=F_SMALL, width=18, anchor='w').grid(
                row=row_i, column=0, padx=8, pady=3, sticky='w')

            var = tk.IntVar(value=current.get(cls, 0) if is_applicable else 0)
            vars_map[cls] = var
            max_for_class = int(capacity / CABIN_SEAT_SIZES.get(cls, 1.0))
            spin = tk.Spinbox(grid, from_=0, to=max_for_class, textvariable=var,
                              width=6, bg=BG3, fg=color if is_applicable else MUTED,
                              buttonbackground=BG3, insertbackground=TEXT,
                              disabledbackground=BG2, disabledforeground=MUTED,
                              font=F_SMALL, state='normal' if is_applicable else 'disabled',
                              relief='flat')
            spin.grid(row=row_i, column=1, padx=8, pady=3)

            tk.Label(grid, text=f'{mult:.1f}×', fg=color if is_applicable else MUTED,
                     bg=BG2, font=F_SMALL).grid(row=row_i, column=2, padx=8, pady=3)

            if not is_unlocked:
                status = '🔒 Research required'
            elif is_supersonic_only and ac.category != 'supersonic':
                status = '🚀 Supersonic only'
            else:
                status = '✅ Available'
            tk.Label(grid, text=status, fg=MUTED if not is_applicable else GREEN,
                     bg=BG2, font=F_SMALL).grid(row=row_i, column=3, padx=8, pady=3, sticky='w')

        # Total indicator
        sep_frame = tk.Frame(dlg, bg=BORDER, height=1)
        sep_frame.pack(fill='x', padx=16, pady=4)

        total_lbl = tk.Label(dlg, text='', fg=TEXT, bg=BG2, font=F_SMALL)
        total_lbl.pack(padx=16, pady=2)

        def _safe_get(var):
            try:
                return max(0, int(var.get()))
            except (tk.TclError, ValueError):
                return 0

        def update_total(*_):
            units = sum(_safe_get(v) * CABIN_SEAT_SIZES.get(cls, 1.0)
                        for cls, v in vars_map.items())
            remaining = capacity - units
            if units > capacity:
                total_lbl.config(
                    text=f'⚠  Space used: {units:.0f} / {capacity}  — {units-capacity:.0f} over limit!',
                    fg=RED)
            elif remaining > 0.5:
                total_lbl.config(
                    text=f'Space used: {units:.0f} / {capacity}  — {remaining:.0f} units → Economy',
                    fg=ORANGE)
            else:
                total_lbl.config(text=f'Space used: {units:.0f} / {capacity}  ✓', fg=GREEN)

        for var in vars_map.values():
            var.trace_add('write', update_total)
        update_total()

        def on_save():
            config = {cls: _safe_get(v) for cls, v in vars_map.items()}
            # Fill remaining space with economy seats
            used_units = sum(v * CABIN_SEAT_SIZES.get(c, 1.0) for c, v in config.items())
            leftover_units = capacity - used_units
            if leftover_units >= 1.0:
                config['economy'] = config.get('economy', 0) + int(leftover_units)
            if config.get('economy', 0) < 0:
                config['economy'] = 0
            for n in serials:
                ok, msg = self.engine.configure_cabin(n, config)
                if not ok:
                    messagebox.showerror('Invalid Configuration', msg, parent=dlg)
                    return
            dlg.destroy()
            self._changed()

        btn_row = tk.Frame(dlg, bg=BG2)
        btn_row.pack(pady=10)
        icon_btn(btn_row, '💾  Save Configuration', on_save,
                 color=GREEN, font=F_SMALL).pack(side='left', padx=4)
        icon_btn(btn_row, 'Cancel', dlg.destroy,
                 color='#3a3a3a', font=F_SMALL).pack(side='left', padx=4)

        dlg.bind('<<Cancel>>', lambda e: dlg.destroy())
        show_dialog(dlg, self)


# ─────────────────────────────────────────────────────────────────────────────
# ROUTES PANEL
# ─────────────────────────────────────────────────────────────────────────────
class RoutesPanel(tk.Frame):
    def __init__(self, parent, state, engine: GameEngine, on_map_refresh=None, refresh_cb=None, **kw):
        super().__init__(parent, bg=BG2, **kw)
        self.state = state
        self.engine = engine
        self.on_map_refresh = on_map_refresh
        self.refresh_cb = refresh_cb
        self._sort = None
        self._build()

    def _build(self):
        # Top: open new route
        top = tk.Frame(self, bg=BG3)
        top.pack(fill='x', padx=8, pady=8)

        tk.Label(top, text='OPEN NEW ROUTE', fg=GOLD, bg=BG3, font=F_SUBHEAD).pack(
            anchor='w', padx=10, pady=(8, 4))

        # Dynamic stop list
        self._stop_vars = [tk.StringVar(), tk.StringVar()]
        self._stops_frame = tk.Frame(top, bg=BG3)
        self._stops_frame.pack(fill='x', padx=10, pady=2)
        self._render_stops()

        btn_row = tk.Frame(top, bg=BG3)
        btn_row.pack(anchor='w', padx=10, pady=(4, 6))
        icon_btn(btn_row, '➕ Add Stop', self._add_stop,
                 color=ACCENT, font=F_SMALL, padx=8, pady=3).pack(side='left', padx=(0, 6))
        icon_btn(btn_row, '✈  Open Route', self._open_route,
                 color=GREEN, font=F_SMALL, padx=10, pady=3).pack(side='left')

        tk.Label(top, text='💡 Quicker: click any city on the map to see its best routes and open one from there',
                 fg=MUTED, bg=BG3, font=F_SMALL).pack(anchor='w', padx=10, pady=(0, 6))

        # Route list
        tk.Label(self, text='YOUR ROUTES', fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(
            anchor='w', padx=12, pady=(4, 2))

        frame = tk.Frame(self, bg=BG2)
        frame.pack(fill='both', expand=True, padx=8, pady=4)

        cols = ('stops', 'dist', 'aircraft', 'weekly_pax', 'load', 'ticket', 'profit', 'rivals', 'status')
        self._tree = ttk.Treeview(frame, columns=cols, show='headings',
                                   selectmode='browse', style='Treeview')
        hdrs = [('stops', 'Route', 170), ('dist', 'Distance', 80), ('aircraft', 'Aircraft', 60),
                ('weekly_pax', 'Wk Pax', 70), ('load', 'Seats Full', 75), ('ticket', 'Ticket', 100),
                ('profit', 'Profit/Mo', 85), ('rivals', 'Rivals', 60), ('status', 'Advice', 190)]
        for col, hdr, w in hdrs:
            self._tree.heading(col, text=hdr, command=lambda c=col: self._sort_by(c))
            self._tree.column(col, width=w, anchor='center')
        self._tree.column('stops', anchor='w')
        self._tree.column('status', anchor='w')

        sb = ttk.Scrollbar(frame, orient='vertical', command=self._tree.yview)
        self._tree.configure(yscrollcommand=sb.set)
        self._tree.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')

        route_btn_row = tk.Frame(self, bg=BG2)
        route_btn_row.pack(fill='x', padx=8, pady=4)
        icon_btn(route_btn_row, '💰  Set Ticket Price', self._set_price,
                 color=ACCENT, font=F_SMALL).pack(side='left', padx=2)
        icon_btn(route_btn_row, '✈  Send Parked Aircraft', self._send_parked,
                 color=GREEN, font=F_SMALL).pack(side='left', padx=2)
        icon_btn(route_btn_row, '🤖  Auto-price On/Off', self._toggle_auto_price,
                 color='#1a4a2a', font=F_SMALL).pack(side='left', padx=2)
        icon_btn(route_btn_row, '🗑  Close Route', self._close_route,
                 color='#5a1a1a', font=F_SMALL).pack(side='left', padx=2)

        # Assigned planes sub-list
        tk.Label(self, text='ASSIGNED AIRCRAFT', fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(
            anchor='w', padx=12, pady=(8, 2))

        ac_frame = tk.Frame(self, bg=BG2)
        ac_frame.pack(fill='x', padx=8, pady=(0, 8))

        ac_cols = ('name', 'condition', 'hours', 'pax', 'revenue', 'status')
        self._ac_tree = ttk.Treeview(ac_frame, columns=ac_cols, show='headings',
                                      selectmode='none', style='Treeview', height=5)
        ac_hdrs = [('name', 'Aircraft', 160), ('condition', 'Cond.', 60),
                   ('hours', 'Hours', 70), ('pax', 'On Board', 80), ('revenue', 'Rev/Trip', 90),
                   ('status', 'Status', 100)]
        for col, hdr, w in ac_hdrs:
            self._ac_tree.heading(col, text=hdr)
            self._ac_tree.column(col, width=w, anchor='center')
        self._ac_tree.column('name', anchor='w')

        ac_sb = ttk.Scrollbar(ac_frame, orient='vertical', command=self._ac_tree.yview)
        self._ac_tree.configure(yscrollcommand=ac_sb.set)
        self._ac_tree.pack(side='left', fill='x', expand=True)
        ac_sb.pack(side='right', fill='y')

        self._tree.bind('<<TreeviewSelect>>', self._on_route_select)

        self.refresh()

    def _render_stops(self):
        for w in self._stops_frame.winfo_children():
            w.destroy()
        names = [f'{c.code}  {c.name}' for c in sorted(CITIES, key=lambda c: c.code)]
        for i, sv in enumerate(self._stop_vars):
            if i > 0:
                tk.Label(self._stops_frame, text='→', fg=ACCENT2, bg=BG3, font=F_SUBHEAD).pack(
                    side='left', padx=4)
            ttk.Combobox(self._stops_frame, textvariable=sv, width=16, values=names,
                         state='readonly', font=F_SMALL).pack(side='left', padx=2)
            if len(self._stop_vars) > 2:
                icon_btn(self._stops_frame, '✕', lambda idx=i: self._remove_stop(idx),
                         color='#5a1a1a', font=F_SMALL, padx=5, pady=1).pack(side='left')

    def _remove_stop(self, idx):
        self._stop_vars.pop(idx)
        self._render_stops()

    def _add_stop(self):
        if len(self._stop_vars) < 5:
            self._stop_vars.append(tk.StringVar())
            self._render_stops()

    def _advice(self, route, stats) -> tuple:
        """(what to do about this route, colour tag)"""
        if not route.aircraft_ids:
            return 'Needs an aircraft', 'idle'
        if stats is None:
            return 'Too early to say', 'ok'
        if stats['load'] > 0.93:
            return 'Full: raise fares or add aircraft', 'good'
        if stats['profit'] < 0:
            if stats['load'] < 0.6:
                return 'Losing money: too many seats', 'bad'
            return 'Losing money: fares too low?', 'bad'
        if stats['load'] < 0.5:
            return 'Half empty: cut fares or aircraft', 'warn'
        return 'Doing well', 'good'

    def _sort_by(self, col):
        self._sort = (col, not self._sort[1]) if self._sort and self._sort[0] == col else (col, True)
        self.refresh()

    def refresh(self):
        s = self.state
        rows, keys = [], {}
        for route in s.routes:
            stats = route.stats() if route.aircraft_ids else None
            foes = {r.id for a, b in zip(route.stops, route.stops[1:])
                    for r in rv.on_pair(s.rivals, rv.pair_key(a, b))}
            advice, tag = self._advice(route, stats)
            auto = ' 🤖' if route.auto_price else ''
            rows.append((route.id, (
                '→'.join(route.stops), f'{route.distance_km:,.0f}km', len(route.aircraft_ids),
                f'{route.weekly_pax:,}', f'{stats["load"]*100:.0f}%' if stats else '—',
                f'${route.ticket_price:,.0f} ({route.price_level*100:.0f}%){auto}',
                short_money(stats['profit']) if stats else '—', len(foes) or '—', advice), tag))
            keys[route.id] = {
                'stops': route.id, 'dist': route.distance_km, 'aircraft': len(route.aircraft_ids),
                'weekly_pax': route.weekly_pax, 'load': stats['load'] if stats else -1,
                'ticket': route.price_level, 'profit': stats['profit'] if stats else -1e30,
                'rivals': len(foes), 'status': advice}
        if self._sort:
            rows.sort(key=lambda r: keys[r[0]][self._sort[0]], reverse=self._sort[1])
        sync_tree(self._tree, rows)
        for tag, color in (('good', GREEN), ('ok', TEXT), ('warn', ORANGE), ('bad', RED), ('idle', GOLD)):
            self._tree.tag_configure(tag, foreground=color)
        self._refresh_ac_list()

    def _on_route_select(self, event):
        self._refresh_ac_list()

    def _refresh_ac_list(self):
        sel = self._tree.selection()
        route = self.state.get_route(sel[0]) if sel else None
        rows = []
        flights = {f.serial: f for f in self.state.active_flights} if route else {}
        for serial in (route.aircraft_ids if route else []):
            owned, f = self.state.get_owned(serial), flights.get(serial)
            flying = f is not None and self.state.game_day >= f.depart_day
            rows.append((serial, (
                owned.name, f'{owned.condition * 100:.0f}%', f'{owned.hours_flown:,}h',
                f'{f.pax}/{f.seats}' if f else '—', money_str(f.revenue) if f else '—',
                '✈ In flight' if flying else '🅿 Boarding'), 'inflight' if flying else 'gate'))
        sync_tree(self._ac_tree, rows)
        self._ac_tree.tag_configure('inflight', foreground=ACCENT2)
        self._ac_tree.tag_configure('gate', foreground=TEXT2)

    def _open_route(self):
        stops = [sv.get()[:3] for sv in self._stop_vars]
        stops = [s for s in stops if s]
        if len(stops) < 2:
            messagebox.showwarning('Missing Fields',
                                   'Select at least an origin and destination.', parent=self)
            return
        ok, msg = self.engine.open_route(stops)
        if ok:
            if self.on_map_refresh:
                self.on_map_refresh()
            if self.refresh_cb:
                self.refresh_cb()
            self.refresh()
            self._stop_vars = [tk.StringVar(), tk.StringVar()]
            self._render_stops()
        else:
            messagebox.showerror('Cannot Open Route', msg, parent=self)

    def _selected_route(self):
        sel = self._tree.selection()
        if not sel:
            messagebox.showwarning('Select Route', 'Select a route first.', parent=self)
            return None
        return self.state.get_route(sel[0])

    def _changed(self):
        if self.on_map_refresh:
            self.on_map_refresh()
        if self.refresh_cb:
            self.refresh_cb()
        self.refresh()

    def _close_route(self):
        route = self._selected_route()
        if route and messagebox.askyesno('Confirm', f'Close route {route.id}?', parent=self):
            self.engine.close_route(route.id)
            self._changed()

    def _send_parked(self):
        """Put the best-suited parked aircraft on the selected route."""
        route = self._selected_route()
        if not route:
            return
        reach = max(route.leg_distances)
        parked = [o for o in self.state.fleet
                  if not o.assigned_route and in_range(get_aircraft(o.ac_id), reach)]
        if not parked:
            messagebox.showinfo('Nothing Parked',
                f'No parked aircraft can fly {reach:,.0f} km. Buy one in the Fleet tab.', parent=self)
            return
        now = self.engine.route_planes(route)
        best = max(parked, key=lambda o: self.engine.forecast(
            route.stops, now + [(get_aircraft(o.ac_id), o.cabin_config, o.is_budget)],
            route.price_level)['profit'])
        if confirm_send(self, self.engine, route, [best.serial]):
            self.engine.assign_aircraft(best.serial, route.id)
        self._changed()

    def _toggle_auto_price(self):
        if 'yield_management' not in self.state.completed_research:
            messagebox.showinfo('Auto-price', "Research 'Yield Management' first (from 1985).", parent=self)
            return
        route = self._selected_route()
        if route:
            route.auto_price = not route.auto_price
            self._changed()

    def _set_price(self):
        route = self._selected_route()
        if not route:
            return
        s, eng = self.state, self.engine
        planes = eng.route_planes(route)
        going_rate = economy.market_fare(route.distance_km, s.year)

        dlg = tk.Toplevel(self)
        dlg.withdraw()
        dlg.title('Ticket Price')
        dlg.configure(bg=BG2)
        dlg.transient(self.winfo_toplevel())
        tk.Label(dlg, text='→'.join(route.stops), fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(pady=(12, 0))
        tk.Label(dlg, text=f'{route.distance_km:,.0f} km  ·  the going rate is ${going_rate:,.0f}  ·  '
                           f'{len(planes)} aircraft',
                 fg=TEXT2, bg=BG2, font=F_SMALL).pack(padx=16)

        level = tk.DoubleVar(value=round(route.price_level * 100))
        price_lbl = tk.Label(dlg, fg=WHITE, bg=BG2, font=F_BIG_NUM)
        price_lbl.pack(pady=(10, 0))
        scale = tk.Scale(dlg, variable=level, from_=40, to=300, resolution=5, orient='horizontal',
                         length=380, showvalue=False, bg=BG2, fg=TEXT, troughcolor=BG3,
                         highlightthickness=0, activebackground=ACCENT, sliderrelief='flat')
        scale.pack(padx=20)
        out_lbl = tk.Label(dlg, fg=TEXT, bg=BG2, font=F_BODY, justify='center')
        out_lbl.pack(pady=8)
        rival_bits = []
        for a, b in zip(route.stops, route.stops[1:]):
            key = rv.pair_key(a, b)
            for r in rv.on_pair(s.rivals, key):
                war = ' in a fare war' if r.war_until.get(key, -1) > s.game_day else ''
                rival_bits.append(f'{r.name} on {key}: {rv.price_on(r, key, s.game_day)*100:.0f}%{war}')
        tk.Label(dlg, text='\n'.join(rival_bits) or 'No rivals on this route',
                 fg=ORANGE if rival_bits else TEXT2, bg=BG2, font=F_SMALL).pack(padx=16)

        def update(*_):
            lv = level.get() / 100
            price_lbl.config(text=f'${going_rate * lv:,.0f}  ({lv*100:.0f}% of going rate)')
            share = sum(eng.market_share(a, b, lv) for a, b in zip(route.stops, route.stops[1:]))
            share /= route.num_legs
            if planes:
                f = eng.forecast(route.stops, planes, lv)
                out_lbl.config(fg=GREEN if f['profit'] >= 0 else RED,
                    text=f'Seats full: {f["load"]*100:.0f}%     Your share: {share*100:.0f}%\n'
                         f'Profit: about {short_money(f["profit"])} a month')
            else:
                out_lbl.config(text=f'Your share of travellers: {share*100:.0f}%\n'
                                    'Assign an aircraft to see the profit', fg=TEXT2)
        level.trace_add('write', update)
        update()

        def on_set(_=None):
            route.auto_price = False
            eng.set_price(route.id, going_rate * level.get() / 100)
            dlg.destroy()
            self._changed()

        btn_row = tk.Frame(dlg, bg=BG2)
        btn_row.pack(pady=12)
        icon_btn(btn_row, 'Set Price', on_set, color=GREEN, font=F_SMALL).pack(side='left', padx=4)
        if planes:
            icon_btn(btn_row, 'Find Best Fare',
                     lambda: level.set(eng.best_price_level(route.stops, planes) * 100),
                     color=ACCENT, font=F_SMALL).pack(side='left', padx=4)
        icon_btn(btn_row, 'Cancel', dlg.destroy, color='#3a3a3a', font=F_SMALL).pack(side='left', padx=4)
        dlg.bind('<Return>', on_set)
        dlg.bind('<<Cancel>>', lambda e: dlg.destroy())
        show_dialog(dlg, self)
        scale.focus_set()


# ─────────────────────────────────────────────────────────────────────────────
# RIVALS PANEL
# ─────────────────────────────────────────────────────────────────────────────
class RivalsPanel(tk.Frame):
    """League table, with a cheque book."""

    def __init__(self, parent, state, engine: GameEngine, refresh_cb=None, **kw):
        super().__init__(parent, bg=BG2, **kw)
        self.state = state
        self.engine = engine
        self.refresh_cb = refresh_cb
        tk.Label(self, text='THE LEAGUE TABLE', fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(
            anchor='w', padx=12, pady=(10, 4))
        frame = tk.Frame(self, bg=BG2)
        frame.pack(fill='both', expand=True, padx=8)
        cols = ('rank', 'name', 'hub', 'fleet', 'pax', 'profit', 'fares', 'shared', 'price')
        self._tree = ttk.Treeview(frame, columns=cols, show='headings', selectmode='browse')
        for col, hdr, w in [('rank', '#', 40), ('name', 'Airline', 200), ('hub', 'Hub', 130),
                            ('fleet', 'Aircraft', 70), ('pax', 'Wk Pax', 90),
                            ('profit', 'Profit/Mo', 90), ('fares', 'Fares', 90),
                            ('shared', 'On Your Routes', 110), ('price', 'Price to Buy', 110)]:
            self._tree.heading(col, text=hdr)
            self._tree.column(col, width=w, anchor='center')
        self._tree.column('name', anchor='w')
        self._tree.pack(side='left', fill='both', expand=True)
        self._tree.bind('<<TreeviewSelect>>', lambda e: self._show_detail())

        bottom = tk.Frame(self, bg=BG3)
        bottom.pack(fill='x', padx=8, pady=8)
        self._detail = tk.Label(bottom, text='', fg=TEXT, bg=BG3, font=F_BODY,
                                justify='left', anchor='w', wraplength=800)
        self._detail.pack(side='left', fill='x', expand=True, padx=12, pady=10)
        self._buy_btn = icon_btn(bottom, '🤝  Buy This Airline', self._buy, color=GREEN)
        self._buy_btn.pack(side='right', padx=12, pady=10)
        self.refresh()

    def refresh(self):
        s = self.state
        mine = {rv.pair_key(a, b) for r in s.routes if r.aircraft_ids
                for a, b in zip(r.stops, r.stops[1:])}
        hist = s.finance_history[-1].profit if s.finance_history else 0.0
        table = [(s.weekly_pax, 'you', s.airline_name, s.hub_code, len(s.fleet), hist, None, None, 'you')]
        for r in s.rivals:
            if r.status == 'active':
                table.append((r.weekly_pax, r.id, r.name, r.hub, r.planes, r.last_profit,
                              r.price_level, len(mine & set(r.pairs)), 'rival'))
        table.sort(key=lambda t: -t[0])
        rows = []
        for i, (pax, rid, name, hub, fleet, profit, fares, shared, tag) in enumerate(table, 1):
            style = '—' if fares is None else ('cheap' if fares < 0.8 else 'dear' if fares > 1.05 else 'average')
            price = '—'
            if tag == 'rival':
                r = next(x for x in s.rivals if x.id == rid)
                price = short_money(rv.buyout_price(r, s.year))
                if any(d > s.game_day for d in r.war_until.values()):
                    style = 'fare war!'
            rows.append((rid, (i, name, f'{CITY_DICT[hub].name} ({hub})', fleet, pax_str(pax),
                               short_money(profit), style, shared if shared is not None else '—', price), tag))
        for r in s.rivals:
            if r.status in ('bust', 'acquired'):
                rows.append((r.id, ('', r.name, f'{CITY_DICT[r.hub].name} ({r.hub})', '', '', '', '', '',
                                    'yours' if r.status == 'acquired' else 'bankrupt'), 'gone'))
        sync_tree(self._tree, rows)
        self._tree.tag_configure('you', foreground=GOLD)
        self._tree.tag_configure('rival', foreground=TEXT)
        self._tree.tag_configure('gone', foreground=MUTED)
        self._show_detail()

    def _selected(self):
        sel = self._tree.selection()
        return next((r for r in self.state.rivals if sel and r.id == sel[0] and r.status == 'active'), None)

    def _show_detail(self):
        r = self._selected()
        if not r:
            waiting = min((x.founded for x in self.state.rivals if x.status == 'waiting'), default=None)
            hint = f' The next newcomer is expected around {waiting}.' if waiting else ''
            self._detail.config(text='Pick a rival to size it up. Buying one brings you its aircraft '
                                     'and every route it flies.' + hint, fg=TEXT2)
            self._buy_btn.config(state='disabled')
            return
        top = sorted(r.pairs, key=lambda k: -r.pairs[k])[:6]
        price = rv.buyout_price(r, self.state.year)
        self._detail.config(fg=TEXT, text=(
            f'{r.name}, flying since {r.founded}. {r.planes} aircraft on {len(r.pairs)} routes, '
            f'{short_money(r.cash)} in the bank.\nBiggest routes: {", ".join(top)}.\n'
            f'Price to buy it outright: {money_str(price)}'))
        self._buy_btn.config(state='normal' if price <= self.state.cash else 'disabled')

    def _buy(self):
        r = self._selected()
        if not r:
            return
        price = rv.buyout_price(r, self.state.year)
        if not messagebox.askyesno('Buy Airline',
                f'Buy {r.name} for {money_str(price)}?\n\nYou get {r.planes} used aircraft and '
                f'{len(r.pairs)} routes.', parent=self):
            return
        ok, msg = self.engine.acquire_rival(r.id)
        (messagebox.showinfo if ok else messagebox.showerror)('Buy Airline', msg, parent=self)
        if self.refresh_cb:
            self.refresh_cb()
        self.refresh()


# ─────────────────────────────────────────────────────────────────────────────
# FINANCE PANEL
# ─────────────────────────────────────────────────────────────────────────────
class FinancePanel(tk.Frame):
    def __init__(self, parent, state, engine: GameEngine, refresh_cb=None, **kw):
        super().__init__(parent, bg=BG2, **kw)
        self.state = state
        self.engine = engine
        self.refresh_cb = refresh_cb
        self._build()

    def _build(self):
        # Top stats row
        stats = tk.Frame(self, bg=BG2)
        stats.pack(fill='x', padx=8, pady=8)

        self._stat_widgets = {}
        for i, (label, key, color) in enumerate([
            ('CASH',      'cash',    GOLD),
            ('NET WORTH', 'worth',   ACCENT2),
            ('TOTAL PAX', 'pax',     GREEN),
            ('REPUTATION','rep',     TEXT),
        ]):
            card = tk.Frame(stats, bg=BG3, padx=16, pady=10)
            card.grid(row=0, column=i, sticky='nsew', padx=4)
            stats.grid_columnconfigure(i, weight=1)
            tk.Label(card, text=label, fg=TEXT2, bg=BG3, font=F_SMALL).pack()
            val_lbl = tk.Label(card, text='—', fg=color, bg=BG3, font=F_MED_NUM)
            val_lbl.pack()
            self._stat_widgets[key] = val_lbl

        # Bank
        bank = tk.Frame(self, bg=BG3)
        bank.pack(fill='x', padx=12, pady=4)
        self._bank_lbl = tk.Label(bank, text='', fg=TEXT, bg=BG3, font=F_BODY, anchor='w')
        self._bank_lbl.pack(side='left', padx=12, pady=8)
        self._repay_btn = icon_btn(bank, 'Repay All You Can', lambda: self._bank(-1.0),
                                   color='#1a3050', font=F_SMALL)
        self._repay_btn.pack(side='right', padx=(3, 10))
        self._borrow_btns = []
        for text, share in (('Borrow the Maximum', 1.0), ('Borrow a Quarter', 0.25)):
            b = icon_btn(bank, text, lambda k=share: self._bank(k), color=ACCENT, font=F_SMALL)
            b.pack(side='right', padx=3)
            self._borrow_btns.append(b)

        # Chart canvas
        tk.Label(self, text='MONTHLY PERFORMANCE', fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(
            anchor='w', padx=12, pady=(8,2))

        self._chart = tk.Canvas(self, bg=BG3, height=180, highlightthickness=0)
        self._chart.pack(fill='x', padx=8, pady=4)
        self._chart.bind('<Configure>', lambda e: self._draw_chart())

        # History table
        tk.Label(self, text='FINANCIAL HISTORY', fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(
            anchor='w', padx=12, pady=(8,2))

        frm = tk.Frame(self, bg=BG2)
        frm.pack(fill='both', expand=True, padx=8, pady=4)

        cols = ('period','revenue','costs','profit','cash')
        self._tree = ttk.Treeview(frm, columns=cols, show='headings',
                                   selectmode='none', style='Treeview')
        hdrs = [('period','Month',80),('revenue','Revenue',100),
                ('costs','Costs',100),('profit','Profit/Loss',110),('cash','Cash',110)]
        for col, hdr, w in hdrs:
            self._tree.heading(col, text=hdr)
            self._tree.column(col, width=w, anchor='center')

        sb = ttk.Scrollbar(frm, orient='vertical', command=self._tree.yview)
        self._tree.configure(yscrollcommand=sb.set)
        self._tree.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')

        self.refresh()

    def _bank(self, share):
        """Borrow a share of the remaining credit, or repay if negative."""
        room = self.engine.credit_limit() - self.state.loan
        ok, msg = self.engine.repay(self.state.loan) if share < 0 else self.engine.borrow(room * share)
        if not ok:
            messagebox.showinfo('Bank', msg, parent=self)
        if self.refresh_cb:
            self.refresh_cb()
        self.refresh()

    def refresh(self):
        s = self.state
        limit = self.engine.credit_limit()
        interest = s.loan * self.engine.loan_rate() / 12
        self._bank_lbl.config(
            text=f'🏦  Loan: {short_money(s.loan)} of {short_money(limit)} available, '
                 f'at {self.engine.loan_rate()*100:.0f}% a year'
                 + (f'  ·  interest {short_money(interest)}/month' if s.loan else ''))
        for b in self._borrow_btns:
            b.config(state='normal' if limit - s.loan > 1 else 'disabled')
        self._repay_btn.config(state='normal' if s.loan > 0 and s.cash > 0 else 'disabled')
        self._stat_widgets['cash'].config(text=money_str(s.cash))
        self._stat_widgets['worth'].config(text=money_str(s.net_worth))
        self._stat_widgets['pax'].config(text=pax_str(s.total_pax))
        self._stat_widgets['rep'].config(text=f'{s.reputation:.0f}/100')

        _MONTHS = ['Jan','Feb','Mar','Apr','May','Jun',
                   'Jul','Aug','Sep','Oct','Nov','Dec']
        sync_tree(self._tree, [
            (f'{rec.year}-{rec.month}',
             (f'{_MONTHS[(rec.month - 1) % 12]} {rec.year}', money_str(rec.revenue),
              money_str(rec.costs), money_str(rec.profit), money_str(rec.cash_end)),
             'profit' if rec.profit >= 0 else 'loss')
            for rec in reversed(s.finance_history[-40:])])
        self._tree.tag_configure('profit', foreground=GREEN)
        self._tree.tag_configure('loss',   foreground=RED)

        self._draw_chart()

    def _draw_chart(self):
        c = self._chart
        c.delete('all')
        w = c.winfo_width() if c.winfo_width() > 1 else 600
        h = 180
        pad = 58

        history = self.state.finance_history[-36:]
        if not history:
            c.create_text(w//2, h//2, text='No data yet — let some time pass!',
                           fill=MUTED, font=F_SMALL)
            return

        rev_vals = [r.revenue for r in history]
        cost_vals = [r.costs for r in history]
        all_vals = rev_vals + cost_vals + [r.profit for r in history]
        mn = min(all_vals + [0])
        mx = max(all_vals + [0.01])

        def vy(v):
            return h - pad - (v - mn) / (mx - mn) * (h - 2*pad) if mx > mn else h//2

        # Zero line
        y0 = vy(0)
        c.create_line(pad, y0, w-pad, y0, fill=BORDER, dash=(4, 4))

        n = len(history)
        slot = (w - 2*pad) / n

        def vx(i):
            return pad + (i + 0.5) * slot

        # Revenue bars
        bar_w = max(3, min(46, slot - 2))
        for i, rec in enumerate(history):
            x = vx(i)
            y_r = vy(rec.revenue)
            y_c = vy(rec.costs)
            # Revenue bar
            c.create_rectangle(x - bar_w/2, y_r, x, y0,
                                 fill=ACCENT, outline='', stipple='')
            # Cost bar
            c.create_rectangle(x, y_c, x + bar_w/2, y0,
                                 fill='#8b2222', outline='')

        # Profit line
        pts = []
        for i, rec in enumerate(history):
            pts.extend([vx(i), vy(rec.profit)])
        if len(pts) >= 4:
            c.create_line(*pts, fill=GOLD, width=2, smooth=True)

        # Labels
        c.create_text(pad-2, vy(mx), text=short_money(mx), fill=TEXT2, font=F_SMALL, anchor='e')
        c.create_text(pad-2, vy(mn), text=short_money(mn), fill=TEXT2, font=F_SMALL, anchor='e')
        c.create_text(pad+5, 8, text='■ Revenue', fill=ACCENT, font=F_SMALL, anchor='w')
        c.create_text(pad+90, 8, text='■ Costs', fill='#e05050', font=F_SMALL, anchor='w')
        c.create_text(pad+170, 8, text='— Profit', fill=GOLD, font=F_SMALL, anchor='w')


# ─────────────────────────────────────────────────────────────────────────────
# EVENTS PANEL
# ─────────────────────────────────────────────────────────────────────────────
class EventsPanel(tk.Frame):
    def __init__(self, parent, state, **kw):
        super().__init__(parent, bg=BG2, **kw)
        self.state = state
        self._build()

    def _build(self):
        tk.Label(self, text='NEWS & EVENTS LOG', fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(
            anchor='w', padx=12, pady=(10,4))

        frame = tk.Frame(self, bg=BG2)
        frame.pack(fill='both', expand=True, padx=8, pady=4)
        sb = tk.Scrollbar(frame, bg=BG2)
        sb.pack(side='right', fill='y')
        self._text = tk.Text(frame, bg=BG3, fg=TEXT, font=F_BODY, state='disabled',
                              relief='flat', yscrollcommand=sb.set,
                              selectbackground=SEL, insertbackground=TEXT,
                              wrap='word', padx=10, pady=8, spacing3=4)
        self._text.pack(side='left', fill='both', expand=True)
        sb.config(command=self._text.yview)

        self._text.tag_configure('event', foreground=ORANGE, font=('Helvetica', 11, 'bold'))
        self._text.tag_configure('news', foreground=TEXT)
        self._text.tag_configure('info', foreground=TEXT2)

        # Aviation timeline
        tk.Label(self, text='AVIATION TIMELINE', fg=GOLD, bg=BG2, font=F_SUBHEAD).pack(
            anchor='w', padx=12, pady=(8,2))
        self._timeline = ttk.Treeview(self, columns=('year','event'), show='headings',
                                       height=8, style='Treeview')
        self._timeline.heading('year', text='Year')
        self._timeline.heading('event', text='Historical Event')
        self._timeline.column('year', width=60, anchor='center')
        self._timeline.column('event', width=400, anchor='w')
        self._timeline.pack(fill='x', padx=8, pady=4)

        for ev in HISTORICAL_EVENTS:
            self._timeline.insert('', 'end', iid=str(ev.year), values=(ev.year, ev.text), tags=('future',))
        self._timeline.tag_configure('past', foreground=TEXT2)
        self._timeline.tag_configure('future', foreground=MUTED)

        self._shown = None
        self.refresh()

    def refresh(self):
        if self._shown == (len(self.state.events_log), self.state.events_log[-1:]):
            return
        self._shown = (len(self.state.events_log), self.state.events_log[-1:])
        for ev in HISTORICAL_EVENTS:
            self._timeline.item(str(ev.year), tags=('past' if ev.year <= self.state.year else 'future',))
        self._text.config(state='normal')
        self._text.delete('1.0', 'end')
        for entry in reversed(self.state.events_log):
            tag = 'event' if '📰' in entry else ('info' if '🛫' in entry else 'news')
            self._text.insert('end', entry + '\n', tag)
        self._text.config(state='disabled')
        self._text.see('1.0')

# ─────────────────────────────────────────────────────────────────────────────
# RESEARCH PANEL
# ─────────────────────────────────────────────────────────────────────────────
class ResearchPanel(tk.Frame):
    def __init__(self, parent, state, engine: GameEngine, refresh_cb=None, **kw):
        super().__init__(parent, bg=BG2, **kw)
        self.state = state
        self.engine = engine
        self.refresh_cb = refresh_cb
        self._selected_proj_id = None
        self._build()

    def _build(self):
        tk.Label(self, text='RESEARCH & INNOVATION', fg=GOLD, bg=BG2,
                 font=F_SUBHEAD).pack(anchor='w', padx=12, pady=(10, 2))

        # Active research progress bar
        self._progress_frame = tk.Frame(self, bg=BG3)
        self._progress_frame.pack(fill='x', padx=8, pady=4)
        self._progress_lbl = tk.Label(self._progress_frame, text='No active research',
                                       fg=TEXT2, bg=BG3, font=F_SMALL)
        self._progress_lbl.pack(anchor='w', padx=10, pady=(6, 2))
        self._progress_bar = tk.Canvas(self._progress_frame, bg=BG3,
                                        height=14, highlightthickness=0)
        self._progress_bar.pack(fill='x', padx=10, pady=(0, 6))

        # Main content: list + detail
        content = tk.Frame(self, bg=BG2)
        content.pack(fill='both', expand=True, padx=8, pady=4)

        # Left: project list
        list_frame = tk.Frame(content, bg=BG2)
        list_frame.pack(side='left', fill='both', expand=True)

        tk.Label(list_frame, text='AVAILABLE PROJECTS', fg=GOLD, bg=BG2,
                 font=F_SMALL).pack(anchor='w', padx=4, pady=(0, 2))

        cols = ('status', 'name', 'cost', 'duration', 'era')
        self._proj_tree = ttk.Treeview(list_frame, columns=cols, show='headings',
                                        selectmode='browse', style='Treeview')
        hdrs = [('status', '', 30), ('name', 'Project', 210),
                ('cost', 'Cost', 80), ('duration', 'Duration', 80), ('era', 'Era', 60)]
        for col, hdr, w in hdrs:
            self._proj_tree.heading(col, text=hdr)
            self._proj_tree.column(col, width=w, anchor='center')
        self._proj_tree.column('name', anchor='w')
        self._proj_tree.bind('<<TreeviewSelect>>', self._on_proj_select)

        sb = ttk.Scrollbar(list_frame, orient='vertical', command=self._proj_tree.yview)
        self._proj_tree.configure(yscrollcommand=sb.set)
        self._proj_tree.pack(side='left', fill='both', expand=True, pady=2)
        sb.pack(side='left', fill='y', pady=2)

        # Right: detail card
        detail_frame = tk.Frame(content, bg=BG3, width=260)
        detail_frame.pack(side='right', fill='y', padx=(8, 0))
        detail_frame.pack_propagate(False)

        self._detail_lbl = tk.Label(detail_frame,
                                     text='Select a project\nto view details',
                                     fg=TEXT2, bg=BG3, font=F_SMALL,
                                     justify='left', wraplength=240)
        self._detail_lbl.pack(padx=10, pady=10, anchor='nw')

        btn_area = tk.Frame(detail_frame, bg=BG3)
        btn_area.pack(fill='x', padx=10, pady=4, side='bottom')

        self._start_btn = icon_btn(btn_area, '🔬  Start Research', self._start_research,
                                    color=ACCENT, font=F_SMALL)
        self._start_btn.pack(fill='x', pady=2)
        self._start_btn.config(state='disabled')

        self._cancel_btn = icon_btn(btn_area, '✖  Cancel Research', self._cancel_research,
                                     color='#5a1a1a', font=F_SMALL)
        self._cancel_btn.pack(fill='x', pady=2)
        self._cancel_btn.config(state='disabled')

        self.refresh()

    def refresh(self):
        self._populate_projects()
        self._update_progress()
        self._on_proj_select(None)

    def _populate_projects(self):
        rows = []
        for proj in RESEARCH_PROJECTS:
            completed = proj.id in self.state.completed_research
            active = proj.id == self.state.active_research
            era_ok = proj.era_min <= self.state.year
            prereq_ok = (not proj.prerequisite or
                         proj.prerequisite in self.state.completed_research)

            if completed:
                status_icon = '✓'
                tag = 'done'
            elif active:
                status_icon = '▶'
                tag = 'active'
            elif not era_ok or not prereq_ok:
                status_icon = '🔒'
                tag = 'locked'
            else:
                status_icon = '○'
                tag = 'avail'

            cost_str = short_money(proj.cost_m * 1e6)
            dur_str = f'{proj.duration_days}d'
            era_str = str(proj.era_min)

            rows.append((proj.id, (status_icon, proj.name, cost_str, dur_str, era_str), tag))
        sync_tree(self._proj_tree, rows)

        self._proj_tree.tag_configure('done',   foreground=MUTED)
        self._proj_tree.tag_configure('active', foreground=ACCENT2)
        self._proj_tree.tag_configure('locked', foreground=MUTED)
        self._proj_tree.tag_configure('avail',  foreground=TEXT)

    def _update_progress(self):
        s = self.state
        bar = self._progress_bar
        bar.delete('all')

        if not s.active_research:
            self._progress_lbl.config(text='No active research  —  select a project and click Start',
                                       fg=TEXT2)
            self._cancel_btn.config(state='disabled')
            return

        proj = next((p for p in RESEARCH_PROJECTS if p.id == s.active_research), None)
        if not proj:
            return

        pct = min(1.0, s.research_progress_days / max(1, proj.duration_days))
        days_left = max(0, proj.duration_days - s.research_progress_days)
        self._progress_lbl.config(
            text=f'▶  {proj.name}  —  {pct*100:.0f}%  ({days_left:.0f} days remaining)',
            fg=ACCENT2)
        self._cancel_btn.config(state='normal')

        # Draw progress bar
        bar.update_idletasks()
        w = bar.winfo_width() or 400
        fill_w = int(w * pct)
        bar.create_rectangle(0, 0, w, 14, fill=BG3, outline='')
        if fill_w > 0:
            bar.create_rectangle(0, 0, fill_w, 14, fill=ACCENT, outline='')
        bar.create_text(w // 2, 7, text=f'{pct*100:.0f}%',
                        fill=WHITE, font=F_SMALL)

    def _on_proj_select(self, event):
        sel = self._proj_tree.selection()
        if not sel:
            return
        proj_id = sel[0]
        self._selected_proj_id = proj_id
        proj = next((p for p in RESEARCH_PROJECTS if p.id == proj_id), None)
        if not proj:
            return

        s = self.state
        completed = proj_id in s.completed_research
        active = proj_id == s.active_research
        era_ok = proj.era_min <= s.year
        prereq_ok = not proj.prerequisite or proj.prerequisite in s.completed_research
        cost = int(proj.cost_m * 1_000_000)
        affordable = cost <= s.cash

        if completed:
            state_txt = '✅ Completed'
            state_col = GREEN
        elif active:
            pct = min(100.0, s.research_progress_days / max(1, proj.duration_days) * 100)
            state_txt = f'▶ In Progress ({pct:.0f}%)'
            state_col = ACCENT2
        elif not era_ok:
            state_txt = f'🔒 Available from {proj.era_min}'
            state_col = MUTED
        elif not prereq_ok:
            prereq = next((p for p in RESEARCH_PROJECTS if p.id == proj.prerequisite), None)
            state_txt = f'🔒 Requires: {prereq.name if prereq else proj.prerequisite}'
            state_col = MUTED
        elif not affordable:
            state_txt = f'💸 Insufficient funds (need ${cost:,})'
            state_col = RED
        else:
            state_txt = '○ Available'
            state_col = TEXT

        sep = '─' * 30
        prereq_line = ''
        if proj.prerequisite:
            prereq = next((p for p in RESEARCH_PROJECTS if p.id == proj.prerequisite), None)
            prereq_status = '✓' if proj.prerequisite in s.completed_research else '✗'
            prereq_line = f'\nRequires: {prereq.name if prereq else proj.prerequisite} {prereq_status}'

        detail = (
            f'🔬 {proj.name}\n'
            f'{sep}\n\n'
            f'{proj.description}\n\n'
            f'💰  Cost: {short_money(proj.cost_m * 1e6)}\n'
            f'⏱  Duration: {proj.duration_days} days\n'
            f'📅  Available: {proj.era_min}+\n'
            f'{prereq_line}\n'
            f'{sep}\n'
            f'📈  Effect:\n{proj.effect_desc}\n\n'
            f'Status: {state_txt}'
        )
        self._detail_lbl.config(text=detail, fg=state_col if completed or not era_ok else TEXT)

        can_start = (not completed and not active and era_ok and
                     prereq_ok and affordable and not s.active_research)
        self._start_btn.config(state='normal' if can_start else 'disabled')

    def _start_research(self):
        if not self._selected_proj_id:
            return
        ok, msg = self.engine.start_research(self._selected_proj_id)
        if ok:
            if self.refresh_cb:
                self.refresh_cb()
            self.refresh()
        else:
            messagebox.showerror('Cannot Start Research', msg, parent=self)

    def _cancel_research(self):
        if not messagebox.askyesno(
                'Cancel Research',
                'Cancel current research?\n50% of the cost will be refunded.',
                parent=self):
            return
        ok, msg = self.engine.cancel_research()
        if ok:
            messagebox.showinfo('Research Cancelled', msg, parent=self)
            if self.refresh_cb:
                self.refresh_cb()
            self.refresh()

