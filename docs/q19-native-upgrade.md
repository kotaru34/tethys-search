# Native Q19 upgrade candidate, existing tool only

Core relay authorization verified; initial sudo probe denied. Do not claim a live upgrade.
The reviewed host script reconstructs the exact prior C008OW2 source
(b7003c134e6ac0da90e993f277ce5267d166c4cd), refuses unknown edits,
loads current candidate through real Open WebUI v0.13.4 loader and checks
one search_web with 18 fields and new categories/artwork. It uses existing
client config and public synthetic smoke before apply. With a row lock,
the exact pinned upstream history writer changes only existing Tethys
Search content, derived meta and specs. Owner, name, creation, active
state and access grants are compared; valves are not written. Local
0600 exclusive backup retains previous source/specs/meta, no published
private identifiers or content. Rollback refuses changed source or ACL.
No Open WebUI restart, model configuration, credential exchange, or
unrelated tool mutation. v0.13.4 cache checks DB content on subsequent
calls. No production mutation before CI and actual Core preflight.
CI covers private backup and actual upstream schema conversion, not the
real live database transaction; actual chat acceptance remains separate.

## Q19OW retry: observed live source differs from expected single pin
Core v0.13.4 confirmed. The first inspection stopped before any database mutation because the installed tool source did not match the assumed old revision. The retry computes exact deterministic source hashes of the bounded reviewed repository history (up to 40 source-changing commits, plus the old pin); only final-newline variants and exact upstream import replacement are permitted. It reports the matching revision without exporting tool source. If no match, it still refuses overwrite. No semantic/AST equivalence or arbitrary edited code is accepted. Rollback validates the original backed-up source against the same historical catalogue.
