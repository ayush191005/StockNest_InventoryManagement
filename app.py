"""StockNest — self-hosted Flask and SQLite inventory management."""

import csv
import hashlib
import io
import math
import os
import secrets
import smtplib
import sqlite3
import ssl
import time
import uuid
from email.message import EmailMessage
from functools import wraps
from pathlib import Path
from urllib.parse import urlsplit

import click
from flask import (
    Flask, Response, abort, flash, g, jsonify, redirect, render_template, request,
    send_from_directory, session, url_for,
)
from PIL import Image, UnidentifiedImageError
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__)
secret = os.environ.get("SECRET_KEY", "")
if len(secret) < 32:
    raise RuntimeError("Set SECRET_KEY to a random value of at least 32 characters.")

app.config.update(
    SECRET_KEY=secret,
    DATABASE=os.environ.get("STOCKNEST_DB_PATH", str(BASE_DIR / "stocknest.db")),
    UPLOAD_FOLDER=os.environ.get("STOCKNEST_UPLOAD_DIR", str(BASE_DIR / "instance" / "uploads")),
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("STOCKNEST_HTTPS", "0") == "1",
)
MAX_PRICE = 100_000_000
MAX_QUANTITY = 1_000_000
RESET_TTL = 30 * 60
RESET_COOLDOWN = 5 * 60
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128


def connect_db():
    db = sqlite3.connect(app.config["DATABASE"], timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def get_db():
    if "_database" not in g:
        g._database = connect_db()
    return g._database


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("_database", None)
    if db is not None:
        db.close()


def init_db():
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    db = connect_db()
    try:
        # Serialize schema changes when several WSGI workers start together.
        db.execute("BEGIN IMMEDIATE")
        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                business_name TEXT NOT NULL,
                category TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                reset_token TEXT,
                reset_expires_at INTEGER,
                auth_version INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        columns = {row["name"] for row in db.execute("PRAGMA table_info(users)")}
        if "reset_expires_at" not in columns:
            db.execute("ALTER TABLE users ADD COLUMN reset_expires_at INTEGER")
            db.execute("UPDATE users SET reset_token=NULL")
        if "auth_version" not in columns:
            db.execute("ALTER TABLE users ADD COLUMN auth_version INTEGER NOT NULL DEFAULT 0")
        db.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                name TEXT NOT NULL,
                description TEXT,
                image TEXT,
                price REAL NOT NULL DEFAULT 0,
                quantity INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS products_user_idx ON products(user_id)")
        db.commit()
    finally:
        db.close()


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def protect_requests():
    # Do not serve legacy uploads from an unauthenticated static URL.
    if request.endpoint == "static" and (
        request.view_args.get("filename", "").replace("\\", "/").startswith("uploads/")
    ):
        abort(404)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        expected = session.get("_csrf", "")
        supplied = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
        if not expected or not supplied or not secrets.compare_digest(
            expected.encode("utf-8"), supplied.encode("utf-8")
        ):
            abort(400, "Missing or invalid CSRF token. Reload the page and try again.")


@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if "user_id" in session or request.endpoint in {
        "login", "signup", "forgot_password", "reset_password", "logout", "change_password",
        "product_image",
    }:
        response.headers["Cache-Control"] = "no-store"
    return response


def current_user():
    if "user_id" not in session:
        return None
    row = get_db().execute(
        "SELECT id,business_name,category,email,auth_version,created_at FROM users WHERE id=?",
        (session["user_id"],),
    ).fetchone()
    if row is None or session.get("auth_version") != row["auth_version"]:
        session.clear()
        return None
    return dict(row)


@app.context_processor
def inject_user():
    return {"current_user": current_user()}


def login_required(view):
    @wraps(view)
    def decorated(*args, **kwargs):
        if current_user() is None:
            flash("Please log in to access your dashboard.", "info")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return decorated


def password_error(password, confirmation):
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        return f"Password must be {MIN_PASSWORD_LENGTH}–{MAX_PASSWORD_LENGTH} characters."
    if password != confirmation:
        return "Passwords do not match."
    return None


def update_password(db, user_id, password):
    db.execute(
        """UPDATE users SET password_hash=?,reset_token=NULL,reset_expires_at=NULL,
           auth_version=auth_version+1 WHERE id=?""",
        (generate_password_hash(password), user_id),
    )


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/services")
def services():
    return render_template("services.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user():
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        bn = request.form.get("business_name", "").strip()
        cat = request.form.get("category", "").strip()
        em = request.form.get("email", "").strip().lower()
        pw = request.form.get("password", "")
        err = password_error(pw, request.form.get("confirm", ""))
        errors = []
        if not 1 <= len(bn) <= 120:
            errors.append("Business name must be 1–120 characters.")
        if not 1 <= len(cat) <= 120:
            errors.append("Business category must be 1–120 characters.")
        if len(em) > 254 or em.count("@") != 1 or any(c.isspace() for c in em) or not all(em.split("@")):
            errors.append("Valid email required.")
        if err:
            errors.append(err)
        db = get_db()
        if not errors:
            try:
                db.execute(
                    "INSERT INTO users (business_name,category,email,password_hash) VALUES(?,?,?,?)",
                    (bn, cat, em, generate_password_hash(pw)),
                )
                db.commit()
                flash("Account created! Please log in.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                db.rollback()
                errors.append("Unable to create account with that email.")
        for error in errors:
            flash(error, "error")
        # Never pass submitted passwords back to the template.
        return render_template("signup.html", form={"business_name": bn, "category": cat, "email": em})
    return render_template("signup.html", form={})


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        em = request.form.get("email", "").strip().lower()
        pw = request.form.get("password", "")
        row = get_db().execute("SELECT * FROM users WHERE email=?", (em,)).fetchone()
        if row and len(pw) <= MAX_PASSWORD_LENGTH and check_password_hash(row["password_hash"], pw):
            session.clear()
            session["user_id"] = row["id"]
            session["auth_version"] = row["auth_version"]
            flash("Welcome back!", "success")
            # Never redirect to an untrusted request parameter.
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    flash("You've been logged out.", "info")
    return redirect(url_for("index"))


def reset_base_url():
    url = os.environ.get("STOCKNEST_PUBLIC_URL", "").rstrip("/")
    try:
        parts = urlsplit(url)
        if parts.scheme == "https" and parts.hostname and not (
            parts.username or parts.password or parts.path or parts.query or parts.fragment
        ):
            return url
    except ValueError:
        pass
    return None


def email_reset_enabled():
    return bool(reset_base_url() and os.environ.get("SMTP_HOST") and os.environ.get("SMTP_FROM"))


def send_reset_email(recipient, token):
    # The origin comes from operator configuration, never the request Host.
    link = reset_base_url() + url_for("reset_password", token=token)
    msg = EmailMessage()
    msg["Subject"] = "StockNest password reset"
    msg["From"] = os.environ["SMTP_FROM"]
    msg["To"] = recipient
    msg.set_content(
        f"A password reset was requested for your StockNest account. "
        f"This link expires in 30 minutes:\n\n{link}\n\n"
        "If you did not request this, ignore this email."
    )
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587")), timeout=10) as smtp:
        smtp.ehlo()
        smtp.starttls(context=ssl.create_default_context())
        smtp.ehlo()
        username = os.environ.get("SMTP_USERNAME")
        if username:
            smtp.login(username, os.environ["SMTP_PASSWORD"])
        smtp.send_message(msg)


def token_digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    enabled = email_reset_enabled()
    if request.method == "POST" and enabled:
        em = request.form.get("email", "").strip().lower()
        db = get_db()
        now = int(time.time())
        row = db.execute(
            "SELECT id FROM users WHERE email=?", (em,)
        ).fetchone()
        if row:
            token = secrets.token_urlsafe(32)
            digest = token_digest(token)
            updated = db.execute(
                """UPDATE users SET reset_token=?,reset_expires_at=? WHERE id=?
                   AND (reset_expires_at IS NULL OR reset_expires_at <= ?)""",
                (digest, now + RESET_TTL, row["id"], now + RESET_TTL - RESET_COOLDOWN),
            )
            db.commit()
            if updated.rowcount:
                try:
                    send_reset_email(em, token)
                except (OSError, smtplib.SMTPException, ValueError, KeyError):
                    # Avoid leaking either the token or the recipient in logs or responses.
                    app.logger.warning("Password reset email delivery failed.")
                    db.execute(
                        "UPDATE users SET reset_token=NULL,reset_expires_at=NULL WHERE id=? AND reset_token=?",
                        (row["id"], digest),
                    )
                    db.commit()
        flash("If an account exists, a reset email may arrive shortly.", "info")
        return redirect(url_for("forgot_password"))
    return render_template("forgot_password.html", email_enabled=enabled)


@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    token = request.args.get("token", "")
    if not token or len(token) > 128:
        flash("Invalid or expired reset link.", "error")
        return redirect(url_for("forgot_password"))
    digest = token_digest(token)
    db = get_db()
    now = int(time.time())
    row = db.execute(
        "SELECT id FROM users WHERE reset_token=? AND reset_expires_at>?",
        (digest, now),
    ).fetchone()
    if not row:
        flash("Invalid or expired reset link.", "error")
        return redirect(url_for("forgot_password"))
    if request.method == "POST":
        pw = request.form.get("password", "")
        error = password_error(pw, request.form.get("confirm", ""))
        if error:
            flash(error, "error")
        else:
            # Consume the token atomically so concurrent reset attempts cannot reuse it.
            updated = db.execute(
                """UPDATE users SET password_hash=?,reset_token=NULL,reset_expires_at=NULL,
                   auth_version=auth_version+1 WHERE id=? AND reset_token=? AND reset_expires_at>?""",
                (generate_password_hash(pw), row["id"], digest, int(time.time())),
            )
            db.commit()
            if updated.rowcount:
                session.clear()
                flash("Password reset. Please log in again.", "success")
                return redirect(url_for("login"))
            flash("Invalid or expired reset link.", "error")
            return redirect(url_for("forgot_password"))
    return render_template("reset_password.html", token=token, changing=False)


@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    user = current_user()
    if request.method == "POST":
        db = get_db()
        row = db.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
        old = request.form.get("current_password", "")
        pw = request.form.get("password", "")
        error = password_error(pw, request.form.get("confirm", ""))
        if len(old) > MAX_PASSWORD_LENGTH or not check_password_hash(row["password_hash"], old):
            flash("Current password is incorrect.", "error")
        elif error:
            flash(error, "error")
        else:
            update_password(db, user["id"], pw)
            db.commit()
            session.clear()
            flash("Password changed. Please log in again.", "success")
            return redirect(url_for("login"))
    return render_template("reset_password.html", changing=True)


@app.cli.command("reset-user-password")
@click.argument("email")
@click.password_option()
def reset_user_password(email, password):
    """Recover an account from a trusted server console."""
    error = password_error(password, password)
    if error:
        raise click.ClickException(error)
    db = get_db()
    row = db.execute("SELECT id FROM users WHERE email=?", (email.strip().lower(),)).fetchone()
    if not row:
        raise click.ClickException("Account not found.")
    update_password(db, row["id"], password)
    db.commit()
    click.echo("Password updated; existing sessions and reset links invalidated.")


def product_input():
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()
    if not 1 <= len(name) <= 200 or len(description) > 2000:
        raise ValueError("Product name must be 1–200 characters and description at most 2,000.")
    try:
        price = float(request.form.get("price", "0"))
        qty = int(request.form.get("quantity", "0"))
    except (ValueError, OverflowError):
        raise ValueError("Invalid price or quantity.") from None
    if not math.isfinite(price) or not 0 <= price <= MAX_PRICE:
        raise ValueError("Price must be finite and between 0 and 100,000,000.")
    if not 0 <= qty <= MAX_QUANTITY:
        raise ValueError("Quantity must be between 0 and 1,000,000.")
    return name, description, round(price, 2), qty


def store_image():
    file = request.files.get("image")
    if not file or not file.filename:
        return None
    name = f"{uuid.uuid4().hex}.png"
    target = Path(app.config["UPLOAD_FOLDER"]) / name
    try:
        # Restrict decoders before opening untrusted input; do not use PIL.ImageMath.
        with Image.open(file.stream, formats=["PNG", "JPEG", "GIF", "WEBP"]) as image:
            if image.format not in {"PNG", "JPEG", "GIF", "WEBP"} or image.width * image.height > 12_000_000:
                raise ValueError("Unsupported image or image dimensions too large.")
            image.thumbnail((1200, 1200))
            # Re-encode pixels rather than serving arbitrary uploaded bytes.
            image.convert("RGBA").save(target, format="PNG")
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError):
        target.unlink(missing_ok=True)
        raise ValueError("Upload a valid PNG, JPEG, GIF or WebP image (max 5 MB / 12 MP).") from None
    return name


def remove_image(name):
    if name and Path(name).name == name:
        try:
            (Path(app.config["UPLOAD_FOLDER"]) / name).unlink(missing_ok=True)
        except OSError:
            app.logger.warning("Unable to remove an unused product image.")


@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    query = request.args.get("q", "").strip()[:200]
    db = get_db()
    rows = db.execute(
        "SELECT * FROM products WHERE user_id=? AND name LIKE ? ORDER BY created_at DESC, id DESC",
        (user["id"], f"%{query}%"),
    ).fetchall()
    products = [dict(row) for row in rows]
    return render_template(
        "dashboard.html", products=products, query=query, user=user,
        total_qty=sum(p["quantity"] for p in products),
        total_val=sum(p["price"] * p["quantity"] for p in products),
        low_stock_count=sum(p["quantity"] <= 5 for p in products),
    )


def csv_text(value):
    """Prevent spreadsheet programs from treating user-entered text as formulas."""
    value = value or ""
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@app.get("/inventory/export.csv")
@login_required
def export_inventory():
    rows = get_db().execute(
        "SELECT name,description,price,quantity FROM products WHERE user_id=? ORDER BY id",
        (current_user()["id"],),
    )
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["Name", "Description", "Unit price (INR)", "Quantity"])
    for row in rows:
        writer.writerow([csv_text(row["name"]), csv_text(row["description"]),
                         f'{row["price"]:.2f}', row["quantity"]])
    return Response(
        buffer.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": 'attachment; filename="stocknest-inventory.csv"'},
    )


@app.get("/product/<int:pid>/image")
@login_required
def product_image(pid):
    row = get_db().execute(
        "SELECT image FROM products WHERE id=? AND user_id=?", (pid, current_user()["id"])
    ).fetchone()
    if not row or not row["image"]:
        abort(404)
    return send_from_directory(app.config["UPLOAD_FOLDER"], row["image"])


@app.route("/product/add", methods=["GET", "POST"])
@login_required
def add_product():
    if request.method == "POST":
        try:
            name, desc, price, qty = product_input()
            image = store_image()
        except ValueError as exc:
            flash(str(exc), "error")
            return render_template("add_product.html", form=request.form)
        db = get_db()
        try:
            db.execute(
                "INSERT INTO products (user_id,name,description,price,quantity,image) VALUES(?,?,?,?,?,?)",
                (current_user()["id"], name, desc, price, qty, image),
            )
            db.commit()
        except sqlite3.Error:
            db.rollback()
            remove_image(image)
            raise
        flash(f"'{name}' added to inventory!", "success")
        return redirect(url_for("dashboard"))
    return render_template("add_product.html", form={})


@app.post("/product/<int:pid>/adjust")
@login_required
def adjust_product(pid):
    user = current_user()
    db = get_db()
    action = request.form.get("action")
    updates = {
        "qty_inc": ("quantity=MIN(quantity+1,?)", MAX_QUANTITY),
        "qty_dec": ("quantity=MAX(quantity-1,?)", 0),
        "prc_inc": ("price=MIN(ROUND(price+1,2),?)", MAX_PRICE),
        "prc_dec": ("price=MAX(ROUND(price-1,2),?)", 0),
    }
    if action not in updates:
        return jsonify(error="Invalid action"), 400
    expression, limit = updates[action]
    # The SQL fragment is selected only from the constant allowlist above.
    changed = db.execute(
        f"UPDATE products SET {expression} WHERE id=? AND user_id=?", (limit, pid, user["id"])
    )
    if not changed.rowcount:
        db.rollback()
        return jsonify(error="Not found"), 404
    row = db.execute("SELECT quantity,price FROM products WHERE id=? AND user_id=?",
                     (pid, user["id"])).fetchone()
    db.commit()
    return jsonify(quantity=row["quantity"], price=row["price"])


@app.post("/product/<int:pid>/sold")
@login_required
def sold_product(pid):
    db = get_db()
    row = db.execute(
        "DELETE FROM products WHERE id=? AND user_id=? RETURNING name,image",
        (pid, current_user()["id"]),
    ).fetchone()
    db.commit()
    if not row:
        abort(404)
    remove_image(row["image"])
    flash(f"'{row['name']}' marked as sold and removed.", "success")
    return redirect(url_for("dashboard"))


@app.route("/product/<int:pid>/edit", methods=["GET", "POST"])
@login_required
def edit_product(pid):
    user = current_user()
    db = get_db()
    row = db.execute("SELECT * FROM products WHERE id=? AND user_id=?", (pid, user["id"])).fetchone()
    if not row:
        abort(404)
    product = dict(row)
    if request.method == "POST":
        try:
            name, desc, price, qty = product_input()
            new_image = store_image()
        except ValueError as exc:
            flash(str(exc), "error")
            return render_template("edit_product.html", product=product)
        try:
            changed = db.execute(
                """UPDATE products SET name=?,description=?,price=?,quantity=?,image=?
                   WHERE id=? AND user_id=?""",
                (name, desc, price, qty, new_image or product["image"], pid, user["id"]),
            )
            if not changed.rowcount:
                remove_image(new_image)
                db.rollback()
                abort(404)
            db.commit()
        except sqlite3.Error:
            db.rollback()
            remove_image(new_image)
            raise
        if new_image:
            remove_image(product["image"])
        flash("Product updated.", "success")
        return redirect(url_for("dashboard"))
    return render_template("edit_product.html", product=product)


@app.route("/profile")
@login_required
def profile():
    user = current_user()
    row = get_db().execute(
        "SELECT COUNT(*) AS total, COALESCE(SUM(price*quantity),0) AS value FROM products WHERE user_id=?",
        (user["id"],),
    ).fetchone()
    return render_template("profile.html", user=user, total_products=row["total"], total_value=row["value"])


init_db()

if __name__ == "__main__":
    app.run(host=os.environ.get("STOCKNEST_HOST", "127.0.0.1"),
            port=int(os.environ.get("PORT", "5000")), debug=False)
