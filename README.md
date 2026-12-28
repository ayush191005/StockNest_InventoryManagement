# StockNest

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![CI](https://github.com/ayush191005/StockNest_InventoryManagement/actions/workflows/ci.yml/badge.svg)](https://github.com/ayush191005/StockNest_InventoryManagement/actions/workflows/ci.yml)

**A lightweight, self-hosted inventory manager for small shops, independent sellers and learning projects.**

StockNest brings product records, prices, stock levels, images and low-stock indicators into one dashboard. It runs on Flask and SQLite, with no subscription or external database required. The codebase is intentionally approachable for Python and web developers.

## Features

- Separate business accounts with password hashing and account-scoped inventory.
- Product creation, editing, search, quantity and price adjustments, and a sold/removal action.
- Dashboard totals, inventory value in INR, units and low-stock indicators (five units or fewer).
- Validated product image uploads; images are available only to their owner.
- Download the complete owned inventory as CSV for spreadsheets or reporting.
- Session-based login, CSRF-protected mutations, password changes and optional email recovery.
- Responsive HTML/CSS/JavaScript interface; no JavaScript build system.

StockNest is intended for small, single-instance deployments. It is not an accounting, tax, ERP, or distributed warehouse platform. The sold action currently removes a product rather than recording a sales transaction.

## Quick start

**Requirements:** Python 3.12 or 3.13, SQLite 3.35+ (included with supported Python builds), and Git.

```bash
git clone https://github.com/ayush191005/StockNest_InventoryManagement.git
cd StockNest_InventoryManagement
python -m venv .venv
```

Activate the virtual environment.

- macOS / Linux: `source .venv/bin/activate`
- Windows PowerShell: `.venv\Scripts\Activate.ps1`

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Generate a unique session secret and start the development server. On macOS / Linux:

```bash
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
python app.py
```

On Windows PowerShell:

```powershell
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"
python app.py
```

Open **http://127.0.0.1:5000**, create an account and add your first product. There is no preconfigured login or sample password. For a persistent installation, save the generated secret in your private environment configuration and reuse it on restart. A new key invalidates existing login sessions.

## Configuration

Set environment variables in your shell or deployment platform (the application does not automatically load a dotenv file when run with `python app.py`). See [`.env.example`](.env.example).

| Setting | Default / required | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | Required (random, at least 32 characters) | Session signing; never commit it |
| `STOCKNEST_DB_PATH` | `stocknest.db` | Persistent SQLite database |
| `STOCKNEST_UPLOAD_DIR` | `instance/uploads` | Private product-image directory |
| `STOCKNEST_HTTPS` | `0` | Set to `1` behind HTTPS for secure cookies |
| `STOCKNEST_HOST` | `127.0.0.1` | Local development server address |
| `PORT` | `5000` | Local development server port |

### Password recovery

A signed-in user can change their password from Profile. Email recovery is **disabled by default**; the application never displays reset tokens to the requester.

To enable email recovery, configure `STOCKNEST_PUBLIC_URL` (an HTTPS origin, e.g. `https://inventory.example.com`), `SMTP_HOST`, `SMTP_FROM`, `SMTP_PORT` (default 587), and `SMTP_USERNAME` / `SMTP_PASSWORD` as required by your provider. SMTP uses STARTTLS with certificate verification. Reset links expire after 30 minutes, are single-use, and reset actions revoke old sessions. Verify end-to-end email delivery before enabling recovery for real users.

If email recovery is disabled, a trusted server operator can recover an account from the server console:

```bash
flask --app app reset-user-password user@example.com
```

The command prompts for a new password. Verify the account owner's identity before running it.

## Deployment

The development server binds to localhost and runs without debug mode. For a network-facing Linux deployment, use a WSGI server behind an HTTPS reverse proxy:

```bash
# Set a persistent random SECRET_KEY and STOCKNEST_HTTPS=1 first.
gunicorn --workers 2 --bind 127.0.0.1:8000 app:app
```

Configure the proxy to terminate HTTPS, limit request rates (particularly login, signup and password reset), avoid logging reset link query strings, restrict public signup if appropriate, and never serve the database or upload directories directly. Keep a single shared SQLite database and private upload directory on persistent storage; back them up regularly. StockNest has not been independently security-audited and is not yet hardened for high-volume multi-node deployment.

### Upgrading an existing installation

Back up the old database and uploads before starting the new version. Read [the upgrade guide](docs/UPGRADING.md) for schema changes, the required secret and the upload migration. Existing password hashes are retained; old sessions and reset links must be discarded.

## Project structure

```text
app.py                  Application, routes and database initialization
templates/              Jinja templates
static/                 CSS and JavaScript
tests/                  Isolated integration and regression tests
docs/                   Maintenance and upgrade guidance
.github/                Workflows, issue and pull request templates
requirements.txt        Pinned direct runtime dependencies
```

## Tests

```bash
python -m unittest discover -s tests -v
python -m pip check
```

Tests create temporary databases and upload directories. They exercise account registration/login, CSRF, ownership boundaries, price/quantity validation, product operations, private images, CSV export, password recovery, and legacy schema migration. SMTP delivery is mocked in tests; no real email is sent.

## Roadmap

- Record stock movement and sales history instead of deleting sold products.
- CSV import with preview, validation and duplicate handling.
- Configurable currency and low-stock thresholds.
- Barcode lookup and accessibility improvements.
- Evaluate stronger login throttling and operational controls for broader deployments.

These are planned improvements, not currently supported features. Feedback and well-scoped pull requests are welcome.

## Contributing and security

- [Contributing guide](CONTRIBUTING.md)
- [Security policy](SECURITY.md) — please report vulnerabilities privately.
- [Dependency audit notes](docs/DEPENDENCIES.md) — known advisory and upgrade plan.
- [Changelog](CHANGELOG.md)

## License

MIT — see [LICENSE](LICENSE). Third-party packages and services retain their own licenses. The UI requests Google Fonts when available and uses system-font fallbacks offline.

Maintained by [Ayush Kamdar](https://github.com/ayush191005).
