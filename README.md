# Inventory and Asset Tracker

Manage a department's computers, projectors, networking devices and lab equipment.

**Stack:** Python, Streamlit (frontend), FastAPI (REST API), SQLite (`inventory.db`).

## Setup

Requires Python 3.10 or later.

    python -m venv venv
    venv\Scripts\activate          # Windows
    source venv/bin/activate       # macOS / Linux
    pip install -r requirements.txt

## Run

Terminal 1 (backend):

    uvicorn backend.main:app --reload

Terminal 2 (frontend, with the virtual environment activated):

    streamlit run frontend/app.py

- App: http://localhost:8501
- API documentation: http://127.0.0.1:8000/docs

Optional sample data: `python seed_data.py`

## Sign in

Create the first administrator once, then sign in with it:

    python create_admin.py

Admins can do everything and create more users. Staff can view, search and report faults.

## Test

    python -m pytest --cov=backend

## REST API

| Method | Endpoint | Purpose | Success |
|---|---|---|---|
| GET | /assets?name=&category=&status= | List and search | 200 |
| GET | /assets/{id} | One asset | 200 |
| POST | /assets | Add | 201 |
| PUT | /assets/{id} | Edit | 200 |
| PATCH | /assets/{id}/condition | Update condition | 200 |
| DELETE | /assets/{id} | Delete | 204 |
| GET | /allocations?open_only= | Allocation records | 200 |
| POST | /allocations | Allocate | 201 |
| PATCH | /allocations/{id}/return | Record return | 200 |

Errors: 404 not found, 409 rule conflict, 422 invalid input.

## Business rules

- Serial numbers are unique (case ignored).
- An asset has at most one open allocation.
- Assets that are Needs Repair, Damaged or Retired cannot be allocated.
- Dates cannot be in the future, and allocation periods cannot overlap.
- An asset with allocation history cannot be deleted; mark it Retired.

## Enhancement: CSV export

The Dashboard has a button that downloads the full inventory, with status and holder, as CSV.

## Accounts, maintenance and activity log

| Method | Endpoint | Who |
|---|---|---|
| POST | /login, /logout | Anyone, signed-in user |
| GET, POST | /users | Admin |
| GET | /activity | Admin |
| GET, POST | /tickets | Signed-in user |
| PATCH | /tickets/{id}/repair, /tickets/{id}/close | Admin |

All other endpoints need a login token. Changing data needs the admin role.

Tests also run automatically on GitHub (`.github/workflows/tests.yml`).
