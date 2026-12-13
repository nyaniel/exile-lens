"""The first check after a real level gain should advance just the linked draft."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
import zipfile

from integration_pob import reference
from integration_sceptre import witch, PLAIN, FOCUS
from test_progression import event
from lens.cli import parser, run
from lens.engine import Engine, Problem
from lens.progression import follow, unfollow


class Progression(unittest.TestCase):
    def test_manual_check_applies_level_and_keeps_both_slots(self):
        doc = dict(ascendancy="Witch1", author="unneeded", link="unused",
                   passives=[dict(id="spells18"), dict(id="spells15")],
                   skills=[dict(id="Metadata/Items/Gem/SkillGemUnearth"),
                           dict(id="Metadata/Items/Gems/SkillGemSkeletalArsonist", level_interval=[6,100]),
                           dict(id="Metadata/Items/Gem/SkillGemRagingSpirits", level_interval=[10,100]),
                           dict(id="Metadata/Items/Gems/SkillGemFlameWall")])
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder, "Client.txt")
            path = Path(folder, "build.xml")
            archive = Path(folder, "guide.zip")
            with zipfile.ZipFile(archive, "w") as z:
                for i in range(3):
                    z.writestr(f"{i}.build", json.dumps(doc))
            xml = witch(PLAIN, FOCUS)
            path.write_text(xml)
            engine = Engine(path)
            self.addCleanup(engine.close)
            with patch("lens.progression.client_log", return_value=log), patch("lens.engine.default_build", return_value=path):
                log.write_bytes(event(5) + event(50, "Other"))
                with self.assertRaises(Problem):
                    follow(path, archive)
                self.assertEqual(path.read_text(), xml)
                log.write_bytes(event(5))
                info = follow(path, archive)
                self.assertEqual(info["skill"], "Unearth")
                profile, = Path(folder).glob("follow-*.json")
                self.assertEqual(profile.stat().st_mode & 0o777, 0o600)
                for text in ["TestWitch", "unneeded", "unused", str(archive)]:
                    self.assertNotIn(text, profile.read_text() + path.read_text())
                log.write_bytes(event(10) + event(88, "Other"))
                self.assertEqual(engine.load()["level"], 5)
                info = engine.gear_build()
                self.assertEqual(info["level"], 10)
                self.assertEqual(info["guideSkills"], ["Skeletal Arsonist", "Raging Spirits", "Flame Wall"])
                self.assertEqual(info["skill"], "Skeletal Arsonist Minion")
                self.assertEqual(info["worn"], ["Weapon 1", "Weapon 2"])
                self.assertEqual([v.text for v in ET.parse(path).findall("Items/Item")], [PLAIN, FOCUS])
                control, = reference([dict(xml=path.read_text())])
                self.assertAlmostEqual(info["before"]["FullDPS"], control["FullDPS"])
                with patch("lens.cli.default_build", return_value=path), redirect_stdout(io.StringIO()) as output:
                    run(parser().parse_args(["level", "11"]))
                self.assertIn("Updated the guide estimate", output.getvalue())
                self.assertEqual(engine.gear_build()["level"], 11)
                log.write_bytes(event(8))
                self.assertEqual(engine.gear_build()["level"], 11)
                log.write_bytes(event(15))
                self.assertEqual(engine.gear_build()["level"], 15)
                self.assertEqual(ET.parse(path).find("Skills/SkillSet/Skill/Gem").get("level"), "5")
                log.write_bytes(event(50, "Other"))
                self.assertTrue(engine.gear_build()["followPaused"])
                unfollow(path)
                self.assertFalse(profile.exists())
                with patch("lens.progression.identities") as read:
                    self.assertEqual(engine.gear_build()["level"], 15)
                    read.assert_not_called()
