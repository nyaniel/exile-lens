"""Small, bounded interface to the isolated Path of Building process."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import threading
from xml.etree import ElementTree
import zlib

ROOT = Path(__file__).resolve().parents[1]
BUILD_LIMIT = 4 * 1024 * 1024
ITEM_LIMIT = 16 * 1024
ENGINE_REV = json.loads((ROOT / "sources.json").read_text())["engine"]["url"].split("/")[-1]
GRANTED_LEVEL = re.compile(
    r"^Grants Skill: Level ([1-9][0-9]?) ([A-Za-z][A-Za-z ']{0,79}) \(Max Level ([1-9][0-9]?)\)(?=\r?$)", re.M)


class Problem(Exception):
    """Safe to show to the player. Never include clipboard or export data."""


def _pob_item(text):
    # PoB expects the source cap and applies character/attribute requirements
    # itself. A literal "(Max Level N)" becomes part of the skill name.
    def granted(match):
        if int(match[1]) <= int(match[3]) <= 20:
            return f"Grants Skill: Level {match[3]} {match[2]}"
        return match[0]

    return GRANTED_LEVEL.sub(granted, text)


def _pob_xml(xml):
    if " (Max Level " not in xml:
        return xml
    root = ElementTree.fromstring(xml)
    for item in root.findall("Items/Item"):
        if item.text:
            item.text = _pob_item(item.text)
    return ElementTree.tostring(root, encoding="unicode")


def default_build():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "exile-lens/build.xml"


def read_file(path, limit, label):
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY), "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                raise Problem(f"Choose a regular {label} file.")
            data = f.read(limit + 1)
    except OSError:
        raise Problem(f"Cannot read the {label} file.") from None
    if len(data) > limit:
        raise Problem(f"The {label} file exceeds the size limit.")
    return data


def parse_build(raw):
    if len(raw) > BUILD_LIMIT:
        raise Problem("Build exceeds 4 MiB.")
    try:
        raw = raw.removeprefix(b"\xef\xbb\xbf").strip()
        if not raw.startswith(b"<"):
            code = b"".join(raw.split())
            compressed = base64.b64decode(code + b"=" * (-len(code) % 4), altchars=b"-_", validate=True)
            stream = zlib.decompressobj()
            raw = stream.decompress(compressed, BUILD_LIMIT + 1)
            if len(raw) > BUILD_LIMIT or not stream.eof or stream.unused_data:
                raise ValueError
        xml = raw.decode("utf-8-sig").strip()
        if "<!" in xml or "\0" in xml:
            raise ValueError
        root = ElementTree.fromstring(xml)
        if root.tag != "PathOfBuilding2" or len(root.findall("Build")) != 1:
            raise ValueError
        build, tree, items = root.find("Build"), root.find("Tree"), root.find("Items")
        if build.get("targetVersion") != "0_1" or tree is None or items is None:
            raise ValueError
        index = int(tree.get("activeSpec", "1"))
        if not 1 <= index <= len(tree.findall("Spec")):
            raise ValueError
        spec = tree.findall("Spec")[index - 1]
        if spec.get("treeVersion") != "1_0":
            raise Problem("Convert the active tree to 1.0 in PoB2, then export again.")
        for node in tree.findall("Spec"):
            if node.get("treeVersion") not in {"0_1", "0_2", "0_3", "0_4", "0_5", "1_0"}:
                raise ValueError
        active = items.get("activeItemSet", "1")
        sets = [s for s in items.findall("ItemSet") if s.get("id") == active]
        if len(sets) != 1:
            raise ValueError
        slots = {s.attrib["name"]: int(s.attrib["itemId"]) for s in sets[0].findall("Slot")
                 if s.get("itemId") != "0"}
        if not slots:
            raise Problem("Equip your current gear in PoB2 before exporting.")
        draft = build.get("exileLensGuide") == "true"
        worn = [s.get("name") for s in sets[0].findall("Slot")
                if s.get("exileLensWorn") == "true" and s.get("name") in slots]
        counted = [g.find("Gem").get("nameSpec", "") for g in root.findall("Skills/SkillSet/Skill")
                   if g.get("includeInFullDPS") == "true" and g.find("Gem") is not None]
        return {"xml": xml, "equipped": slots, "guide": draft or sets[0].get("title") == "Guide estimate",
                "worn": worn, "draft": draft and len(items.findall("ItemSet")) == 1,
                "token": build.get("exileLensProgress"), "observed": int(build.get("exileLensLogLevel", "0")),
                "counted": counted}
    except (ValueError, ElementTree.ParseError, KeyError, zlib.error, LookupError):
        raise Problem("Use a local PoB2 XML save or export code, up to 4 MiB.") from None


def parse_item(data):
    if len(data) > ITEM_LIMIT:
        raise Problem("Item exceeds 16 KiB.")
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n").strip()
    except UnicodeError:
        raise Problem("Copy the item as English text.") from None
    lines = text.split("\n")
    if (not re.match(r"^(?:Item Class: [^\n]{1,80}\n)?Rarity: (?:Rare|Unique|Magic|Normal|Relic)\n", text, re.I)
            or len(lines) > 180 or max(map(len, lines)) > 1024 or "--------" not in lines
            or text.count("Rarity:") != 1 or any(not line.isprintable() for line in lines)):
        raise Problem("Hover identified gear, press Ctrl+C, then check again.")
    if "Unidentified" in lines:
        raise Problem("Identify the item before comparing it.")
    return text


def _bounded_read(proc, action, timeout):
    # Covers a stopped worker, a blocked pipe in either direction and a stalled
    # clipboard owner. read(limit + 1) bounds memory even for an infinite sender.
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    try:
        return action()
    except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired):
        raise Problem("The local process did not return a valid result in time.") from None
    finally:
        timer.cancel()
        timer.join()


def clipboard():
    # Exactly one data request. Never list types, watch, write back or retry.
    cmd = ["/usr/bin/wl-paste", "--no-newline", "--type", "text"]
    try:
        with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as proc:
            try:
                data = _bounded_read(proc, lambda: proc.stdout.read(ITEM_LIMIT + 1), 2)
                if len(data) > ITEM_LIMIT:
                    raise Problem("Clipboard text exceeds 16 KiB.")
                if proc.wait(timeout=0.5):
                    raise Problem("No text available. Copy an item first.")
            finally:
                if proc.poll() is None:
                    proc.kill()
    except (OSError, subprocess.TimeoutExpired):
        raise Problem("Check Wayland and wl-clipboard.") from None
    return parse_item(data)


ERRORS = {
    "build": "PoB could not load all equipped gear. Re-save the build in current PoB2.",
    "unknown": "PoB could not identify this base item.",
    "slot": "No compatible active slot in this build.",
    "unsupported": "Flasks and charms have activation rules. Check them in PoB.",
    "calculation": "PoB could not evaluate this item.",
}


class Engine:
    """One caller at a time. Start over on a changed export or worker failure."""
    def __init__(self, build, *, directory=ROOT / "build" / "engine"):
        self.build = build
        self.directory = directory
        self.proc = self.info = self.digest = None

    def close(self):
        if self.proc is not None:
            self.proc.kill()
            self.proc.wait()
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.proc = self.info = self.digest = None

    def _exchange(self, request, timeout):
        proc = self.proc

        def exchange():
            proc.stdin.write(json.dumps(request, ensure_ascii=False).encode() + b"\n")
            proc.stdin.flush()
            line = proc.stdout.readline(256 * 1024)
            if not line:
                if proc.wait(timeout=1) == 77:
                    raise Problem("Landlock and seccomp are required for PoB.")
                raise Problem("PoB stopped or timed out. Check the build and engine.")
            if not line.endswith(b"\n"):
                raise Problem("PoB returned too much data.")
            return json.loads(line)

        try:
            result = _bounded_read(proc, exchange, timeout)
            if not isinstance(result, dict):
                raise Problem("Invalid PoB response.")
            if result.get("error") in ("slot", "unknown", "unsupported"):
                return result
            if "error" in result:
                raise Problem(ERRORS.get(result["error"], "PoB error."))
            return result
        except Problem:
            self.close()
            raise

    def load(self, *, source=None):
        # A staged draft can be verified in this worker before atomic replacement.
        raw = read_file(source or self.build, BUILD_LIMIT, "PoB2 build")
        digest = hashlib.sha256(raw).digest()
        if self.digest == digest and self.proc.poll() is None:
            return self.info
        self.close()
        request = parse_build(raw)
        try:
            self.proc = subprocess.Popen([ROOT / "build" / "worker"], cwd=self.directory,
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, env={"LANG": "C"})
        except OSError:
            raise Problem("Missing PoB worker. Run make first.") from None
        self.info = self._exchange({"xml": _pob_xml(request["xml"]), "equipped": request["equipped"]}, 30)
        self.info.update(guide=request["guide"], worn=request["worn"], draft=request["draft"])
        self.progress_id, self.logged_level = request["token"], request["observed"]
        if self.progress_id and self.info["draft"]:
            self.info["guideSkills"] = request["counted"]
        self.digest = digest
        return self.info

    def gear_build(self):
        info = self.load()
        if self.progress_id and self.build.absolute() == default_build().absolute():
            from .progression import sync
            try:
                return sync(self, info)
            except (OSError, Problem):
                # A failed transition must not turn into a saved comparison
                # against a half-built stage. Re-read the validated disk file.
                return dict(self.load(), followPaused=True)
        return info

    def compare(self, item, *, crafting=False):
        if not self.info:
            self.load()
        result = self._exchange({"item": _pob_item(item.split("\nNote:", 1)[0]), "crafting": crafting}, 10)
        if "error" in result:
            raise Problem(ERRORS[result["error"]])
        return result
