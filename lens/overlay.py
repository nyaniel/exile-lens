"""GTK is loaded only by the first show/warm process, never by CLI checks."""
import ctypes
import os

from .engine import Problem
from .evaluate import change, headline, rows

CSS = b"""
window.lens { background: transparent; color: #f5f3ed; font: 15px sans-serif; }
.card { background: rgba(17, 23, 31, 0.97); border: 1px solid #526175;
        border-radius: 13px; padding: 17px 20px; }
.eyebrow { color: #a7b6c9; font-size: 12px; font-weight: 700; letter-spacing: 1px; }
.title { color: #f6dfab; font-size: 20px; font-weight: 700; }
.good { color: #7ce7bb; }
.loss { color: #ff9e95; }
.warn { color: #ffd17c; }
.verdict { font-weight: 800; font-size: 18px; }
.muted { color: #b4c3d5; font-size: 13px; }
.hint { color: #b6dcff; font-size: 13px; font-weight: 600; }
.craft { font-size: 15px; font-weight: 700; }
.detail { color: #d2dfec; font-size: 13px; }
.num { font-family: monospace; font-weight: 600; font-size: 14px; }
.rule { background: #364353; min-height: 1px; margin: 4px 0; }
"""


def save_hint(slots, thumb_buttons):
    if not slots:
        return ("Shift+Back   Level up     ·     Ctrl+Back   Level down" if thumb_buttons else
                "Set your level with exile-lens level <number>")
    first, second = ("Mouse Forward", "Shift+Forward") if thumb_buttons else ("Super+F4", "Super+Shift+F4")
    if len(slots) == 1:
        return f"{first}   Save as worn  ·  {slots[0]}"
    return f"Save   ·   {slots[0]}   {first}      ·      {slots[1]}   {second}"


class Overlay:
    def __init__(self):
        os.environ["GDK_BACKEND"] = "wayland"
        os.environ["GSK_RENDERER"] = "cairo"
        os.environ["GTK_A11Y"] = "none"
        try:
            # Interpose on GTK's Wayland calls before importing Gtk. No global LD_PRELOAD.
            ctypes.CDLL("libgtk4-layer-shell.so.0", mode=ctypes.RTLD_GLOBAL)
            import gi
            import cairo
            gi.require_version("Gtk", "4.0")
            gi.require_version("Gdk", "4.0")
            gi.require_version("Gtk4LayerShell", "1.0")
            from gi.repository import Gdk, GLib, Gtk, Gtk4LayerShell, Pango
        except (OSError, ImportError, ValueError):
            raise Problem("Install GTK4, gtk4-layer-shell, PyGObject and Pycairo.") from None
        Gtk.init()
        self.display = Gdk.Display.get_default()
        if not self.display or not Gtk4LayerShell.is_supported():
            raise Problem("A Wayland compositor with layer-shell support is required.")
        self.glib, self.gtk, self.layer = GLib, Gtk, Gtk4LayerShell
        self.ellipsis = Pango.EllipsizeMode.END
        self.empty = cairo.Region()
        style = Gtk.CssProvider()
        style.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(self.display, style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.window = self.timer = None
        self.on_expire = None
        self.settings = {"seconds": 6, "corner": "top-left", "margin": 42, "monitor": None}

    def configure(self, msg):
        # Retain layout only, never a clipboard payload.
        self.settings = {key: msg[key] for key in self.settings}
        self.thumb_buttons = msg.get("thumb_buttons", False)

    def hide(self):
        if self.timer:
            self.glib.source_remove(self.timer)
            self.timer = None
        if self.window:
            self.window.destroy()
            self.window = None

    def label(self, text, style="", align=0, width=0):
        label = self.gtk.Label(label=str(text), xalign=align, hexpand=True)
        for name in style.split():
            label.add_css_class(name)
        if width:
            label.set_max_width_chars(width)
            label.set_ellipsize(self.ellipsis)
        return label

    def line(self, a, b):
        box = self.gtk.Box(spacing=12)
        box.append(a)
        box.append(b)
        self.card.append(box)

    def open(self, badge, color):
        self.hide()
        gtk, layer = self.gtk, self.layer
        win = self.window = gtk.Window(title="Exile Lens")
        win.set_decorated(False)
        win.set_focusable(False)
        win.set_resizable(False)
        win.add_css_class("lens")
        layer.init_for_window(win)
        layer.set_namespace(win, "exile-lens")
        layer.set_layer(win, layer.Layer.OVERLAY)
        layer.set_keyboard_mode(win, layer.KeyboardMode.NONE)
        layer.set_exclusive_zone(win, -1)
        for side in self.settings["corner"].split("-"):
            edge = getattr(layer.Edge, side.upper())
            layer.set_anchor(win, edge, True)
            layer.set_margin(win, edge, self.settings["margin"])
        monitor = self.settings["monitor"]
        if monitor:
            for output in self.display.get_monitors():
                if output.get_connector() == monitor:
                    layer.set_monitor(win, output)
                    break
        self.card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=8)
        self.card.set_size_request(418, -1)
        self.card.add_css_class("card")
        win.set_child(self.card)
        self.line(self.label("EXILE LENS", "eyebrow"), self.label(badge.upper(), "verdict " + color, 1))

    def show(self):
        def expire():
            self.timer = None
            self.hide()
            if self.on_expire:
                self.on_expire()
        self.window.realize()
        self.window.get_surface().set_input_region(self.empty)
        self.window.set_visible(True)
        self.timer = self.glib.timeout_add(self.settings["seconds"] * 1000, expire)

    def message(self, title, text, color="warn"):
        self.open(title, color)
        label = self.label(text)
        label.set_wrap(True)
        label.set_max_width_chars(45)
        self.card.append(label)
        self.show()

    def result(self, info, result, slots):
        best = result["choices"][0]
        self.open(*headline(info, result))
        self.card.append(self.label(result["name"], "title", width=35))
        source = {"guide": "Guide", "worn": "Worn", "export": "PoB"}[best["reference"]]
        matching = best["verdict"] == "Matches worn"
        reference = (f"Already saved in {best['slot']}" if matching else
                     f"{source}   ·   {best['slot']}   ·   {best['replacing']}")
        self.card.append(self.label(reference, "muted", width=49))
        self.card.append(self.gtk.Separator(css_classes=["rule"]))
        grid = self.gtk.Grid(column_spacing=12, row_spacing=7)
        for i, (title, old, new, diff, delta) in enumerate(rows(info, result, best)):
            if i >= 5:
                break
            tint = "good" if delta > 0 else "loss" if delta < 0 else "muted"
            for j, (text, style) in enumerate([(title, ""), (old, "num muted"), ("→", "muted"),
                                                (new, "num"), (diff, "num " + tint)]):
                grid.attach(self.label(text, style, 1 if j else 0), j, i, 1, 1)
        self.card.append(grid)
        for other in result["choices"][1:]:
            if not matching and other["reference"] == "worn":
                self.card.append(self.label(f"{other['slot']}   ·   DPS {change(other['dps'])}    "
                                            f"EHP {change(other['ehp'])}   ·   {other['verdict']}", "muted"))
        for issue in best["issues"][:3]:
            label = self.label("!   " + issue, "warn", width=48)
            label.set_wrap(True)
            label.set_lines(2)
            self.card.append(label)
        self.card.append(self.gtk.Separator(css_classes=["rule"]))
        if tip := result.get("craft"):
            self.line(self.label("CRAFT", "eyebrow"), self.label(tip["title"], "craft " + tip["tone"], 1))
            self.card.append(self.label(tip["summary"], "muted"))
            for text in tip["details"]:
                label = self.label(text, "detail", width=56)
                label.set_wrap(True)
                label.set_lines(2)
                self.card.append(label)
            self.card.append(self.gtk.Separator(css_classes=["rule"]))
        if slots is not None:
            self.card.append(self.label(save_hint([] if matching and len(slots) == 1 else slots,
                                                  self.thumb_buttons), "hint"))
        context = f"Lv {info['level']}  ·  {info['skill']}  ·  Set {info['weaponSet']}"
        if info.get("guideSkills"):
            short = {"Skeletal Arsonist": "Arsonist", "Raging Spirits": "Spirits", "Flame Wall": "Wall"}
            context = f"Lv {info['level']}  ·  " + " + ".join(short.get(s, s) for s in info["guideSkills"])
        source = "Guide estimate" if info["guide"] else "PoB2"
        if info.get("followPaused"):
            source = "Level sync paused"
        self.line(self.label(context, "muted", width=32),
                  self.label(source, "warn" if info.get("followPaused") else "muted", 1))
        self.show()
