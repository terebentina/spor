"""Live test, inside a private headless KWin with a tray of the test's own: the tray icon appears, its menu says what applies now and does it,
opens the settings and closes them again. Without a tray the island starts too.
Run: scripts/contained.sh -- .venv/bin/python tests/tray.py"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from spor.sandbox import Sandbox  # noqa: E402

sb = Sandbox("tray", 76, kind="wayland").start(fresh=True)
ok = []
WATCHER = """<node><interface name="org.kde.StatusNotifierWatcher"><method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method>
<property name="IsStatusNotifierHostRegistered" type="b" access="read"/><property name="ProtocolVersion" type="i" access="read"/></interface></node>"""


def check(name, cond, extra=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, "" if cond else extra, flush=True)


try:
    os.environ.update(sb.a11y_env())
    os.environ["XDG_DATA_HOME"] = str(sb.home / ".local/share")
    os.environ["XDG_CONFIG_HOME"] = str(sb.home / ".config")
    from gi.repository import Gio, GLib
    from spor.overlay import SETTINGS_APP, Overlay
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    turn = GLib.MainContext.default().iteration

    def wait_for(f, s=5.0):
        end = time.time() + s
        while time.time() < end:
            v = f()
            if v:
                return v
            while turn(False):
                pass
            time.sleep(0.05)
        return f()

    def call(name, path, iface, method, args=None):
        return bus.call_sync(name, path, iface, method, args, None, Gio.DBusCallFlags.NONE, 3000, None).unpack()

    def here(name):
        return call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "NameHasOwner", GLib.Variant("(s)", (name,)))[0]

    ov = Overlay(tray=True)
    check("without a tray the island starts", ov.ready.wait(8))
    icons = []

    def called(_bus, sender, _path, _iface, _method, args, inv):
        icons.append((sender, args.unpack()[0]))
        inv.return_value(None)
    bus.register_object("/StatusNotifierWatcher", Gio.DBusNodeInfo.new_for_xml(WATCHER).interfaces[0], called,
                        lambda _b, _s, _p, _i, prop: GLib.Variant("b", True) if prop.startswith("Is") else GLib.Variant("i", 0), None)
    Gio.bus_own_name_on_connection(bus, "org.kde.StatusNotifierWatcher", Gio.BusNameOwnerFlags.NONE, None, None)
    check("a tray that comes later gets the icon", wait_for(lambda: icons))
    who, path = icons[0]

    def prop(name):
        return call(who, path, "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", ("org.kde.StatusNotifierItem", name)))[0]
    check("it is shown, and its picture is there", prop("Status") == "Active" and (Path(prop("IconThemePath")) / f"{prop('IconName')}.svg").exists(),
          (prop("Status"), prop("IconThemePath"), prop("IconName")))

    def menu():
        """What the menu shows: {words: number}."""
        _, (_, _, items) = call(who, prop("Menu"), "com.canonical.dbusmenu", "GetLayout", GLib.Variant("(iias)", (0, -1, [])))
        return {p["label"]: n for n, p, _ in items if p.get("label") and p.get("visible", True)}

    def click(words):
        call(who, prop("Menu"), "com.canonical.dbusmenu", "Event", GLib.Variant("(isvu)", (menu()[words], "clicked", GLib.Variant("i", 0), 0)))

    check("at first there is no microphone to switch and nothing to undo", {"Settings…", "Phone…", "Type a task…", "Quit Spor"} <= set(menu())
          and not {"Undo last task", "Turn the microphone on", "Turn the microphone off"} & set(menu()), list(menu()))
    switched = []
    ov.on_mic = switched.append
    ov.send(mic=True, can_undo=True)
    check("with a microphone and a finished task there is", wait_for(lambda: {"Turn the microphone off", "Undo last task"} <= set(menu())), list(menu()))
    click("Turn the microphone off")
    check("the microphone is switched off, and the menu knows", wait_for(lambda: switched == [False] and "Turn the microphone on" in menu()), (switched, list(menu())))
    ov.send(busy=True)
    check("no Undo while a task runs", wait_for(lambda: "Undo last task" not in menu()), list(menu()))
    ov.send(busy=False)

    ov.send(confirm={"id": 1, "text": "Send it?", "seconds": 30})
    check("no typing while a question is open", wait_for(lambda: "Type a task…" not in menu()), list(menu()))
    ov.send(confirm_done=1)
    check("and again after it", wait_for(lambda: "Type a task…" in menu()), list(menu()))

    click("Settings…")
    check("Settings opens the window", wait_for(lambda: here(SETTINGS_APP) and "Close settings" in menu(), 15), list(menu()))
    time.sleep(1.5)
    click("Close settings")
    check("and closes it again", wait_for(lambda: not here(SETTINGS_APP) and "Settings…" in menu(), 8), list(menu()))

    closed = []
    ov.on_close = lambda: closed.append(1)
    click("Quit Spor")
    check("Quit asks Spor to close", wait_for(lambda: closed))
    ov.close()

    n = len(icons)
    ov = Overlay()
    ov.ready.wait(8)
    time.sleep(1.5)
    check("a single task has no icon", not wait_for(lambda: len(icons) > n, 0.5), icons)
    ov.close()
finally:
    sb.stop()
print(f"{sum(ok)}/{len(ok)}")
sys.exit(0 if ok and all(ok) else 1)
