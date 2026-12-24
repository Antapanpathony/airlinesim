"""Checks that need a window. They open real message boxes and dropdown lists,
because stand-ins hid a crash: on Linux Tk makes those windows itself, and
tkinter cannot look them up. Skipped where there is no screen.

Run with: python3 -m unittest discover tests
"""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import tkinter as tk
    tk.Tk().destroy()
    SCREEN = True
except Exception:
    SCREEN = False

if SCREEN:
    import main
    import saves
    from tkinter import messagebox


@unittest.skipUnless(SCREEN, 'needs a screen')
class ClockTest(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name in ('SAVE_FILE', 'AUTOSAVE_FILE'):
            self.addCleanup(setattr, saves, name, getattr(saves, name))
            setattr(saves, name, os.path.join(folder.name, name + '.json'))
        self.errors = []
        self.app = main.App()
        self.addCleanup(self.app.destroy)
        self.app.report_callback_exception = lambda kind, error, trace: self.errors.append(kind.__name__)
        self.app._start_game('Test Air', 'SIN', 1950, 'normal')
        self.game = self.app._current_screen
        self.game._set_speed(1)
        self.spin(0.2)

    def spin(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            self.app.update()
            time.sleep(0.005)

    def windows(self, path='.'):
        found = [path]
        for child in self.app.tk.splitlist(self.app.tk.call('winfo', 'children', path)):
            found += self.windows(str(child))
        return found

    def assert_clock_moves(self):
        before = self.game.state.game_day
        self.spin(0.4)
        self.assertGreater(self.game.state.game_day, before)

    def test_clock_waits_for_a_message_box_then_carries_on(self):
        seen = []

        def look(step):
            seen.append(self.game.state.game_day)
            if step:
                self.app.after(300, look, step - 1)
                return
            for path in self.windows():
                if 'messagebox' in path and path.endswith('.ok'):
                    self.app.tk.call(path, 'invoke')
        if self.app._windowingsystem != 'x11':
            self.skipTest('message boxes belong to the system here')
        self.app.after(300, look, 1)
        messagebox.showinfo('Test', 'Hello', parent=self.app)
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0], seen[1])
        self.assert_clock_moves()
        self.assertEqual(self.errors, [])

    def test_clock_survives_a_dropdown_list(self):
        self.game._show_tab('fleet')
        self.spin(0.2)
        box = next(p for p in self.windows() if p.endswith('combobox'))
        self.app.tk.call('ttk::combobox::Post', box)
        self.spin(0.3)
        self.app.tk.call('ttk::combobox::Unpost', box)
        self.assert_clock_moves()
        self.assertEqual(self.errors, [])

    def test_one_error_is_reported_and_the_clock_carries_on(self):
        real = self.game.engine.tick

        def broken(hours):
            self.game.engine.tick = real
            raise ValueError('broken once')
        self.game.engine.tick = broken
        self.spin(0.3)
        self.assertEqual(self.errors, ['ValueError'])
        self.assert_clock_moves()

    def test_an_error_that_keeps_coming_pauses_the_game(self):
        def broken(hours):
            raise ValueError('broken for good')
        real, self.game.engine.tick = self.game.engine.tick, broken
        self.spin(0.6)
        self.assertEqual(self.errors, ['ValueError'])       # printed once, not every frame
        self.assertEqual(self.game._speed_idx, 0)
        self.game.engine.tick = real
        self.game._set_speed(1)
        self.assert_clock_moves()


if __name__ == '__main__':
    unittest.main()
