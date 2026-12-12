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
    # C004 Tor startup requires a real proxy check. Exercise the exact
    # renderer and actual upstream settings merge offline, retaining proxy
    # verification. No simulated Tor success.
    import c003_config,c004_config
    from tethys_quality.profile_engines import expanded_settings,configured_engines,EXTRA_ENGINES
    template=Path(__file__).resolve().parents[1]/"deploy/searxng/settings.wikidata.yml.example"
    original=c003_config.settings_candidate(template.read_text())
    for profile in ("private","tor"):
        before=c004_config.settings(original,profile)
        after=expanded_settings(before,profile)
        before_config=yaml.safe_load(before)
        after_config=yaml.safe_load(after)
        assert before_config["outgoing"]==after_config["outgoing"]
        merged=scope["update_settings"](yaml.safe_load((root/"searx/settings.yml").read_text()),after_config)
        pool={e["name"]:e for e in merged["engines"]}
        assert set(pool)==set(configured_engines(after))
        assert all(not pool[e].get("disabled") and not pool[e].get("inactive") for e in EXTRA_ENGINES)
        assert ("ahmia" in pool)==(profile=="tor")
        assert merged["outgoing"].get("using_tor_proxy",False)==(profile=="tor")
        assert not merged["server"]["image_proxy"]
        if profile=="tor":
            assert merged["outgoing"]["proxies"]["all://"][0].startswith("socks5h://")
        print(json.dumps({"scope":"profile_pinned_settings_merge","profile":profile,
                          "status":"passed","engines":len(pool),"proxy_verified_live":False}))
    print(json.dumps({"status":"passed","engine_count":len(engines),"scope":"actual pinned upstream pure YAML merge, not running engine availability"}))

if __name__=="__main__":
    main()
