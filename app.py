"""
StockNest — Inventory Management Web Application
Uses: Flask, sqlite3 (stdlib), Werkzeug (bundled with Flask)
No external ORM or login library required.
"""

import os, uuid, sqlite3
from functools import wraps
from flask import (Flask, render_template, request, redirect,
                   url_for, flash, session, jsonify, g)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime

# ── App Config ────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "stocknest-dev-secret-2024")

BASE_DIR     = os.path.abspath(os.path.dirname(__file__))
DB_PATH      = os.path.join(BASE_DIR, "stocknest.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXT  = {"png", "jpg", "jpeg", "gif", "webp"}
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

# ── DB helpers ────────────────────────────────────────────────────────────────
def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_db(exc):
    db = getattr(g, "_database", None)
    if db: db.close()

def init_db():
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    with sqlite3.connect(DB_PATH) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                business_name TEXT    NOT NULL,
                category      TEXT    NOT NULL,
                email         TEXT    NOT NULL UNIQUE,
                password_hash TEXT    NOT NULL,
                reset_token   TEXT,
                created_at    TEXT    DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS products (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL REFERENCES users(id),
                name        TEXT    NOT NULL,
                description TEXT,
                image       TEXT,
                price       REAL    NOT NULL DEFAULT 0,
                quantity    INTEGER NOT NULL DEFAULT 0,
                created_at  TEXT    DEFAULT (datetime('now'))
            );
        """)

def allowed_file(filename):
    return "." in filename and filename.rsplit(".",1)[1].lower() in ALLOWED_EXT

# ── Auth decorator ────────────────────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access your dashboard.", "info")
            return redirect(url_for("login", next=request.url))
        if not current_user():
            session.clear()
            flash("Session expired. Please log in again.", "info")
            return redirect(url_for("login", next=request.url))
        return f(*args, **kwargs)
    return decorated

# ── Current user helper ───────────────────────────────────────────────────────
@app.context_processor
def inject_user():
    user = None
    if "user_id" in session:
        row  = get_db().execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        if row: user = dict(row)
    return dict(current_user=user)

def current_user():
    if "user_id" not in session: return None
    row = get_db().execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    return dict(row) if row else None

# ── Public routes ─────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/services")
def services():
    return render_template("services.html")

# ── Auth routes ───────────────────────────────────────────────────────────────
@app.route("/signup", methods=["GET","POST"])
def signup():
    if "user_id" in session: return redirect(url_for("dashboard"))
    if request.method == "POST":
        bn   = request.form.get("business_name","").strip()
        cat  = request.form.get("category","").strip()
        em   = request.form.get("email","").strip().lower()
        pw   = request.form.get("password","")
        cpw  = request.form.get("confirm","")
        errs = []
        if not bn:  errs.append("Business name is required.")
        if not cat: errs.append("Business category is required.")
        if not em or "@" not in em: errs.append("Valid email required.")
        if len(pw) < 6: errs.append("Password must be ≥ 6 characters.")
        if pw != cpw: errs.append("Passwords do not match.")
        db = get_db()
        if db.execute("SELECT id FROM users WHERE email=?", (em,)).fetchone():
            errs.append("Email already registered.")
        if errs:
            for e in errs: flash(e, "error")
            return render_template("signup.html", form=request.form)
        db.execute("INSERT INTO users (business_name,category,email,password_hash) VALUES(?,?,?,?)",
                   (bn, cat, em, generate_password_hash(pw)))
        db.commit()
        flash("Account created! Please log in.", "success")
        return redirect(url_for("login"))
    return render_template("signup.html", form={})

@app.route("/login", methods=["GET","POST"])
def login():
    if "user_id" in session: return redirect(url_for("dashboard"))
    if request.method == "POST":
        em = request.form.get("email","").strip().lower()
        pw = request.form.get("password","")
        row = get_db().execute("SELECT * FROM users WHERE email=?", (em,)).fetchone()
        if row and check_password_hash(row["password_hash"], pw):
            session["user_id"] = row["id"]
            flash(f"Welcome back, {row['business_name']}!", "success")
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You've been logged out.", "info")
    return redirect(url_for("index"))

@app.route("/forgot-password", methods=["GET","POST"])
def forgot_password():
    if request.method == "POST":
        em  = request.form.get("email","").strip().lower()
        db  = get_db()
        row = db.execute("SELECT id FROM users WHERE email=?", (em,)).fetchone()
        if row:
            token = uuid.uuid4().hex
            db.execute("UPDATE users SET reset_token=? WHERE id=?", (token, row["id"]))
            db.commit()
            flash(f"Reset link generated (simulated). Visit: /reset-password?token={token}", "info")
            return redirect(url_for("reset_password", token=token))
        flash("No account found with that email.", "error")
    return render_template("forgot_password.html")

@app.route("/reset-password", methods=["GET","POST"])
def reset_password():
    token = request.args.get("token","")
    db    = get_db()
    row   = db.execute("SELECT * FROM users WHERE reset_token=?", (token,)).fetchone()
    if not row:
        flash("Invalid or expired token.", "error")
        return redirect(url_for("forgot_password"))
    if request.method == "POST":
        pw  = request.form.get("password","")
        cpw = request.form.get("confirm","")
        if len(pw) < 6: flash("Password must be ≥ 6 characters.", "error")
        elif pw != cpw: flash("Passwords do not match.", "error")
        else:
            db.execute("UPDATE users SET password_hash=?, reset_token=NULL WHERE id=?",
                       (generate_password_hash(pw), row["id"]))
            db.commit()
            flash("Password reset! Please log in.", "success")
            return redirect(url_for("login"))
    return render_template("reset_password.html", token=token)

# ── Dashboard ─────────────────────────────────────────────────────────────────
@app.route("/dashboard")
@login_required
def dashboard():
    user  = current_user()
    query = request.args.get("q","").strip()
    db    = get_db()
    if query:
        rows = db.execute(
            "SELECT * FROM products WHERE user_id=? AND name LIKE ? ORDER BY created_at DESC",
            (user["id"], f"%{query}%")).fetchall()
    else:
        rows = db.execute(
            "SELECT * FROM products WHERE user_id=? ORDER BY created_at DESC",
            (user["id"],)).fetchall()
    products  = [dict(r) for r in rows]
    total_qty = sum(p["quantity"] for p in products)
    total_val = sum(p["price"] * p["quantity"] for p in products)
    low_stock = [p for p in products if p["quantity"] <= 5]
    return render_template("dashboard.html", products=products, query=query,
                           total_qty=total_qty, total_val=total_val,
                           low_stock_count=len(low_stock), user=user)

# ── Add product ───────────────────────────────────────────────────────────────
@app.route("/product/add", methods=["GET","POST"])
@login_required
def add_product():
    user = current_user()
    if request.method == "POST":
        name  = request.form.get("name","").strip()
        desc  = request.form.get("description","").strip()
        ps    = request.form.get("price","0")
        qs    = request.form.get("quantity","0")
        errs  = []
        if not name: errs.append("Product name is required.")
        try:
            price = float(ps); assert price >= 0
        except: errs.append("Price must be a non-negative number."); price = 0.0
        try:
            qty   = int(qs); assert qty >= 0
        except: errs.append("Quantity must be a non-negative integer."); qty = 0
        if errs:
            for e in errs: flash(e, "error")
            return render_template("add_product.html", form=request.form)
        img_name = None
        file = request.files.get("image")
        if file and file.filename and allowed_file(file.filename):
            ext = file.filename.rsplit(".",1)[1].lower()
            img_name = f"{uuid.uuid4().hex}.{ext}"
            os.makedirs(UPLOAD_FOLDER, exist_ok=True)
            file.save(os.path.join(UPLOAD_FOLDER, img_name))
        db = get_db()
        db.execute("INSERT INTO products (user_id,name,description,price,quantity,image) VALUES(?,?,?,?,?,?)",
                   (user["id"], name, desc, price, qty, img_name))
        db.commit()
        flash(f"'{name}' added to inventory!", "success")
        return redirect(url_for("dashboard"))
    return render_template("add_product.html", form={})

# ── Adjust (AJAX) ─────────────────────────────────────────────────────────────
@app.route("/product/<int:pid>/adjust", methods=["POST"])
@login_required
def adjust_product(pid):
    user   = current_user()
    db     = get_db()
    row    = db.execute("SELECT * FROM products WHERE id=? AND user_id=?",
                        (pid, user["id"])).fetchone()
    if not row: return jsonify(error="Not found"), 404
    action = request.form.get("action")
    qty, price = row["quantity"], row["price"]
    if   action == "qty_inc": qty   += 1
    elif action == "qty_dec": qty    = max(0, qty - 1)
    elif action == "prc_inc": price  = round(price + 1, 2)
    elif action == "prc_dec": price  = round(max(0, price - 1), 2)
    db.execute("UPDATE products SET quantity=?, price=? WHERE id=?", (qty, price, pid))
    db.commit()
    return jsonify(quantity=qty, price=price)

# ── Sold ──────────────────────────────────────────────────────────────────────
@app.route("/product/<int:pid>/sold", methods=["POST"])
@login_required
def sold_product(pid):
    user = current_user()
    db   = get_db()
    row  = db.execute("SELECT * FROM products WHERE id=? AND user_id=?",
                      (pid, user["id"])).fetchone()
    if not row: return redirect(url_for("dashboard"))
    if row["image"]:
        path = os.path.join(UPLOAD_FOLDER, row["image"])
        if os.path.exists(path): os.remove(path)
    db.execute("DELETE FROM products WHERE id=?", (pid,))
    db.commit()
    flash(f"'{row['name']}' marked as sold and removed.", "success")
    return redirect(url_for("dashboard"))

# ── Edit product ──────────────────────────────────────────────────────────────
@app.route("/product/<int:pid>/edit", methods=["GET","POST"])
@login_required
def edit_product(pid):
    user = current_user()
    db   = get_db()
    row  = db.execute("SELECT * FROM products WHERE id=? AND user_id=?",
                      (pid, user["id"])).fetchone()
    if not row: return redirect(url_for("dashboard"))
    product = dict(row)
    if request.method == "POST":
        name = request.form.get("name","").strip()
        if not name:
            flash("Product name is required.", "error")
            return render_template("edit_product.html", product=product)
        desc = request.form.get("description","").strip()
        try:
            price = float(request.form.get("price", product["price"]))
            qty   = int(request.form.get("quantity", product["quantity"]))
        except ValueError:
            flash("Invalid price or quantity.", "error")
            return render_template("edit_product.html", product=product)
        img_name = product["image"]
        file = request.files.get("image")
        if file and file.filename and allowed_file(file.filename):
            if img_name:
                old = os.path.join(UPLOAD_FOLDER, img_name)
                if os.path.exists(old): os.remove(old)
            ext = file.filename.rsplit(".",1)[1].lower()
            img_name = f"{uuid.uuid4().hex}.{ext}"
            os.makedirs(UPLOAD_FOLDER, exist_ok=True)
            file.save(os.path.join(UPLOAD_FOLDER, img_name))
        db.execute("UPDATE products SET name=?,description=?,price=?,quantity=?,image=? WHERE id=?",
                   (name, desc, price, qty, img_name, pid))
        db.commit()
        flash("Product updated.", "success")
        return redirect(url_for("dashboard"))
    return render_template("edit_product.html", product=product)

# ── Profile ───────────────────────────────────────────────────────────────────
@app.route("/profile")
@login_required
def profile():
    user = current_user()
    db   = get_db()
    total_products = db.execute("SELECT COUNT(*) FROM products WHERE user_id=?",
                                (user["id"],)).fetchone()[0]
    row = db.execute("SELECT SUM(price*quantity) FROM products WHERE user_id=?",
                     (user["id"],)).fetchone()
    total_value = row[0] or 0
    return render_template("profile.html", user=user,
                           total_products=total_products, total_value=total_value)

# ── Boot ──────────────────────────────────────────────────────────────────────
init_db()

if __name__ == "__main__":
    app.run(host='0.0.0.0', debug = True)
