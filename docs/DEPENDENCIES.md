# Dependency audit notes

Audit date: 2026-12-28.

A local `pip-audit -r requirements.txt` run identified **one known advisory**, CVE-2026-137940 / [GHSA-rr9w-vmjp-9cg9](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9), in Pillow 13.0.0. The upstream advisory identifies 13.1.0 as fixed; that version was not available from the package index checked during this audit.

The affected ImageMath arithmetic is not used by StockNest. Uploads restrict the decoder to PNG, JPEG, GIF and WebP, reject other formats and overly large images, and re-encode pixels rather than serving the original uploaded bytes. These measures reduce exposure to this specific issue; they are not a claim that image handling or the entire dependency tree is vulnerability-free.

**Maintenance action:** upgrade Pillow to a patched available version, rerun the regression tests and full dependency audit, and update this note. Do not treat the old audit as a clean result. For security-sensitive deployments, review the dependency risk and any newer advisories before exposing the application publicly.

Direct runtime dependencies are pinned in `requirements.txt`. To repeat the dependency audit, install `pip-audit` into a separate development environment and run `pip-audit -r requirements.txt`. Dependabot is configured to propose dependency updates. Review update PRs and test them rather than merging automatically.
