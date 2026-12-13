"""Exercise the shipped host, and separately equip the same items in upstream PoB."""
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from lens.engine import Engine, Problem, ROOT, parse_item
from lens.planner import convert, record, set_level, switch
from lens.evaluate import assess, headline

DATA = ROOT / "tests/fixtures"
HOST = ROOT / "build/worker"
ENGINE = ROOT / "build/engine"


def gear(tag):
    return parse_item((DATA / (tag + ".txt")).read_bytes())


def archer():
    doc = dict(
        ascendancy="Ranger1",
        passives=["projectiles14", "projectiles14", "AscendancyRanger1Small2"],
        skills=[dict(id="Metadata/Items/Gems/SkillGemLightningArrow",
                     support_skills=["Metadata/Items/Gems/SupportGemPrimalArmament"])],
        inventory_slots=[
            dict(inventory_id="Weapon1", additional_text="Shortbow\n1. 10% increased Attack Speed"),
            dict(inventory_id="Offhand1", additional_text="Fire Quiver\n1. Adds 2 to 4 Fire Damage to Attacks"),
        ],
    )
    return convert(doc, 10, 4, "Lightning Arrow", "dex", [], early_points=9, act=1).decode()


def reference(jobs):
    env = {"LUA_PATH": "../runtime/lua/?.lua;../runtime/lua/?/init.lua;./?.lua",
           "LUA_CPATH": str(ROOT / "build/?.so"), "PATH": os.environ["PATH"]}
    proc = subprocess.run(["luajit", ROOT / "tests/reference.lua"], cwd=ENGINE / "src", env=env,
                          input=json.dumps(jobs).encode(), stdout=subprocess.PIPE, timeout=120, check=True)
    return json.loads(proc.stdout)


class Upstream(unittest.TestCase):
    def test_equip_and_recalculate(self):
        jobs, results = [], []
        with tempfile.TemporaryDirectory() as d:
            file = Path(d, "build.xml")
            engine = Engine(file)
            self.addCleanup(engine.close)
            for xml, tags, expected in [
                ((DATA / "spark.xml").read_text(), ["ring"], {"Ring 1", "Ring 2"}),
                (archer(), ["bow", "quiver"], {"Weapon 1", "Weapon 2"}),
                (archer().replace('weaponSet="1"', 'weaponSet="3"')
                         .replace('name="Weapon 1"', 'name="Weapon 1 Set 3"')
                         .replace('name="Weapon 2"', 'name="Weapon 2 Set 3"'),
                 ["bow", "quiver"], {"Weapon 1 Set 3", "Weapon 2 Set 3"}),
            ]:
                file.write_text(xml)
                info = engine.load()
                self.assertEqual(info["tree"], "1_0")
                self.assertNotEqual(info["before"]["Life"], 999999)
                self.assertTrue(info["before"]["FullDPS"] > 0)
                self.assertEqual(info["guide"], tags != ["ring"])
                if info["guide"]:
                    self.assertIn('ascendancyInternalId=""', xml)
                    self.assertNotIn("61461", xml)
                    self.assertIn('nodes="4313"', xml)
                    self.assertEqual(info["before"]["FireResist"], 0)
                    self.assertEqual(info["skill"], "Lightning Arrow")
                jobs.append(dict(xml=xml))
                results.append(info["before"])
                slots = set()
                for tag in tags:
                    raw = gear(tag)
                    item = engine.compare(raw)
                    if tag == "bow":
                        self.assertEqual(item["requiredLevel"], 16)
                    for swap in item["swaps"]:
                        self.assertFalse(swap["dropsOffhand"])
                        jobs.append(dict(xml=xml, slot=swap["slot"], item=raw))
                        results.append(swap["after"])
                        slots.add(swap["slot"])
                self.assertEqual(slots, expected)
                self.assertEqual(engine.compare(raw), item)
            engine.close()

        independent = reference(jobs)
        self.assertEqual(len(independent), len(results))
        for i, (actual, expected) in enumerate(zip(results, independent)):
            with self.subTest(state=i):
                self.assertGreater(len(actual), 20)
                for k, value in actual.items():
                    if not isinstance(value, bool):
                        self.assertTrue(math.isclose(value, expected[k], rel_tol=1e-8, abs_tol=1e-6),
                                        f"{k} differs from equipped PoB output in state {i}")

    def test_bad_base_and_unknown_modifier(self):
        e = Engine(DATA / "spark.xml")
        self.addCleanup(e.close)
        with self.assertRaisesRegex(Problem, "base item"):
            e.compare(gear("ring").replace("Topaz Ring", "Not A Base"))
        skipped = e.compare(gear("ring") + "\n+14 to Impossible Attribute")
        self.assertTrue(all(choice["partial"] for choice in skipped["swaps"]))
        self.assertFalse(any(choice["partial"] for choice in e.compare(gear("ring"))["swaps"]))

    def test_record_draft_only(self):
        with tempfile.TemporaryDirectory() as d:
            draft = Path(d, "build.xml")
            original = (DATA / "spark.xml").read_text()
            draft.write_text(original)
            with self.assertRaises(Problem):
                record(draft, "Ring 2", gear("ring"))
            with self.assertRaisesRegex(Problem, "guide drafts"):
                set_level(draft, 14)
            self.assertEqual(draft.read_text(), original)
            draft.write_text(archer())
            with self.assertRaises(Problem):
                record(draft, "Weapon 1", gear("bow"))
            self.assertEqual(draft.read_text(), archer())
            updated = record(draft, "Weapon 2", gear("quiver") + "\nNote: private")
            self.assertIn("Gale Reach", draft.read_text())
            self.assertNotIn("private", draft.read_text())
            self.assertEqual(updated["skill"], "Lightning Arrow")
            self.assertEqual(updated["worn"], ["Weapon 2"])
            self.assertEqual(draft.stat().st_mode & 0o777, 0o600)
            saved = draft.read_bytes()
            with self.assertRaisesRegex(Problem, "changed"):
                record(draft, "Weapon 2", gear("quiver"), expected=b"stale")
            self.assertEqual(draft.read_bytes(), saved)

    def test_switch_keeps_profiles_separate(self):
        witch = convert(dict(ascendancy="Witch1", passives=[],
                             skills=[dict(id="Metadata/Items/Gem/SkillGemUnearth")],
                             inventory_slots=[dict(inventory_id="Weapon1", additional_text="Withered Wand")]),
                        1, 1, "Unearth", "int", [], early_points=0, act=1)
        with tempfile.TemporaryDirectory() as d:
            draft = Path(d, "build.xml")
            folder = Path(d, "profiles")
            folder.mkdir()
            target = folder / "witch.xml"
            target.write_bytes(witch)
            draft.write_text(archer())
            record(draft, "Weapon 2", gear("quiver"))
            ranger = draft.read_bytes()
            self.assertEqual(switch(draft), ("ranger", ["witch"]))
            self.assertEqual(switch(draft, "Witch"), ("witch", None))
            self.assertEqual(draft.read_bytes(), witch)
            self.assertEqual((folder / "ranger.xml").read_bytes(), ranger)
            self.assertFalse(target.exists())
            self.assertEqual(set_level(draft, 2)["skill"], "Unearth")
            changed = draft.read_bytes()
            self.assertEqual(switch(draft, "ranger"), ("ranger", None))
            self.assertEqual(draft.read_bytes(), ranger)
            self.assertEqual(target.read_bytes(), changed)
            self.assertEqual(switch(draft, "ranger"), ("ranger", None))

    def test_level_change_then_save_bow(self):
        bow = """Item Class: Bows
Rarity: Rare
Sample Reach
Warden Bow
--------
Requires: Level 11, 23 Dex
--------
Item Level: 21
--------
{ Implicit Modifier }
Projectile Attacks have 30(25-35)% chance to Chain
--------
{ Prefix Modifier "Glinting" (Tier: 8) — Damage, Physical, Attack }
Adds 2 to 3 Physical Damage"""
        with tempfile.TemporaryDirectory() as d:
            draft = Path(d, "build.xml")
            draft.write_text(archer())
            engine = Engine(draft)
            self.addCleanup(engine.close)
            first = record(draft, "Weapon 2", gear("quiver"), worker=engine)
            self.assertEqual(first["level"], 10)
            before = draft.read_bytes()
            with self.assertRaisesRegex(Problem, "Requires level 11"):
                record(draft, "Weapon 1", bow, worker=engine)
            for invalid in (0, 101, True):
                with self.assertRaises(Problem):
                    set_level(draft, invalid)
            self.assertEqual(before, draft.read_bytes())
            raised = set_level(draft, 1, relative=True, worker=engine)
            self.assertEqual(raised["level"], 11)
            self.assertEqual(before.replace(b'<Build level="10"', b'<Build level="11"'), draft.read_bytes())
            saved = record(draft, "Weapon 1", bow, worker=engine)
            self.assertEqual(set(saved["worn"]), {"Weapon 1", "Weapon 2"})
            current = set_level(draft, 14, worker=engine)
            self.assertEqual(current["level"], 14)
            self.assertEqual(current["worn"], saved["worn"])
            self.assertIn("Gale Reach", draft.read_text())
            check = assess(current, engine.compare(bow))
            self.assertEqual(headline(current, check)[0], "Matches worn")
            self.assertAlmostEqual(check["choices"][0]["dps"], 0)
            self.assertIn("30% chance to Chain", check["choices"][0]["skippedMod"])
            self.assertFalse(engine.compare(bow.replace("30(25-35)", "31(25-35)"))["swaps"][0]["sameItem"])
            engine.close()


class Isolation(unittest.TestCase):
    def test_worker_policy(self):
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            isolated = directory / "engine"
            (isolated / "src").mkdir(parents=True)
            (isolated / "worker.lua").write_text("""
                local ffi = require("ffi")
                ffi.cdef[[int socket(int domain, int type, int protocol); int fork(void);]]
                assert(io.open("../worker.lua", "r"))
                assert(not io.open("../../outside", "r"))
                assert(not io.open("write-test", "w"))
                assert(ffi.C.socket(2, 1, 0) == -1)
                assert(ffi.C.fork() == -1)
                io.write("isolated")
            """)
            # Put the sentinel outside the permitted engine, even inside a Nix build.
            (directory / "outside").write_text("private")
            output = subprocess.check_output([HOST], cwd=isolated, env={}, timeout=4)
            self.assertEqual(output, b"isolated")
