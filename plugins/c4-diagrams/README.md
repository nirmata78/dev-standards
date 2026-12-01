# c4-diagrams

Deterministic C4 architecture-as-code diagrams from one `workspace.dsl` and `views.json` grid spec — rendered to publication-grade SVGs in pure Python 3 stdlib with zero runtime dependencies.

Architecture diagrams in AI-managed repositories usually rot for one of two reasons: hand-drawn binary exports (Excalidraw, Figma, Draw.io) cannot be diffed or updated cleanly by agents, while automatic graph layout tools (dagre, JointJS, PlantUML, Graphviz) require Java or Docker, clip labels at `1080p`, and reshuffle every box whenever one new service is added.

`c4-diagrams` separates **what exists** (`workspace.dsl`) from **where it sits and what is highlighted** (`views.json`):

- **Zero runtime dependencies:** `c4draw.py` and `render_c4.py` use only the Python 3 standard library (`dataclasses`, no Java, no Docker, no third-party pip packages). Playwright Chromium is optional and loaded only when `--png` is passed.
- **Stable coordinates across derived views:** System Context (`L1`), Container (`L2`), and Component (`L3`) views sit on explicit grids; version cuts (`V1 -> Vn`), request flows, focus zooms, and `BREAKS` / `FIX` / `NEW` overlays inherit the exact pixel coordinates of their source view so nothing moves between revisions or slides.
- **Built-in legibility gate:** Every SVG is checked for text-in-box fit and minimum rendered font size (`>= 18px` on a `1920x1080` canvas), returning structured JSON remedies on failure.

## Install

```
/plugin marketplace add nirmata78/dev-standards
/plugin install c4-diagrams@dev-standards
```

## Skills

| Skill | Invoke | Fires when | Writes |
|---|---|---|---|
| `c4-diagrams` | `/c4-diagrams:c4-diagrams` | creating, updating, or rendering C4 architecture diagrams | yes (`.svg`, `.steps.json`, `.meta.json`, optional `.png`) |

### c4-diagrams

Parses a C4 `workspace.dsl` model and optional `views.json` specification, validates C4 hierarchy boundaries and grid coverage, renders c4model.com-styled SVGs in the Google palette, and enforces the `1080p` legibility gate in a closed repair loop.

Direct CLI usage (any agent or CI runner with `python3`):

```bash
python3 plugins/c4-diagrams/skills/c4-diagrams/scripts/render_c4.py \
  --dsl path/to/workspace.dsl \
  --spec path/to/views.json \
  --out path/to/svg
```

For non-Claude function-calling agents (e.g. Grok / OpenAI-compatible runtimes), an OpenAI `tools` JSON schema is shipped at `skills/c4-diagrams/schemas/tool-definition.json`.

## Layout

```
c4-diagrams/
├── .claude-plugin/
│   └── plugin.json                        # plugin manifest (only file in .claude-plugin/)
├── README.md                              # atomic documentation beside the code
├── skills/
│   └── c4-diagrams/
│       ├── SKILL.md                       # C4 rules, DSL subset, views.json spec, repair workflow
│       ├── scripts/
│       │   ├── c4draw.py                  # stdlib DSL parser, grid layout, orthogonal router, SVG drawer
│       │   └── render_c4.py               # CLI entry point, JSON gate report, optional @2x PNG preview
│       ├── resources/fonts/               # OFL Inter font used by optional --png previews
│       └── schemas/tool-definition.json   # function-calling schema for Grok / OpenAI runtimes
└── tests/                                 # stdlib unittest / pytest suite + byte-locked golden SVGs
```

## Tests & Development

```bash
# Zero-dependency test suite (runs on bare python3 stdlib or pytest)
python3 -m unittest discover -s plugins/c4-diagrams/tests -v

# Load into Claude Code locally
claude --plugin-dir ./plugins/c4-diagrams
```

## Docs

Full guide and integration examples: [docs/plugins/c4-diagrams.md](../../docs/plugins/c4-diagrams.md).
