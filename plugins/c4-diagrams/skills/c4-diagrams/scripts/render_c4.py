#!/usr/bin/env python3
"""CLI entry point for c4-diagrams:
  1. Parses and validates a declarative C4 workspace.dsl in pure Python stdlib (c4draw.parse_dsl: no Java, no Docker)
  2. Draws every view with c4draw.py: c4model.com shapes in the Google palette, laid out on each view's grid, sized to its slot
  3. Derives every extra view declared in views.json with "from": version cuts (hide), status overlays
     (new/breaks/fix/focus/alternate), badges, keep/crop zooms and numbered flows, all from one source layout
     with an identical canvas so boxes never move between V1 … Vn
  4. Optionally renders @2x PNG previews via Playwright Chromium (--png)
  5. Emits a structured JSON report; exits 0 (OK), 2 (DSL or spec error), or 3 (legibility gate or unknown alias)

views.json:
  {"views": {
     "containers": {"slot": "stage", "grid": ["cli . adv", ". ac ."]},  # an exported view laid out on a grid
     "v1": {"from": "containers", "hide": ["stream", "live"]},          # a version cut of it, same pixel positions
     "v2": {"from": "containers", "new": ["stream", "live"]},           # carried boxes on frame 0, new ones revealed
     "ch1-break": {"from": "comp-stream", "keep": ["dedup", "comb"], "crop": true, "breaks": ["dedup"]},
     "flow-live": {"from": "containers", "flow": ["cli->col", "col->log"]},
     "comp-stream": {"video": false}                                    # Markdown only: no 1080p gate
  }}
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import pathlib
import sys
from dataclasses import dataclass, field
from typing import Any

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from c4draw import DslError, Model, Overlay, Slot, Spec, ViewMeta, parse_dsl, render_view  # noqa: E402

_OVERLAY_FIELDS = {f.name for f in dataclasses.fields(Overlay)}


@dataclass
class ViewSpec(Overlay):
    """One output SVG. Overlay fields (hide, new, breaks, fix, focus, alternate, badges, keep, crop, flow, dim) come from Overlay."""
    from_: str = ""
    slot: Slot = "full"
    steps: list[Any] = field(default_factory=list)
    canon: str = ""
    full: bool = True
    lock_viewbox_to: str = ""
    min_px: float = 18.0
    video: bool = True
    grid: list[str] = field(default_factory=list)
    box: tuple[float, float] | None = None
    legend: bool = False

    def overlay(self) -> Overlay:
        return Overlay(**{k: getattr(self, k) for k in _OVERLAY_FIELDS})

    @classmethod
    def from_dict(cls, raw: Any, key: str = "") -> "ViewSpec":
        if not isinstance(raw, dict):
            raise ValueError(f"view '{key}' must be a JSON object")
        kw: dict[str, Any] = {}
        for k, v in raw.items():
            target = "from_" if k == "from" else k
            if target == "box" and v is not None:
                if not isinstance(v, (list, tuple)) or len(v) != 2:
                    raise ValueError(f"view '{key}': 'box' must be [width, height]")
                kw["box"] = (float(v[0]), float(v[1]))
            elif target in {"min_px", "dim"}:
                kw[target] = float(v)
            elif target in {f.name for f in dataclasses.fields(cls)}:
                kw[target] = v
        return cls(**kw)


@dataclass
class WorkspaceSpec:
    views: dict[str, ViewSpec] = field(default_factory=dict)

    @classmethod
    def from_json(cls, text: str) -> "WorkspaceSpec":
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("views.json root must be a JSON object")
        raw_views = data.get("views") or {}
        if not isinstance(raw_views, dict):
            raise ValueError("'views' in views.json must be a JSON object")
        return cls(views={k: ViewSpec.from_dict(v, k) for k, v in raw_views.items()})


def _render_pngs(svg_paths: list[pathlib.Path], width: int = 1920) -> None:
    from playwright.sync_api import sync_playwright

    fonts_dir = SKILL_DIR / "resources" / "fonts"
    inter_uri = (fonts_dir / "Inter-Variable.ttf").resolve().as_uri()
    font_css = f"@font-face {{ font-family: 'Inter'; src: url('{inter_uri}') format('truetype'); font-weight: 100 900; }}"

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 1080}, device_scale_factor=2)
        for sp in svg_paths:
            svg_txt = sp.read_text(encoding="utf-8")
            html_doc = f"""<!doctype html><html><head><style>
            {font_css}
            html, body {{ margin:0; padding:0; background:#fff; width:100%; height:100%; display:flex; align-items:center; justify-content:center; }}
            svg {{ max-width:100%; max-height:100%; width:100%; height:auto; }}
            </style></head><body>{svg_txt}</body></html>"""
            page.set_content(html_doc, wait_until="load")
            page.evaluate("document.fonts.ready.then(() => true)")
            page.locator("svg").first.screenshot(path=str(sp.with_suffix(".png")))
        browser.close()


def run_render(
    dsl_path: pathlib.Path,
    out_dir: pathlib.Path,
    spec_path: pathlib.Path | None = None,
    *,
    export_png: bool = False,
) -> tuple[int, list[ViewMeta]]:
    dsl_path = dsl_path.resolve()
    out_dir = out_dir.resolve()

    def fail(report: dict) -> tuple[int, list[ViewMeta]]:
        print(json.dumps(report, indent=2), file=sys.stderr)
        return 2, []

    spec = WorkspaceSpec()
    if spec_path and spec_path.exists():
        try:
            spec = WorkspaceSpec.from_json(spec_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, TypeError, ValueError) as e:
            return fail({"status": "spec_error", "failures": [{"remedy": f"{spec_path.name}: {e}"}]})

    try:
        model = Model(parse_dsl(dsl_path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return fail({"status": "dsl_error", "failures": [{"remedy": f"No such file: {dsl_path}"}]})
    except DslError as e:
        return fail({"status": "dsl_error", "line": e.line, "failures": [{"remedy": f"{dsl_path.name} {e}"}]})

    out_dir.mkdir(parents=True, exist_ok=True)
    metas: list[ViewMeta] = []
    overflow: dict[str, list[str]] = {}
    out_svgs: list[pathlib.Path] = []
    missing: list[dict] = []
    for key, vspec, sp in native_specs(model, spec, missing):
        m, ovf = render_view(model, sp, out_dir)
        metas.append(m)
        out_svgs.append(out_dir / f"{key}.svg")
        if ovf and vspec.video:
            overflow[key] = ovf
    if export_png and out_svgs:
        try:
            _render_pngs(out_svgs)
        except ImportError:
            return fail({"status": "png_error", "failures": [{"remedy": "--png requires playwright (`pip install playwright`)."}]})
    failures = [m for m in metas if (not m.legibility_ok) or m.unknown_aliases]

    def _remedy(m: ViewMeta) -> str:
        if m.unknown_aliases:
            return (f"views.json names aliases or edges not in view '{m.source}': {m.unknown_aliases}. Use DSL identifiers (last "
                    "segment), 'a->b' for edges, and put every element of the view in its grid.")
        if m.key in overflow:
            return (f"Text does not fit inside {overflow[m.key]}: shorten the description in workspace.dsl, give the view fewer "
                    "columns or rows in its grid, or set \"box\": [width, height].")
        return (f"Smallest text renders at {m.min_rendered_1080p_px}px (< {m.min_px}px) in slot '{m.slot}': use slot 'stage', "
                "fewer columns in the grid, or crop fewer boxes. Mark Markdown-only views with \"video\": false.")

    summary = {
        "status": "ok" if not failures and not missing else ("gate_failed" if failures else "spec_error"),
        "renderer": "native",
        "views_rendered": len(metas),
        "missing_sources": [{**m, "remedy": "'from' must name a view key declared in workspace.dsl"} for m in missing],
        "failures": [{"key": m.key, "min_rendered_1080p_px": m.min_rendered_1080p_px, "unknown_aliases": m.unknown_aliases,
                      "overflow": overflow.get(m.key, []), "remedy": _remedy(m)} for m in failures],
        "views": [m.to_dict() for m in metas],
    }
    print(json.dumps(summary, indent=2))
    return (0 if not failures and not missing else 3), metas


def native_specs(model: Model, spec: WorkspaceSpec, missing: list | None = None):
    """(key, ViewSpec, c4draw.Spec) for every view the renderer draws: the workspace's own views first, then the derived
    ones in declaration order, each inheriting its source's grid, box and canvas. The golden test uses this too."""

    def _sp(key: str, vspec: ViewSpec, source: str, src_spec: ViewSpec) -> Spec:
        return Spec(key=key, source=source, slot=vspec.slot, grid=vspec.grid or src_spec.grid, box=vspec.box or src_spec.box,
                    overlay=vspec.overlay(), steps=vspec.steps, min_px=vspec.min_px if vspec.video else 0.0,
                    canon=vspec.canon or f"c4:{source}", full=vspec.full, legend=vspec.legend, canvas=src_spec.slot)

    for key in model.views:
        vs = spec.views.get(key, ViewSpec())
        yield key, vs, _sp(key, vs, key, vs)
    for key, vspec in spec.views.items():
        if key in model.views:
            continue
        if vspec.from_ not in model.views:
            if missing is not None:
                missing.append({"key": key, "from": vspec.from_})
            continue
        yield key, vspec, _sp(key, vspec, vspec.from_, spec.views.get(vspec.from_, ViewSpec()))


def main() -> None:
    ap = argparse.ArgumentParser(description="c4-diagrams: render C4 workspace.dsl + views.json to 1080p-ready SVGs")
    ap.add_argument("--dsl", type=pathlib.Path, required=True, help="Path to C4 workspace.dsl")
    ap.add_argument("--spec", type=pathlib.Path, help="Optional views.json grid and overlay spec")
    ap.add_argument("--out", type=pathlib.Path, required=True, help="Output directory for SVGs, .steps.json, .meta.json, and PNGs")
    ap.add_argument("--png", action="store_true", help="Also render @2x PNG previews via Playwright Chromium")
    args = ap.parse_args()

    rc, _ = run_render(args.dsl, args.out, args.spec, export_png=args.png)
    sys.exit(rc)


if __name__ == "__main__":
    main()
