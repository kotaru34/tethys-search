#!/usr/bin/env python3
"""Deterministic single-file Open WebUI Tool + native import JSON.
No code execution during build, no credentials, no third-party packages.
"""
import argparse
import ast
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PARTS=("src/tethys_evidence/gateway_wire.py","src/tethys_remote/client.py",
       "src/tethys_remote/quality.py","src/tethys_remote/profile_catalog.py","src/tethys_remote/search_web.py",
       "src/tethys_remote/harness.py","deploy/open-webui/native_adapter.py")
HEADER='''"""
title: Tethys Search
description: Quick context lookup first, broad search, web retrieval, PDF and reverse image search.
version: 0.8.0
required_open_webui_version: 0.13.4
"""
'''
def build():
    chunks=[HEADER]
    for rel in PARTS:
        source=(ROOT/rel).read_text()
        lines=source.splitlines(keepends=True)
        # Strip only top-level internal imports and module docstring. Shared
        # implementation is otherwise copied verbatim, not reimplemented.
        for n in ast.parse(source).body:
            if isinstance(n,ast.ImportFrom) and (n.level or (n.module or "").startswith("tethys_")) or (
                isinstance(n,ast.Expr) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str) and n.lineno==1):
                for i in range(n.lineno-1,n.end_lineno):
                    lines[i]=""
        chunks.append("\n# "+rel+"\n"+"".join(lines).strip()+"\n")
    code="\n".join(chunks)
    compile(code,"tethys_search.py","exec")
    # OWUI's import UI accepts an array of ToolForm objects.
    item={"id":"tethys_search","name":"Tethys Search","content":code,
          "meta":{"description":"Private Tethys Search API: web, images, video, evidence, PDF and reverse image."}}
    return code,json.dumps([item],ensure_ascii=False,indent=2)+"\n"
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    code,record=build()
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/"tethys_search.py").write_text(code)
    (a.out/"tethys_search.json").write_text(record)
if __name__=="__main__":
    main()
