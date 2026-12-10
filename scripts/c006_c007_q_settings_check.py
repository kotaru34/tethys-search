#!/usr/bin/env python3
"""Offline check using actual pinned upstream config/merge implementation.
Extract only the two pure merge functions; no engine initialization or network.
"""
import ast
from collections.abc import MutableMapping
from itertools import filterfalse
import json
from pathlib import Path
import sys
import typing as t
import yaml
from tethys_quality.policy import ALL_ENGINES,POOLS,EXPERIMENTS,trial_settings

def main():
    root=Path(sys.argv[1])
    tree=ast.parse((root/"searx/settings_loader.py").read_text())
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ("update_dict","update_settings")]
    assert len(nodes)==2
    scope={"MutableMapping":MutableMapping,"filterfalse":filterfalse,"t":t}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),"<pinned merge functions>","exec"),scope)
    baseline=yaml.safe_load((root/"searx/settings.yml").read_text())
    assert set(ALL_ENGINES)<={e["name"] for e in baseline["engines"]}
    config=scope["update_settings"](baseline,trial_settings("a"*64))
    engines={e["name"]:e for e in config["engines"]}
    assert set(engines)==set(ALL_ENGINES)
    assert all(isinstance(e.get("engine"),str) and e["engine"] for e in engines.values())
    assert all(not engines[e]["disabled"] for p in POOLS.values() for e in p)
    assert all(engines[e]["disabled"] for e in EXPERIMENTS)
    # Upstream creates all non-reference networks first, then resolves
    # references, including engines disabled by default. A missing name
    # raises KeyError before the web app is ready.
    names={"ipv4","ipv6","default"}|set(config["outgoing"].get("networks",{}))
    names.update(e["name"] for e in engines.values() if not isinstance(e.get("network"),str) and not e.get("inactive"))
    for e in engines.values():
        if isinstance(e.get("network"),str) and not e.get("inactive"):
            assert e["network"] in names, ("unresolved_engine_network",e["name"],e["network"])
    assert engines["qwant videos"]["network"]=="qwant"
    assert config["outgoing"]["networks"]["qwant"]=={}
    assert not config["server"]["image_proxy"] and config["search"]["formats"]==["html","json"]
    from tethys_quality.policy import EXTENDED_POOLS
    assert {e for pool in EXTENDED_POOLS.values() for e in pool}<={e["name"] for e in yaml.safe_load((root/"searx/settings.yml").read_text())["engines"]}
    print(json.dumps({"status":"passed","engine_count":len(engines),"scope":"actual pinned upstream pure YAML merge, not running engine availability"}))

if __name__=="__main__":
    main()
