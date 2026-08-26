# obsidian-excalidraw

A Claude Code skill for reading, generating, and modifying Obsidian
Excalidraw drawings (`.excalidraw.md` files) on disk — safely, and only up to
the conformance level actually verified.

**Pinned target:** Excalidraw plugin **v2.23.7**, Obsidian **1.12.7+**.

---
[comment]: <> (this is a test)
## Why this exists

`.excalidraw.md` files are a **synchronized multi-representation format**, not
plain JSON. The scene JSON, `## Text Elements`, `## Element Links`,
`## Embedded Files`, and per-element `customData` are all live representations
with different load-time precedence. Regenerating "just the JSON" silently
destroys embedded images, equations, and Mermaid editability.

This skill routes every operation through spec-conformant, tested code so that
common failure modes — text/JSON desync, block-ID collisions, dropped embedded
resources, corrupt fractional indices — don't happen by accident.

---

## Layout

```
obsidian-excalidraw/
├── SKILL.md                  # what Claude loads: routing + operation registry
├── README.md                 # this file
├── scripts/
│   ├── excalidraw_lib.py     # core library (all spec reference implementations)
│   ├── inspect_drawing.py    # C1 reader CLI  — Available
│   ├── create_drawing.py     # C2 generator CLI — Candidate
│   └── test_lib.py           # structural self-test (25 assertions)
└── references/
    ├── interop-spec.md        # NORMATIVE spec (R-nnn requirements, fixtures)
    └── agent-guide.md         # practical reasoning, gotchas, runtime bridges
```

---

## Quick start

Inspect an existing drawing (read-only, safe):

```bash
python3 scripts/inspect_drawing.py path/to/drawing.excalidraw.md
python3 scripts/inspect_drawing.py path/to/drawing.excalidraw.md --json
```

Generate a new drawing:

```bash
# minimal empty drawing
python3 scripts/create_drawing.py out.excalidraw.md --empty

# wrap a scene JSON you built
python3 scripts/create_drawing.py out.excalidraw.md --scene scene.json
```

Confirm the library behaves as the spec states in your environment:

```bash
python3 scripts/test_lib.py     # expect: All structural assertions pass.
```

Or just ask Claude in natural language — *"inspect this .excalidraw.md"*,
*"generate an Excalidraw diagram with two boxes and a label"* — and the skill
triggers automatically.

---

## Conformance classes

The skill is deliberately staged. A capability is only exposed once its
evidence supports it.

| Class | Scope | Status |
|---|---|---|
| **C1 Reader** | parse, no writes | **Available** — `inspect_drawing` |
| **C2 Generator** | create new drawings | **Candidate** — structurally valid; plugin fixtures unrun |
| **C3 Mutator** | edit existing drawings | **Gated** — data-loss-adjacent; blocked on §9.2 fixtures |
| **C4 Runtime** | invoke plugin commands | needs a running Obsidian (spec §7) |

**Candidate** means: the output passes the spec's structural checks (Layout A,
mirrored 8-char text IDs, no hand-rolled `index`, versioned `source`, unique
IDs), but plugin *acceptance* is not proven until you open the file once in
Obsidian, or run the §9.1 fixtures. Claude will say so.

**Gated** operations (`update_existing_drawing`,
`create_flowchart_from_mermaid`) are documented but not presented as ready. The
library supplies their hard parts — relationship-safe ID remapping, reference
validation, text-collision guards — but the full verified wrappers are not
finished, and editing an existing file carries real corruption risk until the
mutator fixtures pass.

---

## Evidence tiers

Every factual claim in the spec is tagged. The skill treats them differently:

- **[V] Verified-docs** — checked against primary docs.
- **[S] Reported-source** — secondhand from plugin source; **not** relied on in
  a write path until a plugin round-trip fixture confirms it (spec R-001).
- **[T] Tested** — executed here, but **structural only** — no claim of plugin
  acceptance.
- **[O] Operational** — a judgment call, not plugin behavior.

The 8-char ID rule, text precedence, the block-ref parser, and
Mermaid-in-`customData` are all `[S]`. That is why writes are gated.

---

## Maintenance

- **On any plugin/Obsidian version bump**, re-run the spec §9 fixtures and
  update the pinned version in `scripts/excalidraw_lib.py` (`PLUGIN_VERSION`)
  and the frontmatter target. Behavior claims decay quickly (spec R-002,
  R-163).
- **Requires Python 3** (standard library only). `compressed-json` scenes are
  reported but not decompressed — install/handle LZString separately if you
  need to read them.
- Do **not** run generic Markdown linters over `.excalidraw.md`; they reflow
  section spacing and corrupt parsing (spec R-065).

---

## Where to read more

- Start with `SKILL.md` for the operational routing and fast pointers.
- `references/interop-spec.md` is the source of truth — find the relevant
  `R-nnn` before doing anything the CLIs don't already cover.
- `references/agent-guide.md` explains the *why*: format reasoning, gotchas,
  and the runtime bridge order (official Obsidian CLI → REST → URI).
