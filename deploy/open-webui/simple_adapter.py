# Appended after the existing native adapter; the legacy implementation remains
# an internal transport, not an Open WebUI tool surface.
_LegacyNativeTools = Tools

_SIMPLE_ERRORS = {
    "query_required": "Provide a non-empty search query (up to 500 characters).",
    "invalid_operation_or_profile": "Select standard, private or tor.",
    "invalid_category": "Use a supported text category; images and videos have separate tools. Onion requires tor.",
    "onion_requires_tor": "Onion URLs require the tor profile.",
    "obsolete_onion_v2": "This obsolete v2 onion address cannot be retrieved.",
    "attachment_required": "No compatible attachment was found in the accessible chat context. For reverse image search, earlier images in this chat branch are supported.",
    "select_one_attachment": "Select the intended attachment using the returned 1-based list (images: newest turn first). Ask if unclear.",
    "attachment_index": "Use a 1-based index from the returned attachment list; never 0. Omit the index to discover choices.",
    "attachment_context": "The active chat attachment context could not be verified.",
    "invalid_url_or_mode": "Provide a valid URL for this operation.",
    "profile_not_admitted": "This operation is not enabled for the selected profile.",
    "profile_search_scope": "The selected search is not enabled for this profile.",
    "backend_profile_mismatch": "The response did not match the requested profile; no result was used.",
    "invalid_limit": "The input exceeds the supported bounds.",
    "invalid_visual_mode": "Choose a supported image search kind.",
    "explicit_visual_consent_required": "Image search requires authorization to submit the image.",
    "tool_unavailable": "Search service unavailable; do not repeat the same call immediately.",
    "operator_review_required": "Search backend has a retained worker fault. The fault_reason field identifies the cause when known.",
    "backend_unavailable": "Visual/search backend failed without a specific code; stop unchanged retries.",
    "remote_timeout": "Search service timed out; do not repeat this operation in the current turn.",
    "timeout_budget": "Total operation deadline exhausted; do not repeat this operation in the current turn.",
    "provider_rate_limited": "The selected provider is rate limited; do not upload again.",
    "provider_blocked": "The selected provider refused the request; do not bypass the refusal.",
    "provider_challenge": "The selected provider requires a challenge; do not bypass it.",
    "visual_schema_changed": "The provider response format changed; this needs a backend fix.",
    "duplicate_failure": "This exact operation already failed in this turn. No backend call was made. Continue with existing evidence.",
    "duplicate_inflight": "This exact operation is already running. No duplicate backend call was made.",
    "circuit_open": "The selected backend is temporarily unhealthy. No backend call was made.",
    "backend_busy": "Search backend is handling another operation; use existing evidence rather than repeatedly retrying.",
}

def _failure_class(row):
    code=row.get("error")
    status=row.get("status")
    if row.get("retry_disposition")=="suppressed":
        return "suppressed"
    if status=="invalid_request" or code in ("attachment_required","select_one_attachment","invalid_image","invalid_mime"):
        return "input"
    if code in ("operator_review_required","backend_revision_denied","profile_runtime_unverified","visual_schema_changed",
                "worker_failed","visual_module_import_failed","remote_tls_failed","backend_profile_mismatch"):
        return "operator_action"
    if code=="provider_http" and type(row.get("http_status")) is int and row["http_status"]>=500:
        return "transient"
    if code in ("provider_blocked","provider_challenge","provider_login_required","provider_consent_required","provider_http","provider_redirect_blocked"):
        return "provider_refusal"
    if status=="blocked" or status=="unsupported":
        return "policy_or_authorization"
    if status=="rate_limited" or code in ("timeout","deadline","remote_timeout","timeout_budget","backend_busy","c005_busy",
        "dns_failed","transport_failed","remote_transport_failed","tor_connect_failed","tor_dns_failed","provider_rate_limited"):
        return "transient"
    return "no_results" if status=="no_results" else "unknown_outcome"

def _simple_fields(row, keys, text_limit=600):
    if not isinstance(row, dict):
        return {}
    out = {}
    for key in keys:
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            # Never truncate URLs into different references.
            if key == "url" or key.endswith("_url"):
                if len(value) <= 8192:
                    out[key] = value
            else:
                out[key] = value[:text_limit]
        elif type(value) in (int, float, bool):
            out[key] = value
    return out

def _simple_rows(rows, keys, limit=8, text_limit=600):
    if not isinstance(rows, list):
        return []
    return [v for row in rows[:limit] if (v := _simple_fields(row, keys, text_limit))]

def _simple_result(raw, operation, profile):
    """Project the validated response at the model boundary only."""
    row = json.loads(raw)
    if not isinstance(row, dict) or not isinstance(row.get("status"), str):
        raise ValueError("invalid_response")
    if row.get("profile", profile) != profile:
        return {"status": "unavailable", "profile": profile,
                "error": "backend_profile_mismatch",
                "message": _SIMPLE_ERRORS["backend_profile_mismatch"],
                "failure_protocol":"tethys-search-failure-v1","retry_disposition":"stop_unchanged","error_class":"operator_action"}
    status = row["status"]
    out = {"status": status, "profile": profile}
    if isinstance(row.get("error"), str):
        code = row["error"][:100]
        out["error"] = code
        if code in _SIMPLE_ERRORS:
            out["message"] = _SIMPLE_ERRORS[code]
    for key in ("stage","http_status","previous_error","retry_disposition"):
        out.update(_simple_fields(row,(key,),100))
    if status in ("blocked","unavailable","rate_limited","unsupported"):
        out.setdefault("retry_disposition","stop_unchanged")
    if isinstance(row.get("fault_reason"),str):
        out["fault_reason"]=row["fault_reason"][:100]
    if type(row.get("attachment_count")) is int:
        out["attachment_count"] = row["attachment_count"]
    if isinstance(row.get("attachments"),list):
        out["attachments"] = _simple_rows(row["attachments"], ("index","user_turns_ago","image_in_turn","filename"), 64, 160)
        if row.get("older_attachments_omitted") is True:
            out["older_attachments_omitted"]=True
    if status == "partial":
        out["note"] = "Partial results; some evidence was missing or incomplete."
    if status in ("blocked", "unavailable", "rate_limited", "unsupported"):
        out.setdefault("message", "The requested operation could not complete; do not repeat unchanged or switch profile automatically.")
    if operation == "search":
        keys = ("title", "url", "snippet", "description", "image_url", "source_url",
                "video_url", "publishedDate", "published", "published_date", "duration", "length", "author", "playback_verified")
        out["results"] = _simple_rows(row.get("results"), keys)
        refs = _simple_rows(row.get("video_page_references"), keys, 5)
        if refs:
            out["video_page_references"] = refs
            out["references_note"] = "Video page references are not verified playable videos."
    elif operation == "quick_lookup":
        out["evidence"] = _simple_rows(row.get("evidence"),
            ("title", "url", "excerpt", "kind"), text_limit=1400)
        if status in ("ambiguous", "conflicting", "insufficient"):
            out["note"] = "Evidence may concern different subjects or be insufficient; do not merge unsupported claims."
    elif operation == "fetch":
        out.update(_simple_fields(row, ("url", "title", "markdown"), 24000))
        for key in ("next_offset", "truncated"):
            if type(row.get(key)) in (int, bool):
                out[key] = row[key]
    elif operation == "pdf":
        out.update(_simple_fields(row, ("title", "page_count", "text", "markdown",
                                        "truncated", "ocr_performed", "ocr_required", "text_layer"), 48000))
        if isinstance(row.get("pages"), list):
            pages = _simple_rows(row["pages"], ("page", "page_number", "text", "markdown"), 100, 16000)
            remaining = 48000
            out["pages"] = []
            for page in pages:
                for key in ("text", "markdown"):
                    if key in page and isinstance(page[key], str):
                        if len(page[key]) > remaining:
                            out["truncated"] = True
                        page[key] = page[key][:remaining]
                        remaining -= len(page[key])
                out["pages"].append(page)
                if remaining <= 0:
                    out["truncated"] = True
                    break
            if len(row["pages"]) > len(out["pages"]):
                out["truncated"] = True
    elif operation == "reverse_image":
        keys = ("title", "source_url", "url", "image_url", "description", "provider",
                "match_type", "similarity", "episode", "from", "to", "anilist",
                "timestamp", "filename", "provider_similarity_percent", "association_quality")
        for key in ("matches", "source_evidence"):
            hits = []
            for item in (row.get(key) if isinstance(row.get(key), list) else [])[:8]:
                lead = _simple_fields(item, keys)
                if not lead:
                    continue
                evidence = _simple_rows(item.get("evidence"),
                    ("provider", "match_type", "provider_similarity_percent", "link_basis"), 3)
                if evidence:
                    lead["evidence"] = evidence
                hits.append(lead)
            if hits:
                out[key] = hits
        hints = _simple_rows(row.get("image_hints"), ("title", "provider"), 3)
        if hints:
            out["unlinked_hints"] = hints
        if isinstance(row.get("visual_lead_quality"), str):
            out["quality"] = row["visual_lead_quality"]
        out.update(_simple_fields(row, ("provider", "identity_verified")))
        providers=_simple_rows(row.get("providers"),("provider","status","error","http_status"),2,100)
        if providers:
            out["providers"]=providers
        if isinstance(row.get("fallback_status"),str):
            out["fallback_status"]=row["fallback_status"]
            out["fallback_results"]=_simple_rows(row.get("fallback_results"),("title","url","snippet","description"),5)
        if status in ("blocked","unavailable","rate_limited","unsupported","no_results"):
            out["fallback"] = "Use same-profile text search only with independent descriptive evidence; a different image provider requires explicit user authorization."
            out.setdefault("retry_disposition","stop_unchanged")
        if status in ("ok","partial","no_results"):
            out["note"] = "Provider matches are leads, not independently verified identity."
    if row.get("attachment_cleanup") == "ttl_pending":
        out["attachment_cleanup"] = "ttl_pending"
    # Preserve bounded meaningful warnings, not budgets, counters, internal IDs,
    # transport timings, routing metadata, or provider-specific raw payloads.
    if isinstance(row.get("warnings"), list):
        warnings = [x[:240] for x in row["warnings"] if isinstance(x, str) and x.strip()][:3]
        if warnings:
            out["warnings"] = warnings
    if out.get("retry_disposition") in ("suppressed","stop_unchanged"):
        out["failure_protocol"]="tethys-search-failure-v1"
        out["error_class"]=_failure_class(out)
    elif status=="invalid_request" or out.get("error")=="select_one_attachment":
        out["error_class"]="input"
    return out

class Tools:
    def __init__(self):
        self.citation = False
        self._legacy = _LegacyNativeTools()

    async def _run(self, operation, profile, context, **args):
        try:
            raw = await self._legacy.search_web(operation, profile=profile, **args, **context)
            result = _simple_result(raw, operation, profile)
        except Exception:
            result = {"status": "unavailable", "profile": profile, "error": "tool_unavailable",
                      "message": _SIMPLE_ERRORS["tool_unavailable"],
                      "failure_protocol":"tethys-search-failure-v1","retry_disposition":"stop_unchanged","error_class":"unknown_outcome"}
        return json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))

    async def search_web(self, query: str,
                         category: Literal["standard","wiki","git","tech","science","news","packages","community","onion"]="standard",
                         profile: Literal["standard","private","tor"]="standard",
                         __user__: dict=None, __metadata__: dict=None, __event_emitter__=None) -> str:
        """Search for relevant sources with a short, specific query. Use the appropriate category and requested profile; onion requires tor. Rephrase only when results miss the target; stop when evidence is sufficient."""
        return await self._run("search", profile, {"__user__": __user__, "__metadata__": __metadata__, "__event_emitter__": __event_emitter__},
                               query=query, category=category, max_results=8)

    async def lookup(self, query: str, profile: Literal["standard","private","tor"]="standard",
                     __user__: dict=None, __metadata__: dict=None, __event_emitter__=None) -> str:
        """Quick facts or definitions with source excerpts. Prefer this over broad search for simple factual questions. Do not repeat a lookup if its evidence answers the question. Keep the requested profile."""
        return await self._run("quick_lookup", profile, {"__user__": __user__, "__metadata__": __metadata__, "__event_emitter__": __event_emitter__},
                               query=query, category="standard", max_results=5)

    async def search_images(self, query: str, profile: Literal["standard","private","tor"]="standard",
                            __user__: dict=None, __metadata__: dict=None, __event_emitter__=None) -> str:
        """Find images and their source pages. Use the requested profile."""
        return await self._run("search", profile, {"__user__": __user__, "__metadata__": __metadata__, "__event_emitter__": __event_emitter__},
                               query=query, category="image", max_results=8)

    async def search_videos(self, query: str, profile: Literal["standard","private","tor"]="standard",
                            __user__: dict=None, __metadata__: dict=None, __event_emitter__=None) -> str:
        """Find indexed videos and source pages. Use the requested profile."""
        return await self._run("search", profile, {"__user__": __user__, "__metadata__": __metadata__, "__event_emitter__": __event_emitter__},
                               query=query, category="video", max_results=8)

    async def read_webpage(self, url: str, profile: Literal["standard","private","tor"]="standard",
                           offset: Optional[int]=None,
                           __user__: dict=None, __metadata__: dict=None, __event_emitter__=None) -> str:
        """Read a source when snippets are insufficient or a claim needs verification. Keep the original profile. Use next_offset only when more of the page is relevant; reuse evidence already retrieved."""
        return await self._run("fetch", profile, {"__user__": __user__, "__metadata__": __metadata__, "__event_emitter__": __event_emitter__},
                               url=url, mode="auto", max_chars=12000, offset=offset)

    async def read_pdf(self, attachment_index: Optional[int]=None,
                       __user__: dict=None, __metadata__: dict=None, __files__: list=None,
                       __messages__: list=None, __event_emitter__=None) -> str:
        """Read an attached PDF. Select a 1-based index only if several PDFs are attached."""
        return await self._run("pdf", "standard", {"__user__": __user__, "__metadata__": __metadata__, "__files__": __files__,
                               "__messages__": __messages__, "__event_emitter__": __event_emitter__},
                               attachment_index=attachment_index)

    async def reverse_image(self, kind: Literal["similar","artwork","anime_scene"]="similar",
                            profile: Literal["standard","private","tor"]="standard",
                            url: Optional[str]=None, attachment_index: Optional[int]=None,
                            fallback_query: Optional[str]=None,
                            __user__: dict=None, __metadata__: dict=None, __files__: list=None,
                            __messages__: list=None, __event_emitter__=None) -> str:
        """Search a user-selected image from this chat, including earlier turns, or an explicit public HTTPS image URL. Omit attachment_index first; if multiple images are found, select the intended 1-based index from attachments (newest turn first, user_turns_ago=0 is current). Never use 0, guess an index, or repeat unchanged errors. Ask if unclear. Use only one image source; keep the profile. Optional fallback_query is an independent factual text clue for one same-profile text search if visual providers fail; omit when no such clue is known."""
        mode = {"similar": "visual_similarity", "artwork": "artwork", "anime_scene": "anime_scene"}.get(kind)
        if mode is None:
            await _emit(__event_emitter__,"Tethys Search: invalid_request",True)
            return json.dumps({"status":"invalid_request","profile":profile,"error":"invalid_visual_mode",
                               "message":_SIMPLE_ERRORS["invalid_visual_mode"]})
        return await self._run("reverse_image", profile, {"__user__": __user__, "__metadata__": __metadata__, "__files__": __files__,
                               "__messages__": __messages__, "__event_emitter__": __event_emitter__},
                               mode=mode, url=url, attachment_index=attachment_index, max_results=5, __fallback_query__=fallback_query)

