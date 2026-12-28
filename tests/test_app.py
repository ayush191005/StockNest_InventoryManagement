import io
import os
import re
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing, contextmanager
from unittest.mock import patch
from pathlib import Path

# Configure before importing the application; no real data is used.
_TEST_ROOT = tempfile.TemporaryDirectory()
os.environ["SECRET_KEY"] = "test-only-not-a-production-secret-" * 2
os.environ["STOCKNEST_DB_PATH"] = str(Path(_TEST_ROOT.name) / "bootstrap.db")
os.environ["STOCKNEST_UPLOAD_DIR"] = str(Path(_TEST_ROOT.name) / "uploads")
os.environ["STOCKNEST_HTTPS"] = "0"

from PIL import Image
import app as stocknest

PASSWORD = "test-password-one"
NEW_PASSWORD = "test-password-two"


@contextmanager
def db_connection(path):
    # sqlite3.Connection's own context manager commits/rolls back but does not
    # close the handle. Close explicitly so Windows can remove test databases.
    with closing(sqlite3.connect(path)) as db, db:
        yield db


class StockNestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        stocknest.app.config.update(
            TESTING=True,
            DATABASE=str(Path(self.tmp.name) / "test.db"),
            UPLOAD_FOLDER=str(Path(self.tmp.name) / "uploads"),
        )
        stocknest.init_db()
        self.client = stocknest.app.test_client()

    def db(self):
        return db_connection(stocknest.app.config["DATABASE"])

    def csrf(self, client, path):
        response = client.get(path)
        self.assertEqual(response.status_code, 200)
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def post(self, client, path, data=None, csrf_path=None, **kwargs):
        data = dict(data or {})
        if csrf_path:
            data["csrf_token"] = self.csrf(client, csrf_path)
        else:
            with client.session_transaction() as sess:
                data["csrf_token"] = sess["_csrf"]
        return client.post(path, data=data, **kwargs)

    def signup(self, client, email="owner@example.test", password=PASSWORD):
        return self.post(client, "/signup", {
            "business_name": "Demo Store", "category": "Electronics", "email": email,
            "password": password, "confirm": password,
        }, csrf_path="/signup")

    def login(self, client, email="owner@example.test", password=PASSWORD, path="/login"):
        return self.post(client, path, {"email": email, "password": password}, csrf_path="/login")

    def owner(self):
        self.assertEqual(self.signup(self.client).status_code, 302)
        self.assertEqual(self.login(self.client).location, "/dashboard")
        self.csrf(self.client, "/product/add")

    def add(self, client, **overrides):
        data = {"name": "Keyboard", "description": "Stock item", "price": "100.25", "quantity": "5"}
        data.update(overrides)
        return self.post(client, "/product/add", data)

    def products(self):
        with self.db() as db:
            return db.execute("SELECT id,name,price,quantity,image FROM products ORDER BY id").fetchall()

    def test_public_pages_render(self):
        for path in ["/", "/about", "/services", "/login", "/signup", "/forgot-password"]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_signed_out_dashboard_redirects(self):
        self.assertEqual(self.client.get("/dashboard").location, "/login")

    def test_signup_login_hash_and_logout(self):
        self.owner()
        with self.db() as db:
            password_hash = db.execute("SELECT password_hash FROM users").fetchone()[0]
        self.assertNotEqual(password_hash, PASSWORD)
        self.assertTrue(stocknest.check_password_hash(password_hash, PASSWORD))
        self.assertEqual(self.client.get("/profile").status_code, 200)
        self.assertEqual(self.client.get("/logout").status_code, 405)
        self.assertEqual(self.post(self.client, "/logout").status_code, 302)
        self.assertEqual(self.client.get("/dashboard").location, "/login")

    def test_short_password_and_duplicate_email_are_rejected(self):
        self.assertEqual(self.signup(self.client, password="short").status_code, 200)
        self.assertEqual(self.signup(self.client).status_code, 302)
        self.assertEqual(self.signup(self.client).status_code, 200)
        with self.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM users").fetchone()[0], 1)

    def test_wrong_login_and_untrusted_redirect(self):
        self.signup(self.client)
        self.assertEqual(self.login(self.client, password="wrong").status_code, 200)
        result = self.login(self.client, path="/login?next=https://outside.example")
        self.assertEqual(result.location, "/dashboard")

    def test_csrf_missing_and_invalid(self):
        self.client.get("/signup")
        self.assertEqual(self.client.post("/signup").status_code, 400)
        self.assertEqual(self.client.post("/signup", data={"csrf_token": "wrong"}).status_code, 400)
        self.owner()
        self.assertEqual(self.client.post("/product/add").status_code, 400)
        self.assertEqual(self.client.post("/logout").status_code, 400)

    def test_add_search_adjust_edit_sold(self):
        self.owner()
        self.assertEqual(self.add(self.client).location, "/dashboard")
        pid = self.products()[0][0]
        self.assertIn(b"Keyboard", self.client.get("/dashboard?q=Key").data)
        self.assertNotIn(b"Keyboard", self.client.get("/dashboard?q=Monitor").data)
        response = self.post(self.client, f"/product/{pid}/adjust", {"action": "qty_inc"})
        self.assertEqual(response.json, {"price": 100.25, "quantity": 6})
        self.assertEqual(self.post(self.client, f"/product/{pid}/adjust", {"action": "unknown"}).status_code, 400)
        response = self.post(self.client, f"/product/{pid}/edit",
                             {"name": "Updated", "price": "90.50", "quantity": "3"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.products()[0][1:4], ("Updated", 90.5, 3))
        self.assertEqual(self.post(self.client, f"/product/{pid}/sold").status_code, 302)
        self.assertEqual(self.products(), [])

    def test_invalid_and_non_finite_values(self):
        self.owner()
        for values in [
            {"price": "-1"}, {"price": "nan"}, {"price": "inf"},
            {"price": "100000001"}, {"quantity": "-2"}, {"quantity": "1.5"},
            {"quantity": "1000001"}, {"name": ""},
        ]:
            with self.subTest(values=values):
                self.assertEqual(self.add(self.client, **values).status_code, 200)
        self.assertEqual(self.products(), [])
        self.add(self.client)
        pid = self.products()[0][0]
        result = self.post(self.client, f"/product/{pid}/edit",
                           {"name": "Keyboard", "price": "-5", "quantity": "-1"})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.products()[0][2:4], (100.25, 5))

    def test_adjust_never_goes_negative(self):
        self.owner()
        self.add(self.client, price="0", quantity="0")
        pid = self.products()[0][0]
        for action in ["qty_dec", "prc_dec"]:
            response = self.post(self.client, f"/product/{pid}/adjust", {"action": action})
            self.assertEqual(response.json, {"price": 0, "quantity": 0})

    def test_inventory_isolated_between_accounts(self):
        self.owner()
        self.add(self.client, name="Private Keyboard")
        pid = self.products()[0][0]
        other = stocknest.app.test_client()
        self.signup(other, "other@example.test")
        self.login(other, "other@example.test")
        self.csrf(other, "/product/add")
        self.assertNotIn(b"Private Keyboard", other.get("/dashboard").data)
        self.assertEqual(other.get(f"/product/{pid}/edit").status_code, 404)
        self.assertEqual(self.post(other, f"/product/{pid}/edit", {"name": "Tampered"}).status_code, 404)
        self.assertEqual(self.post(other, f"/product/{pid}/adjust", {"action": "qty_inc"}).status_code, 404)
        self.assertEqual(self.post(other, f"/product/{pid}/sold").status_code, 404)
        self.assertEqual(self.products()[0][1], "Private Keyboard")

    def test_csv_export_is_owner_scoped_and_sanitized(self):
        self.owner()
        self.add(self.client, name="=1+2", description="  @example", quantity="3")
        response = self.client.get("/inventory/export.csv")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/csv")
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertIn(b"'=1+2", response.data)
        self.assertIn(b"'@example", response.data)
        self.assertIn(b"100.25,3", response.data)
        other = stocknest.app.test_client()
        self.signup(other, "other@example.test")
        self.login(other, "other@example.test")
        self.assertNotIn(b"=1+2", other.get("/inventory/export.csv").data)

    def test_image_upload_validated_and_owner_only(self):
        self.owner()
        result = self.add(self.client, image=(io.BytesIO(b"<html>not an image"), "test.png"))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.products(), [])
        tiff = io.BytesIO()
        Image.new("RGB", (10, 10), "red").save(tiff, format="TIFF")
        tiff.seek(0)
        self.assertEqual(self.add(self.client, image=(tiff, "disguised.png")).status_code, 200)
        self.assertEqual(self.products(), [])
        img = io.BytesIO()
        Image.new("RGB", (10, 10), "red").save(img, format="PNG")
        img.seek(0)
        self.assertEqual(self.add(self.client, image=(img, "product.png")).status_code, 302)
        pid, _, _, _, filename = self.products()[0]
        self.assertTrue(filename.endswith(".png"))
        response = self.client.get(f"/product/{pid}/image")
        self.assertEqual(response.mimetype, "image/png")
        self.assertEqual(response.status_code, 200)
        response.close()
        self.assertEqual(self.client.get(f"/static/uploads/{filename}").status_code, 404)
        other = stocknest.app.test_client()
        self.signup(other, "other@example.test")
        self.login(other, "other@example.test")
        self.assertEqual(other.get(f"/product/{pid}/image").status_code, 404)
        self.assertEqual(self.post(self.client, f"/product/{pid}/sold").status_code, 302)
        self.assertFalse((Path(stocknest.app.config["UPLOAD_FOLDER"]) / filename).exists())

    def test_disabled_email_recovery_has_no_token(self):
        self.signup(self.client)
        with patch.dict(os.environ, {"SMTP_HOST": "", "STOCKNEST_PUBLIC_URL": ""}):
            page = self.client.get("/forgot-password")
            self.assertIn(b"Email recovery is not configured", page.data)
            self.csrf(self.client, "/login")
            self.post(self.client, "/forgot-password", {"email": "owner@example.test"})
        with self.db() as db:
            self.assertIsNone(db.execute("SELECT reset_token FROM users").fetchone()[0])

    def test_email_reset_hash_expiry_single_use_and_session_revocation(self):
        self.owner()
        other = stocknest.app.test_client()
        self.login(other)
        with patch.dict(os.environ, {"SMTP_HOST": "smtp.example.test", "SMTP_FROM": "no-reply@example.test",
                                     "STOCKNEST_PUBLIC_URL": "https://inventory.example.test"}):
            with patch.object(stocknest, "send_reset_email") as send:
                response = self.post(self.client, "/forgot-password", {"email": "owner@example.test"},
                                     csrf_path="/forgot-password")
                self.assertEqual(response.status_code, 302)
                send.assert_called_once()
                token = send.call_args.args[1]
                self.assertNotIn(token.encode(), response.data)
                self.post(self.client, "/forgot-password", {"email": "owner@example.test"})
                send.assert_called_once()
        with self.db() as db:
            stored, expires = db.execute("SELECT reset_token,reset_expires_at FROM users").fetchone()
        self.assertEqual(stored, stocknest.token_digest(token))
        self.assertNotEqual(stored, token)
        self.assertGreater(expires, int(time.time()))
        reset = f"/reset-password?token={token}"
        response = self.post(self.client, reset, {"password": NEW_PASSWORD, "confirm": NEW_PASSWORD}, csrf_path=reset)
        self.assertEqual(response.location, "/login")
        self.assertEqual(self.client.get(reset).location, "/forgot-password")
        self.assertEqual(other.get("/dashboard").location, "/login")
        self.assertEqual(self.login(self.client, password=NEW_PASSWORD).location, "/dashboard")

    def test_expired_reset_link_is_rejected(self):
        self.signup(self.client)
        with self.db() as db:
            db.execute("UPDATE users SET reset_token=?,reset_expires_at=?", (stocknest.token_digest("expired"), 1))
        self.assertEqual(self.client.get("/reset-password?token=expired").location, "/forgot-password")

    def test_change_password_requires_current_password(self):
        self.owner()
        wrong = self.post(self.client, "/change-password",
                          {"current_password": "wrong", "password": NEW_PASSWORD, "confirm": NEW_PASSWORD},
                          csrf_path="/change-password")
        self.assertEqual(wrong.status_code, 200)
        result = self.post(self.client, "/change-password",
                           {"current_password": PASSWORD, "password": NEW_PASSWORD, "confirm": NEW_PASSWORD})
        self.assertEqual(result.location, "/login")
        self.assertEqual(self.login(self.client, password=NEW_PASSWORD).location, "/dashboard")

    def test_cli_recovery(self):
        self.signup(self.client)
        result = stocknest.app.test_cli_runner().invoke(args=[
            "reset-user-password", "owner@example.test"], input=NEW_PASSWORD + "\n" + NEW_PASSWORD + "\n")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.login(self.client, password=NEW_PASSWORD).location, "/dashboard")

    def test_legacy_schema_migration_invalidates_old_reset(self):
        old_db = Path(self.tmp.name) / "legacy.db"
        with db_connection(old_db) as db:
            db.execute("""CREATE TABLE users (id INTEGER PRIMARY KEY, business_name TEXT NOT NULL,
                category TEXT NOT NULL, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
                reset_token TEXT, created_at TEXT)""")
            db.execute("INSERT INTO users VALUES(1,'Old','Other','old@example.test','hash','old-token','2026')")
        stocknest.app.config["DATABASE"] = str(old_db)
        stocknest.init_db()
        stocknest.init_db()  # idempotent
        with db_connection(old_db) as db:
            row = db.execute("SELECT business_name,reset_token,reset_expires_at,auth_version FROM users").fetchone()
        self.assertEqual(row, ("Old", None, None, 0))

    def test_security_headers(self):
        response = self.client.get("/login")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
        self.assertEqual(response.headers["Cache-Control"], "no-store")


if __name__ == "__main__":
    unittest.main()
