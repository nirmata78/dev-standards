---
name: c4-diagrams
description: Render deterministic C4 System Context, Container, Component, and version-delta architecture diagrams from one workspace.dsl and views.json grid spec into publication-grade SVGs (and optional @2x PNGs) in pure Python stdlib. Use when the user asks to "draw a C4 diagram", "create system context / container / component diagrams", "update architecture diagrams", "render workspace.dsl", or visualize V1 -> V2 architecture evolution for Markdown docs, ADRs, or 1080p slides.
---

# `c4-diagrams` — Deterministic C4 Architecture-as-Code

One declarative `workspace.dsl` holds the architecture model (people, software systems, containers, components, technologies, tags, relationships, and view scopes). One optional `views.json` places each base view on an explicit grid and derives version cuts (`V1 -> Vn`), numbered request flows, status overlays (`BREAKS`, `FIX`, `NEW`, `IN FOCUS`, `ALTERNATE`), focus zooms, and recap badges from that single layout so boxes never jump between frames or document revisions.

`scripts/render_c4.py` and `scripts/c4draw.py` run on **pure Python 3 stdlib** (`dataclasses`, zero third-party packages, no Java, no Docker).

## Resolving the Renderer Path

Resolve `render_c4.py` relative to this `SKILL.md` directory (`<skill-dir>/scripts/render_c4.py`, or `${CLAUDE_PLUGIN_ROOT}/skills/c4-diagrams/scripts/render_c4.py` when invoked from Claude Code):

```bash
python3 <skill-dir>/scripts/render_c4.py \
  --dsl path/to/workspace.dsl \
  --spec path/to/views.json \
  --out path/to/svg
```

Add `--png` only when `@2x` raster previews are needed (requires Playwright Chromium).

## 1. C4 Abstraction Rules (Strict Separation)

Never mix abstraction levels in one view:

| View keyword | Scope | Allowed elements | Typical count |
| :--- | :--- | :--- | :--- |
| `systemContext <sys> "<key>"` | 1 software system | `person` and `softwareSystem` only (never containers, databases, or queues) | `3–7` |
| `container <sys> "<key>"` | 1 software system | Deployable `container` units of `<sys>` + external actors/systems | `5–14` |
| `component <cont> "<key>"` | 1 container | Internal `component` modules of `<cont>` + immediate neighbour containers/externals | `4–10` |

Every arrow must carry an active verb phrase (`"Appends events"`, `"Reads snapshot"`, not `"uses"` or `"data"`), and container/component arrows should carry protocol/wire technology (`"HTTPS"`, `"gRPC"`, `"SQL"`, `"Kafka"`). Keep box descriptions to `<= 45` characters so text fits cleanly at `>= 18px`.

## 2. Supported `workspace.dsl` Grammar

`c4draw.parse_dsl` validates every line and fails with line-numbered remedies (`exit 2`) on unknown identifiers, scope leaks, or unsupported constructs:

```dsl
workspace "Title" "Description" {
    !identifiers hierarchical
    !impliedRelationships false

    model {
        usr = person "Customer" "Places orders."
        pay = softwareSystem "Payment Gateway" "Card network." "External"

        ord = softwareSystem "Ordering" "Accepts and settles orders." {
            api = container "Order API" "Validates and records orders." "Go" "App" {
                val = component "Validator" "Checks idempotency and limits." "Go"
                repo = component "Order Repo" "Transactional writes." "Go"
            }
            db  = container "Orders DB" "Transactional ledger." "PostgreSQL" "Database"
            bus = container "Order Events" "Durable event log." "Kafka" "Queue"
        }

        usr -> ord "Places orders" "HTTPS"
        ord -> pay "Authorizes card" "HTTPS"
        usr -> ord.api "POST /v1/orders" "HTTPS"
        ord.api -> ord.db "Writes order + outbox" "SQL"
        ord.api -> ord.bus "Publishes events" "Kafka"
        ord.api -> pay "POST /authorize" "HTTPS"
        ord.api.val -> ord.api.repo "Passes validated command"
        ord.api.repo -> ord.db "INSERT order" "SQL"
    }

    views {
        systemContext ord "c4-context" {
            include *
            autoLayout lr
        }
        container ord "containers" {
            include *
            autoLayout lr
        }
        component ord.api "comp-api" {
            include *
            autoLayout lr
        }
    }
}
```

### Shape & Boundary Tags

- `person` -> head + body silhouette (`#174EA6` outline, `#E8F0FE` fill)
- Tag `"External"` on any `person` or `softwareSystem` -> neutral grey external styling (`#80868B` outline, `#F1F3F4` fill)
- Tag on `container` / `softwareSystem`:
  - `"Database"` -> cylinder
  - `"Queue"` -> queue/log box
  - `"Bucket"` -> object-store bucket
  - `"Folder"` -> filesystem/archive folder
  - `"Browser"` -> browser window chrome
  - `"App"` -> service/CLI box with `>_` badge
- `component` -> component box with C4 dual-tab component icon
- Elements belonging to the enclosing `softwareSystem` (in a `container` view) or `container` (in a `component` view) are automatically wrapped in a dashed boundary box.
- Because `views.json` addresses elements by the **last segment** of their hierarchical identifier (`ord.api` -> `api`), keep final identifier segments unique across a workspace.

## 3. `views.json` — Grids, Slots, and Derived Views

Without `views.json`, `render_c4.py` computes a deterministic layered layout (`auto_grid`). Supplying `views.json` pins exact grid coordinates and derives overlays without moving a single pixel:

```json
{
  "views": {
    "c4-context": {
      "slot": "stage",
      "legend": true,
      "grid": [
        "usr  ord  pay"
      ]
    },
    "containers": {
      "slot": "stage",
      "grid": [
        "usr  api  pay",
        " .   db   bus"
      ]
    },
    "v1":        { "from": "containers", "hide": ["bus"] },
    "v2":        { "from": "containers", "new": ["bus"] },
    "flow-v1":   { "from": "containers", "hide": ["bus"], "flow": ["usr->api", "api->db", "api->pay"] },
    "db-break":  { "from": "containers", "keep": ["api", "db"], "breaks": ["db"] },
    "bus-fix":   { "from": "containers", "keep": ["api", "db", "bus"], "fix": ["bus"] },
    "recap":     { "from": "containers", "badges": { "bus": "Outbox" } },
    "comp-api":  { "video": false, "grid": ["usr val repo db"] }
  }
}
```

### `views.json` Fields

| Field | Purpose |
| :--- | :--- |
| `"grid"` | Rows of whitespace-separated DSL identifiers (last segment); `.`, `-`, or `_` leaves an empty cell. Derived views inherit their source view's grid and canvas. |
| `"slot"` | Target `1920x1080` canvas (`1 svg px = 1 frame px`): `"stage"` (`1800x860`), `"full"` (`1704x780`, default), `"composite"` (`1704x480`), `"split"` (`820x740`). |
| `"box"` | Optional `[width, height]` cap so small grids do not stretch into oversized boxes. |
| `"from"` | Key of a base view in `workspace.dsl` to derive from (inherits layout, edge routes, and `viewBox`). |
| `"hide"` | Elements (`"bus"`) or edges (`"api->pay"`) omitted in an earlier architecture version (`V1`), while keeping remaining elements in their final positions. |
| `"new"` / `"breaks"` / `"fix"` / `"focus"` / `"alternate"` | Highlights named elements and attaches status pills (`NEW`, `BREAKS`, `FIX`, `IN FOCUS`, `ALTERNATE`). |
| `"badges"` | `{"alias": "Label"}` white-and-blue callout pills on the top-left of elements (e.g. recap views). |
| `"keep"` + `"crop"` | Dims elements outside `"keep"` (`opacity="0.28"` in place so context stays visible); `"crop": true` zooms the `viewBox` onto the kept subset. |
| `"flow"` | `["a->b", "b->c", ...]` highlights edges in sequence and places numbered blue step discs (`1`, `2`, ...). |
| `"steps"` | Explicit progressive reveal order (`["usr", ["api", "db"], "bus"]`) written to `<key>.steps.json`. |
| `"video": false` | Disables the `18px @ 1080p` minimum font gate for views rendered only in scrollable Markdown docs. |
| `"legend": true` | Draws a compact colour legend (`Person`, `External system`, `In scope`) along the bottom-left. |

## 4. Workflow & Closed-Loop Self-Repair

1. **Author or update** `workspace.dsl` and `views.json` next to your architecture docs or solution directory.
2. **Run `render_c4.py`** and inspect the JSON report on stdout/stderr:
   - `exit 0` (`status: "ok"`): every `<key>.svg`, `<key>.steps.json`, and `<key>.meta.json` is written and passes legibility and alias checks.
   - `exit 2` (`status: "dsl_error"` or `"spec_error"`): fix the exact line/field named in `failures[0].remedy` and re-run.
   - `exit 3` (`status: "gate_failed"` or `"spec_error"`):
     - `unknown_aliases`: ensure every element in the view appears in its `"grid"` and overlay aliases match the final identifier segment.
     - `overflow`: shorten verbose descriptions in `workspace.dsl`, reduce columns/rows in `"grid"`, or adjust `"box"`.
     - `min_rendered_1080p_px < 18`: switch `"slot"` to `"stage"`, use fewer columns, or set `"video": false` if the diagram is Markdown-only.
3. **Link SVGs** from your Markdown docs or ADRs (`![Container view](diagrams/containers.svg)`).
4. **Stop condition:** if `workspace.dsl` and `views.json` already match the codebase and `render_c4.py` exits `0` with no diff in output SVGs, report that architecture diagrams are up to date and make no unnecessary edits.
