# Security

How Dining Points Budget protects accounts now that data lives on a hosted server
instead of each computer. Each point names the file that does it and the test that
checks it.

## Architecture

```
Desktop app (Qt)  --HTTPS-->  Server (FastAPI on Render)  --TLS-->  Postgres (Neon)
                                       |
                                       +--HTTPS-->  Apps Script (sends code emails)
```

The desktop app never connects to the database. Only the server knows the database
password, and the app holds no secret of any kind.

## What is protected, and how

| Protection | Where | Tested by |
|---|---|---|
| **No secrets in the app.** The database password is a Render environment variable, never in the repository or the app. Locally it lives in `server/.env`, which git ignores. | `server/app/config.py`, `.gitignore`, `render.yaml` (`sync: false`) | — |
| **Encrypted connections.** The app only uses `https://` servers (plain `http` only for `localhost` while developing) and never follows a redirect to `http`. The server reaches Neon over TLS with certificate checks. | `UI/serverclient.cpp` (`allowed`), `server/app/db.py` (`_postgres_url`) | `remote_accounts_test.cpp`: "Only https servers are used" |
| **Sign-in tokens.** Signing in gives a random 256-bit token that expires after 12 hours. The app keeps it in memory only. The database stores only its SHA-256 hash, so a leaked copy of the database can't be used to sign in. | `server/app/security.py` (`start_session`) | `test_security.py`: `test_tokens_are_stored_only_as_hashes` |
| **Each user reaches only their own data.** Every `/me` route takes the account from the token, never from the request, and every query is filtered by that account. Knowing another user's purchase ID doesn't help. | `server/app/main.py` (`signed_in`), `server/app/money.py` | `test_security.py`: `test_the_account_comes_from_the_token_not_the_request`, `test_every_me_route_needs_a_token` |
| **Sign out works.** Signing out deletes the token on the server. Changing or resetting a password signs out every other device. | `server/app/main.py` (`sign_out`), `accounts.change_password`, `codes.reset_password` | `test_signing_out_ends_the_token`, `test_changing_the_password_signs_out_other_devices`, `test_a_password_reset_signs_out_everywhere` |
| **Password storage.** PBKDF2-SHA256 with 600,000 iterations and a random 16-byte salt per password, compared in constant time. Passwords over 1,024 characters are refused, so nobody can make hashing slow on purpose. | `server/app/security.py` | `test_passwords_are_stored_only_as_salted_hashes` |
| **Rate limits.** At most 10 password checks per account and 50 per address per 15 minutes; 10 sign-ups and 20 code emails per address per hour; 30 code checks per address per 15 minutes. Over the limit the server answers 429 and the app says "Too many tries". | `server/app/security.py` (`RateLimiter`), `server/app/main.py` | `test_password_guessing_is_rate_limited` |
| **Emailed codes.** 6 digits from a secure random source, stored only as a salted hash, valid 15 minutes, cancelled after 5 wrong tries, usable once. | `server/app/codes.py` | `test_a_code_is_cancelled_after_five_wrong_tries`, `test_two_step_sign_in_needs_the_emailed_code` |
| **No account discovery through sign-in.** An unknown email and a wrong password give the same answer and take about the same time (the server hashes anyway). | `server/app/accounts.py` (`check_password`), `security.waste_hash_time` | `test_unknown_email_and_wrong_password_look_the_same` |
| **No SQL injection.** Every query uses bound parameters; no user input is ever pasted into SQL. | `server/app/*.py` | — |
| **Input checks on the server.** The server checks every rule itself (amounts, dates, lengths, plans) instead of trusting the app. Request bodies over 64 KB are refused. IDs the app puts into URLs may contain only letters, digits and `-`. | `server/app/rules.py`, `server/app/main.py` (`BodySizeLimit`), `UI/remoteaccounts.cpp` (`safeId`) | `test_bad_purchases_are_refused`, `test_huge_requests_are_refused`, "IDs that could change the URL are refused" |
| **Consistent balances.** Every change locks the account's row first, so two windows changing one balance at once can't overwrite each other. Changes are all-or-nothing transactions. | `server/app/db.py` (`lock_account`, `in_transaction`) | `test_money.py` |
| **Errors reveal nothing.** Unexpected errors are logged on the server and answered with a plain `StorageError`, never a stack trace. Codes and passwords are never logged. | `server/app/main.py`, `server/app/emails.py` | `test_malformed_requests_get_a_plain_error` |
| **Least privilege for email.** The Gmail account's access stays on Google's servers. The Apps Script only serves callers that send its shared secret, which is set only in Render's dashboard, so only the server can send. It only sends one fixed message and limits itself. No email URL or secret is in the app or on GitHub. | `apps-script/send-code.gs`, `server/app/emails.py` | `test_the_email_sender_gets_the_secret` |

## Known limitations

- **Rate limits are kept in memory** on one server instance. They reset when Render
  restarts the server, and several instances would need a shared store such as Redis.
- **Per-address limits trust Render's proxy** to add the caller's address last in
  `X-Forwarded-For` (`TRUST_PROXY=1`). Per-account limits don't depend on it.
- **A friend's balance is visible to accepted friends**, by design (the Friends tab).
- **`cancelSignUp` needs only an email.** It can only delete an account whose email was
  never verified, so the worst case is someone restarting another person's unfinished
  sign-up.
- **The app waits for each request.** While it waits (up to a minute when Render's free
  plan wakes the server), the window doesn't respond.
- **Without a server the app falls back to the local SQLite file**, which the tests
  use. That file holds password hashes, as it did before.
