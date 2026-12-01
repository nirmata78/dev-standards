"""Unit tests for c4draw.py: grid layout, shapes, overlays, reveal plans and the 1080p legibility gate.
Runnable with either `python3 -m unittest discover -s plugins/c4-diagrams/tests` (stdlib only) or `pytest`."""
from __future__ import annotations

import json
import pathlib
import re
import sys
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parents[1] / "skills" / "c4-diagrams" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from c4draw import Model, Overlay, Spec, render_view  # noqa: E402


def _el(i: int, ident: str, name: str, desc: str, tech: str = "", tags: str = "Element", children=None, key: str = "containers") -> dict:
    e: dict = {"id": str(i), "identifier": ident, "name": name, "description": desc, "tags": tags}
    if tech:
        e["technology"] = tech
    if children:
        e[key] = children
    return e


def _rel(i: int, s: int, d: int, desc: str, tech: str = "") -> dict:
    r: dict = {"id": str(i), "sourceId": str(s), "destinationId": str(d), "description": desc, "tags": "Relationship"}
    if tech:
        r["technology"] = tech
    return r


def workspace() -> dict:
    user = _el(1, "user", "Shopper", "Buys things.", tags="Element,Person")
    user["relationships"] = [_rel(20, 1, 3, "Uses", "HTTPS"), _rel(21, 1, 4, "Browses", "HTTPS")]
    pay = _el(2, "pay", "Payments", "Card network.", tags="Element,Software System,External")
    api = _el(4, "shop.api", "Shop API", "Orders and carts.", "Go", "Element,Container,App")
    api["relationships"] = [_rel(22, 4, 5, "Writes orders", "SQL"), _rel(23, 4, 2, "Charges", "HTTPS")]
    db = _el(5, "shop.db", "Orders DB", "One row per order.", "PostgreSQL", "Element,Container,Database")
    q = _el(6, "shop.q", "Events", "Order events.", "Kafka", "Element,Container,Queue")
    api["relationships"].append(_rel(24, 4, 6, "Publishes", "Kafka"))
    shop = _el(3, "shop", "Shop", "Sells things.", tags="Element,Software System", children=[api, db, q])
    return {
        "model": {"people": [user], "softwareSystems": [pay, shop]},
        "views": {
            "systemContextViews": [{"key": "ctx", "softwareSystemId": "3", "elements": [{"id": "1"}, {"id": "2"}, {"id": "3"}],
                                    "relationships": [{"id": "20"}]}],
            "containerViews": [{"key": "cont", "softwareSystemId": "3",
                                "elements": [{"id": i} for i in ("1", "2", "4", "5", "6")],
                                "relationships": [{"id": i} for i in ("21", "22", "23", "24")]}],
        },
    }


GRID = ["user   .     pay",
        "api    db    q  "]


def _boxes(svg: str) -> dict[str, float]:
    out = {}
    for m in re.finditer(r'<g class="c4-el" data-k="e:(\w+)"[^>]*>(<rect|<path|<circle)[^>]*?(?:x|d|cx)="M?([\d.]+)', svg):
        out[m.group(1)] = float(m.group(3))
    return out


class TestC4Draw(unittest.TestCase):
    def test_model_aliases_shapes_and_types(self):
        m = Model(workspace())
        self.assertEqual(set(m.els), {"user", "pay", "shop", "api", "db", "q"})
        self.assertEqual(m.els["db"].shape, "database")
        self.assertEqual(m.els["q"].shape, "queue")
        self.assertEqual(m.els["api"].shape, "app")
        self.assertEqual(m.els["user"].shape, "person")
        self.assertTrue(m.els["pay"].external)
        self.assertEqual(m.els["api"].type_line(), "[Container: Go]")
        self.assertEqual(m.els["pay"].type_line(), "[External System]")
        self.assertEqual(m.views["cont"].scope, "shop")
        self.assertTrue(m.internal(m.views["cont"], "api"))
        self.assertFalse(m.internal(m.views["cont"], "user"))

    def test_render_grid_boundary_technology_and_gate(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = pathlib.Path(td)
            m = Model(workspace())
            meta, overflow = render_view(m, Spec(key="cont", source="cont", slot="stage", grid=GRID), tmp_path)
            svg = (tmp_path / "cont.svg").read_text(encoding="utf-8")
            self.assertEqual(meta.viewbox, (0.0, 0.0, 1800.0, 860.0))
            self.assertTrue(meta.legibility_ok)
            self.assertEqual(overflow, [])
            self.assertGreaterEqual(meta.min_rendered_1080p_px, 18)
            self.assertIn('data-k="b:shop"', svg)
            self.assertIn("[Software System]", svg)
            self.assertIn("[HTTPS]", svg)
            self.assertIn("[Container: PostgreSQL]", svg)
            self.assertNotIn("Helvetica", svg)
            self.assertNotIn("Arial", svg)
            steps = json.loads((tmp_path / "cont.steps.json").read_text(encoding="utf-8"))
            flat = {k for st in steps for k in st}
            self.assertTrue({"e:user", "e:api", "l:api-db", "l:user-api"} <= flat)

    def test_derived_views_keep_every_pixel(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = pathlib.Path(td)
            m = Model(workspace())
            render_view(m, Spec(key="cont", source="cont", slot="stage", grid=GRID), tmp_path)
            render_view(m, Spec(key="v1", source="cont", slot="stage", grid=GRID, canvas="stage", overlay=Overlay(hide=["q", "pay"])), tmp_path)
            full = _boxes((tmp_path / "cont.svg").read_text(encoding="utf-8"))
            v1 = _boxes((tmp_path / "v1.svg").read_text(encoding="utf-8"))
            self.assertNotIn("q", v1)
            self.assertNotIn("pay", v1)
            for a in v1:
                self.assertEqual(v1[a], full[a])
            self.assertNotIn("l:api-q", (tmp_path / "v1.svg").read_text(encoding="utf-8"))

    def test_overlays_pills_badges_keep_and_flow(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = pathlib.Path(td)
            m = Model(workspace())
            ov = Overlay(breaks=["db"], fix=["q"], badges={"api": "M1"}, keep=["api", "db"])
            render_view(m, Spec(key="z", source="cont", slot="stage", grid=GRID, overlay=ov), tmp_path)
            svg = (tmp_path / "z.svg").read_text(encoding="utf-8")
            self.assertIn('data-k="p:breaks:db"', svg)
            self.assertIn(">BREAKS<", svg)
            self.assertIn('data-k="p:fix:q"', svg)
            self.assertIn('data-k="p:badge:api"', svg)
            self.assertIsNotNone(re.search(r'data-k="e:user" opacity="0.28"', svg))
            self.assertEqual(json.loads((tmp_path / "z.steps.json").read_text(encoding="utf-8")),
                             [["p:breaks:db"], ["p:fix:q"], ["p:badge:api"]])
            render_view(m, Spec(key="f", source="cont", slot="stage", grid=GRID, overlay=Overlay(flow=["user->api", "db->api"])), tmp_path)
            self.assertEqual(json.loads((tmp_path / "f.steps.json").read_text(encoding="utf-8")), [["f:1"], ["f:2"]])
            self.assertEqual((tmp_path / "f.svg").read_text(encoding="utf-8").count('class="c4-flow"'), 2)

    def test_new_reveals_each_box_with_its_edges(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = pathlib.Path(td)
            m = Model(workspace())
            render_view(m, Spec(key="v2", source="cont", slot="stage", grid=GRID, overlay=Overlay(new=["q"])), tmp_path)
            steps = json.loads((tmp_path / "v2.steps.json").read_text(encoding="utf-8"))
            self.assertEqual(steps, [["e:q", "p:new:q", "l:api-q"]])

    def test_unknown_alias_and_overflow_fail_the_gate(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = pathlib.Path(td)
            m = Model(workspace())
            meta, _ = render_view(m, Spec(key="bad", source="cont", slot="stage", grid=GRID, overlay=Overlay(breaks=["nope"])), tmp_path)
            self.assertIn("nope", meta.unknown_aliases)
            ws = workspace()
            ws["model"]["softwareSystems"][1]["containers"][0]["description"] = "A description far too long to fit in a small box " * 3
            meta, overflow = render_view(Model(ws), Spec(key="o", source="cont", slot="stage", grid=GRID), tmp_path)
            self.assertEqual(overflow, ["api"])
            self.assertFalse(meta.legibility_ok)

    def test_grid_must_place_every_element(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = pathlib.Path(td)
            m = Model(workspace())
            meta, _ = render_view(m, Spec(key="g", source="cont", slot="stage", grid=["user . pay", "api db ."]), tmp_path)
            self.assertTrue(any("q" in u for u in meta.unknown_aliases))

    def test_crop_scales_up_the_kept_boxes(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_path = pathlib.Path(td)
            m = Model(workspace())
            meta, _ = render_view(m, Spec(key="c", source="cont", slot="full", grid=GRID, canvas="stage",
                                          overlay=Overlay(keep=["api", "db"], crop=True)), tmp_path)
            self.assertLess(meta.viewbox[2], 1800)
            self.assertGreater(meta.scale_1080p, 1.0)


if __name__ == "__main__":
    unittest.main()
