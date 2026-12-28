# Contributing to StockNest

Thanks for considering a contribution. StockNest aims to stay understandable, self-hostable and useful for small inventory workflows.

## Getting started

1. Read the README and follow the local setup instructions (use your own test secret).
2. Find an existing issue or create a proposal before working on large changes.
3. Fork the repository and create a descriptive branch from `main`.
4. Make a focused change. Use only synthetic data in fixtures, screenshots or examples.
5. Run `python -m unittest discover -s tests -v` and `python -m pip check`.
6. For features affecting the web interface, manually verify the changed flow on desktop and mobile.
7. Open a pull request describing the problem, approach, validation, and any migration or configuration implications.

## Standards

Prefer existing Flask/Jinja conventions, small functions, parameterized SQL and clear user-facing errors. Keep all inventory operations scoped to the authenticated owner. Every mutation must be CSRF-protected and covered by a regression test when practical. Never commit secrets, real customer data, databases or uploaded documents.

For behavior changes update documentation and add tests. Avoid unrelated formatting changes and new dependencies without a clear need.

The project welcomes respectful collaboration. Harassment, personal attacks and disclosure of others' private information are not acceptable. Maintainers may remove disruptive content and close contributions that do not meet these standards.

By submitting a contribution, you agree that your contribution can be distributed under the project's MIT license. Only submit material you have permission to license.

**Security reports:** follow [SECURITY.md](SECURITY.md), not public issue templates.
