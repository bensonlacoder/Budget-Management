# Dining Points Budget server

The hosted backend for the desktop app: a FastAPI web API in front of a Postgres
database on Neon, deployed on Render. See [../SECURITY.md](../SECURITY.md) for how it
protects accounts.

## Files

- `app/main.py`: the web API: routes, sign-in checks, rate limits, request size limit.
- `app/accounts.py`: sign-up, sign-in, profile, password, two-step setting.
- `app/codes.py`: emailed codes for verification, password reset and two-step sign-in.
- `app/money.py`: balance, days left, purchases, refunds, history, Plan tab settings.
- `app/friends.py`: friend requests and the friends list.
- `app/security.py`: password hashing, sign-in tokens, rate limits.
- `app/rules.py`: limits and checks, the same as `UI/localaccounts.h`.
- `app/db.py`: tables, connection and transactions.
- `app/emails.py`: sends codes through the Apps Script web app.
- `tests/`: pytest tests, run on SQLite and (in CI) Postgres.

## Run it on your computer

From the repository root, in Git Bash:

```bash
cd server
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt   # macOS/Linux: .venv/bin/python
cp .env.example .env
```

Open `server/.env` and paste Neon's connection string after `DATABASE_URL=`. To try it
without Neon, use `DATABASE_URL=sqlite:///./dev.sqlite3` instead.

```bash
.venv/Scripts/python -m pytest -q                      # run the tests
.venv/Scripts/python -m uvicorn app.main:app --reload  # start the server
```

The API docs are then at http://127.0.0.1:8000/docs. To point the desktop app at
this local server, set `DINING_POINTS_SERVER_URL=http://127.0.0.1:8000` before starting
it (in Qt Creator: Projects > Run > Environment).

## Deploy on Render

1. Push this branch to GitHub.
2. In Render, choose **New > Blueprint** and pick the repository. Render reads
   `render.yaml` from the repository root.
3. When it asks for `DATABASE_URL`, paste Neon's connection string. For
   `EMAIL_SENDER_URL` and `EMAIL_SENDER_SECRET`, paste the Apps Script URL and its
   secret (see "Email codes" in the main README). Then **Apply**.
4. When the deploy finishes, open `https://<your-service>.onrender.com/health`. It
   should show `{"ok":true}`.
5. If the address differs from `ServerClient::DefaultUrl` in `UI/serverclient.h`,
   put it there and rebuild the app.

The tables are created automatically the first time the server starts.

Render's free plan puts the server to sleep after a while without requests, and the
first request after that takes up to a minute. Open the app a minute before a demo.
