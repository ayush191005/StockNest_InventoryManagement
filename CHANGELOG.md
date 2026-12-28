# Changelog

## Unreleased

- Add MIT license, contributor and security guidance, issue templates and automated CI.
- Remove the predictable development session secret and default debug/network exposure.
- Protect state-changing operations with CSRF checks; remove untrusted login redirects.
- Replace simulated password reset with opt-in email recovery using hashed, expiring single-use tokens; add authenticated password change and trusted console recovery.
- Revoke previous sessions on password changes, and migrate legacy user records.
- Validate inventory amounts and uploaded images; restrict product images to their owner.
- Add per-account CSV export with spreadsheet-formula injection mitigation.
- Add isolated regression tests and upgrade/deployment documentation.

## Initial implementation

- Account registration, login, product inventory dashboard and product management using Flask, SQLite and vanilla JavaScript.
