"""Check installed routes and exercise per-mode approval policy."""
import importlib.util
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
base = (Path(__file__).resolve().parents[1]/'core')
spec = importlib.util.spec_from_file_location("mission", base/"scripts/mission.py")
mission = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mission)


class Modes(unittest.TestCase):
    def test_routes(self):
        refs = base/"references"
        routes = (refs/"routing.md").read_text(encoding="utf8")
        installed = {p.stem for p in (refs/"modes").glob("*.md")}
        self.assertTrue(installed)
        for mode in installed:
            with self.subTest(mode=mode):
                self.assertIn(mode, mission.MODES)
                self.assertIn("(modes/" + mode + ".md)", routes)
                guide = (refs/"modes"/(mode+".md")).read_text(encoding="utf8")
                for header in ("## A ", "## B ", "## C ", "## 交付"):
                    self.assertIn(header, guide)
                plan = dict(agreement="scope", reply="yes", scope="local", approved=True,
                            owner="author", cases={"a":"b"}, mode=mode, independent=True)
                mission.validate(plan)
                plan["independent"] = False
                if mode in {"full", "strategy", "research"}:
                    with self.assertRaises(ValueError):
                        mission.validate(plan)
                else:
                    mission.validate(plan)


if __name__ == "__main__":
    unittest.main()
