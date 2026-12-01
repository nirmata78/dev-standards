---
title: c4-diagrams
---

# c4-diagrams

**Version** 0.1.0 · **License** MIT ·
[Source](https://github.com/nirmata78/dev-standards/tree/main/plugins/c4-diagrams)

Deterministic C4 architecture-as-code diagrams from one `workspace.dsl` and `views.json` grid specification, rendered to publication-grade SVGs in pure Python 3 stdlib with zero runtime dependencies.

## Why this exists

Markdown documentation and ADRs survive AI-assisted iteration when every fact has one text source of truth ([pragmatic-codewiki](pragmatic-codewiki.md)). Architecture diagrams usually break that rule:

1. **Hand-placed canvas exports** (Excalidraw, Figma, Draw.io) are opaque to code review and painful for agents to update without drifting from the codebase.
2. **Automatic graph layout engines** (dagre, JointJS, Graphviz, PlantUML) require Java or Docker containers, produce tiny or clipped labels on `1920x1080` displays, and scramble the entire diagram layout whenever a single container is added between `V1` and `V2`.

`c4-diagrams` keeps a declarative text model (`workspace.dsl`) while replacing nondeterministic graph layout with an explicit per-view grid (`views.json`) and a zero-dependency Python SVG renderer (`c4draw.py`):

- **Zero third-party packages:** Runs on bare `python3` (`dataclasses` + stdlib only — no Java, no Docker, no pip install). Optional `@2x` PNG previews (`--png`) load Playwright Chromium on demand.
- **Pixel-locked derived views:** Version cuts (`hide`, `new`), numbered request flows (`flow`), focus zooms (`keep`, `crop`), incident/challenge overlays (`breaks`, `fix`, `focus`, `alternate`), and recap callouts (`badges`) all inherit their source view's grid and `viewBox`, so boxes never jump between revisions or slides.
- **Mechanical legibility gate:** Every rendered view is checked for text overflow inside shapes and minimum rendered font size (`>= 18px` at `1080p`), failing with exit code `3` and an actionable JSON remedy when violated.

## Install

```
/plugin marketplace add nirmata78/dev-standards
/plugin install c4-diagrams@dev-standards
```

## Integration guide

### 1. Store one workspace beside your architecture docs

Keep `workspace.dsl` and `views.json` in `docs/architecture/` (or at the root of a design document) and commit the generated `.svg` files so GitHub Markdown and Pages render them with zero build step:

```
docs/architecture/
├── workspace.dsl
├── views.json
└── diagrams/
    ├── c4-context.svg
    ├── containers.svg
    └── comp-api.svg
```

### 2. Render and gate-check in CI or locally

Because the renderer uses only the Python 3 standard library, any CI runner can verify that committed diagrams pass the DSL and legibility gates without installing dependencies:

```bash
python3 path/to/render_c4.py \
  --dsl docs/architecture/workspace.dsl \
  --spec docs/architecture/views.json \
  --out docs/architecture/diagrams
```

Exit codes:
- `0` — all views rendered and passed the legibility and alias gates (`status: "ok"`).
- `2` — syntax, scope, or `views.json` schema error (`status: "dsl_error"` or `"spec_error"`), with line-numbered remedies on `stderr`.
- `3` — legibility gate failure (`< 18px` at `1080p` or text overflowing its box) or unknown alias in `views.json` (`status: "gate_failed"`).

### 3. Pair with `pragmatic-codewiki`

Treat `workspace.dsl` + `views.json` as **Derived** documentation (updated by `/c4-diagrams:c4-diagrams` when containers, components, or external integrations change on a branch) while keeping ADRs that explain *why* those boundaries were chosen in the **Intent** tier.

## Skills

### c4-diagrams

**Invoke** `/c4-diagrams:c4-diagrams` · **Model-invocable** yes · **Writes** yes

*When it fires:* when the user asks to draw, create, update, or render C4 architecture diagrams (System Context, Container, Component, request flows, or `V1 -> V2` architecture evolution) for Markdown documentation, ADRs, or `1080p` presentation decks.

*What it does:*
1. Models the system in `workspace.dsl` enforcing strict C4 level separation (`systemContext`, `container`, `component`), active verb labels on relationships, wire protocols, and shape tags (`Database`, `Queue`, `Bucket`, `Folder`, `Browser`, `App`, `External`).
2. Places base views on readable grids in `views.json` and declares any derived views (`from` + `hide`, `new`, `flow`, `keep`, `breaks`, `fix`, `badges`) without duplicating the model.
3. Runs `scripts/render_c4.py`, inspects the JSON gate report, and repairs any overflow, legibility, or alias error until `render_c4.py` exits `0`.

*Output:* `<key>.svg` diagrams, `<key>.steps.json` progressive reveal plans, `<key>.meta.json` gate metrics (plus optional `<key>.png` previews when `--png` is requested), and Markdown image links where applicable.

*Stop condition:* when `workspace.dsl` and `views.json` already reflect the current architecture and `render_c4.py` exits `0` with no SVG changes, it reports that diagrams are current and leaves files untouched.

## Verify it loads

```bash
python3 scripts/check_repo.py
python3 -m unittest discover -s plugins/c4-diagrams/tests -v
claude plugin validate ./plugins/c4-diagrams --strict
claude --plugin-dir ./plugins/c4-diagrams
```
