# Tethys Search

Personal metasearch for the family and Yuki. The owner defines priorities; Yuki is a trusted maintainer and may work autonomously. Use the existing code and live system to understand problems. Implement first when the cause is clear; choose useful, focused tests as needed. No mandatory checkpoint chain, exact historical CI gate, repeated operator approval or documentation ceremony. Git history and a single deployment backup are the recovery points.

- Preserve the user's explicit Standard / Private (VPS) / Tor selection, including IPv4-only routing. Never silently reroute a private request to Standard. Keep credentials, private addresses and personal payloads out of public Git.
- Keep the family UI native to SearXNG and the AI interface compact. No extra LLM, mandatory paid API or extra server by default.
- Prefer readable errors over generic failures; preserve actual network/authentication protections and fix root causes rather than masking them.
- Use README.md for architecture and deployment. Older commits retain the historical migrations and evidence; they are not instructions or prerequisites for new development.
