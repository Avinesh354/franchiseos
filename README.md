# FranchiseOS

**Live demo:** https://franchiseos-avinesh.netlify.app/ (click "owner" to try it)

Multi-tenant GST billing and inventory system for franchise businesses.
Django 5.2, Django REST Framework, React (Vite). MySQL locally, PostgreSQL on
the hosted demo.

![Dashboard](docs/dashboard.png)
![Billing](docs/billing.png)

## Features
- Separate data for every business, with owner, manager and staff roles
- Multi-item GST invoices (CGST + SGST), printing and cancellation
- Stock ledger: purchases, corrections, transfers; suppliers and average cost
- Gross profit, sales charts, low-stock list, CSV export, audit log
- JWT login: access token in memory, rotating refresh token in an HttpOnly cookie
- Stock cannot go negative; a retried bill is not saved twice

## Design decisions
| Problem | Approach |
|---|---|
| One business reading another's data | Every query is filtered by organization; related ids are validated against it |
| Two cashiers selling the last item | The organization row is locked for each stock write, plus a database constraint |
| Lost response, user taps again | Each bill carries a unique reference |
| Price changes later | Invoice lines copy name, price, tax and cost |
| Stolen token from page scripts | The refresh token is not readable by JavaScript |

The organization lock is simple and avoids deadlocks, but stock writes for one
business run one at a time. A very busy business would need finer locks.

## Run on Windows (PowerShell)

Create the database once, as the MySQL admin:

```sql
CREATE DATABASE franchiseos_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'franchiseos_app'@'localhost' IDENTIFIED BY 'YourStrongPassword';
GRANT ALL PRIVILEGES ON franchiseos_db.* TO 'franchiseos_app'@'localhost';
GRANT ALL PRIVILEGES ON test_franchiseos_db.* TO 'franchiseos_app'@'localhost';
```

If you ran an earlier version, drop and recreate the database first (this
deletes its data). The migrations have changed.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
cd backend
pip install -r requirements-dev.txt
copy .env.example .env      # set the secret key and DB password
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

No MySQL yet? Set `DB_ENGINE=sqlite` in `.env`.

Second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Demo logins (password `Demo@12345`):
`demo_owner`, `demo_manager`, `demo_staff`.

## Tests
```powershell
cd backend
coverage run --source=accounts,operations manage.py test
coverage report
cd ..\frontend
npm test
```
The browser test (`e2e/test_flow.py`) runs in CI; see `.github/workflows/ci.yml`.

## Deploy
See [DEPLOY.md](DEPLOY.md).

## Limitations
- GST covers sales within one state (no IGST), and there are no GST return reports
  or credit notes. It is not certified accounting software.
- No password reset by email, and no payment gateway.
- Product dropdowns in Inventory list the first 100 products.
- Rate limiting is per server process.
