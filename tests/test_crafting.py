import unittest
from unittest.mock import Mock
from pathlib import Path

from lens.crafting import addition, blocks, compare, endpoints, quality_trial, summary
from lens.engine import Problem

DATA = Path(__file__).parent / "fixtures"


class Formatting(unittest.TestCase):
    def test_multi_line_affix_and_range_markers(self):
        lines = [
            "Item Level: 30", "Quality: +7%", "--------",
            "{ Implicit Modifier }", "+3(1-4) to Strength", "--------",
            '{ Prefix Modifier "Test" (Tier: 5) — Life }',
            "Adds 6(4-6) to 9(7-11) Physical Damage", "+10(10-20) to maximum Life",
            '{ Suffix Modifier "of Speed" }', "5.5(4.5-6.5)% increased Attack Speed",
            "--------", "{ Rune Modifier }", "+5(1-8) to maximum Life",
        ]
        self.assertEqual(blocks(lines), [("Prefix", "Test", 6, 9), ("Suffix", "of Speed", 9, 11)])
        self.assertIn("Adds 4(4-6) to 7(7-11)", endpoints(lines, 2))
        high = endpoints(lines, 3)
        self.assertIn("+4(1-4) to Strength", high)
        self.assertIn("6.5(4.5-6.5)%", high)
        self.assertIn("+5(1-8) to maximum Life", high)
        self.assertEqual(quality_trial(high).count("Quality:"), 1)
        self.assertIn("Quality: +20%", quality_trial(high))

    def test_regal_converts_only_a_full_magic(self):
        raw = (DATA / "magic.txt").read_text().strip()
        mod = dict(side="Suffix", name="of Talent", line="11% increased Cast Speed")
        plan = dict(base="Iron Ring", rarity="MAGIC", prefixes=1, suffixes=0)
        self.assertIn("Rarity: Magic", addition(raw, plan, mod))
        self.assertIn("Rarity: Rare\nExample\nIron Ring", addition(raw, dict(plan, suffixes=1), mod))
        self.assertIn("2 open prefixes", summary(dict(plan, ilvl=7, openPrefixes=2, openSuffixes=1)))

    def test_simulation_errors_keep_the_real_comparison(self):
        engine = Mock()
        info = dict(className="Ranger", level=20, disabled=False, before=dict(FullDPS=100, TotalEHP=200))
        plan = dict(rarity="MAGIC", advanced=False, ilvl=6, prefixes=1, suffixes=0,
                    openPrefixes=0, openSuffixes=1,
                    examples=[dict(name="of Talent", side="Suffix", line="11% increased Cast Speed")])
        item = dict(name="Ring", requiredLevel=1, plan=plan, swaps=[
            dict(slot="Ring 1", partial=False, dropsOffhand=False, after=dict(FullDPS=120, TotalEHP=200))])
        engine.compare.side_effect = [item, Problem("unsupported trial")]
        result = compare(engine, info, "text")
        self.assertEqual(result["choices"][0]["verdict"], "Upgrade")
        self.assertEqual(result["craft"]["title"], "Preview unavailable")
        self.assertEqual(engine.compare.call_count, 2)
        engine.compare.reset_mock()
        engine.compare.side_effect = [item]
        compare(engine, info, "text", obsolete=lambda: True)
        self.assertEqual(engine.compare.call_count, 1)
