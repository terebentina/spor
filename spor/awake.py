"""Keep the screen on while a task runs, the way a video player does; it may lock again when the task ends.

A locked screen stops Spor (it cannot see or reach the desktop any more), so a long task done while the
user is away ended with "screen-locked". It uses org.freedesktop.ScreenSaver.Inhibit on the session bus (KDE,
GNOME, Xfce ...); the hold also ends when Spor exits.
"""
from __future__ import annotations

import threading


class Awake:
    def __init__(self, app: str = "Spor", log=None):
        self.app, self.log = app, log or (lambda t: None)
        self.cookie = None
        self.held = False
        self._lock = threading.Lock()
        self._bus = None

    def hold(self, why: str = "Spor is working on a task"):
        with self._lock:
            if self.held:
                return
            try:
                from gi.repository import Gio, GLib
                if self._bus is None:
                    self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
                r = self._bus.call_sync("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver",
                                        "Inhibit", GLib.Variant("(ss)", (self.app, why)), GLib.VariantType("(u)"),
                                        Gio.DBusCallFlags.NONE, 3000, None)
                self.cookie = r.unpack()[0]
                self.held = True
            except Exception as e:  # noqa: BLE001  no screen saver service: nothing to keep awake
                self.log(f"awake: could not keep the screen on ({e})")

    def release(self):
        with self._lock:
            if not self.held:
                return
            self.held = False
            try:
                if self.cookie is not None:
                    from gi.repository import Gio, GLib
                    self._bus.call_sync("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver",
                                        "UnInhibit", GLib.Variant("(u)", (self.cookie,)), None, Gio.DBusCallFlags.NONE, 3000, None)
            except Exception as e:  # noqa: BLE001
                self.log(f"awake: could not let the screen lock again ({e})")
            self.cookie = None
