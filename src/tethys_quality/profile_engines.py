"""Render additional engine membership from the accepted C004 worker settings.

This is a candidate renderer, not an installer. Network/proxy settings
are retained byte-for-byte; the live runtime seal must be renewed after
an operator-controlled worker lifecycle.
"""
EXTRA_POOLS={"video":("bing videos","youtube","sepiasearch"),
             "packages":("npm","crates.io","docker hub","packagist")}
IMAGE_POOL=("bing images","wikicommons.images")
EXTRA_ENGINES=tuple(e for pool in EXTRA_POOLS.values() for e in pool)+("wikicommons.images",)
LEGACY=("bing","brave","duckduckgo","wikipedia","wikidata","github","arxiv",
        "bing images","bing news","hackernews")

def configured_engines(text):
    if not isinstance(text,str) or len(text)>65536:
        raise ValueError("worker_settings_budget")
    start="    keep_only:\n"
    end="    remove:\n"
    if text.count(start)!=1 or text.count(end)!=1:
        raise ValueError("worker_engine_inventory")
    section=text.split(start,1)[1].split(end,1)[0]
    lines=section.splitlines()
    if not lines or any(not x.startswith("      - ") or not x[8:].strip() for x in lines):
        raise ValueError("worker_engine_inventory")
    names=tuple(x[8:] for x in lines)
    if len(set(names))!=len(names):
        raise ValueError("worker_engine_duplicate")
    return names

def expanded_settings(baseline,profile):
    if profile not in ("private","tor"):
        raise ValueError("invalid_profile")
    expected=LEGACY+(("ahmia",) if profile=="tor" else ())
    if configured_engines(baseline)!=expected or baseline.count("\npreferences:\n")!=1:
        raise ValueError("worker_baseline_inventory")
    if ("using_tor_proxy: true" in baseline)!= (profile=="tor") or ("socks5h://" in baseline)!=(profile=="tor"):
        raise ValueError("worker_proxy_baseline")
    changed=baseline.replace("    remove:\n","".join("      - "+e+"\n" for e in EXTRA_ENGINES)+"    remove:\n",1)
    overrides="".join("  - name: "+e+"\n    disabled: false\n    inactive: false\n" for e in EXTRA_ENGINES)
    changed=changed.replace("\npreferences:\n","\n"+overrides+"\npreferences:\n",1)
    if configured_engines(changed)!=expected+EXTRA_ENGINES:
        raise ValueError("worker_candidate_inventory")
    return changed
