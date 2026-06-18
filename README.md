# ⬡ StockNest — Smart Inventory Management

A modern, full-stack inventory management web application built with **Flask** (Python), **SQLite** (stdlib), and vanilla **HTML/CSS/JS**.

---

## 📁 Project Structure

```
stocknest/
├── app.py                   # Main Flask application (all routes + DB logic)
├── stocknest.db             # SQLite database (auto-created on first run)
├── requirements.txt         # Python dependencies
├── README.md
│
├── templates/               # Jinja2 HTML templates
│   ├── base.html            # Base layout (navbar, flash, footer)
│   ├── index.html           # Landing page (hero, features, CTA)
│   ├── about.html           # About Us page
│   ├── services.html        # Services page
│   ├── login.html           # Login form
│   ├── signup.html          # Registration form
│   ├── forgot_password.html # Forgot password (simulated)
│   ├── reset_password.html  # Password reset form
│   ├── dashboard.html       # Main inventory dashboard
│   ├── add_product.html     # Add product form
│   ├── edit_product.html    # Edit product form
│   └── profile.html         # Business profile page
│
└── static/
    ├── css/
    │   └── style.css        # Complete stylesheet (responsive, modern UI)
    ├── js/
    │   └── main.js          # Hamburger, flash dismiss, search debounce
    └── uploads/             # Product image uploads (auto-created)
```

---

## ✨ Features

### Public Pages
- **Home** — Hero section, feature grid, CTA strip
- **About Us** — Mission, vision, values
- **Services** — Feature breakdown with cards

### Authentication
- Signup with: Business Name, Business Category, Email, Password
- Login with email + password (Werkzeug hashed passwords)
- Session-based authentication (Flask sessions)
- Forgot Password / Reset Password (simulated — token shown on screen)

### Dashboard
- Greeting with business name
- **Analytics bar**: Total Products · Inventory Value · Total Units · Low Stock count
- **Real-time search** with debounce (filters by product name)
- Product cards with image, description, price, quantity

### Product Management
- Add products: name, description, image upload, price, quantity
- **+/− buttons** for quantity (AJAX — no page reload)
- **+/− buttons** for price (AJAX — no page reload)
- **Edit** product (full form with image replace)
- **Sold** button — removes product + cleans up image file

### UX Enhancements
- Flash messages (success / error / info) with auto-dismiss after 5s
- Low-stock badge (≤5 units) on product cards
- Responsive layout (mobile hamburger menu, sidebar collapses)
- Scroll-reveal animations on cards
- Image preview before upload

---

## 🚀 Setup & Run

### Prerequisites
- Python 3.8 or higher
- pip

### 1. Clone / download the project

```bash
cd stocknest
```

### 2. Create a virtual environment (recommended)

```bash
python3 -m venv venv

# macOS / Linux
source venv/bin/activate

# Windows
venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

> **Note:** Only `Flask` is required. `Werkzeug` ships with Flask. The database uses Python's built-in `sqlite3` — no SQLAlchemy needed.

### 4. Run the app

```bash
python app.py
```

Or using the Flask CLI:

```bash
flask --app app run --debug
```

### 5. Open in browser

```
http://localhost:5000
```

---

## 🔧 Environment Variables

| Variable     | Default                        | Purpose                  |
|--------------|--------------------------------|--------------------------|
| `SECRET_KEY` | `stocknest-dev-secret-2024`    | Flask session signing key |
| `PORT`       | `5000`                         | Server port              |

Set a strong secret key in production:
```bash
export SECRET_KEY="your-very-secret-random-string"
python app.py
```

---

## 📦 Dependencies (requirements.txt)

```
Flask>=2.3
Werkzeug>=2.3
```

Everything else (`sqlite3`, `uuid`, `os`, `functools`) is part of Python's standard library.

---

## 🗄️ Database Schema

**users**
| Column        | Type    | Notes              |
|---------------|---------|--------------------|
| id            | INTEGER | Primary key        |
| business_name | TEXT    | Required           |
| category      | TEXT    | Business category  |
| email         | TEXT    | Unique             |
| password_hash | TEXT    | Werkzeug hashed    |
| reset_token   | TEXT    | For password reset |
| created_at    | TEXT    | ISO datetime       |

**products**
| Column      | Type    | Notes            |
|-------------|---------|------------------|
| id          | INTEGER | Primary key      |
| user_id     | INTEGER | Foreign key → users |
| name        | TEXT    | Required         |
| description | TEXT    | Optional         |
| image       | TEXT    | Filename in uploads/ |
| price       | REAL    | ≥ 0              |
| quantity    | INTEGER | ≥ 0              |
| created_at  | TEXT    | ISO datetime     |

---

## 🧪 Running Tests

```bash
python3 -c "
import app, os, sqlite3
os.remove('stocknest.db') if os.path.exists('stocknest.db') else None
app.init_db()
c = app.app.test_client()
assert c.get('/').status_code == 200
assert c.get('/about').status_code == 200
assert c.get('/dashboard').status_code == 302  # redirect to login
print('All tests passed!')
"
```

---

## 📸 Pages at a Glance

| Route               | Page                  |
|--------------------|-----------------------|
| `/`                | Landing Page          |
| `/about`           | About Us              |
| `/services`        | Services              |
| `/signup`          | Register              |
| `/login`           | Login                 |
| `/forgot-password` | Forgot Password       |
| `/reset-password`  | Reset Password        |
| `/dashboard`       | Inventory Dashboard   |
| `/product/add`     | Add Product           |
| `/product/<id>/edit` | Edit Product        |
| `/profile`         | Business Profile      |

---

## 🛡️ Security Notes

- Passwords are hashed with `Werkzeug`'s `generate_password_hash` (PBKDF2-SHA256)
- Sessions signed with `SECRET_KEY` via Flask's secure cookie system
- File uploads validated by extension whitelist
- All product routes verify `user_id` ownership before any read/write
- Password reset tokens are single-use (cleared after use)

---

*Built with ♥ using Flask · SQLite · Vanilla CSS*
