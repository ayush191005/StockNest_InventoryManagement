# Upgrade guide

This release candidate changes session management, reset tokens, and product-image access. Test against a copy before touching a real installation.

1. Stop old application processes. Back up the SQLite database (including any WAL/SHM state if applicable, or use SQLite's backup API) and upload directory.
2. Install the new Python dependencies in a fresh virtual environment. Set `SECRET_KEY` to a new cryptographically random value (at least 32 characters); never reuse the documented historical development key. Existing browser sessions will be invalidated.
3. Keep the original database location or set `STOCKNEST_DB_PATH` to its absolute path. Startup adds missing `reset_expires_at` and `auth_version` columns and clears legacy reset tokens. It does not intentionally remove accounts or products.
4. If the old installation has images under `static/uploads/`, copy the files into a private directory, such as `instance/uploads/`. Keep original filenames because product records refer to them. Configure `STOCKNEST_UPLOAD_DIR` if using a custom directory. After verifying authenticated access, remove the copies from the old publicly served static path. Never configure a public web-root directory as the upload directory.
5. Start the new version in an isolated environment, sign in, check familiar inventory data and images, and verify add/edit/adjust/export operations.
6. Only after the checks succeed, restart the real service behind HTTPS with `STOCKNEST_HTTPS=1`, appropriate rate limits and persistent storage. If you will use email recovery, verify a real reset email using a test account.
7. Keep the backup until the deployment has been verified. If you must roll back, stop new processes and restore the matching pre-upgrade database and images. Do not run the old version on a public endpoint with its known insecure defaults.

Existing passwords shorter than the new 12-character minimum can still be used to sign in (subject to the 128-character input cap); new and changed passwords must satisfy the new policy. If needed, the trusted server-operator recovery command is documented in the README.
