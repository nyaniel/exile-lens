"""Keep the engine hot for a short play session. No clipboard access here."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import socket
import stat
from typing import NamedTuple

from .engine import Engine, Problem, default_build, parse_item
from .crafting import compare
from .planner import SLOTS, record, set_level

IDLE_SECONDS = 300
MAX_PACKET = 40 * 1024


class Card(NamedTuple):
    raw: str
    slots: list[str]
    digest: bytes
    weight: int


class Confirmation(NamedTuple):
    title: str
    message: str


def valid(packet):
    if not isinstance(packet, dict):
        return False
    if packet.get("action") == "remember":
        return set(packet) == {"action", "second"} and type(packet["second"]) is bool
    if packet.get("action") == "adjust":
        return (set(packet) == {"action", "delta"} and type(packet["delta"]) is int
                and packet["delta"] in (-1, 1))
    if packet.get("action") != "show":
        return packet.get("action") in ("warm", "dismiss", "stop")
    if any(type(packet.get(flag, False)) is not bool for flag in ("can_save", "thumb_buttons")):
        return False
    for key, minimum, maximum in (("seconds", 1, 60), ("margin", 0, 500), ("weight", 0, 100)):
        if type(packet.get(key)) is not int or not minimum <= packet[key] <= maximum:
            return False
    if packet.get("corner") not in ("top-left", "top-right", "bottom-left", "bottom-right"):
        return False
    if "monitor" not in packet:
        return False
    for key, limit in (("monitor", 128), ("error", 256)):
        value = packet.get(key)
        if value is not None and (not isinstance(value, str) or not value.isprintable() or len(value) > limit):
            return False
    return bool(packet.get("error")) or isinstance(packet.get("item"), str)


def address(build):
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", ""))
    if not runtime.is_absolute() or not os.environ.get("WAYLAND_DISPLAY"):
        raise Problem("Run the overlay inside your Wayland session.")
    info = runtime.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise Problem("XDG_RUNTIME_DIR must be private to your user.")
    key = os.environ["WAYLAND_DISPLAY"] + "\0" + str(build.absolute())
    return runtime / ("exile-lens-" + hashlib.sha256(os.fsencode(key)).hexdigest()[:16] + ".sock")


def dispatch(build, message):
    path = address(build)
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.settimeout(0.3)
        # Serialize bind and stale socket recovery, but never block on another
        # user's runtime directory or unlink a non-socket.
        lock = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                sock.sendto(json.dumps(message, ensure_ascii=False).encode(), str(path))
                return
            except ConnectionRefusedError:
                if not stat.S_ISSOCK(path.lstat().st_mode):
                    raise Problem("Unexpected file at the overlay socket.")
                path.unlink()
            except FileNotFoundError:
                pass
            if message["action"] in ("stop", "dismiss", "remember"):
                return
            sock.bind(str(path))
            os.chmod(path, 0o600)
            sock.setblocking(False)
        finally:
            os.close(lock)
        try:
            from .overlay import Overlay
            session = Session(Engine(build), Overlay())
            session.run(sock, message)
        finally:
            path.unlink(missing_ok=True)


class Session:
    def __init__(self, engine, view):
        self.engine = engine
        self.view = view
        self.glib = view.glib
        self.loop = self.glib.MainLoop()
        self.generation = 0
        self.expiry = self.loading = None
        self.pending = None
        self.visible = None
        self.adjusting = None
        self.view.on_expire = self.forget
        self.executor = ThreadPoolExecutor(max_workers=1)

    def forget(self):
        self.visible = None

    def run(self, sock, first):
        def receive(*_):
            try:
                raw = sock.recv(MAX_PACKET + 1)
                if len(raw) <= MAX_PACKET:
                    self.submit(json.loads(raw))
            except (ValueError, AttributeError, TypeError, KeyError, RecursionError, BlockingIOError):
                pass
            return True

        self.glib.io_add_watch(sock.fileno(), self.glib.PRIORITY_DEFAULT, self.glib.IO_IN, receive)
        try:
            self.submit(first.copy())
            first.clear()
            self.loop.run()
        finally:
            self.executor.shutdown(wait=True, cancel_futures=True)
            self.engine.close()

    def submit(self, packet):
        if not valid(packet):
            return
        action = packet["action"]
        snapshot = self.visible or self.adjusting
        if action == "remember":
            if not self.visible or len(self.visible.slots) <= int(packet["second"]):
                return
            slot = self.visible.slots[int(packet["second"])]
        if action == "adjust":
            if self.engine.build.absolute() != default_build().absolute():
                return
            self.adjusting = snapshot
        else:
            self.adjusting = None
        self.forget()
        self.generation += 1
        for timer in [self.expiry, self.loading]:
            if timer:
                self.glib.source_remove(timer)
        self.loading = None
        if self.pending:
            self.pending.cancel()
            self.pending = None
        self.view.hide()
        if action == "stop":
            self.loop.quit()
            return
        self.expiry = self.glib.timeout_add_seconds(IDLE_SECONDS, self.loop.quit)
        if action == "dismiss":
            return
        gen = self.generation
        if action == "show":
            self.view.configure(packet)
            if packet.get("error"):
                self.view.message("Check item", packet["error"])
                return
            self.loading = self.glib.timeout_add(160, self.waiting)
        # Queue explicit edits in order. Only obsolete read-only checks can be cancelled.
        if action == "adjust":
            self.view.message("Updating level", "Recalculating your guide in Path of Building…")
            job = self.executor.submit(self.adjust, packet["delta"], snapshot, gen)
        elif action == "remember":
            self.view.message("Saving worn gear", f"Checking {slot} in Path of Building…")
            job = self.executor.submit(self.save, snapshot.raw, slot, snapshot.digest)
        else:
            job = self.pending = self.executor.submit(self.calculate, packet, gen)
        job.add_done_callback(lambda future: self.glib.idle_add(self.finish, gen, future))

    def waiting(self):
        self.loading = None
        self.view.message("Comparing gear", "Loading your build in Path of Building 2…")

    def calculate(self, packet, generation):
        info = self.engine.gear_build() if packet.get("can_save") else self.engine.load()
        if packet["action"] == "show":
            digest = self.engine.digest
            raw = parse_item(packet["item"].encode())
            result = compare(self.engine, info, raw, packet["weight"],
                             obsolete=lambda: generation != self.generation)
            snapshot = None
            if packet.get("can_save") and info["draft"] and self.engine.build.absolute() == default_build().absolute():
                slots = sorted(c["slot"] for c in result["choices"]
                               if c["slot"] in SLOTS.values() and not c["dropsOffhand"])
                if slots:
                    # An over-level item may be recalculated, but never saved yet.
                    snapshot = Card(raw, slots if result["level"] <= info["level"] else [],
                                    digest, packet["weight"])
            return info, result, snapshot

    def adjust(self, delta, card, generation):
        updated = set_level(self.engine.build, delta, relative=True, worker=self.engine)
        if card and generation == self.generation:
            return self.calculate(dict(action="show", item=card.raw, weight=card.weight, can_save=True), generation)
        return Confirmation(f"Level {updated['level']}", f"{updated['skill']}  ·  Guide updated. Equipment unchanged.")

    def save(self, raw, slot, digest):
        updated = record(self.engine.build, slot, raw, worker=self.engine, expected=digest)
        count = len(updated["worn"])
        return Confirmation("Saved as worn",
                            f"{slot}  ·  Level {updated['level']}  ·  {count} slot{'s' if count != 1 else ''} saved")

    def finish(self, generation, future):
        if generation != self.generation:
            return
        self.adjusting = None
        if self.loading:
            self.glib.source_remove(self.loading)
            self.loading = None
        try:
            value = future.result()
            if isinstance(value, Confirmation):
                self.view.message(*value, "good")
            elif value:
                info, result, snapshot = value
                self.view.result(info, result, snapshot.slots if snapshot else None)
                self.visible = snapshot
        except Problem as e:
            self.view.message("Check build or item", str(e))
        except Exception:
            self.view.message("Comparison unavailable", "Check this item in PoB2.")
        self.pending = None
