"""Operator-approved provider admission, separate from experimental codecs.

No personal accounts, paid endpoints, or billing-dependent free tiers.
A technical-account exception requires a separate explicit operator decision.
"""
from tethys_search.fetch_policy import FetchError

# Live proof is specific to input and capability, not the entire provider.
# TinEye via SearXNG is a URL-only duplicate search, not object recognition.
CAPABILITIES={
    "trace.moe":{"modes":("anime_scene",),"inputs":("attachment","public_url"),"state":"guest_verified"},
    "tineye":{"modes":("duplicate",),"inputs":("attachment","public_url"),"state":"disabled_paid"},
    # Yandex is removed. Its output was poor for both text and reverse image, so it is not
    # replaced by redistributing the same rows. Each replacement keeps its own role and the
    # path that actually produced results, measured 2026-12-28 on the standard profile.
    "tineye_searxng":{"modes":("duplicate",),"inputs":("public_url",),"state":"guest_verified","role":"exact_copy_search"},
    "bing_visual":{"modes":("visual_similarity","product"),"inputs":("attachment","public_url"),"state":"candidate","role":"visual_and_product_reference","path":"executed_page_rows","api_path_produced_results":False},
    "iqdb":{"modes":("visual_similarity",),"inputs":("attachment","public_fixture"),"state":"guest_artwork_references_verified","role":"artwork_reference","exact_identity_verified":False},
    "google_lens":{"modes":("visual_similarity","product"),"inputs":("attachment","public_url"),"state":"candidate","role":"visual_and_product_reference","path":"executed_page_rows","static_read_produced_results":False},
}

def require_live_upload(provider,key):
    if provider=="tineye":
        raise FetchError("paid_provider_disabled")
    if provider!="trace.moe":
        raise FetchError("provider_not_admitted")
    if key is not None:
        raise FetchError("provider_credentials_disabled")
