"""UI theme constants and helpers for Airline Empire"""
import tkinter as tk
from tkinter import ttk

# ── Palette ───────────────────────────────────────────────────────────────────
BG       = '#07101e'   # deepest background
BG2      = '#0d1d35'   # panel background
BG3      = '#122540'   # card / inset background
BORDER   = '#1a3a5c'   # borders
ACCENT   = '#1a78c2'   # primary blue
ACCENT2  = '#0fa3c2'   # teal accent
GOLD     = '#e8b04b'   # gold / highlight
GREEN    = '#27c870'   # profit / positive
RED      = '#e74c3c'   # loss / negative
ORANGE   = '#e8843a'   # warning
TEXT     = '#d4e9f7'   # primary text
TEXT2    = '#6fa8c8'   # secondary text
MUTED    = '#3d6080'   # muted text
WHITE    = '#ffffff'
HOVER    = '#1d3a60'
SEL      = '#1a4a80'

# Sky gradient colors for map
SKY_TOP  = '#07101e'
SKY_BOT  = '#0a1f3a'
LAND     = '#1a3326'   # continent fill
LAND2    = '#1f3d2e'   # continent highlight
OCEAN    = '#081828'   # ocean fill
ROUTE_C  = '#1a78c2'   # route line
ROUTE_A  = '#27c870'   # active route line
CITY_C   = '#e8b04b'   # city dot
HUB_C    = '#e8b04b'   # hub dot (larger)

# Fonts – fall back gracefully
def _pick_font(*candidates):
    import tkinter.font as tkfont
    try:
        avail = tkfont.families()
        for c in candidates:
            if c in avail:
                return c
    except Exception:
        pass
    return 'Helvetica'

_SANS = _pick_font('Inter', 'SF Pro Display', 'Segoe UI', 'Helvetica Neue', 'Arial')
_MONO = _pick_font('JetBrains Mono', 'Fira Code', 'Consolas', 'Courier New', 'Courier')

F_TITLE   = (_SANS, 32, 'bold')
F_HEAD    = (_SANS, 15, 'bold')
F_SUBHEAD = (_SANS, 12, 'bold')
F_BODY    = (_SANS, 11)
F_SMALL   = (_SANS, 9)
F_MONO    = (_MONO, 10)
F_BIG_NUM = (_SANS, 22, 'bold')
F_MED_NUM = (_SANS, 16, 'bold')

def apply_theme(root: tk.Tk):
    """Apply ttk style theme."""
    style = ttk.Style(root)
    style.theme_use('clam')

    style.configure('.',
        background=BG2, foreground=TEXT,
        fieldbackground=BG3, troughcolor=BG,
        bordercolor=BORDER, darkcolor=BG, lightcolor=BG2,
        insertcolor=TEXT, arrowcolor=TEXT2,
        font=F_BODY)

    style.configure('TFrame', background=BG2)
    style.configure('Card.TFrame', background=BG3, relief='flat')
    style.configure('TLabel', background=BG2, foreground=TEXT, font=F_BODY)
    style.configure('Dim.TLabel', background=BG2, foreground=TEXT2, font=F_SMALL)
    style.configure('Card.TLabel', background=BG3, foreground=TEXT, font=F_BODY)
    style.configure('Head.TLabel', background=BG2, foreground=WHITE, font=F_HEAD)
    style.configure('Gold.TLabel', background=BG2, foreground=GOLD, font=F_SUBHEAD)
    style.configure('Green.TLabel', background=BG2, foreground=GREEN, font=F_BODY)
    style.configure('Red.TLabel', background=BG2, foreground=RED, font=F_BODY)

    style.configure('TButton', background=ACCENT, foreground=WHITE,
        borderwidth=0, focusthickness=0, font=F_BODY, padding=(12, 6))
    style.map('TButton',
        background=[('active', ACCENT2), ('disabled', MUTED)],
        foreground=[('disabled', TEXT2)])

    style.configure('Gold.TButton', background=GOLD, foreground=BG, font=(_SANS,11,'bold'), padding=(14,7))
    style.map('Gold.TButton', background=[('active', '#f0c060')])

    style.configure('Danger.TButton', background='#8b1a1a', foreground=WHITE, padding=(12,6))
    style.map('Danger.TButton', background=[('active', RED)])

    style.configure('Nav.TButton', background=BG2, foreground=TEXT2,
        borderwidth=0, font=F_SUBHEAD, padding=(10,8), anchor='w')
    style.map('Nav.TButton',
        background=[('active', HOVER), ('selected', SEL)],
        foreground=[('active', WHITE), ('selected', GOLD)])

    style.configure('TNotebook', background=BG, tabmargins=0)
    style.configure('TNotebook.Tab',
        background=BG2, foreground=TEXT2, padding=(14, 6),
        font=F_BODY, borderwidth=0)
    style.map('TNotebook.Tab',
        background=[('selected', BG3)],
        foreground=[('selected', WHITE)])

    style.configure('Treeview', background=BG3, foreground=TEXT,
        fieldbackground=BG3, rowheight=26, font=F_BODY, borderwidth=0)
    style.configure('Treeview.Heading', background=BG2, foreground=GOLD,
        font=(_SANS,10,'bold'), relief='flat', borderwidth=0)
    style.map('Treeview',
        background=[('selected', SEL)],
        foreground=[('selected', WHITE)])

    style.configure('TScrollbar', background=BG2, troughcolor=BG,
        borderwidth=0, arrowsize=12)

    style.configure('TEntry', background=BG3, foreground=TEXT,
        fieldbackground=BG3, insertcolor=TEXT, bordercolor=BORDER,
        font=F_BODY, padding=5)

    style.configure('TCombobox', background=BG3, foreground=TEXT,
        fieldbackground=BG3, arrowcolor=TEXT2, font=F_BODY)
    style.map('TCombobox', fieldbackground=[('readonly', BG3)])

    style.configure('TSeparator', background=BORDER)
    style.configure('TProgressbar', background=ACCENT, troughcolor=BG3,
        borderwidth=0, thickness=6)

    return style


def colored_label(parent, text, color=TEXT, font=F_BODY, bg=BG2, **kw):
    return tk.Label(parent, text=text, fg=color, bg=bg, font=font, **kw)


class FlatButton(tk.Label):
    """A flat, coloured button that looks the same on every platform.

    tk.Button ignores its background colour on macOS, which left white text on
    near-white buttons. A label honours its colours everywhere.
    """

    def __init__(self, parent, text='', command=None, bg=ACCENT, fg=WHITE, font=F_BODY,
                 activebackground=None, activeforeground=None, state='normal', **kw):
        for unused in ('relief', 'bd'):
            kw.pop(unused, None)
        super().__init__(parent, text=text, bg=bg, fg=fg, font=font, **kw)
        self._command = command
        self._colors = (bg, fg)
        self._hover = (activebackground, activeforeground)
        self._state = 'normal'
        self.bind('<Enter>', self._on_enter)
        self.bind('<Leave>', self._on_leave)
        self.bind('<ButtonRelease-1>', self._on_click)
        self.config(state=state)

    def config(self, **kw):
        if 'command' in kw:
            self._command = kw.pop('command')
        state = kw.pop('state', None)
        if 'bg' in kw or 'fg' in kw:
            self._colors = (kw.pop('bg', self._colors[0]), kw.pop('fg', self._colors[1]))
            self._paint()
        if state is not None:
            self._state = state
            super().config(cursor='hand2' if state == 'normal' else '')
            self._paint()
        if kw:
            super().config(**kw)

    configure = config

    def _paint(self, hover=False):
        bg, fg = self._colors
        if self._state != 'normal':
            bg, fg = BG2, MUTED
        elif hover:
            bg = self._hover[0] or lerp_color(bg, WHITE, 0.18)
            fg = self._hover[1] or fg
        super().config(bg=bg, fg=fg)

    def _on_enter(self, _):
        self._paint(hover=True)

    def _on_leave(self, _):
        self._paint()

    def _on_click(self, event):
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        if inside and self._state == 'normal' and self._command:
            self._command()

    def invoke(self):
        if self._state == 'normal' and self._command:
            self._command()


def icon_btn(parent, text, command=None, color=ACCENT, fg=WHITE, font=F_BODY,
             padx=14, pady=6, **kw):
    return FlatButton(parent, text=text, command=command, bg=color, fg=fg, font=font,
                      padx=padx, pady=pady, **kw)


def sync_tree(tree: ttk.Treeview, rows):
    """Make a Treeview show `rows` [(iid, values, tag)] with the fewest changes.

    Rebuilding the whole list on every refresh lost the scroll position and fought
    with the player's clicks; this only touches what is different.
    """
    wanted = [str(r[0]) for r in rows]
    keep = set(wanted)
    stale = [i for i in tree.get_children() if i not in keep]
    if stale:
        tree.delete(*stale)
    for iid, values, tag in rows:
        iid = str(iid)
        values = tuple(str(v) for v in values)
        if not tree.exists(iid):
            tree.insert('', 'end', iid=iid, values=values, tags=(tag,))
        elif tuple(map(str, tree.item(iid, 'values'))) != values or tree.item(iid, 'tags') != (tag,):
            tree.item(iid, values=values, tags=(tag,))
    if list(tree.get_children()) != wanted:
        for i, iid in enumerate(wanted):
            tree.move(iid, '', i)


def dialog_open(widget) -> bool:
    """True while a dialog, message box or dropdown list has hold of the input.

    Asks Tk itself instead of calling grab_current(). On Linux, message boxes and
    dropdown lists are windows that Tk makes on its own, tkinter has no object for
    them, and grab_current() raises KeyError while one is open.
    """
    try:
        holder = str(widget.tk.call('grab', 'current', str(widget)))
        if not holder:
            return False
        return str(widget.tk.call('winfo', 'toplevel', holder)) != str(widget.winfo_toplevel())
    except tk.TclError:                 # it closed while we were asking
        return False


def show_dialog(dlg: tk.Toplevel, parent, width=None, height=None):
    """Centre a dialog that was built while withdrawn, then show it modally.

    Building it hidden avoids the empty zero-height windows seen on Wayland.
    """
    dlg.update_idletasks()
    top = parent.winfo_toplevel()
    w = width or dlg.winfo_reqwidth()
    h = height or dlg.winfo_reqheight()
    x = top.winfo_rootx() + (top.winfo_width() - w) // 2
    y = top.winfo_rooty() + (top.winfo_height() - h) // 2
    dlg.geometry(f'{w}x{h}+{max(0, x)}+{max(0, y)}')
    dlg.deiconify()
    dlg.lift()
    dlg.wait_visibility()
    dlg.grab_set()
    dlg.focus_set()
    dlg.bind('<Escape>', lambda e: dlg.event_generate('<<Cancel>>'))


def rounded_frame(parent, bg=BG3, **kw):
    f = tk.Frame(parent, bg=bg, **kw)
    return f


def separator(parent, orient='horizontal', color=BORDER):
    if orient == 'horizontal':
        return tk.Frame(parent, bg=color, height=1)
    else:
        return tk.Frame(parent, bg=color, width=1)


def money_str(amount: float) -> str:
    """Format an exact dollar amount with comma separators."""
    if amount < 0:
        return f'-${abs(amount):,.0f}'
    return f'${amount:,.0f}'


def short_money(amount: float) -> str:
    """$1.2B / $340M / $56K: for places where every digit would be noise."""
    sign, a = ('-' if amount < 0 else ''), abs(amount)
    for size, unit in ((1e12, 'T'), (1e9, 'B'), (1e6, 'M'), (1e3, 'K')):
        if a >= size:
            n = a / size
            return f'{sign}${n:.0f}{unit}' if n >= 100 else f'{sign}${n:.1f}{unit}'
    return f'{sign}${a:.0f}'


def pax_str(n: int) -> str:
    if n >= 1_000_000_000:
        return f'{n/1_000_000_000:.2f}B'
    elif n >= 1_000_000:
        return f'{n/1_000_000:.1f}M'
    elif n >= 1000:
        return f'{n/1000:.0f}K'
    return str(n)


def km_str(k: float) -> str:
    return f'{k:,.0f} km'


def lerp_color(c1: str, c2: str, t: float) -> str:
    """Linearly interpolate between two hex colors."""
    r1, g1, b1 = int(c1[1:3],16), int(c1[3:5],16), int(c1[5:7],16)
    r2, g2, b2 = int(c2[1:3],16), int(c2[3:5],16), int(c2[5:7],16)
    r = int(r1 + (r2-r1)*t)
    g = int(g1 + (g2-g1)*t)
    b = int(b1 + (b2-b1)*t)
    return f'#{r:02x}{g:02x}{b:02x}'
