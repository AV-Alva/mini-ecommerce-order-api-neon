# Mini E-Commerce Order API | FastAPI + NeonDB

A small e-commerce order-management REST API using **FastAPI, PostgreSQL on Neon, SQLAlchemy 2, Psycopg 3 and Pydantic 2**.

## Features

- Create/list products with unit price and available stock
- Place multi-product orders and retrieve all/individual orders
- Reject unknown product IDs, invalid/duplicate quantities, and insufficient stock
- Calculate the **order total on the server** from prices stored in PostgreSQL
- Deduct stock atomically in the same database transaction as the order
- Progress through `PLACED → PROCESSING → SHIPPED → DELIVERED`, one step at a time
- Store unit-price and product-name snapshots in order items, preserving purchase history
- Interactive Swagger UI at `/docs`

## Project structure

```text
mini-ecommerce-order-api-neon/
├── app/
│   ├── __init__.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   └── main.py
├── tests/
│   └── test_api.py
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## 1. Create a Neon database

1. Sign in at https://console.neon.tech/ and create a project/database.
2. Open **Connect**, select the desired branch/database, and copy your PostgreSQL connection string (pooled is fine).
3. Keep the SSL parameters (`sslmode=require`; retain `channel_binding=require` if Neon includes it).
4. Never commit a connection string containing a real password.

## 2. Configure Windows PowerShell + VS Code

```powershell
cd D:\Projects\mini-ecommerce-order-api-neon
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `.env` in VS Code and replace the placeholder with the **actual** Neon connection URL:

```dotenv
DATABASE_URL=postgresql://USER:PASSWORD@YOUR_HOST-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require
```

If Neon supplies `&channel_binding=require`, keep it. The code automatically adapts the `postgresql://` URL to SQLAlchemy's Psycopg 3 dialect.

**No venv activation needed:**

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs to try APIs with Swagger UI. The three tables are created on application startup.

If you prefer activation and PowerShell blocks scripts, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal only, then `.\.venv\Scripts\Activate.ps1`.

## API endpoints

| Method | Endpoint | Description | Success |
|---|---|---|---|
| POST | `/products` | Add product | 201 |
| GET | `/products` | List products | 200 |
| POST | `/orders` | Place order | 201 |
| GET | `/orders` | List all orders | 200 |
| GET | `/orders/{order_id}` | Get order | 200 |
| PUT | `/orders/{order_id}/status` | Move order to next status | 200 |

## Swagger demo: full order flow

### A. Create two products

`POST /products`

```json
{"name":"Wireless Mouse","price":799.00,"stock":10}
```

`POST /products`

```json
{"name":"USB-C Cable","price":299.50,"stock":20}
```

### B. List products

`GET /products` returns the IDs (typically `1` and `2` on a fresh DB; use the actual IDs returned by your API).

### C. Place order

`POST /orders` (substitute actual product IDs):

```json
{
  "customer_name":"Asha",
  "customer_email":"asha@example.com",
  "items":[
    {"product_id":1,"quantity":2},
    {"product_id":2,"quantity":1}
  ]
}
```

The server calculates **2 × ₹799.00 + 1 × ₹299.50 = ₹1897.50**. The request contains **no** `total_amount` field.

Example response (IDs, timestamp may differ):

```json
{
  "id":1,
  "customer_name":"Asha",
  "customer_email":"asha@example.com",
  "status":"PLACED",
  "total_amount":"1897.50",
  "created_at":"2026-12-04T00:00:00Z",
  "items":[
    {"product_id":1,"product_name":"Wireless Mouse","quantity":2,"unit_price":"799.00","subtotal":"1598.00"},
    {"product_id":2,"product_name":"USB-C Cable","quantity":1,"unit_price":"299.50","subtotal":"299.50"}
  ]
}
```

### D. Review orders

- `GET /orders`
- `GET /orders/1` (use the actual order ID)
- `GET /products` now shows reduced stock: 8 mice, 19 cables

### E. Move order through its lifecycle

`PUT /orders/1/status` — make three calls, one per status:

```json
{"status":"PROCESSING"}
```

```json
{"status":"SHIPPED"}
```

```json
{"status":"DELIVERED"}
```

### F. Test validations

| Scenario | Expected |
|---|---|
| Product ID does not exist | 404 |
| Quantity = 0 or negative | 422 |
| Quantity exceeds available stock | 400 |
| Duplicate product IDs in one order | 422 |
| Empty items array | 422 |
| Negative product price | 422 |
| Skip from PLACED to SHIPPED | 400 |
| Get nonexistent order | 404 |

**Note:** Pydantic uses decimal values for prices and the API serializes them as strings to preserve monetary precision. Fields absent from the request, including `total_amount`, cannot affect the calculated amount; by default Pydantic ignores unexpected fields. For strict rejection of unknown fields, add `ConfigDict(extra="forbid")` to request schemas.

## Testing

Tests use an isolated in-memory SQLite database (not Neon), so you can test logic without affecting real orders:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Neon-specific concurrent stock locking requires PostgreSQL and should be integration-tested against an isolated Neon test branch before production use.

## GitHub submission

```powershell
git init
git add .
git commit -m "Build FastAPI e-commerce order API with Neon PostgreSQL"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/mini-ecommerce-order-api-neon.git
git push -u origin main
```

Create an **empty repository** on GitHub first. Check `git status` and `git ls-files` and confirm `.env` is not tracked. If a credential was ever committed, rotate it in Neon immediately (deleting the file alone does not remove it from Git history).

## Learning concepts

- **FastAPI** exposes endpoints and generates Swagger UI/OpenAPI docs
- **Pydantic** validates client input; **SQLAlchemy** maps Python objects to SQL tables
- **Psycopg 3** lets SQLAlchemy communicate with Neon PostgreSQL
- **Transactions** commit the order and stock deduction together or roll both back
- **`SELECT ... FOR UPDATE`** serializes competing stock deductions on PostgreSQL
- **Decimal/Numeric** prevents floating-point monetary rounding problems

## Production improvements

Add authentication/authorization, payment processing, an idempotency key, tax/shipping rules, a separate customer table, stock replenishment/cancellation, Alembic migrations, observability and pagination before using for real commerce. This demonstration does not implement payment capture or refunds.
