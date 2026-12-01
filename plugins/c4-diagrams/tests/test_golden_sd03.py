"""Style lock: the SD-03 reference diagrams lock the approved visual output of c4-diagrams byte-for-byte.
Runnable with either `python3 -m unittest discover -s plugins/c4-diagrams/tests` (stdlib only) or `pytest`."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "skills" / "c4-diagrams" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from c4draw import Model, parse_dsl, render_view  # noqa: E402
from render_c4 import WorkspaceSpec, native_specs  # noqa: E402

GOLDEN = HERE / "golden" / "sd03"
KEYS = sorted(p.stem for p in GOLDEN.glob("*.svg"))


class TestGoldenSd03(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.out = pathlib.Path(cls._td.name)
        model = Model(parse_dsl((GOLDEN / "workspace.dsl").read_text(encoding="utf-8")))
        spec = WorkspaceSpec.from_json((GOLDEN / "views.json").read_text(encoding="utf-8"))
        cls.metas = {}
        for key, _vspec, sp in native_specs(model, spec):
            if key in KEYS:
                cls.metas[key] = render_view(model, sp, cls.out)

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def test_golden_set_is_complete(self):
        self.assertTrue({"c4-context", "containers", "comp-stream", "comp-billing"} <= set(KEYS))

    def test_svg_matches_approved_look(self):
        for key in KEYS:
            with self.subTest(key=key):
                meta, overflow = self.metas[key]
                self.assertTrue(meta.legibility_ok)
                self.assertEqual(overflow, [])
                self.assertEqual(meta.unknown_aliases, [])
                self.assertEqual(
                    (self.out / f"{key}.svg").read_text(encoding="utf-8"),
                    (GOLDEN / f"{key}.svg").read_text(encoding="utf-8"),
                    f"{key}.svg drifted from the approved golden SVG output",
                )


if __name__ == "__main__":
    unittest.main()
