import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lens.progression import identities, route, settings_file
from lens.engine import Problem


def event(level, name="TestWitch", cls="Witch"):
    return (f"2026/12/13 05:01:02 123456 0ef0123a [INFO Client 123] : "
            f"{name} ({cls}) is now level {level}\r\n").encode()


class LogReader(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name, "Client.txt")
        task = patch("lens.progression.client_log", return_value=self.log)
        task.start()
        self.addCleanup(task.stop)

    def test_identity_class_and_ignored_messages(self):
        self.log.write_bytes(event(14) + event(15, cls="Infernalist") + event(8) +
                             event(57, cls="Ranger") + event(100, "Friend: TestWitch") +
                             event(90, "#TestWitch") + event(101) + b"message " + event(99) +
                             event(78, "Different") + event(68).rstrip())
        matches = identities("salt")
        self.assertEqual(len(matches), 2)
        key = hashlib.sha256(b"saltTestWitch").hexdigest()
        self.assertEqual(matches[key], (15, True))
        self.assertNotIn("TestWitch", repr(matches))
        self.assertNotIn(key, identities("another"))

    def test_reader_boundary_missing_files_and_links(self):
        self.assertFalse(identities("salt"))
        other = self.log.with_suffix(".other")
        other.write_bytes(event(75))
        self.log.symlink_to(other)
        self.assertFalse(identities("salt"))
        self.log.unlink()
        self.log.write_bytes(b"x" + event(75) + event(6))
        with patch("lens.progression.TAIL", self.log.stat().st_size - 1):
            self.assertEqual(list(identities("salt").values()), [(6, False)])
        with self.assertRaises(Problem):
            settings_file(self.log, "../unrelated")

    def test_route_keeps_connected_passives_and_budgets_travel(self):
        data = {"start": {"Witch": [0]}, "points": {"quest": (1, 6, 2)},
                "links": {0: [[1]], 1: [[2]], 2: [[3]], 3: [[4]]},
                "node": {"a": (1, False, False), "b": (2, True, False), "c": (3, False, False),
                         "d": (4, False, False), "lost": (50, False, False), "asc": (77, False, True)}}
        stages = [dict(passives=[dict(id=k) for k in ("lost", "a", "a", "d", "c", "asc")])]
        self.assertEqual(route(stages, 1, 1, False, data), [])
        self.assertEqual(route(stages, 3, 1, False, data), [{"id":"a"}, {"id":"b"}])
        self.assertEqual([n["id"] for n in route(stages, 6, 1, True, data)], ["a", "b", "c", "d", "asc"])
