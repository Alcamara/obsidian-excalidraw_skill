#!/usr/bin/env python3
"""inspect_drawing (C1, Available) — read-only structural report on a
.excalidraw.md file.

This is the only operation the spec marks Available: read-only work needs
only structural validation, no plugin round-trip (R-150, §10).

Usage:
    python3 inspect_drawing.py path/to/drawing.excalidraw.md [--json]
"""

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from excalidraw_lib import parse_drawing, DrawingParseError  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="Inspect an Obsidian Excalidraw drawing.")
    ap.add_argument("path")
    ap.add_argument("--json", action="store_true", help="Emit the raw report as JSON.")
    args = ap.parse_args()

    p = pathlib.Path(args.path)
    if not p.exists():
        print(f"error: file not found: {p}", file=sys.stderr)
        return 2

    text = p.read_text(encoding="utf-8")
    try:
        report = parse_drawing(text)
    except DrawingParseError as exc:
        print(f"NOT A VALID DRAWING: {exc}", file=sys.stderr)
        return 1

    if args.json:
        import json
        # Drop the full scene from JSON output to keep it scannable.
        slim = {k: v for k, v in report.items() if k != "scene"}
        print(json.dumps(slim, indent=2))
        return 0

    print(f"File: {p}")
    print(f"  Valid container:    {report['valid_container']}")
    print(f"  excalidraw-plugin:  {report['excalidraw_plugin']}")
    print(f"  Comment layout:     {report['layout']} "
          f"({'searchable' if report['layout'] == 'A' else 'fully commented'})")
    print(f"  Fence label:        {report['fence_label']} "
          f"(compressed={report['compressed']})")
    print(f"  source:             {report['source']}")
    print(f"  source version:     {report['source_version']}")
    print(f"  ## sections:        {', '.join(report['sections']) or '(none)'}")
    print(f"    Text Elements:    {report['has_text_elements']}")
    print(f"    Element Links:    {report['has_element_links']}")
    print(f"    Embedded Files:   {report['has_embedded_files']}")
    if report["element_count"] is not None:
        print(f"  Elements:           {report['element_count']}")
        print(f"  Element types:      {report['element_types']}")
        print(f"  Text elements:      {report['text_element_count']}")
    for note in report["notes"]:
        print(f"  NOTE: {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
