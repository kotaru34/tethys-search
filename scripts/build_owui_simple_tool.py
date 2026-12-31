#!/usr/bin/env python3
"""Build a separate, reversible native interface candidate from the reviewed transport."""
import argparse
import json
from pathlib import Path
from build_owui_tool import build as build_legacy, ROOT

def build():
    code, _ = build_legacy()
    code = code.replace("version: 0.8.0\n", "version: 0.9.3\n", 1)
    if "version: 0.9.3\n" not in code:
        raise ValueError("unexpected legacy version")
    code = code.replace("description: Quick context lookup first, broad search, web retrieval, PDF and reverse image search.",
                        "description: Simple web, image, video, document and reverse-image tools.", 1)
    code += "\n" + (ROOT / "deploy/open-webui/simple_adapter.py").read_text()
    compile(code, "tethys_search.py", "exec")
    # Same ID for an in-place replacement. Do not register both interfaces.
    record = [{"id": "tethys_search", "name": "Tethys Search", "content": code,
               "meta": {"description": "Search the web, find images/videos, read sources, PDFs and reverse-search images."}}]
    return code, json.dumps(record, ensure_ascii=False, indent=2) + "\n"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    code, record = build()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "tethys_search.py").write_text(code)
    (args.out / "tethys_search.json").write_text(record)

if __name__ == "__main__":
    main()

