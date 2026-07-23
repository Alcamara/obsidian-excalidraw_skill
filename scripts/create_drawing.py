#!/usr/bin/env python3
"""create_drawing (C2, Candidate) — generate a new .excalidraw.md.

Structurally validated but NOT plugin-fixture verified. Per R-150 / §10 the
generated file is a Candidate, not a proven operation: it passes the spec's
structural checks (Layout A, mirrored 8-char text IDs, no `index`, versioned
source, unique IDs), but plugin ACCEPTANCE is only established by the §9.1
fixtures (F-01..F-11) run against plugin v2.23.7. State this to the user.

Two modes:
  --empty              Emit a minimal empty drawing (F-01 shape).
  --scene scene.json   Wrap a caller-supplied scene JSON. IDs and references
                       are validated; text-element IDs must already be 8-char
                       Markdown-safe (run the remapper first if not).

Usage:
    python3 create_drawing.py out.excalidraw.md --empty
    python3 create_drawing.py out.excalidraw.md --scene scene.json
"""

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from excalidraw_lib import (  # noqa: E402
    IdGenerator, build_scene, wrap_layout_a, validate_known_references,
)


def main():
    ap = argparse.ArgumentParser(description="Generate an Obsidian Excalidraw drawing.")
    ap.add_argument("out", help="Output .excalidraw.md path.")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--empty", action="store_true", help="Minimal empty drawing.")
    g.add_argument("--scene", help="Path to a scene JSON file to wrap.")
    ap.add_argument("--no-ref-check", action="store_true",
                    help="Skip validate_known_references (not recommended).")
    args = ap.parse_args()

    out = pathlib.Path(args.out)
    if not out.name.endswith(".excalidraw.md"):
        print("error: output must end with .excalidraw.md (R-010)", file=sys.stderr)
        return 2

    if args.empty:
        scene = build_scene([])
    else:
        scene = json.loads(pathlib.Path(args.scene).read_text(encoding="utf-8"))
        if scene.get("type") != "excalidraw":
            print("error: scene JSON is missing type:'excalidraw' (R-050)",
                  file=sys.stderr)
            return 2
        # Ensure required top-level keys exist without clobbering caller data.
        scene.setdefault("version", 2)
        scene.setdefault("source", build_scene([])["source"])
        scene.setdefault("appState", {"gridSize": None, "viewBackgroundColor": "#ffffff"})
        scene.setdefault("files", {})
        scene.setdefault("elements", [])

    if not args.no_ref_check:
        # Arrow reciprocity is converter-scoped; a hand-built scene may omit
        # it, so only enforce structural reference resolution here.
        try:
            validate_known_references(scene, check_arrow_reciprocity=False)
        except ValueError as exc:
            print(f"error: scene failed reference validation: {exc}", file=sys.stderr)
            return 1

    # Seed the ID tracker so any downstream additions stay unique.
    IdGenerator([e["id"] for e in scene["elements"]])

    try:
        body = wrap_layout_a(scene)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body, encoding="utf-8")
    print(f"Wrote {out}")
    print("NOTE: Candidate operation — structurally valid, but plugin "
          "acceptance is unverified until the §9.1 fixtures (F-01..F-11) "
          "pass against plugin v2.23.7. Open the file in Obsidian to confirm.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
