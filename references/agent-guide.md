# Driving the Obsidian Excalidraw Plugin from a Coding Agent

**A practical technical guide.** Companion to `interop-spec.md`. The spec is
normative (requirement IDs, conformance classes); this guide explains the
reasoning, the gotchas, and the runtime bridges.

> **Version scope.** Behavioral claims are pinned to Obsidian Excalidraw
> plugin **v2.23.7** and Obsidian **1.12.7+** unless noted.
>
> **Provenance of claims.**
> - **[Verified-docs, date]** — checked against primary documentation.
> - **[Reported-source, version]** — secondhand from plugin source; verify
>   with golden-file tests (§9 of the spec) before shipping.
> - **[Tested, environment]** — executed and confirmed.
> - **[Operational recommendation]** — a judgment call, not plugin behavior.
>
> Re-verify on every plugin bump; the plugin ships roughly monthly and the
> file format has had breaking changes before (v1.2.0, ~v2.2.0).

---

## TL;DR

- The most reliable way for a CLI/filesystem agent to create Excalidraw
  drawings is to **write `.excalidraw.md` files directly to the vault**:
  Markdown with `excalidraw-plugin: parsed` frontmatter, a `# Excalidraw Data`
  section, a `## Text Elements` block, and a `## Drawing` section with a fence
  labeled `json`. The plugin loads it when the drawing is next opened or
  reloaded — an already-displayed view will not pick it up on its own.
- **A running Obsidian 1.12.7+ has an official CLI** (`obsidian commands`,
  `obsidian command id=`, `obsidian eval`, `obsidian dev:errors`) that can
  discover and execute Excalidraw's registered commands. Preferred bridge when
  the app is running; *not* a headless runtime.
- **Bindings, containers, arrows, and standalone inline images are
  representable entirely in scene JSON** — producible headlessly. Plugin-native
  vault-file/URL/equation embeds may also depend on `## Embedded Files`, and
  Mermaid source lives in element `customData`. What requires a running
  Obsidian is the *ergonomics* of `ExcalidrawAutomate` and anything depending
  on runtime state (selection, active view, plugin-native export).
- For headless use: generate `.excalidraw` JSON directly, convert Mermaid
  **flowcharts** with pinned `@excalidraw/mermaid-to-excalidraw` +
  `@excalidraw/excalidraw`. Conversion to *synchronized plugin-native*
  `.excalidraw.md` stays **gated** on relationship-safe ID remapping plus a
  plugin round-trip test.
- `update_existing_drawing` is **data-loss-adjacent**. See §8.

---

## 1. The `.excalidraw.md` file format

### 1.1 Section order

1. YAML frontmatter — `excalidraw-plugin: parsed`, typically `tags: [excalidraw]`
2. Warning line + optional "back of note" Markdown (preserved). Conventional
   output, not a recognition requirement.
3. `# Excalidraw Data`
4. `## Text Elements`
5. Optionally `## Element Links`
6. Optionally `## Embedded Files`
7. `%%` — opens the Obsidian comment block
8. `## Drawing` + a fence labeled `json` or `compressed-json`
9. `%%` — closes the comment block

### 1.2 Two supported comment layouts

Where the `%%` opens is a real choice with an indexing tradeoff.
**[Reported-source, v2.23.7]** the plugin records it via `textElementCommentedOut`.

**Layout A — searchable (default recommendation).** Only the drawing payload
is commented out. Obsidian search, block references, tasks, and Markdown
indexing still see the text.

```markdown
# Excalidraw Data

## Text Elements
Hello World ^abc12345

%%
## Drawing
...
%%
```

**Layout B — fully commented.** The whole data section is hidden. Undermines
much of the reason `## Text Elements` exists. Use only when hiding the section
is deliberate.

### 1.3 `parsed` vs `raw` is NOT compression

Orthogonal axes:

| Axis | Values | Controls |
|---|---|---|
| `excalidraw-plugin` frontmatter | `parsed` / `raw` | How Markdown text is **interpreted on the canvas** |
| Fence language | `json` / `compressed-json` | Whether the scene JSON is **stored compressed** |

`parsed` is normal. Any combination is valid. `raw` does not decompress; `json`
does not change text interpretation.

### 1.4 Minimum viable files

See `scripts/create_drawing.py --empty` (Fixture 1 shape) and the text-sync
example produced by building a scene with one `text_element` (Fixture 2). The
text element's `^blockID` must be exactly 8 chars and equal its element `id`.
Both use Layout A and a versioned `source`.

### 1.5 The synchronized representations

Treat all as **synchronized**, with different precedence:

| Concern | Primary persisted representation (v2.23.7) |
|---|---|
| Geometry, styling, bindings, existence, z-order | **JSON scene** |
| Text of an element whose ID matches a `## Text Elements` entry | **`## Text Elements`** (during load) |
| Element links (Ctrl/Cmd+K) | **`## Element Links`** |
| Vault-file, URL, equation mappings | **`## Embedded Files`** |
| Mermaid source for image elements | **JSON element `customData`** |

> **[Reported-source, v2.23.7]** `ExcalidrawData.ts` states Markdown text
> elements take priority over JSON text on load.

Consequences: when **creating**, write both consistently. When **updating
text**, update both or the stale `## Text Elements` entry wins on load. When
**updating geometry/style**, JSON governs.

**Mirroring is a generation invariant, not a parser requirement.** The plugin
can regenerate missing entries, but generated files should mirror anyway to
avoid first-load ID normalization and text surprises.

### 1.6 `## Embedded Files`

Maps file IDs to vault files, external URLs, local file URLs, and equations.
**Mermaid is the exception** — [Reported-source, v2.23.7] Mermaid data is
deliberately *not* written here; `mermaidText` lives in the image element's
`customData` and is recovered via `getMermaidImageElements()`.

`## Embedded Files` is distinct from the top-level `files` map (data-URL
binaries). **For updaters this is critical:** rebuilding only JSON +
`## Text Elements` + `## Element Links` **silently drops** plugin-managed image
and equation references. Preserve `## Embedded Files` byte-for-byte, and
preserve unknown element `customData`, or you destroy Mermaid editability.

### 1.7 IDs: eight characters for anything keyed from Markdown

> **[Reported-source, v2.23.7]** `ExcalidrawData.ts` parses 8-char block IDs
> and normalizes longer text-element IDs. `findNewElementLinksInScene()`
> applies the same to non-text elements in `## Element Links`.

| Element | ID requirement |
|---|---|
| Text elements in `## Text Elements` | Exactly 8 block-reference-safe chars |
| Non-text elements in `## Element Links` | Exactly 8 block-reference-safe chars |
| Unlinked non-text elements | Ordinary Excalidraw nanoid-style IDs are fine |

Use `IdGenerator` in `scripts/excalidraw_lib.py` — it records issued IDs so
uniqueness (a hard scene invariant) is checked by default. Version-scoped, not
an eternal guarantee.

### 1.8 Compression

`compressed-json` blocks are `LZString.compressToBase64(JSON.stringify(scene))`
chunked into 256-char lines. Chunking does **not** make them diff-friendly —
output is opaque base64. Use uncompressed `json` for review/editing/generation
and version control; `compressed-json` only to reduce file size. A later plugin
save MAY convert to compressed if the **separate** drawing-compression setting
is on — the "Decompress in Markdown View" setting does not govern save-time
compression.

### 1.9 The `source` field

**Not** the recognition mechanism (frontmatter + `# Excalidraw Data` are). But
not inert: [Reported-source, v2.23.7] the plugin derives a saved version by
splitting `source` at the release-tag prefix, falling back to an older
compatibility version otherwise — which may influence migration. Emit a
versioned URL, and **preserve the original `source` when updating** unless
deliberately migrating.

---

## 2. Element schema

Common fields: `id`, `type`, `x`, `y`, `width`, `height`, `angle`,
`strokeColor`, `backgroundColor`, `fillStyle` (`hachure`/`cross-hatch`/
`solid`), `strokeWidth`, `strokeStyle` (`solid`/`dashed`/`dotted`), `roughness`
(0/1/2), `opacity` (0–100), `groupIds`, `frameId`, `roundness`
(`{type:number}` or `null`), `seed`, `version`, `versionNonce`, `isDeleted`,
`boundElements`, `updated`, `link`, `locked`, and a fractional `index` string
in recent versions.

Types: `rectangle`, `ellipse`, `diamond`, `arrow`, `line`, `freedraw`, `text`,
`image`, `frame`, `embeddable`.

### 2.1 Text elements

Extra fields: `text`, `rawText`, `fontSize`, `fontFamily`, `textAlign`,
`verticalAlign`, `containerId`, `originalText`, `autoResize`, `lineHeight`.
`fontFamily`: **1 = Virgil**, **2 = Helvetica**, **3 = Cascadia**, `5` =
local/custom. Newer excalidraw.com files may use Excalifont and differ.

### 2.2 Bindings and containers are headless-capable

Ordinary JSON fields; only the *ergonomics* (`ea.connectObjects`, automatic
focus/gap, live re-binding) need the runtime.

- **Arrow → shape:** arrow sets `startBinding`/`endBinding` as
  `{elementId, focus, gap}`; each bound shape lists `{id: <arrowId>,
  type: "arrow"}` in `boundElements`.
- **Container → text:** container lists `{id: <textId>, type: "text"}`; text
  sets `containerId`. Place bound text immediately after its container.

`convertToExcalidrawElements()` can construct/normalize binding fields from
skeleton data but does **not** infer relationships from geometry.

### 2.3 Fractional indices

The issue is *algorithmic generation*, not length. `"a10"` does not sort after
`"a9"`. Do one of: use `convertToExcalidrawElements()`; use Excalidraw's index
utilities; or **omit `index`** and let Excalidraw normalize on load (simplest;
z-order follows array order). Never hand-roll a counter — invalid/duplicate
indices have caused stacking glitches and app freezes.

### 2.4 Images and embedded resources

Three distinct mechanisms; distinguish them (§1.6): top-level `files` map
(inline data URLs via an image element's `fileId`); `## Embedded Files`
(plugin-native mappings); element `customData` (Mermaid source). An updater
must preserve `## Embedded Files` **and** unknown `customData`.

### 2.5 Minimum viable scene

`type:"excalidraw"`, `version:2`, `source`, `elements`, `appState:{gridSize,
viewBackgroundColor}`, `files:{}`. Elements need at least `id`, `type`, `x`,
`y`, `width`, `height`. When writing raw files, provide the full field set to
avoid regeneration surprises (see `base_element` in the library).

---

## 3. ExcalidrawAutomate and the Script Engine

Access: `const ea = ExcalidrawAutomate;`. Stage in `ea.elementsDict`, commit
via `await ea.addElementsToView()` or `await ea.create()`. To edit existing
scene elements, first `copyViewElementsToEAforEditing()`.

Key methods: `reset()`, `clear()`, `addRect`, `addDiamond`, `addEllipse`,
`addText`, `addLine`, `addArrow`, `connectObjects`, `addImage`, `addEmbeddable`,
`addToGroup`, `setView`, `getViewSelectedElement()`, `getViewElements()`,
`getExcalidrawAPI()`, `create()`, `createSVG()`, `createPNG()`, `measureText()`.

- **Await async calls** (`addElementsToView()`, `create()`).
- **Validate a selection exists** before dereferencing `getViewSelectedElement()`.
- **Pass `save=true`** to `addElementsToView` to minimize data-loss risk.
- **Prefer high-level deletion helpers** over setting `isDeleted = true`, which
  skips bookkeeping and can leave dangling bindings.

**Installing scripts.** Place a `.md`/`.txt`/`.js` file of valid JavaScript in
the Excalidraw scripts folder (not vault root). Library scripts land in
`.../Scripts/Downloaded/` and appear in the palette prefixed `Downloaded/`.

---

## 4. Automating Obsidian from outside — bridge order

### 4.1 Official Obsidian CLI (preferred local bridge)

**[Verified-docs, 2026-07-23]** Obsidian 1.12 introduced an official CLI:

```bash
obsidian commands filter=obsidian-excalidraw-plugin   # discover
obsidian command id="<command-id>"                    # execute
obsidian eval code="app.plugins.plugins['obsidian-excalidraw-plugin'].manifest.version"
obsidian plugin:reload id=obsidian-excalidraw-plugin
obsidian dev:errors      # captured JS errors
obsidian dev:console     # captured console messages
obsidian dev:screenshot path=out.png
```

Requirements: Obsidian **1.12.7+**; enable under Settings → General → Command
line interface; target a vault with `vault=<name>` first. Requires the desktop
runtime — **not headless**. macOS symlinks `/usr/local/bin/obsidian` (needs
admin); Linux copies to `~/.local/bin/obsidian`; Windows needs the 1.12.7+
installer's terminal redirector.

### 4.2 HTTP / MCP

**Obsidian Local REST API** (`coddingtonbear/obsidian-local-rest-api`) —
desktop-only, HTTPS `127.0.0.1:27124` (HTTP `27123`), bearer-token auth,
note CRUD + List/Execute commands. `dsebastien/obsidian-cli-rest` is an
alternative. Packages named "excalidraw-mcp" are usually standalone canvas
servers, **not** Obsidian drivers.

### 4.3 URI fallback

**Advanced URI** (`Vinzent03/obsidian-advanced-uri`) —
`obsidian://adv-uri?vault=<v>&commandid=<id>`; or `obsidian://command?id=<id>`.
Command IDs are version- and installation-dependent.

### 4.4 Fully headless

No running Obsidian: direct `.excalidraw.md` generation, standalone
`.excalidraw` generation, Mermaid flowchart conversion, browser-based SVG/PNG
export. There is **no** path to executing an ExcalidrawAutomate script or a
plugin-native render from a bare shell.

---

## 5. Standalone / non-Obsidian approaches

- **`@excalidraw/excalidraw`** — `convertToExcalidrawElements()` (skeleton →
  full elements, backfills fields + indices), `exportToSvg`, `exportToBlob`,
  `restore()`.
- **`@excalidraw/mermaid-to-excalidraw`** — `parseMermaidToExcalidraw(syntax,
  {fontSize})` → `{elements, files}`, then `convertToExcalidrawElements`.
- **Rendering CLIs** — `excalidraw-brute-export-cli` (Playwright headless
  Firefox), `@swiftlysingh/excalidraw-cli`, `Timmmm/excalidraw_export`,
  `JRJurman/excalidraw-to-svg`, `@excalidraw/utils`.

Assume **only flowcharts** produce native editable elements; other Mermaid
types fall back to embedded dataURL images. Pin package versions and test your
diagram types. Rendering CLIs are optional, version-pinned adapters with real
font-fidelity differences.

---

## 6. Workflows

### 6.1 Generate → wrap → save (recommended, headless)

Implemented in `scripts/excalidraw_lib.py` + `scripts/create_drawing.py`.
**[Tested, CPython; structural checks only]** — Layout A ordering, balanced
markers, 8-char mirrored text IDs, no explicit `index`, versioned `source`, ID
uniqueness. Plugin load/save behavior is the job of the golden-file fixtures.

**Configure Markdown linters carefully** — generic linters reflow section
spacing and can break parsing. Exclude `.excalidraw.md` by default.

### 6.2 Mermaid flowchart → Excalidraw (Node) — GATED

`convertToExcalidrawElements()` emits standard IDs, and flowcharts routinely
contain bound text inside containers. Naively rewriting text IDs to 8 chars
strands references (`boundElements`, `containerId`, `startBinding`/
`endBinding`, `frameId`, `appState.selectedElementIds`). Group IDs are a
separate namespace and must stay unchanged. Three paths:

- **Option A — relationship-safe remapper (headless).** `remap_markdown_ids` +
  `validate_known_references` in the library. **[Tested, structural only]**;
  round-trip through the plugin is a golden fixture, not established here.
- **Option B — ship generated IDs, let the plugin normalize.** Write long IDs
  with an empty `## Text Elements`; first plugin save is *expected* to
  normalize. Tradeoff: first-write IDs are unstable. Do **not** write long IDs
  into `## Text Elements` yourself.
- **Option C — finalize through the plugin runtime.** Most reliable; requires
  running Obsidian.

**Fail-closed preflight (R-086)** before remapping: reject when an element whose
ID changes carries non-allowlisted `customData`; converter emitted unexpected
types; `appState` has ID-bearing fields beyond `selectedElementIds`; schema
mismatch; or pinned package versions differ. Preserving `customData` is not
sufficient if it internally references a changed ID.

Full `create_flowchart_from_mermaid` sequence: see spec §10.1. §5 supplies
steps 3–5 only. **Gated** on the Mermaid golden fixture (F-35). Do not leave
normalization as a comment and call the result plugin-native.

### 6.3 Trigger a script (Obsidian must be running)

Two distinct tests. **Discovery**:

```bash
obsidian vault=MyVault commands filter=obsidian-excalidraw-plugin
```

**Execution** (clear buffers first — `dev:errors` reports stale errors):

```bash
obsidian vault=MyVault dev:errors clear
obsidian vault=MyVault dev:console clear
obsidian vault=MyVault command id="obsidian-excalidraw-plugin:scriptengine-<ScriptName>"
obsidian vault=MyVault dev:errors
obsidian vault=MyVault dev:console level=error
```

Discovery passing does **not** mean a script will run.

### 6.4 Headless render

```bash
npx @swiftlysingh/excalidraw-cli convert diagram.excalidraw --format svg
excalidraw-brute-export-cli --input diagram.excalidraw --output diagram.svg
```

---

## 7. Gotchas

- **Save races.** The plugin uses a `lastSaveTimestamp`; external writes while
  a view is open can be silently overwritten. Write only when closed (§8). An
  external write is not visible until the drawing is reopened/reloaded.
- **Markdown linters can corrupt these files.** Exclude by default.
- **Text containing section delimiters.** Text shaped like `## Drawing`,
  `## Embedded Files`, `%%`, or a trailing `^abc12345` can collide with the
  parser. Validate before serializing (`validate_text`).
- **Text desync.** `^blockID` must equal the 8-char element `id`, and Markdown
  text must match `rawText`. Markdown wins on load — a mismatch can resurrect
  stale text over your JSON edit.
- **Compressed files.** Decompress with LZ-String before editing, or write
  `json`.
- **Fractional indices.** Generate algorithmically or omit; never hand-roll.
- **Version compatibility.** Elements from excalidraw.com using newer fields
  than the installed plugin may be dropped on save.
- **excalidraw.com incompatibility.** `.excalidraw.md` files are not importable
  at excalidraw.com; extract the JSON first.
- **No headless plugin execution.** For CI, use the standalone npm/CLI path.

---

## 8. `update_existing_drawing` — high-risk protocol

Materially riskier than creating. Treat as data-loss-adjacent. **An agent
cannot prove from the filesystem that a drawing is not open.** Require explicit
user confirmation that it is closed, or refuse. Never imply detection.

Protocol (spec R-092): confirm closed → read bytes + hash into memory → backup
**from the in-memory bytes** → parse scene and *all* recognized sections →
construct modified file in memory (text changes applied to **both** JSON and
`## Text Elements`) → re-read source and compare hash, abort on drift → write
temp file, validate → atomic replace → read back and validate → retain backup
until a plugin load/save cycle confirms integrity.

**Never rebuild from a template or a reduced schema.** Preserve byte-for-byte
where practical — Markdown: unknown frontmatter keys, back-of-note content,
`## Embedded Files`, any unrecognized `##` section, comment layout, whitespace.
JSON: original `source`, unknown scene/`appState`/element fields, element
`customData`, top-level `files`. Reconstructing only recognized sections
silently drops images, equations, and Mermaid sources.

---

## 9. Verification: source inspection *and* golden-file tests

Both are required. Source inspection establishes *intent* for a pinned version;
golden-file load/save tests establish *actual behavior* in the assembled
environment, catching normalization/migration/runtime interactions. For each
`[Reported-source]` claim, run a round-trip: write a known file, open in
Obsidian, save, re-read, diff against expected golden output. Required fixtures
are enumerated in spec §9. `scripts/test_lib.py` covers the **structural**
subset; it does not establish plugin acceptance.

---

## 10. Suggested skill structure

See spec §10 (operation registry) — this skill implements it. Read-only work
(`inspect_drawing`) is safe today. Write operations are Candidates until the
baseline plugin fixtures pass. `update_existing_drawing` and
`create_flowchart_from_mermaid` are Gated: documented, not exposed. Runtime
integrations require a running Obsidian.

---

## 11. Caveats

- The plugin evolves quickly; folder defaults, setting names, and command IDs
  shift. Verify with `obsidian commands filter=obsidian-excalidraw-plugin`.
- Basic serialization forms for `## Element Links` / `## Embedded Files` are
  known, but complete authoring support (optional metadata, legacy forms, color
  maps, migration) is not claimed. Preserve unless using a source-verified
  serializer.
- All `[Reported-source, v2.23.7]` behaviors are secondhand — confirm with
  golden-file tests before shipping write operations.
- "No such tool exists" claims about fast-moving software decay quickly (an
  earlier draft wrongly denied the official CLI). Re-check §4 each release.

**Primary sources:** `obsidian.md/help/cli`;
`github.com/zsviczian/obsidian-excalidraw-plugin` (README, `AutomateHowTo.md`,
`docs/ExcalidrawScriptsEngine.md`, `docs/API/utility.md`,
`docs/Release-notes.md`, `src/shared/ExcalidrawData.ts`); `docs.excalidraw.com`;
`coddingtonbear/obsidian-local-rest-api`; `Vinzent03/obsidian-advanced-uri`.
