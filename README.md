# ShopEase — Flask E-commerce

A complete online store built with **Flask** and **MySQL**: customer accounts, product catalogue with sorting and
detail pages, live cart, **Razorpay** checkout, order tracking, and an admin panel for products, orders and customers.

**Live demo:** https://shopease-tce8.onrender.com (demo payments, no real money)

## Screenshots

| Login | Shop |
|---|---|
| ![Login page](docs/screenshots/login.png) | ![Shop page](docs/screenshots/shop.png) |

| Product | Cart |
|---|---|
| ![Product page](docs/screenshots/product-page.png) | ![Cart page](docs/screenshots/cart.png) |

| Checkout (demo payments) | Order tracking |
|---|---|
| ![Checkout](docs/screenshots/checkout.png) | ![Orders](docs/screenshots/orders.png) |

| Profile | Admin dashboard |
|---|---|
| ![Profile](docs/screenshots/profile.png) | ![Admin dashboard](docs/screenshots/admin-dashboard.png) |

## Features

| Storefront | Admin panel (`/admin`) |
|---|---|
| Home page with flash deals and new arrivals | Dashboard: revenue, orders, low-stock alerts |
| Shop page with sorting + pagination, product detail pages | Product CRUD with image upload |
| Search, live cart (AJAX quantity updates) | Order management with status updates |
| Razorpay checkout with signature verification | Customer list |
| Order history with a delivery progress tracker | Role-based access (`is_admin`) |

Security basics included: CSRF protection on every form, hashed passwords, safe redirects, upload type/size limits,
per-user cart ownership checks, and a `/health` endpoint for monitoring.

## Project structure

```
ecommerce/
├── main.py                 # development entry point
├── wsgi.py                 # production entry point (gunicorn / waitress)
├── config.py               # all settings, read from .env
├── requirements.txt        # runtime deps      requirements-dev.txt = + pytest
├── .env.example            # copy to .env
├── Dockerfile · docker-compose.yml
├── database/
│   ├── schema.sql          # MySQL tables
│   └── seed.sql            # optional: 2 demo products
├── deploy/                 # systemd unit + nginx config for a Linux server
├── media/                  # uploaded product images
├── tests/test_app.py       # automated tests (run against MySQL)
├── .vscode/                # ready-made run/debug/test configs
├── .github/workflows/ci.yml
└── website/
    ├── __init__.py  extensions.py  models.py  forms.py  utils.py  payment.py
    ├── views.py  auth.py  admin.py
    ├── static/css/app.css, static/js/app.js
    └── templates/          # storefront pages + templates/admin/
```

---

## Option A — Docker (fastest, works on any server)

```bash
cp .env.example .env          # Windows: copy .env.example .env
# edit .env: set SECRET_KEY, DB_USER, DB_PASSWORD and your Razorpay keys
docker compose up -d --build
```

Open <http://localhost:8000>. MySQL is created automatically with the tables from `database/schema.sql`.
Want the two demo products? Uncomment the `seed.sql` line in `docker-compose.yml` before the first start.

Create your admin account:

```bash
docker compose exec web flask --app main create-admin you@example.com
```

## Option B — Local setup in VS Code

**Requirements:** Python 3.10+ and MySQL 8 (or MariaDB 10.4+).

**1. Open the folder in VS Code** and accept the "install recommended extensions" prompt.

**2. Create the virtual environment** (VS Code terminal):

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows        (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
```

**3. Create the database** (MySQL shell as root):

```sql
CREATE DATABASE ecommerce_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'shop'@'localhost' IDENTIFIED BY 'a-strong-password';
GRANT ALL ON ecommerce_db.* TO 'shop'@'localhost';
-- only needed to run the tests:
CREATE DATABASE ecommerce_db_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
GRANT ALL ON ecommerce_db_test.* TO 'shop'@'localhost';
```

**4. Configure:**

```bash
copy .env.example .env            # macOS/Linux: cp .env.example .env
```

Edit `.env` — set `SECRET_KEY`, `DB_USER` / `DB_PASSWORD`, and your Razorpay test keys.

**5. (Optional) load demo products, then create an admin:**

```bash
mysql -u shop -p ecommerce_db < database/seed.sql
flask --app main create-admin you@example.com
```

**6. Run** — press **F5** in VS Code (choose *Run ShopEase*) or:

```bash
python main.py                    # http://127.0.0.1:5000
```

Tables are created automatically on first start if they don't exist.

## Configuration (`.env`)

| Variable | Purpose | Default |
|---|---|---|
| `SECRET_KEY` | Signs sessions. **Required in production** (app refuses to start without it) | — |
| `FLASK_DEBUG` | `1` for development, `0` for production | `0` |
| `DB_HOST` `DB_PORT` `DB_USER` `DB_PASSWORD` `DB_NAME` | MySQL connection | `127.0.0.1` `3306` `root` — `ecommerce_db` |
| `DATABASE_URL` | Full SQLAlchemy URL instead of the `DB_*` parts | — |
| `PAYMENT_MODE` | `razorpay` (real) or `demo` (simulated checkout, dev only — needs `FLASK_DEBUG=1`) | `razorpay` |
| `RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET` | Payment gateway keys (not needed in demo mode) | — |
| `STORE_NAME` `SUPPORT_EMAIL` `SUPPORT_PHONE` | Branding shown on the site | ShopEase … |
| `SHIPPING_FEE` | Flat shipping fee in ₹ | `200` |
| `SESSION_COOKIE_SECURE` | `1` when served over HTTPS | `0` |
| `TRUST_PROXY` | `1` when behind nginx / a load balancer | `0` |

## Admin panel

Visit `/admin` after signing in as an admin. Manage admins from the command line:

```bash
flask --app main create-admin someone@example.com     # new administrator (asks for name + password)
flask --app main make-admin   someone@example.com     # promote an existing customer
```

## Tests

Tests run against a **separate MySQL database** (default `<DB_NAME>_test`, e.g. `ecommerce_db_test`) because each test
recreates the tables. The name must end in `_test` — a safety guard stops the suite from touching real data.

```bash
python -m pytest -q
# or point at any other test database:
TEST_DATABASE_URL="mysql+pymysql://user:pass@127.0.0.1/mydb_test?charset=utf8mb4" python -m pytest -q
```

GitHub Actions (`.github/workflows/ci.yml`) runs the same suite against a MySQL service on every push and pull request.

## Deploying to a server

**Linux (Ubuntu) with systemd + nginx**

```bash
sudo apt install python3-venv mysql-server nginx
sudo mkdir -p /var/www/shopease && sudo chown $USER /var/www/shopease
git clone <your-repo-url> /var/www/shopease && cd /var/www/shopease
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env          # FLASK_DEBUG=0, SECRET_KEY, DB_*, SESSION_COOKIE_SECURE=1, TRUST_PROXY=1
sudo chown -R www-data:www-data media
sudo cp deploy/shopease.service /etc/systemd/system/ && sudo systemctl enable --now shopease
sudo cp deploy/nginx.conf /etc/nginx/sites-available/shopease   # edit server_name, then enable + reload nginx
sudo certbot --nginx -d shop.example.com                        # free HTTPS
```

**Windows server:** `pip install -r requirements.txt` then `waitress-serve --listen=0.0.0.0:8000 wsgi:app`.

**Checklist:** `FLASK_DEBUG=0` · strong `SECRET_KEY` · HTTPS + `SESSION_COOKIE_SECURE=1` · live Razorpay keys only in the
server's environment · regular MySQL backups (`mysqldump ecommerce_db > backup.sql`) · back up the `media/` folder too.
Monitor the site with `GET /health` (returns 200 when the app and database are up).

## Free live demo (Render + TiDB Cloud)

A free, card-less way to get a public link. **Render** runs the app (Docker) and **TiDB Cloud Starter** provides a free
MySQL-compatible database. Free-tier rules change, so check each provider's current limits.

1. **Database:** create a free *Starter* cluster at <https://tidbcloud.com>, open **Connect**, and note the host, port
   (`4000`), user and password. Create a database: `CREATE DATABASE ecommerce_db;` (SQL Editor).
2. **Create tables, admin and demo products from your PC** (PowerShell; values come from the TiDB *Connect* dialog):
   ```powershell
   $env:DB_HOST="gateway01.xxxx.prod.aws.tidbcloud.com"; $env:DB_PORT="4000"
   $env:DB_USER="xxxx.root"; $env:DB_PASSWORD="your-password"; $env:DB_NAME="ecommerce_db"; $env:DB_SSL="1"
   flask --app main create-admin you@example.com
   flask --app main seed-demo
   ```
3. **App:** on <https://render.com> choose *New → Blueprint* (or *Web Service → Docker*), pick this repository, and fill
   `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` with the same values. `render.yaml` sets everything else.
4. Open the `https://<name>.onrender.com` link when the deploy finishes.

Good to know on the free plan: the app sleeps after ~15 minutes without visitors and takes about a minute to wake;
its disk is **temporary**, so product images uploaded through the admin panel are lost on restart (images committed to
`media/` stay). `PAYMENT_MODE=demo` makes checkout a clearly-labelled simulation; use `razorpay` with live keys for a real store.

## Publishing to GitHub

```bash
git init && git add . && git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/<you>/<repo>.git && git push -u origin main
```

`.gitignore` already keeps `.env`, virtual environments and uploaded images out of the repository.
