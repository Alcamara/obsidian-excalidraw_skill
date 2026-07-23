#!/usr/bin/env python3
"""Structural self-test for excalidraw_lib.

Mirrors the spec's [T, structural] assertions (§3, §5, §9.3). This proves the
library matches the spec's stated behavior; it does NOT establish plugin
acceptance — that requires the §9 plugin round-trip fixtures.

Run:  python3 test_lib.py
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from excalidraw_lib import (  # noqa: E402
    validate_text, remap_markdown_ids, validate_known_references,
    SAFE_MARKDOWN_ID,
)

passed = 0
failed = []


def ok(name):
    global passed
    passed += 1


def check(name, cond):
    if cond:
        ok(name)
    else:
        failed.append(name)


def rejects(name, value):
    try:
        validate_text(value)
    except ValueError:
        ok(name)
    else:
        failed.append(f"{name} (should have rejected)")


def accepts(name, value):
    try:
        validate_text(value)
        ok(name)
    except ValueError:
        failed.append(f"{name} (should have accepted)")


# --- §3 text validation ---------------------------------------------------
rejects("F-reserved-drawing-heading", "## Drawing")
rejects("F-reserved-embedded-heading", "## Embedded Files")
rejects("F-comment-delimiter", "%%")
rejects("F-07 punctuation 8-char block ref", "label ^ab-c_123")
rejects("F-08 astral block ref (4 emoji = 8 UTF-16 units)", "label ^😀😀😀😀")
rejects("F-09 multiple carets, valid trailing", "prefix ^long-content then ^abc12345")
rejects("F-trailing-blockref", "some text ^abcd1234")

accepts("benign-plain", "Start")
accepts("benign-multiline", "Line one\nLine two")
accepts("benign-caret-not-8", "note ^abc")             # 3 chars, not a block ref
accepts("benign-caret-mid-line", "a ^abcd1234 more")   # not at line end
accepts("benign-hash-in-word", "C# language")
accepts("benign-percent", "50% done")


# --- §5 remapping ---------------------------------------------------------
def scene_with(elements, app_state=None):
    return {"type": "excalidraw", "version": 2, "elements": elements,
            "appState": app_state or {}, "files": {}}


needs = lambda el: el["type"] == "text"

# F-30-ish: containers + bound text + arrow + frame + group + selection.
scene = scene_with(
    [
        {"id": "rect0000000000AA", "type": "rectangle", "x": 0, "y": 0,
         "width": 100, "height": 50, "groupIds": ["grpA"],
         "boundElements": [{"id": "toolongtextid1", "type": "text"},
                           {"id": "arrow00000000BB", "type": "arrow"}]},
        {"id": "toolongtextid1", "type": "text", "x": 5, "y": 5,
         "width": 40, "height": 20, "containerId": "rect0000000000AA",
         "groupIds": ["grpA"], "text": "hi", "rawText": "hi"},
        {"id": "rect0000000000CC", "type": "rectangle", "x": 200, "y": 0,
         "width": 100, "height": 50,
         "boundElements": [{"id": "ab-c_123", "type": "text"},
                           {"id": "arrow00000000BB", "type": "arrow"}]},
        {"id": "ab-c_123", "type": "text", "x": 205, "y": 5, "width": 40,
         "height": 20, "containerId": "rect0000000000CC", "text": "yo",
         "rawText": "yo"},
        {"id": "arrow00000000BB", "type": "arrow", "x": 100, "y": 25,
         "width": 100, "height": 0,
         "startBinding": {"elementId": "rect0000000000AA", "focus": 0, "gap": 4},
         "endBinding": {"elementId": "rect0000000000CC", "focus": 0, "gap": 4},
         "boundElements": []},
        {"id": "frame000000000DD", "type": "frame", "x": -10, "y": -10,
         "width": 400, "height": 100},
    ],
    app_state={"selectedElementIds": {"toolongtextid1": True}},
)
# Group ID deliberately equal to nothing element-like here; add a colliding one:
scene["elements"][0]["groupIds"].append("rect0000000000CC")  # group id == an element id

import copy
original = copy.deepcopy(scene)
remapped, mapping = remap_markdown_ids(scene, needs)

check("F-84 input not mutated", scene == original)
check("F-30 over-length text ID remapped", "toolongtextid1" in mapping)
check("F-34 unsafe 8-char text ID remapped", "ab-c_123" in mapping)
check("F-only-text remapped (rects untouched)",
      "rect0000000000AA" not in mapping and "rect0000000000CC" not in mapping)
check("F-all remapped text IDs are safe",
      all(SAFE_MARKDOWN_ID.fullmatch(v) for v in mapping.values()))

# Group membership unchanged despite group-id/element-id collision (R-056/R-081).
new_rect0 = next(e for e in remapped["elements"] if e["type"] == "rectangle")
check("F-31 group membership preserved",
      "rect0000000000CC" in new_rect0["groupIds"] and "grpA" in new_rect0["groupIds"])

# selectedElementIds key rewritten.
sel = remapped["appState"]["selectedElementIds"]
check("F-selection key remapped", mapping["toolongtextid1"] in sel)

# References resolve and are reciprocal.
try:
    validate_known_references(remapped)
    ok("F-88 references resolve after remap")
except ValueError as exc:
    failed.append(f"F-88 references resolve after remap: {exc}")


# --- negative remap/validation cases --------------------------------------
def expect_error(name, fn):
    try:
        fn()
    except ValueError:
        ok(name)
    else:
        failed.append(f"{name} (should have raised)")


expect_error("F-33 duplicate input IDs rejected",
             lambda: remap_markdown_ids(
                 scene_with([{"id": "dup00000", "type": "rectangle", "x": 0,
                              "y": 0, "width": 1, "height": 1},
                             {"id": "dup00000", "type": "rectangle", "x": 0,
                              "y": 0, "width": 1, "height": 1}]),
                 needs))

expect_error("F-dangling containerId rejected",
             lambda: validate_known_references(
                 scene_with([{"id": "txt00000", "type": "text", "x": 0, "y": 0,
                              "width": 1, "height": 1, "containerId": "missing0"}])))

expect_error("F-non-text with containerId rejected",
             lambda: validate_known_references(
                 scene_with([{"id": "rct00000", "type": "rectangle", "x": 0,
                              "y": 0, "width": 1, "height": 1,
                              "containerId": "rct00000"}])))

expect_error("F-frameId to non-frame rejected",
             lambda: validate_known_references(
                 scene_with([{"id": "aaa00000", "type": "rectangle", "x": 0,
                              "y": 0, "width": 1, "height": 1,
                              "frameId": "bbb00000"},
                             {"id": "bbb00000", "type": "rectangle", "x": 0,
                              "y": 0, "width": 1, "height": 1}])))

# --- report ---------------------------------------------------------------
print(f"PASSED: {passed}")
if failed:
    print(f"FAILED: {len(failed)}")
    for f in failed:
        print(f"  - {f}")
    raise SystemExit(1)
print("All structural assertions pass.")
