# Obsidian Excalidraw Agent Interoperability Specification

**Version:** 1.0
**Status:** Draft — normative for implementers; production conformance gated (§9)
**Target:** Obsidian Excalidraw plugin **v2.23.7**; Obsidian **1.12.7+**
**Date:** 2026-07-23

---

## §0 Scope, conformance, and evidence

### §0.1 Scope

This specification defines how a non-interactive agent (CLI, CI job, or coding agent) MUST read, generate, and modify Obsidian Excalidraw drawings on disk, and how it MAY invoke the plugin at runtime.

It covers the `.excalidraw.md` container format, the synchronized Markdown representations, element-ID constraints, relationship integrity, and the operational protocols required for safe writes.

It does NOT specify plugin internals, rendering behavior, or the upstream Excalidraw editor.

### §0.2 Requirement keywords

MUST / MUST NOT / SHOULD / SHOULD NOT / MAY are to be interpreted as in RFC 2119. Every normative statement carries a stable identifier of the form **R-nnn**. Implementations claim conformance by requirement ID.

### §0.3 Conformance classes

| Class | Definition | Requirements |
|---|---|---|
| **C1 — Reader** | Parses drawings; makes no writes | §1–§3 (R-010…R-065) |
| **C2 — Generator** | Creates new drawings | C1 + §4–§5 (R-070…R-089) |
| **C3 — Mutator** | Modifies existing drawings | C2 + §6 (R-090…R-095) |
| **C4 — Runtime** | Invokes plugin commands | C1 + §7 (R-120…R-127) |

A C3 implementation is NOT conformant until the §9.2 fixtures pass. A C2 implementation is not conformant until §9.1 fixtures pass.

### §0.4 Evidence tiers

Every factual claim in this specification carries a tier. Implementers MUST NOT treat a lower tier as settled.

| Tier | Meaning |
|---|---|
| **[V]** Verified-docs | Checked against primary documentation; date given |
| **[S]** Reported-source | From secondhand inspection of plugin source at the pinned version; **not** independently confirmed by this document |
| **[T]** Tested | Executed in a stated environment; assertions listed |
| **[O]** Operational | A judgment call by this specification, not a claim about plugin behavior |

**R-001** An implementation MUST NOT rely on a **[S]** claim in a write path until the corresponding §9 fixture passes.

**R-002** An implementation MUST record the plugin and Obsidian versions it was validated against, and MUST re-run §9 on any version change.

---

## §1 Container format

### §1.1 Structure

**R-010** A drawing file MUST be valid Markdown with the extension `.excalidraw.md`.

**R-011** Frontmatter MUST contain `excalidraw-plugin` with value `parsed` or `raw`.

**R-012** The file MUST contain a `# Excalidraw Data` heading.

**R-013** The file MUST contain a `## Drawing` section whose fenced block is labeled `json` or `compressed-json`.

**R-014** Sections, when present, MUST appear in this order:

```
frontmatter
[warning line, back-of-note Markdown]
# Excalidraw Data
## Text Elements
[## Element Links]
[## Embedded Files]
%%
## Drawing
<fence>
%%
```

**R-015** `excalidraw-plugin: parsed|raw` controls Markdown text interpretation on canvas. It MUST NOT be treated as a compression setting. Compression is determined solely by the fence label (R-013).

**R-016** The warning line is conventional output, not a recognition mechanism. An implementation MUST NOT require it when parsing.

### §1.2 Comment layouts

Two layouts are supported. The position of the opening `%%` determines whether Markdown consumers can index the text.

**Layout A — searchable** (`%%` opens immediately before `## Drawing`): Obsidian search, block references, and tasks see `## Text Elements`.

**Layout B — fully commented** (`%%` opens before `# Excalidraw Data`): the entire data section is hidden.

**R-017** A generator SHOULD emit Layout A. Layout B SHOULD be used only when hiding generated metadata is a deliberate goal, since it forfeits indexing of text, tasks, and block references.

**R-018** A mutator MUST preserve the layout of the file it modifies. **[S]** The plugin records the layout via `textElementCommentedOut` and is expected to preserve it on save; confirm with the §9.1 Layout A/B fixtures.

### §1.3 Synchronized representations

A drawing has up to four representations. They are synchronized, not redundant.

| Concern | Primary persisted representation (v2.23.7) |
|---|---|
| Geometry, styling, bindings, element existence, z-order | JSON scene |
| Text of a text element whose ID matches a `## Text Elements` entry | `## Text Elements` **[S]** |
| Element links attached via Create Link | `## Element Links` |
| Vault-file, external-URL, local-file-URL, equation mappings | `## Embedded Files` |
| Mermaid source for generated image elements | element `customData` **[S]** |

**R-020** **[S]** During load, text from `## Text Elements` takes priority over the corresponding JSON text when IDs match. An implementation changing text MUST update both representations.

**R-021** A generator MUST mirror every text element into `## Text Elements` as `<rawText> ^<id>`.

**R-022** The plugin can regenerate missing `## Text Elements` entries, so R-021 is a generation invariant rather than a parser requirement. An implementation MUST NOT rely on regeneration to produce stable first-write IDs.

**R-023** Mermaid source MUST NOT be written to `## Embedded Files`. **[S]** The plugin deliberately omits it there and recovers it from image-element `customData`.

**R-024** Known serialization forms **[S]**:

```
## Element Links
<element-id>: <link>

## Embedded Files
<file-id>: [[<vault path>]]
<file-id>: <URL>
<file-id>: $$<LaTeX>$$
```

These forms are sufficient to READ these sections. This specification does NOT define complete authoring support for optional metadata, legacy forms, color maps, or migration behavior. An implementation SHOULD preserve rather than regenerate them.

### §1.4 Identifiers

**R-030** **[S]** A text element represented in `## Text Elements` MUST have an ID of exactly eight block-reference-safe characters (`[A-Za-z0-9]{8}`), identical to its `^blockID`.

**R-031** **[S]** A non-text element represented in `## Element Links` MUST satisfy R-030.

**R-032** An unlinked non-text element MAY use ordinary Excalidraw IDs.

**R-033** A generated ID MUST be checked against all existing scene IDs before acceptance. Collision probability is low ($62^8$), but uniqueness is a hard scene invariant.

**R-034** An ID generator MUST record issued IDs. A stateless generator that relies on the caller to track results does not satisfy R-033.

Reference implementation **[T, CPython 3.12.3]**:

```python
import secrets, string
BLOCKREF_SAFE = string.ascii_letters + string.digits

def markdown_element_id(existing_ids):
    """8 safe chars for any element keyed from a Markdown sync section.
    [Reported-source, v2.23.7]

    Takes a MUTABLE set and records the result, so correct usage is the
    default rather than relying on the caller to remember to store it.
    """
    while True:
        candidate = ''.join(secrets.choice(BLOCKREF_SAFE) for _ in range(8))
        if candidate not in existing_ids:
            existing_ids.add(candidate)
            return candidate
```

### §1.5 Compression

**R-035** `compressed-json` content is `LZString.compressToBase64(JSON.stringify(scene))`, chunked into 256-character lines.

**R-036** A generator SHOULD emit `json`. Compressed output is opaque base64; a small scene edit rewrites most lines, so it is unsuitable for review and version control.

**R-037** An implementation MUST NOT assume the "Decompress Excalidraw JSON in Markdown View" setting governs save-time compression. These are separate settings; a later plugin save MAY convert to `compressed-json` if the drawing-compression setting is enabled.

### §1.6 The `source` field

**R-040** `source` MUST NOT be used as the drawing-recognition mechanism. Recognition derives from frontmatter and structure (R-011, R-012).

**R-041** **[S]** The plugin derives a saved plugin version by splitting `source` at the release-tag prefix, falling back to an older compatibility version when none is extractable. A generator SHOULD therefore emit a versioned URL:

```
https://github.com/zsviczian/obsidian-excalidraw-plugin/releases/tag/2.23.7
```

**R-042** A mutator MUST preserve the original `source` unless deliberately migrating.

---

## §2 Scene and element requirements

**R-050** A scene MUST contain `type: "excalidraw"`, `version`, `elements`, `appState`, and `files`.

**R-051** Every element MUST carry at minimum `id`, `type`, `x`, `y`, `width`, `height`.

**R-052** Fractional `index` values are algorithmically generated ordering keys. An implementation MUST NOT synthesize them with a decimal counter — `"a10"` does not sort after `"a9"`. It MUST use `convertToExcalidrawElements()`, the official index utilities, or omit `index` and permit normalization.

**R-053** Bindings and containers are ordinary JSON fields and MUST be producible headlessly. Only high-level ergonomics require a runtime.

**R-054** An arrow binds via `startBinding` / `endBinding` (`{elementId, focus, gap}`); each bound shape MUST list the arrow in `boundElements`.

**R-055** A container MUST list bound text as `{id, type: "text"}` in `boundElements`; the text MUST set `containerId` to the container. The bound text SHOULD immediately follow its container in the array.

**R-056** `groupIds` occupy a **separate namespace** from element IDs. An implementation MUST NOT rewrite `groupIds` when remapping element IDs.

**R-057** Container-capable types for the pinned converter are `rectangle`, `ellipse`, `diamond`, and **`arrow`**. Arrow labels are valid — Mermaid edge labels (`-->|Yes|`) produce text bound to an arrow. An implementation MUST NOT reject them.

**R-058** Embedded resources use three distinct mechanisms: top-level `files` (inline data URLs), `## Embedded Files` (plugin-native mappings), and element `customData` (Mermaid source). An implementation MUST distinguish them.

---

## §3 Text serialization

**R-060** Before serializing text into `## Text Elements`, an implementation MUST reject content that can collide with the section or block-reference parser.

**R-061** **[S]** The block-reference parser is `/\s\^(.{8})[\n]+/`. In JavaScript without the `/u` flag, `.` counts **UTF-16 code units**. An implementation in a code-point-counting language MUST convert before measuring; a naive regex port fails open on astral characters (four emoji are 8 UTF-16 units but 4 code points).

**R-062** Validation MUST examine **every** eligible caret position on a line, not only the first. A consuming regex takes the first caret and swallows the remainder, so `prefix ^long-content then ^abc12345` is judged on a 27-character capture and passes while the plugin still sees a valid trailing `^abc12345`.

**R-063** Validation MUST reject lines matching the reserved section headings and the `%%` delimiter.

**R-064** Validation MAY reject more than the source parser (e.g. trailing horizontal whitespace). Conservative rejection is the correct bias for a serializer.

**R-065** An implementation MUST NOT run generic Markdown linters over `.excalidraw.md` unless the exact configuration has been round-trip tested; linters reflow section spacing and can corrupt text parsing.

Reference implementation **[T, CPython 3.12.3]** — rejects 7 delimiter/block-ref forms including multi-caret and astral cases; accepts 6 benign forms. See `scripts/excalidraw_lib.py` (`validate_text`, `utf16_code_units`, `BLOCK_REF_CANDIDATE`).

---

## §4 Generation (C2)

**R-070** A generator MUST produce a file satisfying §1 and a scene satisfying §2.

**R-071** A generator MUST validate every text string against §3 before serialization.

**R-072** A generator SHOULD omit `index` (R-052) unless it uses official index utilities.

**R-073** A generator MUST NOT claim plugin-native output for a scene whose text IDs do not satisfy R-030.

Reference implementation **[T, CPython 3.12.3; structural checks only]** — produces Layout A, balanced markers, mirrored 8-character text IDs, no `index`, versioned `source`, unique IDs, no surplus ID consumption. Plugin acceptance is NOT established by this test. See `scripts/excalidraw_lib.py` (`build_scene`, `text_element`, `wrap_layout_a`) and `scripts/create_drawing.py`.

---

## §5 Identifier remapping (C2/C3)

Required when converting generator output (e.g. `@excalidraw/mermaid-to-excalidraw`) whose IDs do not satisfy R-030.

**R-080** Remapping MUST rewrite element IDs and all known persisted element-ID references atomically: `id`, `containerId`, `frameId`, `boundElements[].id`, `startBinding.elementId`, `endBinding.elementId`, and `appState.selectedElementIds` keys.

**R-081** Remapping MUST NOT rewrite `groupIds` (R-056).

**R-082** The remap criterion MUST be the safe-ID pattern, not string length. An existing ID such as `ab-c_123` is eight characters but outside the safe alphabet.

**R-083** Remapping MUST reject duplicate element IDs in its input and MUST verify uniqueness of its output.

**R-084** Remapping MUST NOT mutate its input scene.

**R-085** Remapping MUST return the old→new mapping.

**R-086** An implementation MUST fail closed when the scene carries ID-bearing metadata outside the handled set. At minimum it MUST reject when:

- an element whose ID will change carries non-allowlisted non-empty `customData`
- the converter emitted element types outside the accepted set
- `appState` contains ID-bearing fields beyond `selectedElementIds`
- converter output fails schema comparison
- pinned package versions differ from those recorded

**R-087** Preserving `customData` byte-for-byte is NOT sufficient. If it internally references an ID that changed, faithful preservation preserves a dangling reference.

**R-088** After remapping, an implementation MUST validate that every known reference resolves and that relationships are mutual.

**R-089** Reciprocity checks that depend on converter guarantees MUST be scoped and disableable.

Reference implementation **[T, CPython 3.12.3; structural assertions only]** — see `scripts/excalidraw_lib.py` (`remap_markdown_ids`, `validate_known_references`) and the fixtures in `scripts/test_lib.py`.

Verified positive cases: two containers with bound text, arrow bound to both, frame, group membership, `customData`, `appState` selection, one over-length text ID, one 8-character-but-unsafe ID, and a group ID deliberately colliding with an old element ID — all IDs normalized, all references resolved, group membership unchanged, input unmutated. A separate arrow-label fixture (Mermaid `A -->|Yes| B`) passes with the edge label bound to an arrow.

Verified negative cases (all rejected): duplicate input IDs; missing arrow reciprocity; `frameId` targeting a non-frame; stale `selectedElementIds` key; non-text element carrying `containerId`. The `check_arrow_reciprocity=False` opt-out was exercised separately.

---

## §6 Mutation (C3)

Mutation is data-loss-adjacent and carries the strictest requirements in this specification.

**R-090** An implementation MUST NOT assume it can detect whether a drawing is open in Obsidian. No reliable filesystem signal exists.

**R-091** An implementation MUST obtain explicit user confirmation that the drawing is closed, or MUST refuse the operation. It MUST NOT imply detection capability.

**R-092** The mutation sequence MUST be:

1. Read original bytes and metadata into memory; compute and retain a hash
2. Write the backup **from the retained bytes**, never by re-reading
3. Parse the scene and all recognized Markdown sections
4. Construct the modified file in memory
5. Re-read the source and compare against the retained hash; abort on drift
6. Write a temporary file and validate it
7. Replace atomically where the platform supports it
8. Read back and validate
9. Retain the backup until a plugin load/save cycle confirms integrity

**R-093** An implementation MUST NOT rebuild the document from a template, nor rebuild elements from a reduced schema, unless normalization is the explicit purpose.

**R-094** The following MUST be preserved byte-for-byte where practical:

*Markdown:* unknown frontmatter keys; back-of-note content; `## Embedded Files`; any unrecognized `##` section; comment layout; whitespace and section spacing.

*JSON:* original `source`; unknown scene fields and `appState` properties; unknown element fields; element `customData`; top-level `files`.

**R-095** An implementation that reconstructs only recognized sections will silently drop plugin-managed image references, equations, and Mermaid sources. Dropping `customData` destroys Mermaid editability even when `## Embedded Files` survives intact.

---

## §7 Runtime invocation (C4)

**R-120** **[V, 2026-07-23]** Where Obsidian 1.12.7+ is available, an implementation SHOULD prefer the official CLI over URI or third-party bridges:

```bash
obsidian vault=<name> commands filter=obsidian-excalidraw-plugin
obsidian vault=<name> command id="<command-id>"
```

**R-121** The CLI requires the desktop application runtime. If Obsidian is not running, the first command MAY launch it; plugin commands execute only once the vault and plugins are loaded. This is NOT a headless runtime.

**R-122** An implementation MUST distinguish two tests:

- **Discovery** — `commands filter=` proves the plugin loaded and registered commands
- **Execution** — requires correct active view, selection, and script registration

Discovery passing does NOT establish that a script will run.

**R-123** Before an execution test, an implementation MUST clear diagnostic buffers and target the vault explicitly:

```bash
obsidian vault=<name> dev:errors clear
obsidian vault=<name> dev:console clear
obsidian vault=<name> command id="<command-id>"
obsidian vault=<name> dev:errors
obsidian vault=<name> dev:console level=error
```

**R-124** Fallback order is: official CLI → Local REST API (authenticated HTTP/MCP) → Advanced URI. Command IDs are version- and installation-dependent.

**R-125** Runtime scripts MUST `await` asynchronous ExcalidrawAutomate calls and SHOULD pass `save=true` to `addElementsToView` to minimize data-loss risk.

**R-126** Runtime scripts MUST validate that a selection exists before dereferencing it.

**R-127** Runtime scripts SHOULD use high-level deletion helpers rather than setting `isDeleted` directly, which skips bookkeeping and can leave dangling bindings.

---

## §8 Interface boundaries

**R-130** These operations are fully headless and require no running Obsidian: file generation, standalone `.excalidraw` generation, Mermaid conversion, browser-based SVG/PNG export.

**R-131** These require a running Obsidian: ExcalidrawAutomate execution, plugin-native rendering and export, and anything depending on runtime state.

**R-132** Mermaid conversion MUST assume **flowcharts only** for native editable elements. Other diagram types may fall back to embedded images. Package versions MUST be pinned and diagram types tested.

**R-133** Community rendering CLIs MUST be treated as optional, version-pinned adapters. Font fidelity varies.

---

## §9 Conformance fixtures

An implementation claims conformance only after the fixtures for its class pass against the pinned versions.

### §9.1 C2 — Generator fixtures

| ID | Fixture | Verifies |
|---|---|---|
| F-01 | Minimal empty drawing | R-010…R-014 parse; opens in plugin |
| F-02 | Text synchronization | R-021 mirroring; block references resolve |
| F-03 | Layout A | R-017; text indexed by Obsidian search |
| F-04 | Layout B | R-018; `textElementCommentedOut` round-trips |
| F-05 | Long text ID (>8) | R-030 normalization on load |
| F-06 | Short text ID (<8) | R-030 parser rejection |
| F-07 | Punctuation block ref (`^ab-c_123`) | R-061 alphabet independence |
| F-08 | Astral block ref (`^😀😀😀😀`) | R-061 UTF-16 counting |
| F-09 | Multiple carets | R-062 full candidate enumeration |
| F-10 | >10 elements | R-052 index normalization past `"a9"` |
| F-11 | Linked non-text element | R-031 normalization |

### §9.2 C3 — Mutator fixtures

| ID | Fixture | Verifies |
|---|---|---|
| F-20 | Text precedence conflict | R-020 Markdown wins over divergent JSON |
| F-21 | `## Embedded Files` — vault file | R-094 `[[path]]` survives |
| F-22 | `## Embedded Files` — URL | R-094 URL form survives |
| F-23 | `## Embedded Files` — equation | R-094 `$$LaTeX$$` survives |
| F-24 | Mermaid image `customData` | R-023, R-095 survives; absent from Embedded Files |
| F-25 | Unknown `customData` on update | R-094 not stripped |
| F-26 | Induced drift | R-092 step 5 aborts |
| F-27 | Comment-layout preservation | R-018 |

### §9.3 C2/C3 — Remapping fixtures

| ID | Fixture | Verifies |
|---|---|---|
| F-30 | Bound text, 2 containers, arrows, frame, groups | R-080, R-088 |
| F-31 | Group ID colliding with element ID | R-056, R-081 membership unchanged |
| F-32 | Arrow-label edge (Mermaid `A -->\|Yes\| B`) | R-057 arrow accepted as container |
| F-33 | Duplicate input IDs | R-083 rejection |
| F-34 | Unsafe 8-char ID (`ab-c_123`) | R-082 pattern criterion |
| F-35 | Full Mermaid round-trip | Unique IDs; safe text IDs; `## Text Elements` uses **remapped** IDs; container/text and arrow reciprocity; frames; unchanged groups; preserved `customData` and `files`; edge labels attached; no unexpected normalization |

### §9.4 C4 — Runtime fixtures

| ID | Fixture | Verifies |
|---|---|---|
| F-40 | Command discovery | R-122 registration under pinned version |
| F-41 | Command execution | R-122, R-123 with cleared buffers |

### §9.5 Evidence requirement

**R-140** Source inspection and fixture execution answer different questions and are BOTH required. Source inspection establishes implementation intent for a pinned version; fixtures establish actual behavior in the assembled environment, catching normalization and runtime interactions that reading source does not reveal.

---

## §10 Operation registry

**R-150** An implementation MUST NOT expose an operation as available until the fixtures for its class pass.

### Available

| Operation | Class | Prereqs | Validation |
|---|---|---|---|
| `inspect_drawing` | C1 | File exists | Structural validation is sufficient for read-only work |

### Candidate — structurally validated, plugin fixtures outstanding

| Operation | Class | Blocked on |
|---|---|---|
| `create_empty_drawing` | C2 | F-01 |
| `create_drawing_from_scene` | C2 | F-01…F-03 |
| `export_standalone_drawing` | C2 | Render-adapter validation (R-133) |

### Gated — documented, MUST NOT be exposed

| Operation | Class | Blocked on |
|---|---|---|
| `update_existing_drawing` | C3 | F-20…F-27 |
| `create_flowchart_from_mermaid` | C2 | F-30…F-35, plus a complete synchronized wrapper (§10.1) |

### Optional runtime integrations

| Operation | Class | Justified when |
|---|---|---|
| `install_automation_script` | C2 | Preparing runtime workflows (filesystem write, headless) |
| `execute_automation_script` | C4 | Behavior depends on runtime state: selection, active view, plugin-native export, scene mutation, UI-dependent flows |

### §10.1 Mermaid wrapper — required sequence

**R-151** A conformant `create_flowchart_from_mermaid` MUST perform, in order:

1. Convert Mermaid to a scene (flowchart syntax only, R-132)
2. Select elements requiring Markdown-safe IDs
3. Run the fail-closed preflight (R-086)
4. Remap (R-080…R-085)
5. Validate references (R-088)
6. Generate `## Text Elements` **from the remapped scene**, never pre-remap elements
7. Validate every text string (§3)
8. Wrap using Layout A (R-017)
9. Preserve `files` and `customData` (R-094)
10. Write the `.excalidraw.md`

§5 supplies steps 3–5 only. Steps 1, 2, and 6–10 are unimplemented in this specification.

---

## §11 Known limitations

**R-160** The following claims are **[S]** — secondhand relative to this specification and unconfirmed by its authors. Implementations MUST verify them via §9 before shipping write operations:

- Text precedence during load (R-020)
- The eight-character ID rule and its extension to linked non-text elements (R-030, R-031)
- `source`-based version inference (R-041)
- The `.{8}` block-reference parser (R-061)
- Mermaid storage in element `customData` (R-023)
- Comment-layout preservation (R-018)

**R-161** The complete serialization of `## Element Links` and `## Embedded Files`, including optional metadata, legacy forms, and color maps, is NOT specified here. Implementations MUST preserve rather than regenerate.

**R-162** All **[T]** evidence in this specification is structural, executed under CPython 3.12.3. No claim in this document establishes plugin acceptance of generated output.

**R-163** Claims about the absence of tooling decay quickly. An earlier revision of the source document asserted no official Obsidian CLI existed; that was false as of Obsidian 1.12. Re-verify §7 on each Obsidian release.

---

## Appendix A — Primary sources

| Source | Used for |
|---|---|
| `obsidian.md/help/cli` | §7 official CLI **[V, 2026-07-23]** |
| `zsviczian/obsidian-excalidraw-plugin` — `src/shared/ExcalidrawData.ts` | §1 format, ID rules, text precedence **[S]** |
| — `docs/API/utility.md`, `docs/ExcalidrawScriptsEngine.md`, `AutomateHowTo.md` | §7 runtime semantics |
| — `docs/Release-notes.md` | Format-change history |
| `docs.excalidraw.com` | §2 element schema; mermaid-to-excalidraw |
| `coddingtonbear/obsidian-local-rest-api` | §7 HTTP/MCP bridge |
| `Vinzent03/obsidian-advanced-uri` | §7 URI fallback |

## Appendix B — Requirement index

| Range | Section | Class |
|---|---|---|
| R-001…R-002 | Evidence handling | All |
| R-010…R-042 | Container format | C1 |
| R-050…R-058 | Scene and elements | C1 |
| R-060…R-065 | Text serialization | C1/C2 |
| R-070…R-073 | Generation | C2 |
| R-080…R-089 | Identifier remapping | C2/C3 |
| R-090…R-095 | Mutation | C3 |
| R-120…R-127 | Runtime invocation | C4 |
| R-130…R-133 | Interface boundaries | All |
| R-140 | Evidence requirement | All |
| R-150…R-151 | Operation registry | All |
| R-160…R-163 | Known limitations | All |
