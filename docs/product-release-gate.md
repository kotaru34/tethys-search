# C003–C008 exact release gate

Each ordinary workflow has its own file triggers. That can leave a new HEAD without an exact-pin result for an unchanged layer. This explicit gate reuses the six existing CI workflows in parallel on a single revision: Offline, Evidence (real isolated systemd/TLS), Quality (pinned SearXNG), Native Open WebUI schema/build, Chromium UI and fallback Yuki toolkit. It requires all six to succeed before the final result job. No deployment credentials, environment or guest access. Changes to this note on the product branch trigger the gate; normal feature development can keep narrower path-based triggers. For every intended deployment candidate, require the full gate on the exact commit, not a combination of older runs. C009/C010 remain outside this gate.

## First run

Requested after the combined internal thumbnail runtime and Gateway dispatcher, fixed-public trial, and updated native smoke. The native image proxy HTTP route is still disabled. Native registry updater integration, live Search migration, CSE/Lens observations, authenticated live browser, external router acceptance and full thumbnail transport remain pending. A green gate establishes CI evidence only.
