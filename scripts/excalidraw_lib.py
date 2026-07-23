"""Core library for reading, generating, and remapping Obsidian Excalidraw
drawings on disk.

Pinned to Obsidian Excalidraw plugin v2.23.7 / Obsidian 1.12.7+.

This module bundles the reference implementations from the interoperability
spec (see references/interop-spec.md). Every write-path function models the
PLUGIN PARSER, not a convenient approximation of it, because the failure mode
of getting these wrong is silent data corruption in the user's vault.

Evidence tiers, verbatim from the spec:
  [V] Verified-docs   [S] Reported-source   [T] Tested   [O] Operational

Claims tagged [S] (text precedence, the 8-char ID rule, the .{8} block-ref
parser, source-based version inference, Mermaid in customData, comment-layout
preservation) are secondhand relative to the spec and MUST be confirmed with
the plugin round-trip fixtures (§9) before any write operation ships. The [T]
evidence here is STRUCTURAL only — it does not establish plugin acceptance.
"""

import copy
import json
import re
import secrets
import string

PLUGIN_VERSION = "2.23.7"
SOURCE = (
    "https://github.com/zsviczian/obsidian-excalidraw-plugin/releases/tag/"
    f"{PLUGIN_VERSION}"
)

# Block-reference-safe alphabet. Deliberately narrower than what the plugin's
# .{8} parser would tolerate: a conservative serializer should reject more than
# the source parser, never less (R-064).
BLOCKREF_SAFE = string.ascii_letters + string.digits
SAFE_MARKDOWN_ID = re.compile(r"^[A-Za-z0-9]{8}$")

# Container-capable types for the pinned converter (R-057). "arrow" belongs
# here: Mermaid edge labels (-->|Yes|) become text bound to an arrow, and
# omitting it would reject valid converter output.
CONTAINER_TYPES = {"rectangle", "ellipse", "diamond", "arrow"}


# --------------------------------------------------------------------------
# Identifiers (§1.4)
# --------------------------------------------------------------------------

class IdGenerator:
    """Stateful ID generator that records every ID it issues.

    R-033/R-034: uniqueness is a hard scene invariant and a stateless
    generator that trusts the caller to remember results does not satisfy it.
    Seed with the existing scene IDs, then let this own the bookkeeping.
    """

    def __init__(self, existing_ids=None):
        self.used = set(existing_ids or ())

    def markdown_id(self):
        """8 safe chars for anything keyed from a Markdown sync section
        (text elements in ## Text Elements, non-text in ## Element Links).
        Matches the element's ^blockID. [S, v2.23.7]"""
        return self._issue(8)

    def element_id(self, n=16):
        """Ordinary Excalidraw-style ID for an unlinked non-text element."""
        return self._issue(n)

    def _issue(self, n):
        while True:
            candidate = "".join(secrets.choice(BLOCKREF_SAFE) for _ in range(n))
            if candidate not in self.used:
                self.used.add(candidate)
                return candidate


# --------------------------------------------------------------------------
# Text serialization guard (§3)
# --------------------------------------------------------------------------

SECTION_DELIMITER = re.compile(
    r"^\s*#{1,2}\s*"
    r"(Excalidraw Data|Text Elements|Element Links|Embedded Files|Drawing)"
    r"\s*$"
)
COMMENT_DELIMITER = re.compile(r"^\s*%%\s*$")
# Lookahead so overlapping matches are all found (R-062): a consuming regex
# would grab the first caret and swallow the rest of the line.
BLOCK_REF_CANDIDATE = re.compile(r"(?=(?:^|\s)\^([^\r\n]*$))")


def utf16_code_units(value):
    """Count UTF-16 code units, matching the JavaScript parser's `.` semantics
    without the /u flag (R-061). surrogatepass keeps the counter robust
    against isolated surrogates."""
    return len(value.encode("utf-16-le", errors="surrogatepass")) // 2


def validate_text(value):
    """Conservatively reject text that can collide with plugin delimiters or
    the block-reference parser. Returns the value unchanged if it is safe;
    raises ValueError otherwise. Must run on EVERY text string before it is
    mirrored into ## Text Elements (R-060, R-071)."""
    for line in value.splitlines():
        if SECTION_DELIMITER.match(line):
            raise ValueError(f"Reserved Excalidraw heading in text: {line!r}")
        if COMMENT_DELIMITER.match(line):
            raise ValueError(f"Excalidraw comment delimiter in text: {line!r}")
        for match in BLOCK_REF_CANDIDATE.finditer(line):
            candidate = match.group(1).rstrip(" \t")
            if utf16_code_units(candidate) == 8:
                raise ValueError(
                    "Text ends with a sequence that may parse as a block "
                    f"reference: {line!r}. Use ExcalidrawAutomate or a tested "
                    "serializer for such content."
                )
    return value


# --------------------------------------------------------------------------
# Scene element builders (§2, §4)
# --------------------------------------------------------------------------

def base_element(kind, x, y, w, h, ids, element_id=None, **extra):
    """Build a fully-populated non-text element. `ids` is an IdGenerator.

    `index` is deliberately omitted (R-052): Excalidraw normalizes z-order
    from array order on load, and hand-rolling "a0","a1",... breaks past "a9".
    """
    import time

    e = {
        "id": element_id or ids.element_id(),
        "type": kind,
        "x": x, "y": y, "width": w, "height": h,
        "angle": 0, "strokeColor": "#1e1e1e", "backgroundColor": "#a5d8ff",
        "fillStyle": "solid", "strokeWidth": 2, "strokeStyle": "solid",
        "roughness": 1, "opacity": 100, "groupIds": [], "frameId": None,
        "roundness": {"type": 3}, "seed": secrets.randbelow(2**31),
        "version": 1, "versionNonce": secrets.randbelow(2**31),
        "isDeleted": False, "boundElements": [],
        "updated": int(time.time() * 1000), "link": None, "locked": False,
    }
    e.update(extra)
    return e


def text_element(x, y, content, ids, font_size=20):
    """Build a text element with an 8-char Markdown-safe ID matching its
    ^blockID. Validates the content first (R-071)."""
    validate_text(content)
    w, h = len(content) * font_size * 0.55, font_size * 1.25
    return base_element(
        "text", x, y, w, h, ids,
        element_id=ids.markdown_id(),
        backgroundColor="transparent", roundness=None,
        text=content, rawText=content, originalText=content,
        fontSize=font_size, fontFamily=1, textAlign="left",
        verticalAlign="top", containerId=None, autoResize=True,
        lineHeight=1.25,
    )


def build_scene(elements, view_background="#ffffff"):
    """Assemble a minimum-viable scene (R-050)."""
    return {
        "type": "excalidraw",
        "version": 2,
        "source": SOURCE,
        "elements": elements,
        "appState": {"gridSize": None, "viewBackgroundColor": view_background},
        "files": {},
    }


WARNING_LINE = (
    "==⚠  Switch to EXCALIDRAW VIEW in the MORE OPTIONS menu of "
    "this document. ⚠=="
)


def wrap_layout_a(scene, tags=("excalidraw",)):
    """Wrap a scene in a Layout A .excalidraw.md document (R-017): only the
    drawing payload is commented out, so Obsidian search, block references,
    and tasks still index ## Text Elements.

    Mirrors every text element into ## Text Elements (R-021). Text content is
    re-validated here as a backstop even if the caller built elements with
    text_element().
    """
    text_els = [e for e in scene["elements"] if e.get("type") == "text"]
    for e in text_els:
        validate_text(e.get("rawText", e.get("text", "")))
        if not SAFE_MARKDOWN_ID.fullmatch(e["id"]):
            raise ValueError(
                f"Text element {e['id']!r} does not satisfy the 8-char "
                "Markdown-safe ID rule (R-030); remap before wrapping."
            )
    text_lines = "\n\n".join(
        f"{e['rawText']} ^{e['id']}" for e in text_els
    )
    tag_line = ", ".join(tags)
    return (
        "---\n"
        "excalidraw-plugin: parsed\n"
        f"tags: [{tag_line}]\n"
        "---\n"
        f"{WARNING_LINE}\n"
        "\n"
        "# Excalidraw Data\n"
        "\n"
        "## Text Elements\n"
        f"{text_lines}\n"
        "\n"
        "%%\n"
        "## Drawing\n"
        "```json\n"
        f"{json.dumps(scene)}\n"
        "```\n"
        "%%\n"
    )


# --------------------------------------------------------------------------
# Identifier remapping (§5)
# --------------------------------------------------------------------------

def remap_markdown_ids(scene, needs_8char):
    """Rewrite selected element IDs and all KNOWN persisted element-ID
    references atomically (R-080). Returns (deep-copied scene, old->new map).
    Does not mutate the input (R-084).

    Handles: element `id`, `containerId`, `frameId`, `boundElements[].id`,
    `startBinding.elementId`, `endBinding.elementId`, and
    `appState.selectedElementIds` keys.

    Does NOT handle unknown `customData`, future schema fields, or arbitrary
    nested metadata. Callers MUST run a fail-closed preflight (R-086) before
    calling this, and validate_known_references() after.
    """
    scene = copy.deepcopy(scene)
    els = scene["elements"]

    original_ids = [e["id"] for e in els]
    if len(original_ids) != len(set(original_ids)):
        raise ValueError("Scene contains duplicate element IDs")

    existing = set(original_ids)
    mapping = {}

    for e in els:
        # Criterion is the SAFE-ID pattern, not len() (R-082): "ab-c_123" is
        # 8 chars but outside the conservative alphabet.
        if needs_8char(e) and not SAFE_MARKDOWN_ID.fullmatch(e["id"]):
            while True:
                nid = "".join(secrets.choice(BLOCKREF_SAFE) for _ in range(8))
                if nid not in existing:
                    break
            mapping[e["id"]] = nid
            existing.add(nid)

    if not mapping:
        return scene, mapping

    m = lambda i: mapping.get(i, i)
    for e in els:
        e["id"] = m(e["id"])
        if e.get("containerId"):
            e["containerId"] = m(e["containerId"])
        if e.get("frameId"):
            e["frameId"] = m(e["frameId"])
        if e.get("boundElements"):
            e["boundElements"] = [{**b, "id": m(b["id"])} for b in e["boundElements"]]
        for k in ("startBinding", "endBinding"):
            if e.get(k) and e[k].get("elementId"):
                e[k] = {**e[k], "elementId": m(e[k]["elementId"])}
        # groupIds is a SEPARATE NAMESPACE (R-056/R-081) -- left untouched.

    remapped_ids = [e["id"] for e in els]
    if len(remapped_ids) != len(set(remapped_ids)):
        raise ValueError("ID remapping produced duplicate element IDs")

    st = scene.get("appState", {})
    if isinstance(st.get("selectedElementIds"), dict):
        st["selectedElementIds"] = {
            m(k): v for k, v in st["selectedElementIds"].items()
        }

    return scene, mapping


def validate_known_references(scene, check_arrow_reciprocity=True):
    """Assert known element-ID references resolve and relationships are mutual
    (R-088). `check_arrow_reciprocity` is scoped to the pinned Mermaid
    converter output (R-089); disable it if a supported upstream form does not
    guarantee that bound shapes list their arrows."""
    els = scene["elements"]
    ids_list = [e["id"] for e in els]
    if len(ids_list) != len(set(ids_list)):
        raise ValueError("Scene contains duplicate element IDs")
    ids = set(ids_list)
    by_id = {e["id"]: e for e in els}

    for e in els:
        for key in ("containerId", "frameId"):
            target = e.get(key)
            if target is not None and target not in ids:
                raise ValueError(f"{e['id']} has dangling {key}: {target}")

        if e.get("frameId") and by_id[e["frameId"]]["type"] != "frame":
            raise ValueError(
                f"{e['id']} frameId points to non-frame {e['frameId']}"
            )

        for bound in e.get("boundElements") or []:
            if bound["id"] not in ids:
                raise ValueError(
                    f"{e['id']} has dangling bound element: {bound['id']}"
                )

        if e.get("containerId"):
            if e.get("type") != "text":
                raise ValueError(f"Non-text element {e['id']} has containerId")
            c = by_id[e["containerId"]]
            if c.get("type") not in CONTAINER_TYPES:
                raise ValueError(
                    f"{e['id']} points to non-container {c['id']} ({c.get('type')})"
                )
            if not any(
                b.get("id") == e["id"] and b.get("type") == "text"
                for b in c.get("boundElements") or []
            ):
                raise ValueError(
                    f"container {c['id']} lost reciprocal text {e['id']}"
                )

        for key in ("startBinding", "endBinding"):
            binding = e.get(key)
            if not binding:
                continue
            target_id = binding.get("elementId")
            if target_id not in ids:
                raise ValueError(f"{e['id']} has dangling {key}: {target_id}")
            if check_arrow_reciprocity:
                target = by_id[target_id]
                if not any(
                    b.get("id") == e["id"] and b.get("type") == "arrow"
                    for b in target.get("boundElements") or []
                ):
                    raise ValueError(
                        f"{target_id} does not reciprocally bind arrow {e['id']}"
                    )

    selected = scene.get("appState", {}).get("selectedElementIds")
    if isinstance(selected, dict):
        unknown = set(selected) - ids
        if unknown:
            raise ValueError(
                f"selectedElementIds contains unknown IDs: {sorted(unknown)}"
            )
    return scene


# --------------------------------------------------------------------------
# Reader (§1) — parse an existing .excalidraw.md
# --------------------------------------------------------------------------

FENCE_RE = re.compile(r"```(compressed-json|json)\s*\n(.*?)\n```", re.DOTALL)
FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
HEADING_RE = re.compile(r"^(#{1,2})\s+(.*?)\s*$", re.MULTILINE)


class DrawingParseError(Exception):
    pass


def parse_drawing(text):
    """Structurally parse a .excalidraw.md document. Read-only (C1).

    Returns a dict describing the file. Raises DrawingParseError when the
    mandatory container structure (R-010..R-014) is absent. Does NOT mutate,
    normalize, or attempt to repair anything.
    """
    report = {
        "valid_container": False,
        "excalidraw_plugin": None,
        "layout": None,            # "A", "B", or None
        "fence_label": None,       # "json" | "compressed-json"
        "compressed": None,
        "sections": [],            # ## headings present in order
        "has_text_elements": False,
        "has_element_links": False,
        "has_embedded_files": False,
        "source": None,
        "source_version": None,
        "scene": None,             # parsed only when fence is plain json
        "element_count": None,
        "element_types": None,
        "text_element_count": None,
        "notes": [],
    }

    fm = FRONTMATTER_RE.match(text)
    if fm:
        m = re.search(r"^excalidraw-plugin:\s*(\S+)", fm.group(1), re.MULTILINE)
        if m:
            report["excalidraw_plugin"] = m.group(1)

    has_data_heading = re.search(r"^#\s+Excalidraw Data\s*$", text, re.MULTILINE)
    fence = FENCE_RE.search(text)

    if report["excalidraw_plugin"] in ("parsed", "raw") and has_data_heading and fence:
        report["valid_container"] = True
    else:
        missing = []
        if report["excalidraw_plugin"] not in ("parsed", "raw"):
            missing.append("frontmatter excalidraw-plugin: parsed|raw (R-011)")
        if not has_data_heading:
            missing.append("# Excalidraw Data heading (R-012)")
        if not fence:
            missing.append("## Drawing json/compressed-json fence (R-013)")
        raise DrawingParseError(
            "Not a recognizable Excalidraw drawing. Missing: "
            + "; ".join(missing)
        )

    report["fence_label"] = fence.group(1)
    report["compressed"] = fence.group(1) == "compressed-json"

    # Layout detection (R-018): where does the first %% open relative to the
    # # Excalidraw Data heading?
    data_idx = has_data_heading.start()
    comment_idx = text.find("%%")
    if comment_idx != -1 and comment_idx < data_idx:
        report["layout"] = "B"  # fully commented
    else:
        report["layout"] = "A"  # searchable

    for m in HEADING_RE.finditer(text):
        if m.group(1) == "##":
            report["sections"].append(m.group(2))
    report["has_text_elements"] = "Text Elements" in report["sections"]
    report["has_element_links"] = "Element Links" in report["sections"]
    report["has_embedded_files"] = "Embedded Files" in report["sections"]

    if not report["compressed"]:
        try:
            scene = json.loads(fence.group(2))
        except json.JSONDecodeError as exc:
            raise DrawingParseError(f"Drawing JSON is not parseable: {exc}")
        report["scene"] = scene
        report["source"] = scene.get("source")
        els = scene.get("elements", [])
        report["element_count"] = len(els)
        types = {}
        for e in els:
            types[e.get("type")] = types.get(e.get("type"), 0) + 1
        report["element_types"] = types
        report["text_element_count"] = types.get("text", 0)
    else:
        report["notes"].append(
            "Drawing fence is compressed-json; scene not parsed. Decompress "
            "with LZString.decompressFromBase64 (strip newlines first) to "
            "inspect the scene (R-035)."
        )

    if report["source"]:
        vm = re.search(r"/releases/tag/([^/\s]+)", report["source"])
        if vm:
            report["source_version"] = vm.group(1)

    return report
