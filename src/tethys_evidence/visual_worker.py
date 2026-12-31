"""The worker's visual operation, using the path that produces rows.

Same request contract as visual_upload, same response shape the gateway passes to the UI. The
difference is which client made the top-level document:

  - a browser bound to the profile's exit makes its own document, so the provider reads the
    profile's fingerprint and rows come back (measured 2026-12-29: Bing 8, Google Lens 4 on the
    same image);
  - a browser with no route cannot make a document, so the broker answers it and the provider
    reads a second client. On that shape the same image returns no blocks. The path records
    document_by so a row is never attributed to a path that did not produce it.

Providers whose own plain path answers (IQDB, trace.moe) are unchanged: the plain path is used
when it is the path that produced results. Nothing here guesses a value or invents an address.
"""
import base64
import hashlib

from tethys_search.fetch_policy import FetchError
from tethys_search.fetch_filters import DOMAINS, blocked
from . import guard, visual_path
from .visual_normalize import MODES, result_row
from .profile_binding import launch_options, namespace_option
from .visual_transport import visual_upload

MAX_IMAGE = 4 * 1024 * 1024
BOUND_PROVIDERS = ("google_lens", "bing_visual")


def decode(row):
    raw = row.get("image_b64")
    if not isinstance(raw, str) or len(raw) > 4 * ((MAX_IMAGE + 2) // 3):
        raise FetchError("upload_budget")
    try:
        data = base64.b64decode(raw, validate=True)
    except ValueError:
        raise FetchError("invalid_base64") from None
    if not 4 <= len(data) <= MAX_IMAGE or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise FetchError("sanitized_jpeg_required")
    if hashlib.sha256(data).hexdigest() != row.get("sha256"):
        raise FetchError("image_digest_mismatch")
    return data


def visual_rows(row, browser, image_url=None, transport=None, trace=None):
    """Rows for one provider. A row is a source URL, recorded against the path that produced it."""
    if not isinstance(row, dict) or row.get("operation") != "visual_upload":
        raise FetchError("invalid_request")
    provider = row.get("provider")
    profile = row.get("profile")
    if profile not in guard.PROFILES:
        raise FetchError("profile_scope")
    if row.get("consent") is not True:
        raise FetchError("provider_not_admitted")
    mode = row.get("mode")
    if mode not in MODES:
        raise FetchError("invalid_visual_mode")
    if provider not in BOUND_PROVIDERS:
        # A provider whose own plain path produced results keeps that path.
        if transport is None:
            raise FetchError("no_path_to_answer")
        return visual_upload(row, transport)
    if browser is None:
        raise FetchError("no_path_to_answer")
    # The address the provider was asked for is the caller's, never a local file path.
    image = image_url if image_url else row.get("public_image_url")
    if not image:
        data = decode(row)
        # Bytes with no public address cannot be sent as a provider address. The upload form is
        # the only path for them, and on the measured build that form answers 500 with no
        # token, so the result is stated as no path rather than as a failure of the provider.
        return {"status": "insufficient", "error": "public_image_url_required", "provider": provider,
                "matches": [], "image_hints": [], "document_by": "none",
                "bytes": len(data)}
    bundle = visual_path.open_path(browser, profile, own_route=getattr(browser, "own_route", None))
    out = visual_path.run(browser, provider, visual_path.image_url(provider, image, profile),
                          profile, mode, max_results=row.get("max_results") or 20,
                          own_route=bundle["own_route"])
    if trace is not None:
        trace.append({"provider": provider, "path": out["path"], "document_by": out["document_by"],
                      "rows": len(out["matches"]), "guard": out.get("guard_stats")})
    return out


def bound(browser, profile, transit=None, namespace=None):
    """A browser bound to one profile's exit. A transit from another profile is refused."""
    if transit is not None:
        launch_options(profile, transit)
    elif namespace is not None:
        namespace_option(profile, namespace)
    else:
        raise FetchError("no_bound_exit")
    return {"profile": profile, "own_route": True}
