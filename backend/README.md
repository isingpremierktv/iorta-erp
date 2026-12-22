# Backend (server program)

Python + FastAPI. This is the layer every screen talks to: it checks
logins and permissions, applies the business rules, and reads and writes
the database. In VB6 terms, it is the code that used to sit behind each
form's buttons, moved to one place that every PC and tablet shares.

## Phase 0 (done so far)

| Endpoint | What it does |
|---|---|
| `POST /auth/login` | Password or PIN login. Requires a DTR punch-in at that branch (unless the user has `login.skip_punch_check`), and only one open login per user |
| `POST /auth/logout`, `GET /auth/me` | End the session, or show who is logged in |
| `GET/POST /branches` | List and create branches |
| `GET/PUT /branches/{id}/settings/{key}` | Settings as data; a branch value overrides the company-wide value |
| `GET/POST /users` | List and create users with roles (needs `users.manage`) |

The screen locks after `login.idle_minutes` of no activity.

## Run it on your PC (Windows)

1. Install Python 3.12 or newer from python.org (tick "Add to PATH").
2. Build the database: `mariadb -u root -p < ..\database\iorta_schema.sql`, then
   `mariadb -u root -p < ..\database\seed_phase0.sql`.
3. In this `backend` folder:

   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.example .env      (then edit .env: database password, a long random JWT secret)
   uvicorn app.main:app --reload
   ```

4. Open http://127.0.0.1:8000/docs. Every endpoint can be tried there with a "Try it out" button.

To create the first administrator, run the small script in `docs/first-admin.md`.

## Tests

The tests build a fresh `iorta_test` database from the schema files, so they need a local MariaDB:

```
set IORTA_TEST_ADMIN_URL=mysql+pymysql://root:YOURPASSWORD@127.0.0.1:3306/
python -m pytest -q
```
