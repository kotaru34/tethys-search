# Video discovery research — 2026-12-09

User requires web-wide video discovery in browser and AI, including Reddit
and independent websites, not only YouTube. Keep resource footprint small.

## Evidence at pinned SearXNG 8db8dcca1d56edcc537a5094384b6d32fa264ae4

- [Settings](https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/settings.yml)
  contains google videos, duckduckgo videos, qwant videos, bing videos,
  youtube, dailymotion, vimeo, sepiasearch, peertube and mediathekviewweb.
- [Google Videos](https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/engines/google_videos.py)
  uses ordinary Google request/response helpers, tbm=vid, no API key;
  extracts source URL, title, duration, thumbnail. Shares Google web access
  failure risk; test independently, not assumed working.
- [Google CSE](https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/engines/google_cse.py)
  supports only web and image categories (Literal["", "image"]), no
  video mode. CSE web can discover video-host pages, not evidence of
  a dedicated video index. [Google video indexing](https://developers.google.com/search/docs/appearance/video)
  includes eligible third-party watch pages and embedded videos.
- [DDG extra](https://github.com/searxng/searxng/blob/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/engines/duckduckgo_extra.py)
  uses query-specific vqd with images/videos/news endpoints. Prior live
  DDG text success, DDG media refusals; no assumption one implies other.
  [DDG sources](https://duckduckgo.com/duckduckgo-help-pages/results/sources)
  states traditional links/images largely sourced from Bing.
- Qwant uses undocumented API video category; test cross-site coverage.
  Dailymotion uses its video API; Vimeo uses an unofficial short-lived
  web JWT cached natively for 300 seconds; SepiaSearch federated
  PeerTube index; MediathekViewWeb German public broadcaster catalog.
  Platform adapters complement, do not replace web-wide indexes.
- [Utilibre review](https://github.com/mycelibre/utilibre/blob/main/docs/searxng-engine-review.md)
  selected Bing Videos, YouTube, Dailymotion, Wikimedia Commons videos;
  DDG/Qwant blocked on their VM. [Melonslab](https://www.melonslab.com/guides/searxng-podman)
  reports Bing/DDG/Dailymotion/SepiaSearch/Commons video mix. Evidence of
  practical diverse pools, not proof they work here.
- Existing upstream [pagination issue #1550](https://github.com/searxng/searxng/issues/1550)
  and [Google Videos issue #4127](https://github.com/searxng/searxng/issues/4127)
  are historical failure reports, not proof current pinned code fails.

## Next quality package

Retain YouTube as proven platform; test Google Videos, Qwant Videos,
DDG Videos when cooldown permits and no known active refusal, Dailymotion,
Vimeo, SepiaSearch and Wikimedia Commons videos if loaded at pin. Test
MediathekViewWeb for German content. Bing Videos remains opt-in pending
relevance review. Compare one broad index plus one or two platform engines,
not all per request. Include fixed non-YouTube target videos/news/community
and technical queries, check source URL/domain, exact clip/page relevance,
native UI and API metadata, latency and resource usage. Do not count
generic web pages as verified videos. A bounded CSE web discovery fallback
may return separately labelled video-page references when dedicated indexes
are insufficient; no automatically fetched/played videos or remote embeds.
Keep all routing profiles fail-closed and browser thumbnail privacy review.
No new services or deployment in this research step. Operator consent
authorization recorded in AGENTS.md; Lens normal consent-flow research
remains pending.
