"""Unit tests for parse_dsl: golden model snapshots, line-numbered diagnostics, and tag normalization.
Runnable with either `python3 -m unittest discover -s plugins/c4-diagrams/tests` (stdlib only) or `pytest`."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "skills" / "c4-diagrams" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from c4draw import DslError, Model, parse_dsl  # noqa: E402
from render_c4 import run_render  # noqa: E402


def workspace(model: str = "", views: str = 'systemContext s "k" {\n include *\n }') -> str:
    return f'''workspace "W" {{
    !identifiers hierarchical
    !impliedRelationships false
    model {{
        u = person "U"
        s = softwareSystem "S" {{
            a = container "A" {{
                x = component "X"
            }}
        }}
        {model}
    }}
    views {{
        {views}
    }}
}}
'''


MODEL_LINE = 11
VIEW_LINE = 14


class TestDslParser(unittest.TestCase):
    def test_dsl_parser_matches_golden_model(self):
        for name in ("sd03", "grammar"):
            with self.subTest(name=name):
                folder = HERE / "golden" / name
                ours = Model(parse_dsl((folder / "workspace.dsl").read_text(encoding="utf-8")))
                theirs = Model(json.loads((folder / "workspace.json").read_text(encoding="utf-8")))
                for part in ("els", "rels", "views"):
                    self.assertEqual(getattr(ours, part), getattr(theirs, part), part)
                    self.assertEqual(list(getattr(ours, part)), list(getattr(theirs, part)), f"order of {part}")

    def test_model_errors_name_the_line(self):
        cases = [
            ('u -> nope "Uses"', "unknown identifier 'nope'"),
            ('u -> s.b "Uses"', "did you mean"),
            ('u -> later\n later = softwareSystem "L"', "unknown identifier 'later'"),
            ('u -> s "Uses"\n u -> s "Uses"', "duplicate relationship"),
            ('s -> s.a.x "Has"', "parent or its child"),
            ('u = softwareSystem "Z"', "declared twice"),
            ('z = softwareSystem "S"', "already used"),
            ('z = softwareSystem "Z" {\n x = container "Q"\n }\n y = softwareSystem "Y" {\n a = container "R"\n }', "last segment"),
            ('u -> s "Uses', "unterminated"),
            ('u -> s "a" "b" "c" "d"', "too many values"),
            ('q = widget "Q"', "unexpected 'widget'"),
            ('c = container "C"', "belongs inside"),
            ('z = softwareSystem "Z" { }', "must end the line"),
            ('!include other.dsl', "unexpected '!include'"),
        ]
        for model_src, message in cases:
            with self.subTest(model=model_src):
                with self.assertRaisesRegex(DslError, message) as ctx:
                    parse_dsl(workspace(model_src))
                self.assertGreaterEqual(ctx.exception.line, MODEL_LINE)

    def test_view_errors_name_the_line(self):
        cases = [
            ('systemContext s "k" {\n include s.a\n }', "cannot be drawn"),
            ('container s "k" {\n include s\n }', "cannot be drawn"),
            ('container s "k" {\n include s.a.x\n }', "cannot be drawn"),
            ('component s.a "k" {\n include s.a\n }', "cannot be drawn"),
            ('container s.a "k" {\n include *\n }', "is a container"),
            ('systemContext s "k" {\n }\n systemContext s "k" {\n }', "used twice"),
            ('systemContext s {\n }', "views.json names views by key"),
            ('systemContext s "k" {\n animation\n }', "not supported in a view"),
            ('systemContext s "k" {\n exclude "element.tag==X"\n }', "unknown identifier"),
        ]
        for views_src, message in cases:
            with self.subTest(views=views_src):
                with self.assertRaisesRegex(DslError, message) as ctx:
                    parse_dsl(workspace(views=views_src))
                self.assertGreaterEqual(ctx.exception.line, VIEW_LINE)

    def test_implied_relationships_must_be_off(self):
        with self.assertRaisesRegex(DslError, "impliedRelationships false"):
            parse_dsl(workspace().replace("!impliedRelationships false", ""))

    def test_unclosed_block_points_at_its_opening_line(self):
        with self.assertRaisesRegex(DslError, "never closed") as ctx:
            parse_dsl(workspace().rstrip().removesuffix("}"))
        self.assertEqual(ctx.exception.line, 1)

    def test_style_blocks_and_themes_are_skipped(self):
        extra = 'theme default\n styles {\n element "Element" {\n width 400\n }\n }'
        plain = parse_dsl(workspace())
        styled = parse_dsl(workspace(views='systemContext s "k" {\n include *\n }\n ' + extra))
        self.assertEqual(styled, plain)

    def test_render_reports_a_dsl_error_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = pathlib.Path(td)
            dsl = tmp_path / "workspace.dsl"
            dsl.write_text(workspace('u -> nope "Uses"'), encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc, metas = run_render(dsl, tmp_path / "svg")
            report = json.loads(err.getvalue())
            self.assertEqual(rc, 2)
            self.assertEqual(metas, [])
            self.assertFalse((tmp_path / "svg").exists())
            self.assertEqual(report["status"], "dsl_error")
            self.assertEqual(report["line"], MODEL_LINE)
            self.assertTrue(report["failures"][0]["remedy"].startswith("workspace.dsl line 11: unknown identifier"))

    def test_tags_are_trimmed(self):
        model = 'z = softwareSystem "Z" "" "External ,  App" {\n tags "One, Two" "Three"\n }\n u -> z "Uses" "" "Async, Hot"'
        out = parse_dsl(workspace(model))
        z = next(e for e in out["model"]["softwareSystems"] if e["name"] == "Z")
        self.assertEqual(z["tags"], "Element,Software System,External,App,One,Two,Three")
        self.assertEqual(out["model"]["people"][0]["relationships"][0]["tags"], "Relationship,Async,Hot")
        self.assertTrue(Model(out).els["z"].external)


if __name__ == "__main__":
    unittest.main()
