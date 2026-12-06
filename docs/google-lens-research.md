# Google Lens research — 2026-12-07

Objective: accountless visual reference/product discovery and image source
lookup for both browser users and Yuki. Not ordinary Google Images text
search, not Google CSE, not a local catalog vector database. No paid API,
personal account, third-party image hosting or extra LLM. No live Lens
upload was performed in this research; no provider availability claim.

## Evidence

- Google documents ordinary file/URL input:
  https://support.google.com/websearch/answer/1325808
- Mozilla Firefox iOS issue #34457, June 29 2026, closed July 1:
  https://github.com/mozilla-mobile/firefox-ios/issues/34457
  Specifies JPEG preprocessing and multipart POST to the public Lens upload
  endpoint with dimensions and normal browser navigation. Context-menu
  integration #34710 and subsequent bug #34870 show actual browser work.
  Not evidence of an official general-purpose JSON API or headless server access.
- Search by Image extension #432, April 3 2026:
  https://github.com/dessant/search-by-image/issues/432
  File upload broke and was fixed in 30ac9ee; URL input remained usable.
  Good reference for browser handoff; extension opens provider UI rather
  than returning normalized server results.
- PicImageSearch current GoogleLens adapter:
  https://github.com/kitUIN/PicImageSearch/blob/main/PicImageSearch/engines/google_lens.py
  inspected source blob 85b50dd49ad9eaf08757cc7e3d22e95c59171246;
  model blob 0f6bc78dd1da81a206e0a2483386e1b682c4036b.
  Separate from deprecated legacy Google engine. Supports file and URL
  input and all/products/visual/exact modes. Reads provider-generated
  result tab links and parses titles/source links/thumbnails from HTML.
  No API key in adapter. Reports HTTP 403 with hl on upload. Markup and
  session dependent; no live validation from Tethys. Best lightweight
  reference for normal HTTP adapter/parser, not a dependency to blindly install.
- chrome-lens-search:
  https://github.com/darcodev/chrome-lens-search
  MIT project, claims product titles and merchant links, browser/HTTP hybrid.
  Relies on verified session cookies and undetected browser; not adopting
  stealth, cookie transfer or challenge evasion. Author claims ~2s hot path,
  not independently verified. Useful evidence that result rendering depends
  on session/JS and parser can return noisy references.
- Lingolens:
  https://github.com/OSINT-mindset/lingolens
  Chromium/Playwright plus Streamlit; author reports language/region-dependent
  results. Uses stealth and persistent profiles, not suitable as a direct
  dependency. Useful UX reference: crop, gallery, source links, locale.
- Lasso:
  https://github.com/alienware377/Lasso-Circle-to-Search-Windows
  Author reports direct upload session expiry/403; ordinary top-level
  browser navigation works. Reinforces distinction between opening a result
  page and extracting it server-side.
- Google Lens Pro:
  https://github.com/taazkareem/google-lens-pro
  Claims Chromium protobuf uploads and commercial result extraction.
  Chromium source includes Lens overlay server protobuf definitions
  https://chromium.googlesource.com/chromium/src/+/HEAD/third_party/lens_server_proto/lens_overlay_server.proto
  This is an internal protocol, not a supported public search API; do not
  add stealth browser or reverse-engineered browser credentials as baseline.
- SearXNG reverse image discussion:
  https://github.com/searxng/searxng/issues/291
  Long-standing desired feature. Existing text image category is distinct
  from uploading image bytes to external providers.

Paid SerpApi/SearchAPI/Apify integrations demonstrate demand and structured
outputs but do not meet current accountless recurring cost requirements.
Official Cloud Vision catalog search is not a substitute for web-wide Lens.
Community reports include broken links and unstable behavior; no universal
quality or availability guarantee.

## Candidate path (not implemented or deployed)

1. Extend existing sanitized image pipeline with one normal, bounded
   Lens upload probe using a fixed public image, Standard only. Prefer
   direct HTTP if normal response supplies structured matches, otherwise
   ordinary Chromium page rendering with same profile and explicit user
   authorization. No stealth, CAPTCHA automation, repeated uploads or
   IP changes in response to provider denial. No personal session cookies.
2. Keep response handling and parser separable; distinguish blocked,
   rate_limited, js_required, session_expired, schema_changed,
   no_results and success with actual attributed sources. Follow only
   provider-generated approved HTTPS result routes, preserve session
   continuity within one job, do not log session URL or image bytes.
3. Reuse existing C005 egress/broker constraints and C006 normalization;
   do not enable unrestricted Chromium outbound traffic. Stop when tunnel
   unavailable, no profile downgrade. If normal rendering cannot operate
   inside current constraints, report unavailable rather than bypass.
4. Evaluate a public indexed image (source lookup), ordinary product photo
   with known model, then explicitly authorized local Pakman bottle or
   other unindexed photo. Separate exact image copies from similar objects
   and product references; verify result source pages independently.
   No automatic claim of exact identity, stock or price.
5. Native SearXNG browser UI first; optional small image-search page/entry
   with upload or URL, crop, provider mode and results. Share same
   backend logic with Yuki, no feature-for-feature tool mirror. Explicit
   external upload disclosure; browser-direct Lens handoff is a separate
   option which uses browser IP and must never be labelled Private/Tor.
   No raw provider HTML rendered in family UI. No external thumbnails
   silently loaded for a private profile.

No service or dependency change in this checkpoint. Existing Yandex
visual reference, trace.moe and TinEye URL paths remain unchanged.
