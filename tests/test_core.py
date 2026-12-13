import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

from lens.engine import BUILD_LIMIT, ITEM_LIMIT, Problem, _pob_item, _pob_xml, clipboard, parse_build, parse_item
from lens.evaluate import assess, rank
from lens.planner import balance, switch, variant

DATA = Path(__file__).parent / "fixtures"
XML = (DATA / "spark.xml").read_bytes()
RING = (DATA / "ring.txt").read_bytes()


class Validation(unittest.TestCase):
    def test_code_matches_xml(self):
        code = base64.urlsafe_b64encode(zlib.compress(XML)).rstrip(b"=")
        self.assertEqual(parse_build(code), parse_build(XML))

    def test_bad_exports(self):
        bomb = base64.urlsafe_b64encode(zlib.compress(b"x" * (BUILD_LIMIT + 1)))
        for bad in [b"<PathOfBuilding/>", XML.replace(b"1_0", b"0_5"),
                    XML.replace(b"1_0", b"../"), XML.replace(b'itemId="1"', b'itemId="bad"'),
                    b"<!DOCTYPE foo>" + XML, b"http://example.com", bomb, XML[:-8]]:
            with self.subTest(size=len(bad)), self.assertRaises(Problem):
                parse_build(bad)

    def test_reject_non_items(self):
        for text in [b"secret", b"a" * (ITEM_LIMIT+1), RING+b"Unidentified\n", RING+b"\x00",
                     RING+b"\xff", RING+RING, RING+b"\x1b[0m"]:
            with self.assertRaises(Problem) as err:
                parse_item(text)
            self.assertNotIn("secret", str(err.exception))

    def test_crlf(self):
        self.assertEqual(parse_item(RING.replace(b"\n", b"\r\n")), parse_item(RING))

    def test_granted_skill_cap_only_in_worker_input(self):
        line = "Grants Skill: Level 2 Skeletal Warrior Minion (Max Level 4)"
        expected = "Grants Skill: Level 4 Skeletal Warrior Minion"
        self.assertEqual(_pob_item(line), expected)
        for other in (line + " (implicit)", line.replace("Level 4", "Level 1"),
                      line.replace("Level 4", "Level 21"), "Note: " + line):
            self.assertEqual(_pob_item(other), other)
        xml = f"<Root><Items><Item>{line}</Item></Items><Notes>{line}</Notes></Root>"
        self.assertEqual(_pob_xml(xml), xml.replace(line, expected, 1))

    def test_clipboard_once_even_on_error(self):
        for raw in (RING, b"secret"):
            with patch("lens.engine.subprocess.Popen") as popen:
                proc = popen.return_value.__enter__.return_value
                proc.stdout = io.BytesIO(raw)
                proc.wait.return_value = 0
                proc.poll.return_value = 0
                if raw == RING:
                    self.assertEqual(clipboard(), parse_item(raw))
                else:
                    with self.assertRaises(Problem):
                        clipboard()
                popen.assert_called_once()
                self.assertEqual(popen.call_args.args[0][1:], ["--no-newline", "--type", "text"])

    def test_zip_is_never_extracted(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "test.zip")
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("../evil.build", json.dumps({"skills": []}))
                z.writestr("second.build", json.dumps({"passives": []}))
            self.assertEqual(variant(path, 2), {"passives": []})
            self.assertEqual(variant(path, 1), {"skills": []})
            with self.assertRaises(Problem):
                variant(path, 3)
            self.assertFalse(Path(d, "evil.build").exists())

    def test_switch_rejects_unsafe_profiles_without_changing_the_draft(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "build.xml")
            folder = Path(d, "profiles")
            folder.mkdir()
            saved = folder / "witch.xml"
            draft = XML.replace(b"<Build ", b'<Build exileLensGuide="true" ')
            path.write_bytes(draft)
            for name in ("../witch", "witch", "/tmp/test", "", "witch.xml"):
                with self.assertRaises(Problem):
                    switch(path, name)
            saved.symlink_to(path)
            with self.assertRaises(Problem):
                switch(path, "witch")
            saved.unlink()
            for bad in (draft, XML, b"bad"):
                saved.write_bytes(bad)
                with self.assertRaises(Problem):
                    switch(path, "witch")
            self.assertEqual(path.read_bytes(), draft)
            self.assertFalse((folder / "ranger.xml").exists())

    def test_attribute_budget(self):
        xml = b'<PathOfBuilding2><Tree><Spec><Overrides><AttributeOverride dexNodes="1,2,3"/></Overrides></Spec></Tree></PathOfBuilding2>'
        result = balance(xml, dict(Dex=22, ReqDex=15, Str=10, Int=7, ReqInt=14), "dex")
        self.assertIn(b'dexNodes="2,3"', result)
        self.assertIn(b'intNodes="1"', result)


class Decisions(unittest.TestCase):
    def setUp(self):
        self.base = dict(FullDPS=100, CombinedDPS=200, TotalEHP=200, FireResist=80,
                         ChaosResist=20, Str=15, ReqStr=10, MovementSpeedMod=1.2)
        self.info = {"before": self.base, "class": "Ranger", "level": 10, "disabled": False}

    def result(self, **mod):
        swap = dict(slot="Ring 1", partial=False, after={**self.base, "FullDPS": 130, **mod})
        return assess(self.info, dict(requiredLevel=5, name="Test", swaps=[swap]))

    def test_cautions(self):
        for mod in [dict(FireResist=79), dict(ReqStr=17), dict(SpiritUnreserved=-1),
                    dict(MovementSpeedMod=1.1), dict(TotalEHP=180), dict(FullDPS=0)]:
            self.assertEqual(self.result(**mod)["choices"][0]["verdict"], "Review")
        self.assertEqual(self.result(ChaosResist=0, ChaosInoculation=True)["choices"][0]["verdict"], "Upgrade")

    def test_dps_metric_and_zero(self):
        del self.base["FullDPS"]
        self.base.update(MinionDPS=20)
        self.assertEqual(self.result(MinionDPS=25)["choices"][0]["dps"], 25)
        self.base.update(MinionDPS=0, CombinedDPS=0)
        self.assertIsNone(self.result(CombinedDPS=300)["choices"][0]["score"])

    def test_exact_match_precedes_a_better_second_slot(self):
        info = dict(self.info, guide=True, worn=["Ring 1", "Ring 2"])
        swaps = [dict(slot="Ring 1", after=dict(self.base, FullDPS=180), partial=False),
                 dict(slot="Ring 2", after=self.base, sameItem=True, partial=True)]
        result = assess(info, dict(name="Band", requiredLevel=1, swaps=swaps))
        self.assertEqual(result["choices"][0]["slot"], "Ring 2")
        self.assertEqual(result["choices"][0]["verdict"], "Matches worn")
        self.assertFalse(rank([(1, 0, result)], None)[0]["eligible"])

    def test_rank_excludes_risk_and_expensive(self):
        result = rank([(1, 4, self.result()), (2, 2, self.result()), (3, 0, self.result()),
                       (4, 0.1, self.result(Str=1)), (5, 1, self.result(FullDPS=120))], 3)
        self.assertEqual([r["index"] for r in result if r["eligible"]], [3, 5, 2])
        self.assertIsNone(result[0]["value"])
        self.assertAlmostEqual(result[1]["value"], 12)


class LocalSocket(unittest.TestCase):
    def test_untrusted_messages(self):
        from lens.session import valid
        packet = dict(action="show", item="x", weight=60, margin=42, seconds=2, corner="top-left", monitor=None)
        self.assertTrue(valid(packet))
        for change in (dict(action="read-clipboard"), dict(margin=-1), dict(seconds=True),
                       dict(seconds=2000), dict(monitor=4), dict(weight=None), dict(error="a\x00"),
                       dict(thumb_buttons="true"), dict(thumb_buttons=1)):
            self.assertFalse(valid({**packet, **change}))
        self.assertFalse(valid([]))


class InGameShortcut(unittest.TestCase):
    def test_card_shows_correct_save_buttons_per_check(self):
        from lens.overlay import Overlay, save_hint
        view = Overlay.__new__(Overlay)
        view.settings = {}
        view.configure({"thumb_buttons": True, "item": "never retained"})
        self.assertEqual(view.settings, {})
        self.assertIn("Mouse Forward", save_hint(["Helmet"], view.thumb_buttons))
        hint = save_hint(["Ring 1", "Ring 2"], view.thumb_buttons)
        self.assertIn("Ring 1   Mouse Forward", hint)
        self.assertIn("Ring 2   Shift+Forward", hint)
        self.assertIn("Shift+Back", save_hint([], True))
        self.assertIn("exile-lens level", save_hint([], False))
        view.configure({})
        self.assertIn("Super+F4", save_hint(["Helmet"], view.thumb_buttons))

    def test_confirm_focus_before_reading(self):
        from lens.cli import run, parser
        steam = "steam_app_2694490"
        args = parser().parse_args(["show", "--poe-copy", "--thumb-buttons"])
        with patch("lens.cli.subprocess.check_output") as focus, patch("lens.cli.clipboard") as read, \
                patch("lens.session.dispatch") as send, patch("lens.cli.time.sleep"):
            for response in [b"{}", b"[]", b"invalid", b'{"class":"terminal"}',
                             json.dumps({"class": steam, "initialClass": "other"}).encode()]:
                focus.return_value = response
                run(args)
            focus.side_effect = FileNotFoundError
            run(args)
            read.assert_not_called()
            send.assert_not_called()
            focus.side_effect = None
            focus.return_value = json.dumps({"class": steam, "initialClass": steam}).encode()
            read.return_value = parse_item(RING)
            run(args)
            read.assert_called_once_with()
            self.assertEqual(send.call_args.args[1]["item"], parse_item(RING))
            self.assertTrue(send.call_args.args[1]["can_save"])
            self.assertTrue(send.call_args.args[1]["thumb_buttons"])

    def test_save_action_never_pastes(self):
        from lens.cli import run, parser
        from lens.session import valid
        with patch("lens.cli.clipboard") as read, patch("lens.session.dispatch") as send:
            run(parser().parse_args(["remember", "--second"]))
            packet = send.call_args.args[1]
            self.assertEqual(packet, {"action": "remember", "second": True})
            self.assertTrue(valid(packet))
            self.assertFalse(valid(dict(packet, item="unexpected")))
            self.assertFalse(valid(dict(packet, second=1)))
            read.assert_not_called()

    def test_adjust_is_one_local_step_with_no_paste(self):
        from lens.cli import run, parser
        from lens.session import valid
        with patch("lens.cli.clipboard") as read, patch("lens.session.dispatch") as send:
            for direction, delta in (("up", 1), ("down", -1)):
                run(parser().parse_args(["adjust", direction]))
                packet = send.call_args.args[1]
                self.assertEqual(packet, {"action": "adjust", "delta": delta})
                self.assertTrue(valid(packet))
                for invalid in (True, 0, 2, -2, "1"):
                    self.assertFalse(valid(dict(packet, delta=invalid)))
                self.assertFalse(valid(dict(packet, item="extra")))
            read.assert_not_called()

    def test_guides_never_outrank_worn_slots(self):
        from lens.evaluate import headline
        info = dict(guide=True, worn=[], level=20, disabled=False,
                    before=dict(FullDPS=100, TotalEHP=100))
        item = dict(name="Test", requiredLevel=1, swaps=[
            dict(slot="Ring 1", partial=False, after=dict(FullDPS=150, TotalEHP=100)),
            dict(slot="Ring 2", partial=False, after=dict(FullDPS=90, TotalEHP=99))])
        self.assertEqual(headline(info, assess(info, item))[0], "Guide only")
        self.assertEqual(headline(info, assess(info, dict(item, requiredLevel=21)))[0], "Needs level 21")
        info["worn"] = ["Ring 2"]
        self.assertEqual(assess(info, item)["choices"][0]["slot"], "Ring 2")
        self.assertEqual(headline(info, assess(info, item))[0], "Keep yours")
        info["worn"].append("Ring 1")
        self.assertEqual(headline(info, assess(info, item))[0], "Upgrade")
        item["requiredLevel"] = 30
        self.assertEqual(headline(info, assess(info, item))[0], "Needs level 30")
