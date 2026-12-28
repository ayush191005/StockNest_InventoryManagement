# Security policy

StockNest is an early-stage self-hosted application. Security fixes target the current main branch and the next maintained release; historic snapshots should not be deployed.

## Report a vulnerability privately

Use [GitHub private vulnerability reporting](https://github.com/ayush191005/StockNest_InventoryManagement/security/advisories/new) if enabled. If it is unavailable, contact the repository maintainer privately via their [GitHub profile](https://github.com/ayush191005) to coordinate a secure channel before sharing sensitive details.

Include the affected version or commit, an explanation of the issue, reproduction steps using a test instance, and the potential impact. Do not include secrets, personal data, or testing against systems you do not own or have authorization to test. Please avoid public disclosure until the maintainer has had a reasonable opportunity to investigate and coordinate a fix.

## Secure operation

Generate a unique session secret, put production behind HTTPS, enable secure cookies, store databases and uploads outside any public web root, configure reverse-proxy rate limiting, and keep dependencies and backups up to date. Do not reuse the historical development key. Optional email recovery must be configured and verified before use. See the README and upgrade guide for details.

This is not a guarantee of security or an independently audited application.
