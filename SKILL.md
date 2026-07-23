---
name: obsidian-excalidraw
description: >
  Read, generate, and modify Obsidian Excalidraw drawings (.excalidraw.md files)
  on disk safely and conformantly, per the pinned interoperability spec (plugin
  v2.23.7 / Obsidian 1.12.7+). Use this skill whenever the user wants to inspect,
  create, generate, edit, convert, or validate an Excalidraw drawing, diagram, or
  .excalidraw.md / .excalidraw file in an Obsidian vault — including "make an
  Excalidraw diagram", "generate a flowchart in my vault", "read this
  .excalidraw.md", "convert this Mermaid to Excalidraw", "add a box to my
  drawing", "why won't my Excalidraw file open", or any task touching Excalidraw
  scene JSON, text-element block IDs, bindings/containers, embedded files, or the
  Obsidian CLI for Excalidraw commands. Trigger even if the user says "Excalidraw"
  without saying "Obsidian", or names a .excalidraw.md path.
---

# Obsidian Excalidraw

Read, generate, and modify Obsidian Excalidraw drawings on disk — safely,
and only up to the conformance level actually verified.

**Pinned target:** Excalidraw plugin **v2.23.7**, Obsidian **1.12.7+**.
On any version change, the spec's §9 fixtures must be re-run (R-002).

## The one rule that prevents data loss

These files are a **synchronized multi-representation format**, not plain
JSON. The scene JSON, `## Text Elements`, `## Element Links`, `## Embedded
Files`, and element `customData` are all live representations with different
precedence. Rebuilding "just the JSON" silently destroys embedded images,
equations, and Mermaid editability.

So: **never hand-write or regenerate these files freehand.** Route every
operation through the bundled, spec-conformant tools below. When a tool
doesn't cover what's needed, read the reference first — do not improvise the
serialization.

## Bundled files

```
scripts/
  excalidraw_lib.py   — core library: IDs, text validation, scene builders,
                        Layout A wrapper, ID remapper, reference validator,
                        drawing parser. All spec reference implementations.
  inspect_drawing.py  — CLI: read-only structural report (C1, Available).
  create_drawing.py   — CLI: generate empty/from-scene (C2, Candidate).
  test_lib.py         — structural self-test (25 assertions from spec §3/§5/§9.3).
references/
  interop-spec.md     — NORMATIVE. Requirement IDs (R-nnn), conformance
                        classes, fixtures. The source of truth.
  agent-guide.md      — practical reasoning, gotchas, runtime bridges.
```

## Conformance classes — know which one you're in

| Class | You are... | Bundled support |
|---|---|---|
| **C1 Reader** | parsing, no writes | `inspect_drawing.py` — **ready to use** |
| **C2 Generator** | creating new drawings | `create_drawing.py` — **Candidate** (structurally valid; plugin fixtures unrun) |
| **C3 Mutator** | editing existing drawings | **Gated** — do not expose until §9.2 fixtures pass |
| **C4 Runtime** | invoking plugin commands | needs a running Obsidian (§7) |

The gating is not bureaucracy. A `[Reported-source]` claim (text precedence,
the 8-char ID rule, the block-ref parser, Mermaid-in-`customData`) is
secondhand until a plugin round-trip fixture confirms it. Relying on one in a
write path is exactly how vaults get corrupted (R-001).

## Operation registry (spec §10)

**Available now** — read-only, structural validation suffices:
- `inspect_drawing` → `python3 scripts/inspect_drawing.py <file> [--json]`

**Candidate** — structurally validated, plugin fixtures outstanding. Usable,
but always tell the user the output is unverified against the live plugin
until they open it once in Obsidian:
- `create_empty_drawing` → `create_drawing.py <out> --empty`
- `create_drawing_from_scene` → `create_drawing.py <out> --scene scene.json`
- `export_standalone_drawing` → needs a render adapter (R-133); not bundled.

**Gated — MUST NOT present as available:**
- `update_existing_drawing` (C3) — data-loss-adjacent. Blocked on F-20…F-27.
  If the user asks to edit an existing drawing, follow the §8 protocol *and*
  say plainly that this operation is not yet fixture-verified, so it carries
  real corruption risk. Get explicit confirmation the file is closed in
  Obsidian (there is no way to detect this from the filesystem — R-090/R-091).
- `create_flowchart_from_mermaid` (C2) — blocked on F-30…F-35 and a complete
  wrapper (§10.1). The library supplies the hard part (relationship-safe ID
  remapping, steps 3–5); steps 1, 2, 6–10 are not implemented. Do not ship
  Mermaid output as "plugin-native".

**Runtime (C4)** — requires a running Obsidian desktop app:
- `install_automation_script` (headless filesystem write) and
  `execute_automation_script` (via the official CLI → REST → URI, §7).

## How to work

1. **Identify the class.** Reading? Generating? Editing? Runtime? This decides
   which tools are legitimate and whether the operation is gated.

2. **Run the self-test once** if you're about to generate or remap, to confirm
   the library behaves as the spec states in this environment:
   ```bash
   python3 scripts/test_lib.py     # expect: All structural assertions pass.
   ```

3. **Use the CLIs / library functions — don't reimplement.**
   - Inspect: `inspect_drawing.py`.
   - Generate: build elements with `IdGenerator` + `base_element` /
     `text_element`, assemble with `build_scene`, then `create_drawing.py
     --scene`, or call `wrap_layout_a` directly. Every text string must pass
     `validate_text` first (the builders do this for you).
   - Remap converter output: `remap_markdown_ids` then
     `validate_known_references`, after a fail-closed preflight (R-086).

4. **State evidence honestly.** For any generated file, say it is structurally
   valid but plugin-acceptance-unverified until opened in Obsidian (or until
   the §9 fixtures run). Do not claim "plugin-native" for anything whose text
   IDs don't satisfy R-030, or whose fixtures haven't passed (R-073).

5. **For anything the tools don't cover**, read `references/interop-spec.md`
   (find the relevant R-nnn) before touching a byte. Preserve unknown
   sections, `customData`, and `files` rather than regenerating them (R-094,
   R-161).

## Fast pointers

- Text won't parse / block refs broken → §1.7, §3, `validate_text`.
- File won't open in Obsidian → `inspect_drawing.py`, then §1.1 (R-010…R-014).
- Mermaid → Excalidraw → §6.2 + §10.1; remember it's gated.
- Editing an existing file → §8 protocol; gated, high risk.
- Compressed (`compressed-json`) file → §1.5; decompress with LZString first
  (the parser reports but does not decompress it).
- Running plugin commands → §7; official `obsidian` CLI is the preferred bridge.
