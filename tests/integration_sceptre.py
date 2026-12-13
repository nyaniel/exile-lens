"""Compare legal sceptre swaps against a full independent PoB equip."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from integration_pob import reference
from lens.engine import Engine, Problem
from lens.evaluate import headline
from lens.planner import convert, record
from lens.session import Session


PLAIN = """Item Class: Sceptres
Rarity: Normal
Rattling Sceptre
--------
Spirit: 100
--------
Item Level: 1
--------
Grants Skill: Level 1 Skeletal Warrior Minion"""

RARE = """Item Class: Sceptres
Rarity: Rare
Test Standard
Rattling Sceptre
--------
Spirit: 110 (augmented)
--------
Item Level: 8
--------
Grants Skill: Level 2 Skeletal Warrior Minion (Max Level 3)
--------
+1 to Level of all Minion Skills
10% increased Spirit
+17 to maximum Mana"""

FOCUS = """Item Class: Foci
Rarity: Magic
Twig Focus of the Seal
--------
Energy Shield: 12
--------
Item Level: 5
--------
+8% to Cold Resistance"""


def witch(main, off):
    doc = dict(ascendancy="Witch1", passives=[], skills=[dict(id="Metadata/Items/Gem/SkillGemUnearth")],
               inventory_slots=[dict(inventory_id="Weapon1", additional_text="Withered Wand"),
                                dict(inventory_id="Offhand1", additional_text="Twig Focus")])
    root = ET.fromstring(convert(doc, 5, 1, "Unearth", "int", [], early_points=0, act=1))
    for slot, raw in zip(root.findall("Items/ItemSet/Slot"), (main, off)):
        slot.set("exileLensWorn", "true")
        root.find(f"Items/Item[@id='{slot.get('itemId')}']").text = raw
    return ET.tostring(root, encoding="unicode")


class Sceptres(unittest.TestCase):
    def test_save_recheck_and_replace_with_focus(self):
        xml = witch(PLAIN, FOCUS)
        # The stock PoB control takes the source skill cap in its item text.
        control = RARE.replace("Level 2 Skeletal Warrior Minion (Max Level 3)", "Level 3 Skeletal Warrior Minion")
        before, equipped = reference([dict(xml=xml), dict(xml=xml, slot="Weapon 1", item=control)])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "build.xml")
            path.write_text(xml)
            session = Session.__new__(Session)
            session.generation = 1
            session.engine = Engine(path)
            self.addCleanup(session.engine.close)

            def check(raw, expected, label):
                packet = dict(action="show", item=raw, weight=60, can_save=True)
                with patch("lens.session.default_build", return_value=path):
                    info, result, card = session.calculate(packet, 1)
                self.assertEqual(card.slots, ["Weapon 1"])
                self.assertEqual(headline(info, result)[0], label)
                self.assertEqual(len(result["choices"]), 1)
                choice = result["choices"][0]
                self.assertFalse(choice["partial"])
                self.assertEqual(choice["after"]["ColdResist"], before["ColdResist"])
                for field, val in choice["after"].items():
                    if type(val) is not bool:
                        self.assertAlmostEqual(val, expected[field], places=5, msg=field)
                if label == "Matches worn":
                    self.assertEqual(choice["after"], info["before"])
                    self.assertEqual((choice["dps"], choice["ehp"]), (0, 0))
                return card

            check(PLAIN, before, "Matches worn")
            card = check(RARE, equipped, "Upgrade")
            with self.assertRaises(Problem):
                record(path, "Weapon 2", RARE, worker=session.engine)
            self.assertEqual(path.read_text(), xml)
            session.save(card.raw, card.slots[0], card.digest)
            saved = ET.parse(path)
            self.assertEqual(saved.find("Items/Item[@id='1']").text, RARE)
            self.assertEqual(saved.find("Items/Item[@id='2']").text, FOCUS)
            check(RARE, equipped, "Matches worn")
            check(PLAIN, before, "Keep yours")
            check(RARE + "\nNote: test", equipped, "Matches worn")

    def test_offhand_sceptre_and_alternate_set(self):
        xml = witch("Rarity: Normal\nWithered Wand\nImplicits: 0", PLAIN)
        xml = xml.replace('weaponSet="1"', 'weaponSet="3"').replace('name="Weapon 1"', 'name="Weapon 1 Set 3"')
        xml = xml.replace('name="Weapon 2"', 'name="Weapon 2 Set 3"')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "build.xml")
            path.write_text(xml)
            engine = Engine(path)
            self.addCleanup(engine.close)
            for item in (RARE, PLAIN):
                swaps = engine.compare(item)["swaps"]
                self.assertEqual([s["slot"] for s in swaps], ["Weapon 2 Set 3"])
            self.assertTrue(swaps[0]["sameItem"])
