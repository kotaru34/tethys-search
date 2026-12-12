"""Shared search category capabilities, independent of transport availability."""
PROFILE_LOOKUP_CATEGORIES=("standard","wiki","git","tech","science","news","community","packages")
PROFILE_SEARCH_CATEGORIES=PROFILE_LOOKUP_CATEGORIES+("image","video")
STANDARD_LOOKUP_CATEGORIES=("standard","wiki","git","tech")

def profile_category_allowed(profile,operation,category):
    if profile=="standard":
        return category in (STANDARD_LOOKUP_CATEGORIES if operation=="quick_lookup" else PROFILE_SEARCH_CATEGORIES)
    if profile not in ("private","tor"):
        return False
    if operation=="quick_lookup":
        return category in PROFILE_LOOKUP_CATEGORIES
    return operation=="search" and (category in PROFILE_SEARCH_CATEGORIES or (profile=="tor" and category=="onion"))
