"""Compare preview results against separately equipped, hand-written items."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from integration_pob import archer, DATA, gear, reference
from lens.crafting import compare
from lens.engine import Engine
from lens.evaluate import percent
from lens.session import Session


class Crafting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine(DATA / "spark.xml")
        cls.addClassCleanup(cls.engine.close)
        cls.info = cls.engine.load()

    def evaluate(self, raw):
        return compare(self.engine, self.info, raw)

    def test_magic_aug_regal_and_budget(self):
        raw = gear("magic")
        initial = self.engine.compare(raw)
        plan = self.engine.compare(raw, crafting=True)["plan"]
        self.assertEqual((plan["prefixes"], plan["suffixes"]), (1, 0))
        self.assertTrue(plan["examples"])
        for mod in plan["examples"]:
            self.assertEqual(mod["side"], "Suffix")
            self.assertLessEqual(mod["level"], 5)
            self.assertNotEqual(mod["group"], "IncreasedLife")
        result = self.evaluate(raw)
        tip = result["craft"]
        self.assertEqual(tip["title"], "Try one Augment")
        self.assertEqual(tip["slot"], "Ring 2")
        self.assertEqual(tip["example"]["mod"], "11% increased Cast Speed")
        self.assertEqual(self.engine.compare(raw), initial)
        complete = raw.replace("Hale Iron Ring", "Hale Iron Ring of Talent") + (
            '\n{ Suffix Modifier "of Talent" (Tier: 6) — Speed }\n10(9-12)% increased Cast Speed')
        full = self.evaluate(complete)["craft"]
        self.assertEqual(full["step"], "Regal")
        self.assertIn("save Regal", full["title"])
        self.assertTrue(full["example"]["id"])
        self.assertFalse(any(m["group"] in ("IncreasedLife", "IncreasedCastSpeed")
                             for m in self.engine.compare(complete, crafting=True)["plan"]["examples"]))
        plain = ("Item Class: Rings\nRarity: Magic\nIron Ring of Talent\n--------\n"
                 "Item Level: 11\n--------\n10% increased Cast Speed")
        self.assertEqual(self.evaluate(plain)["craft"]["openPrefixes"], 1)
        # A promising affix must still beat the worn item on this build.
        strong = dict(self.info, before=dict(self.info["before"], FullDPS=50000, TotalEHP=90000))
        self.assertEqual(compare(self.engine, strong, raw)["craft"]["title"], "Skip crafting")

    def test_rare_guards_and_full_slots(self):
        rare = gear("craft-rare")
        tip = self.evaluate(rare)["craft"]
        self.assertEqual((tip["openPrefixes"], tip["openSuffixes"]), (2, 1))
        self.assertEqual(tip["step"], "Exalt")
        self.assertEqual(tip["risk"]["stat"], "Fire res")
        self.assertEqual(tip["risk"]["change"], -8)
        self.assertIn("save Exalt", tip["title"])
        full = rare + """
{ Prefix Modifier "Glinting" (Tier: 8) — Physical }
Adds 2(1-2) to 3 Physical Damage to Attacks
{ Prefix Modifier "Precise" (Tier: 8) — Attack }
+24(11-32) to Accuracy Rating
{ Suffix Modifier "of the Seal" (Tier: 8) — Resistance }
+6(6-10)% to Cold Resistance"""
        plan = self.engine.compare(full, crafting=True)["plan"]
        self.assertEqual((plan["openPrefixes"], plan["openSuffixes"]), (0, 0))
        self.assertNotIn("examples", plan)
        tip = self.evaluate(full)["craft"]
        self.assertEqual(tip["step"], "Chaos")
        self.assertIn("replaces", tip["example"])
        self.assertIn("risk", tip)
        for flag in ("Corrupted", "Mirrored", "Sanctified"):
            locked = self.evaluate(rare + "\n--------\n" + flag)["craft"]
            self.assertEqual(locked["title"], "Locked · skip crafting")
            self.assertNotIn("example", locked)
        for ambiguous in (gear("ring"), rare.replace("Hale", "Missing"),
                          rare.replace("Item Level: 11", "Item Level: 0")):
            self.assertNotIn("example", self.evaluate(ambiguous)["craft"])
        self.assertNotIn("craft", self.evaluate("Item Class: Rings\nRarity: Normal\nIron Ring\n--------\nItem Level: 5"))
        unrecorded = compare(self.engine, dict(self.info, guide=True, worn=[]), rare)
        self.assertEqual(unrecorded["craft"]["title"], "Save worn gear first")
        high = self.evaluate(rare.replace("Item Level: 11", "Requires: Level 99\n--------\nItem Level: 99"))
        self.assertNotIn("example", high["craft"])

    def test_save_uses_original_drop_and_ignores_preview(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "build.xml")
            source = (DATA / "spark.xml").read_text().replace(
                "<Build ", '<Build exileLensGuide="true" ').replace(
                '<Slot name="Ring 2"', '<Slot exileLensWorn="true" name="Ring 2"')
            path.write_text(source)
            session = Session.__new__(Session)
            session.engine = Engine(path)
            session.generation = 2
            packet = dict(action="show", item=gear("magic"), weight=60, can_save=True)
            try:
                with patch("lens.session.default_build", return_value=path):
                    _, result, card = session.calculate(packet, 2)
                    self.assertEqual(result["craft"]["example"]["mod"], "11% increased Cast Speed")
                    self.assertEqual(path.read_text(), source)
                    session.save(card.raw, "Ring 2", card.digest)
                    saved = ET.parse(path).find("Items/Item[@id='2']").text
                    self.assertEqual(saved, gear("magic"))
                    self.assertNotIn("Cast Speed", saved)
            finally:
                session.engine.close()

    def test_equipped_controls(self):
        magic = self.evaluate(gear("magic"))["craft"]
        rare = self.evaluate(gear("craft-rare"))["craft"]
        xml = (DATA / "spark.xml").read_text()
        # Use ordinary copy text, independent of the advanced-copy transformations.
        def ring(name, modifiers):
            return dict(xml=xml, slot="Ring 2", item=(
                "Item Class: Rings\nRarity: " + name + "\n--------\nItem Level: 11\n--------\n"
                "Adds 1 to 2 Physical Damage to Attacks (implicit)\n--------\n" + modifiers))
        name = "Rare\nControl Loop\nIron Ring"
        mods = "+18 to maximum Life\n+8% to Fire Resistance\n+7 to Dexterity"
        bow = """Item Class: Bows
Rarity: Magic
Humming Shortbow
--------
Item Level: 5
--------
{ Prefix Modifier "Humming" (Tier: 9) — Lightning }
Adds 1 to 5(4-6) Lightning Damage"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "guide.xml")
            source = archer().replace('name="Weapon 1"', 'exileLensWorn="true" name="Weapon 1"')
            path.write_text(source)
            engine = Engine(path)
            try:
                bow_result = compare(engine, engine.load(), bow)
            finally:
                engine.close()
        self.assertEqual(rare["example"]["mod"], "11% increased Cast Speed")
        controls = reference([
            dict(xml=xml),
            ring("Magic\nHale Iron Ring of Talent", "+18 to maximum Life\n11% increased Cast Speed"),
            ring(name, mods), ring(name, mods + "\n11% increased Cast Speed"),
            ring(name, "+10 to maximum Life\n+6% to Fire Resistance\n+5 to Dexterity"),
            ring(name, "+19 to maximum Life\n+10% to Fire Resistance\n+8 to Dexterity"),
            ring(name, "+18 to maximum Life\n+7 to Dexterity"),
            dict(xml=source, slot="Weapon 1", item=bow),
            dict(xml=source, slot="Weapon 1", item=bow.replace("Item Level:", "Quality: +20%\nItem Level:")),
        ])
        for tip, index in ((magic, 1), (rare, 3)):
            for stat, field in (("FullDPS", "dps"), ("TotalEHP", "ehp")):
                self.assertAlmostEqual(tip["example"][field], percent(controls[0][stat], controls[index][stat]))
        for label, index in (("low", 4), ("high", 5)):
            self.assertAlmostEqual(rare["rolls"][label]["EHP"], percent(controls[2]["TotalEHP"], controls[index]["TotalEHP"]))
        self.assertEqual(rare["risk"]["change"], controls[6]["FireResist"] - controls[2]["FireResist"])
        self.assertAlmostEqual(bow_result["craft"]["quality"]["delta"]["DPS"],
                               percent(controls[7]["FullDPS"], controls[8]["FullDPS"]))
