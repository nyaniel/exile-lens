"""Convert an explicit, local Build Planner variant into an editable PoB2 draft."""
from collections import defaultdict
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree as ET
import zipfile
import zlib

from .engine import BUILD_LIMIT, ITEM_LIMIT, ROOT, Engine, Problem, parse_build, parse_item, read_file

SLOTS = {
    "Weapon1": "Weapon 1", "Offhand1": "Weapon 2", "Helm1": "Helmet",
    "BodyArmour1": "Body Armour", "Boots1": "Boots", "Belt1": "Belt",
    "Gloves1": "Gloves", "Amulet1": "Amulet", "Ring1": "Ring 1", "Ring2": "Ring 2",
}


def variant(path, number):
    raw = read_file(path, BUILD_LIMIT, "planner")
    try:
        if raw.startswith(b"PK"):
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                files = [f for f in archive.infolist() if f.filename.endswith(".build")]
                if not 1 <= number <= len(files):
                    raise Problem(f"Choose --variant 1 through {len(files)}.")
                member = files[number - 1]
                # No extraction, links, arbitrary compression or archive-controlled paths.
                if (member.file_size > BUILD_LIMIT or member.flag_bits & 1 or
                        member.compress_type not in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED)):
                    raise ValueError
                with archive.open(member) as f:
                    raw = f.read(BUILD_LIMIT + 1)
        elif number != 1:
            raise Problem("Single .build files only have variant 1.")
        doc = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(doc, dict):
            raise ValueError
        return doc
    except (zipfile.BadZipFile, ValueError, RuntimeError, OSError, EOFError, zlib.error):
        raise Problem("Cannot read this Build Planner file.") from None


def active(rows, level):
    if not isinstance(rows, list) or len(rows) > 1024:
        raise ValueError
    for entry in rows:
        row = {"id": entry} if isinstance(entry, str) else entry
        interval = row.get("level_interval", [1, 100])
        if isinstance(interval, int):
            interval = [interval, 100]
        if interval[0] <= level <= (interval[1] if len(interval) > 1 else 100):
            yield row


def guide_gear(doc, level):
    for row in active(doc.get("inventory_slots", []), level):
        slot = SLOTS.get(row["inventory_id"])
        if not slot or row.get("unique_name"):
            continue
        # Only accept a base followed by a numbered list. Prose is not equipment.
        lines = row.get("additional_text", "").strip().splitlines()
        if not lines or len(lines) > 20 or not re.fullmatch(r"[\w '\-]{2,64}", lines[0]):
            continue
        mods = [re.sub(r"^\d+[.)]\s*", "", s) for s in lines[1:] if re.match(r"^\d+[.)]", s)]
        yield slot, "\n".join(["Rarity: RARE", "Guide " + lines[0], lines[0], "Implicits: 0", *mods])


def _add_items(root, doc, level, gear):
    items = ET.SubElement(root, "Items", activeItemSet="1")
    equipped = dict(guide_gear(doc, level))
    worn = set()
    for arg in gear:
        slot, _, path = arg.partition("=")
        if not path or slot not in SLOTS.values():
            raise Problem("Use --gear 'Weapon 1=bow.txt' or another PoB equipment slot.")
        equipped[slot] = parse_item(read_file(path, ITEM_LIMIT, "gear"))
        worn.add(slot)
    if not equipped:
        raise Problem("No usable equipment. Add your own with --gear, especially for unique-only guides.")
    for i, text in enumerate(equipped.values(), 1):
        ET.SubElement(items, "Item", id=str(i)).text = text
    chosen = ET.SubElement(items, "ItemSet", id="1", title="Guide estimate", weaponSet="1")
    for i, slot in enumerate(equipped, 1):
        entry = ET.SubElement(chosen, "Slot", name=slot, itemId=str(i))
        if slot in worn:
            entry.set("exileLensWorn", "true")


def catalog():
    lookup = defaultdict(dict)
    for kind, key, *val in json.loads((ROOT / "build/catalog.json").read_text()):
        lookup[kind][key] = val
    return lookup


def convert(doc, level, gem_level, main, attribute, gear, early_points=None, act=None, only_main=False,
            *, lookup=None, keep_items=None):
    lookup = lookup or catalog()
    try:
        class_id, name, ascendancy = lookup["class"][doc["ascendancy"]]
        root = ET.Element("PathOfBuilding2")
        ET.SubElement(root, "Build", level=str(level), targetVersion="0_1", viewMode="TREE",
                      className=name, ascendClassName=ascendancy if early_points is None else "None",
                      characterLevelAutoMode="false",
                      mainSocketGroup="1", exileLensGuide="true")
        tree = ET.SubElement(root, "Tree", activeSpec="1")
        # Planner exports can repeat a node. A second attribute override for
        # the same ID would silently undo the first one when PoB loads it.
        nodes, attrs, sets = {}, [], defaultdict(list)
        for row in active(doc["passives"], level):
            key, is_attr, asc_node = lookup["node"][row["id"]]
            if early_points is not None and (asc_node or len(nodes) >= early_points):
                continue
            weapon = row.get("weapon_set") or 0
            key = str(key)
            if key in nodes:
                if weapon != nodes[key]:
                    raise Problem("Conflicting weapon sets on one passive. Check the planner in PoB2.")
                continue
            nodes[key] = weapon
            if is_attr:
                attrs.append(key)
            if weapon in (1, 2, 3):
                sets[weapon].append(key)
        spec = ET.SubElement(tree, "Spec", treeVersion="1_0", nodes=",".join(nodes),
                             classInternalId=str(class_id),
                             ascendancyInternalId=doc["ascendancy"] if early_points is None else "")
        ET.SubElement(spec, "Sockets")
        for weapon, ids in sets.items():
            ET.SubElement(spec, f"WeaponSet{weapon}", nodes=",".join(ids))
        ET.SubElement(ET.SubElement(spec, "Overrides"), "AttributeOverride",
                      **{a + "Nodes": ",".join(attrs) if a == attribute else "" for a in ("str", "dex", "int")})
        skills = ET.SubElement(ET.SubElement(root, "Skills", activeSkillSet="1"), "SkillSet", id="1")
        groups = list(active(doc["skills"], level))
        if main:
            groups.sort(key=lambda g: lookup["gem"][g["id"]][1].casefold() != main.casefold())
            if not groups or lookup["gem"][groups[0]["id"]][1].casefold() != main.casefold():
                raise Problem("That main skill is absent from this variant.")
        if not groups:
            raise Problem("No active skills at this stage.")
        if only_main:
            groups = groups[:1]
        for index, row in enumerate(groups):
            group = ET.SubElement(skills, "Skill", enabled="true", mainActiveSkill="1",
                                  set1="true", set2="true", set3="true",
                                  includeInFullDPS="true" if index == 0 else "false")
            for i, gem in enumerate([row, *active(row.get("support_skills", []), level)]):
                gem_id, title, maximum = lookup["gem"][gem["id"]]
                ET.SubElement(group, "Gem", gemId=gem_id, nameSpec=title, quality="0", enabled="true",
                              level="1" if i else str(min(maximum, gem_level)))
        if keep_items is not None:
            root.append(keep_items)
        else:
            _add_items(root, doc, level, gear)
        if act:
            config = ET.SubElement(ET.SubElement(root, "Config", activeConfigSet="1"), "ConfigSet", id="1")
            ET.SubElement(config, "Input", name="resistancePenalty", number=str(-10 * (act - 1)))
            for key, (chapter, area_level) in lookup["quest"].items():
                unlocked = chapter < act or (chapter == act and area_level <= level)
                ET.SubElement(config, "Input", name=key, boolean=str(unlocked).lower())
        ET.SubElement(root, "Notes").text = (
            "Guide estimate. Check gear, implicits, attribute choices, skills, levels, passives and configuration."
        )
        ET.indent(root)
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, OverflowError):
        raise Problem("Invalid or unknown planner class, passive, gem or equipment data for 1.0.") from None


def balance(xml, stats, primary):
    """Distribute unassigned +5 passives only in a newly generated draft."""
    root = ET.fromstring(xml)
    overrides = root.find("Tree/Spec/Overrides/AttributeOverride")
    available = overrides.get(primary + "Nodes").split(",")
    if available == [""]:
        return xml
    surplus = max(0, int((stats[primary.title()] - stats.get("Req" + primary.title(), 0)) // 5))
    for attr in ("Str", "Int", "Dex"):
        if attr.lower() == primary:
            continue
        need = max(0, int((stats.get("Req" + attr, 0) - stats[attr] + 4) // 5))
        count = min(need, surplus, len(available))
        overrides.set(attr.lower() + "Nodes", ",".join(available[:count]))
        available = available[count:]
        surplus -= count
    overrides.set(primary + "Nodes", ",".join(available))
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _draft_class(raw):
    parsed = parse_build(raw)
    if not parsed["draft"]:
        raise Problem("Only single-set Exile Lens drafts support switching. Open PoB exports with --build.")
    name = ET.fromstring(parsed["xml"]).find("Build").get("className", "").lower()
    if not re.fullmatch("[a-z]{1,32}", name):
        raise Problem("Missing or invalid character class in the guide draft.")
    return name


def switch(path, name=None):
    """Keep build.xml active and park each other class in profiles/<class>.xml."""
    folder = path.parent / "profiles"
    if path.is_symlink() or folder.is_symlink():
        raise Problem("Use a regular draft and profiles directory.")
    lock = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        # Serialize with record and level changes, including the overlay worker.
        fcntl.flock(lock, fcntl.LOCK_EX)
        raw = read_file(path, BUILD_LIMIT, "active draft")
        current = _draft_class(raw)
        if name is None:
            saved = sorted(p.stem for p in folder.glob("*.xml")
                           if re.fullmatch("[a-z]{1,32}", p.stem) and not p.is_symlink() and p.is_file())
            return current, saved
        name = name.lower()
        if name == current:
            return current, None
        if not re.fullmatch("[a-z]{1,32}", name):
            raise Problem("Use a class name such as witch or ranger.")
        target = folder / (name + ".xml")
        outgoing = folder / (current + ".xml")
        if target.is_symlink() or not target.is_file():
            raise Problem("No saved draft for that class. Run exile-lens switch to list classes.")
        data = read_file(target, BUILD_LIMIT, "saved draft")
        if _draft_class(data) != name:
            raise Problem("Saved class does not match the profile filename.")
        engine = Engine(target)
        try:
            info = engine.load()
            if (engine.digest != hashlib.sha256(data).digest() or info["class"].lower() != name
                    or info["disabled"] or info["skill"] == "Punch" or not info["draft"]):
                raise Problem("Check the saved class and main skill in PoB2.")
        finally:
            engine.close()
        if (path.is_symlink() or target.is_symlink() or raw != read_file(path, BUILD_LIMIT, "active draft")
                or data != read_file(target, BUILD_LIMIT, "saved draft")):
            raise Problem("A draft changed during the switch. Try again.")
        # Link first so the old file remains available across the atomic rename.
        # Never overwrite another saved draft. A retry can reuse the same link.
        try:
            os.link(path, outgoing, follow_symlinks=False)
        except FileExistsError:
            if outgoing.is_symlink() or not outgoing.samefile(path):
                raise Problem("Another saved draft already uses the active class name.")
        try:
            target.replace(path)
        except OSError:
            if not outgoing.is_symlink() and outgoing.samefile(path):
                outgoing.unlink()
            raise
        return name, None
    finally:
        os.close(lock)


def _edit_draft(path, edit, *, worker=None, expected=None):
    """Validate one local change with PoB before replacing a guide draft."""
    if path.is_symlink():
        raise Problem("The default draft cannot be a symlink for this operation.")
    lock = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    tmp = None
    engine = worker or Engine(path)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        raw = read_file(path, BUILD_LIMIT, "draft")
        if expected is not None and hashlib.sha256(raw).digest() != expected:
            raise Problem("Build changed. Copy the equipped item again.")
        root = ET.fromstring(parse_build(raw)["xml"])
        if root.find("Build").get("exileLensGuide") != "true" or len(root.findall("Items/ItemSet")) != 1:
            raise Problem("Only Exile Lens guide drafts support edits. Edit an imported build in PoB2.")
        info = engine.load()
        next_skill = edit(root, engine, info)
        ET.indent(root)
        with NamedTemporaryFile(dir=path.parent, delete=False) as out:
            tmp = Path(out.name)
            out.write(ET.tostring(root, encoding="utf-8", xml_declaration=True))
        updated = engine.load(source=tmp)
        if next_skill:
            # A planned level transition can change the primary skill. Resolve
            # flexible travel nodes against the actual worn equipment in PoB.
            xml = tmp.read_bytes()
            adjusted = balance(xml, updated["before"], "int")
            if xml != adjusted:
                tmp.write_bytes(adjusted)
                updated = engine.load(source=tmp)
        if (updated["disabled"] or updated["skill"] != (next_skill or info["skill"])
                or updated["class"] != info["class"] or (next_skill and not updated["before"].get("FullDPS", 0))):
            raise Problem("This change would disable or switch the main skill. Check it in PoB2.")
        if updated["level"] != int(root.find("Build").get("level")):
            raise Problem("PoB could not apply that level. Check the build in PoB2.")
        if path.is_symlink() or raw != read_file(path, BUILD_LIMIT, "draft"):
            raise Problem("The draft changed during the check. Please try again.")
        tmp.replace(path)
        return updated
    except (ValueError, AttributeError, TypeError):
        raise Problem("Invalid item or draft. Re-create the draft with plan.") from None
    finally:
        if worker is None:
            engine.close()
        if tmp:
            tmp.unlink(missing_ok=True)
        os.close(lock)


def set_level(path, level, *, relative=False, worker=None):
    """Keep ordinary drafts intact. Explicitly linked guides advance with the level."""
    if type(level) is not int or not (level in (-1, 1) if relative else 1 <= level <= 100):
        raise Problem("Use your character level from 1 to 100.")

    def edit(root, engine, info):
        target = info["level"] + level if relative else level
        if not 1 <= target <= 100:
            raise Problem(f"Your guide is already at level {info['level']}.")
        if root.find("Build").get("exileLensProgress"):
            from .progression import advance
            return advance(path, root, target)
        root.find("Build").set("level", str(target))

    return _edit_draft(path, edit, worker=worker)


def record(path, slot_name, text, *, worker=None, expected=None):
    """Save a manual snapshot in a Lens draft. Never edit imported PoB saves."""
    if slot_name not in SLOTS.values():
        raise Problem("Use a gear slot such as 'Weapon 1', 'Weapon 2' or 'Ring 1'.")

    def edit(root, engine, info):
        # Keep price and stash notes out of the saved build.
        clean = text.split("\nNote:", 1)[0]
        item = engine.compare(clean)
        choice = next((s for s in item["swaps"] if s["slot"] == slot_name), None)
        if not choice or choice["dropsOffhand"]:
            raise Problem("This item cannot fill that slot while keeping the other equipped gear.")
        if item["requiredLevel"] > info["level"]:
            raise Problem(f"Requires level {item['requiredLevel']}. Your draft is level {info['level']}. "
                          "Use exile-lens level with your current character level.")

        items = root.find("Items")
        selected = items.find("ItemSet")
        slot = selected.find(f"Slot[@name='{slot_name}']")
        if slot is None:
            key = str(max(int(i.get("id")) for i in items.findall("Item")) + 1)
            slot = ET.SubElement(selected, "Slot", name=slot_name, itemId=key)
            target = ET.Element("Item", id=key)
            items.insert(0, target)
        else:
            target = items.find(f"Item[@id='{int(slot.get('itemId'))}']")
        target.text = clean
        slot.set("exileLensWorn", "true")

    return _edit_draft(path, edit, worker=worker, expected=expected)
