"""Opt-in, on-demand leveling for the Witch minion guide. No background reader."""
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
from xml.etree import ElementTree as ET

from .engine import Problem, read_file
from .planner import _edit_draft, active, catalog, convert, variant

# Only the English local system format. Party members can appear here too.
# Never accept chat prefixes, a substring of a message or a partial last line.
EVENT = re.compile(
    rb"^\d{4}/\d\d/\d\d \d\d:\d\d:\d\d \d{1,18} [0-9a-fA-F]{1,16} "
    rb"\[INFO Client \d{1,12}\] : ([\w\x80-\xff]{1,96}) "
    rb"\((Witch|Infernalist)\) is now level ([1-9][0-9]?|100)\r?\n", re.M)
TAIL = 4 * 1024 * 1024
SETTINGS_LIMIT = 128 * 1024


def client_log():
    return Path.home() / ".local/share/Steam/steamapps/common/Path of Exile 2/logs/Client.txt"


def identities(salt):
    """Return salted fingerprints and highest observed levels, never log text."""
    try:
        flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
        with os.fdopen(os.open(client_log(), flags), "rb") as stream:
            meta = os.fstat(stream.fileno())
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid():
                return {}
            start = max(0, meta.st_size - TAIL)
            stream.seek(start)
            data = stream.read(TAIL)
    except OSError:
        return {}
    found = {}
    for match in EVENT.finditer(data, int(start > 0)):
        key = hashlib.sha256(salt.encode("ascii") + match[1]).hexdigest()
        candidate = (int(match[3]), match[2] == b"Infernalist")
        found[key] = max(found.get(key, (0, False)), candidate)
    return found


# PoB 1.0 active gem level requirements. The Act 1 targets come from the
# published Witch path. Higher-level stages use the character-level ceiling.
GEM_LEVELS = (1, 3, 6, 10, 14, 18, 22, 26, 31, 36, 41, 46, 52, 58, 64, 66, 72, 78, 84, 90)
ACT_STARTS = (1, 17, 33, 46, 58, 65)
ACT_ONE = {"Skeletal Arsonist": 5, "Raging Spirits": 4, "Flame Wall": 3, "Unearth": 4, "Contagion": 4}
ARSONIST = "Skeletal Arsonist"
SPIRITS = "Raging Spirits"
WALL = "Flame Wall"


def guide_stages(archive):
    """Retain only the build identifiers and skill intervals, never gear or URLs."""
    def gem(row):
        return {k: row[k] for k in ("id", "level_interval") if k in row}

    stages = []
    for index in (1, 2, 3):
        doc = variant(archive, index)
        try:
            if doc["ascendancy"] != "Witch1":
                raise ValueError
            stages.append(dict(passives=[gem(row) for row in doc["passives"]],
                               skills=[dict(gem(row), support_skills=[gem(s) for s in row.get("support_skills", [])])
                                       for row in doc["skills"]]))
        except (TypeError, KeyError, ValueError, AttributeError):
            raise Problem("Expected the Infernalist leveling guide with the Witch path first.") from None
    return stages


def route(stages, level, act, ascended, lookup):
    """Follow connected guide nodes in order, deduplicating repeated travel nodes."""
    budget = level - 1 + sum(points for chapter, at, points in lookup["points"].values()
                             if chapter < act or (chapter == act and at <= level))
    neighbours = defaultdict(set)
    for node, (links,) in lookup["links"].items():
        for other in links:
            neighbours[node].add(other)
            neighbours[other].add(node)
    start, = lookup["start"]["Witch"]
    attributes = {key: string_id for string_id, (key, is_attr, asc) in lookup["node"].items()
                  if is_attr and not asc}
    taken = {start}
    choices, ascendancy = {}, {}
    for stage in stages:
        for row in active(stage["passives"], level):
            node, _, asc = lookup["node"][row["id"]]
            (ascendancy if asc else choices)[node] = row
    ordered = []
    while len(ordered) < budget:
        node = next((n for n in choices if n not in taken and neighbours[n] & taken), None)
        if node is None:
            # Some exports omit a travel node between clusters. Spend a point
            # only on an unambiguous one-node attribute connection.
            for goal in choices:
                if goal in taken:
                    continue
                links = [n for n in neighbours[goal] if n not in taken and n in attributes
                         and neighbours[n] & taken]
                if len(links) == 1:
                    node = links[0]
                    break
            if node is None:
                break
            ordered.append(dict(id=attributes[node]))
        else:
            ordered.append(choices[node])
        taken.add(node)
    if ascended:
        ordered.extend(ascendancy.values())
    return ordered


def step(root, stages, level, ascended, lookup):
    """Update only the guide-owned parts. All existing item IDs and wear marks stay intact."""
    act = sum(level >= threshold for threshold in ACT_STARTS)
    index = 2 if level >= 40 else 1 if act >= 2 or ascended else 0
    stages = stages[:index + 1]
    groups = {}
    for row in active(stages[-1]["skills"], level):
        title = lookup["gem"][row["id"]][1]
        # Weapon and ascendancy grants come from the equipped items and tree.
        # An unspecified spectre cannot be used as a concrete damage source.
        if title in (*ACT_ONE, "Pain Offering", "Elemental Weakness"):
            if (title == "Contagion" and level < 2) or (title == WALL and level < 3):
                continue
            groups[title] = row
    main = "Unearth" if level < 6 else ARSONIST if index < 2 else SPIRITS
    if main not in groups or (level >= 10 and not {SPIRITS, WALL}.issubset(groups)):
        raise Problem("Missing the expected minion skills in this Witch guide stage.")
    doc = dict(ascendancy="Witch1", skills=list(groups.values()),
               passives=route(stages, level, act, ascended, lookup))
    ceiling = sum(level >= required for required in GEM_LEVELS)
    xml = convert(doc, level, ceiling, main, "int", [], None if ascended else 150, act,
                  lookup=lookup, keep_items=root.find("Items"))
    template = ET.fromstring(xml)
    counted = {main}
    if level >= 6:
        counted.update((ARSONIST, SPIRITS, WALL))
    for group in template.findall("Skills/SkillSet/Skill"):
        gem = group.find("Gem")
        name = gem.get("nameSpec")
        group.set("includeInFullDPS", str(name in counted).lower())
        if index == 0:
            gem.set("level", str(min(ceiling, ACT_ONE[name])))
        if level < 3:
            for support in group.findall("Gem")[1:]:
                group.remove(support)
    build = root.find("Build")
    build.attrib.update(template.find("Build").attrib)
    for tag in ("Tree", "Skills", "Config"):
        if root.find(tag) is not None:
            root.remove(root.find(tag))
        root.append(template.find(tag))
    build.set("exileLensAct", str(act))
    if root.find("Notes") is not None and root.findtext("Notes", "").startswith("Witch · Infernalist path ·"):
        root.find("Notes").text = (
            "Witch · Infernalist path · Guide estimate. Check gems, passives, minion counts and quest bonuses."
        )
    return main + " Minion" if main == ARSONIST else main


def settings_file(path, token):
    if not token or not re.fullmatch("[0-9a-f]{32}", token):
        raise Problem("Invalid linked guide identifier.")
    return path.parent / ("follow-" + token + ".json")


def settings(path, token):
    file = settings_file(path, token)
    if file.is_symlink():
        raise Problem("Expected a private local guide file.")
    try:
        doc = json.loads(read_file(file, SETTINGS_LIMIT, "linked guide"))
        if not isinstance(doc["stages"], list) or not re.fullmatch("[0-9a-f]{64}", doc["character"]):
            raise ValueError
        return doc
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        raise Problem("Cannot read linked guide settings. Use exile-lens follow --off to disconnect.") from None


def advance(path, root, level, *, observation=None, profile=None):
    build = root.find("Build")
    if build.get("className") != "Witch":
        raise Problem("This guide is for a Witch.")
    profile = profile or settings(path, build.get("exileLensProgress"))
    ascended = build.get("ascendClassName") == "Infernalist"
    if observation:
        level, ascended = observation
        build.set("exileLensLogLevel", str(level))
    try:
        return step(root, profile["stages"], level, ascended, catalog())
    except (TypeError, ValueError, AttributeError, KeyError, IndexError):
        raise Problem("Guide data does not match the installed PoB version.") from None


def follow(path, archive):
    """Explicit opt-in only. Never follow a log path supplied by a build."""
    token = secrets.token_hex(16)
    file = settings_file(path, token)
    candidates = identities(token)
    if len(candidates) != 1:
        raise Problem("Expected one Witch with level-up messages in the local Steam Client.txt.")
    character, observation = next(iter(candidates.items()))
    profile = dict(character=character, stages=guide_stages(archive))
    payload = json.dumps(profile, separators=(",", ":")).encode()
    if len(payload) > SETTINGS_LIMIT:
        raise Problem("The guide has too many entries.")

    def edit(root, engine, info):
        build = root.find("Build")
        if not info["draft"] or info["class"] != "Witch" or build.get("exileLensProgress"):
            raise Problem("Select an unlinked Witch guide draft first.")
        build.set("exileLensProgress", token)
        return advance(path, root, None, observation=observation, profile=profile)

    with file.open("xb") as out:
        os.fchmod(out.fileno(), 0o600)
        out.write(payload)
    try:
        return _edit_draft(path, edit)
    except Exception:
        file.unlink(missing_ok=True)
        raise


def unfollow(path):
    linked = None

    def edit(root, engine, info):
        nonlocal linked
        attrs = root.find("Build").attrib
        if not attrs.get("exileLensProgress"):
            raise Problem("This draft is not linked.")
        linked = settings_file(path, attrs["exileLensProgress"])
        for key in ("exileLensProgress", "exileLensLogLevel", "exileLensAct"):
            attrs.pop(key, None)

    info = _edit_draft(path, edit)
    if linked.is_file() and not linked.is_symlink():
        linked.unlink(missing_ok=True)
    return info


def sync(engine, info):
    token = engine.progress_id
    if not token or not info["draft"] or info["class"] != "Witch":
        return info
    profile = settings(engine.build, token)
    observed = identities(token).get(profile["character"])
    if not observed:
        return dict(info, followPaused=True)
    if observed[0] <= engine.logged_level:
        return info

    def edit(root, worker, previous):
        return advance(engine.build, root, None, observation=observed, profile=profile)

    return _edit_draft(engine.build, edit, worker=engine, expected=engine.digest)
