# ✈ Airline Empire · 1900–2050

> Build your airline from biplane to hypersonic jet — a Python strategy simulation spanning 150 years of aviation history.

---

## Overview

**Airline Empire** is a real-time airline management game written in Python with a Tkinter GUI. Starting anywhere from 1903 to 2040, you build a global airline from scratch — buying aircraft, opening routes, pricing tickets, and surviving the economic shocks that shaped real aviation history.

The game spans eight distinct aircraft eras, featuring **63 real aircraft** (Wright Flyer through to a Mach 5 Hermeus Halcyon), **52 world airports**, and historically accurate events that hit your bottom line exactly when they should.

---

![The world map](docs/map.png)

## Features

- **63 aircraft** across eight eras, from the 1903 Wright Flyer to 2050 hydrogen flying wings
- **52 world airports** on a zoomable map with real coastlines
- **Rival airlines** that open routes, fight fare wars, go bust, and can be bought outright
- **Fares that matter**: passengers compare your price with the going rate and with your rivals
- **History with teeth**: wars, oil shocks, 9/11 and COVID move demand and fuel for months or years
- **Decisions**: strikes, film crews, suspicious charters and the olive memo
- **A guide** that suggests the one move that helps most now, and does it when you press the button
- **Five difficulties**, from Relaxed (milder crises, no bankruptcy) to Tycoon
- **Goals** from your first flight to the last airline standing, with cash rewards
- **Bank loans**, and 180 days to climb out of the red before the banks take over
- **Fleet management** in bulk: buy, assign, refit, overhaul, or trade in many aircraft at once
- **Research tree**: cabin classes, night flying, budget subsidiary, auto-pricing and more
- **Save, load and a yearly autosave**

---

## Requirements

- Python 3.8+
- `tkinter` (standard library — requires Tcl/Tk to be installed)

### Install tkinter if missing

| Platform | Command |
|----------|---------|
| Ubuntu / Debian | `sudo apt install python3-tk` |
| Fedora / RHEL | `sudo dnf install python3-tkinter` |
| Arch Linux | `sudo pacman -S tk` |
| macOS (Homebrew) | `brew install python-tk` |

---

## Running the Game

```bash
python3 main.py
```

Or use the launcher script (handles multiple Python versions):

```bash
chmod +x run.sh && ./run.sh
```

---

## How to Play

### 1. Start a New Game
Choose your airline name, hub airport, starting year (1903–2040) and difficulty. The setup screen shows the aircraft and cash you get, and your best first route.

New to it? Pick **Relaxed**, leave **Guide me through the first year** ticked and follow the green button. The **Guide** button in the top bar turns it on or off in any year.

The one trap to know: aircraft on the same route share the same passengers. Spread them out. The game warns you before you overfill a route.

### 2. Open a Route
Click a city on the map. The airport guide lists every destination with its demand, its rivals and the profit one of your aircraft would make there. **Open Route and Send Aircraft** does both at once.

### 3. Grow the Fleet
- The **Fleet** tab shows what each type really costs to run and its best route from your hub
- Shift-click or Ctrl-click to act on several aircraft together
- **Replace with Market Pick** trades old aircraft in and keeps them on their routes
- Auto-maintenance overhauls worn aircraft; old airframes still get dearer every year

### 4. Run the Routes
- The **Routes** tab shows how full each route is, what it earns, and what to do about it
- **Set Ticket Price** previews load, market share and profit as you drag the slider
- Routes through your hub feed each other: the more you have, the more connecting traffic you get

### 5. Watch the World
- The top bar shows world demand and the fuel price. When a crisis hits, park aircraft (they cost far less on the ground), cut fares or borrow
- The **Rivals** tab is the league table. Buying a rival brings you its aircraft and routes

### Keys

| Key | Does |
|-----|------|
| Space | Pause and resume |
| 1 to 5 | Game speed |
| M F R V B T N | Map, Fleet, Routes, Rivals, Finance, Research, News |

---

## Aircraft Eras

| Era | Years | Highlight Aircraft |
|-----|-------|--------------------|
| Pioneer | 1903–1929 | Wright Flyer, Ford Trimotor |
| Golden Age | 1930–1945 | Boeing 314 Clipper |
| Piston Era | 1945–1957 | Lockheed Constellation, DC-7 |
| Jet Dawn | 1952–1969 | de Havilland Comet, Boeing 707, 727 |
| Wide Body | 1969–1982 | Boeing 747, Concorde, DC-10 |
| Modern | 1982–1999 | A320, 757/767, 747-400, 777 |
| 2000s | 2000–2019 | A380, 787 Dreamliner, A350 |
| Future | 2024–2050 | Boom Overture, ZEROe, Hermeus Halcyon (Mach 5), Starship Airliner |

---

## Project Structure

```
airlinesim/
├── main.py          # Application entry point, menus, game screen and loop
├── engine.py        # Game state and simulation: flights, money, research
├── economy.py       # Fares, demand, fuel, running costs and historical shocks
├── rivals.py        # Computer-run airlines
├── story.py         # Goals and decisions
├── guide.py         # The guide that suggests the next move
├── saves.py         # Saving, loading and upgrading old saves
├── data.py          # Aircraft database (63 aircraft) and 52-city airport database
├── world_outline.py # Coastlines (Natural Earth, public domain)
├── map_widget.py    # Interactive world map canvas widget
├── panels.py        # Fleet, Routes, Rivals, Finance, Research and News panels
├── ui_theme.py      # Colour palette, fonts, and shared UI helpers
├── tests/           # python3 -m unittest discover tests
└── run.sh           # Cross-platform Python launcher script
```

---

## Built With

- **Python 3** — game logic and data
- **Tkinter** — GUI framework
- **No external dependencies** — runs out of the box on any Python 3.8+ installation with tkinter
