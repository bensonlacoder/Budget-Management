# Project Dining Budget

Project Dining Budget is a desktop app that helps Santa Clara University students
spend their dining points evenly across the quarter. Students log purchases (picking
items from SCU menus so prices fill in), see how much they can spend per day, per
week and per meal, get alerts when they overspend or are on track to run out, compare
their actual spending with their budget in charts, and see friends' balances.

The app is built with Qt 6 (C++17). Accounts and data are stored in PostgreSQL through
a hosted server ([server/](server/README.md)), so they persist across sessions,
restarts and computers. A local SQLite file is used when no server is set.

## Final project documents

| Document | Link |
| --- | --- |
| Demo video | [Watch on Google Drive](https://drive.google.com/file/d/1x84rGdclufPeb64WgM0qBIdMMeqdJQVd/view?usp=sharing) |
| Proposal | [docs/Proposal.pdf](docs/Proposal.pdf) |
| Interview summary | [docs/Interview summary.pdf](docs/Interview%20summary.pdf) |
| User requirements | [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) |
| Specifications | [docs/SPECIFICATIONS.md](docs/SPECIFICATIONS.md) |
| CRC diagram | [docs/crc-final.png](docs/crc-final.png) |
| ER diagram | [docs/er-diagram.png](docs/er-diagram.png) (also [SVG](docs/er-diagram.svg)) |
| Usability test summary | [docs/Usability Interview Summary.pdf](docs/Usability%20Interview%20Summary.pdf) |
| Usability test 1 (questions, notes, signatures) | [docs/Usability Testing Interview 1.pdf](docs/Usability%20Testing%20Interview%201.pdf) |
| Usability test 2 (questions, notes, signatures) | [docs/Usability Testing Interview 2.pdf](docs/Usability%20Testing%20Interview%202.pdf) |
| Security design | [SECURITY.md](SECURITY.md) |
| Menu price sources | [docs/dining-menu.md](docs/dining-menu.md) |

## Run in Qt Creator

1. Open `CMakeLists.txt` or `UI/UI.pro` in Qt Creator.
2. Select a Qt 6 desktop kit with a matching C++17 compiler.
3. Click **Run**.

The app connects to the hosted server by default, so no setup is needed to create an
account and sign in.

## Build, test, and run from a terminal

Run these commands from the repository root. Each block installs the
dependencies (CMake, a C++17 compiler, and Qt 6), then builds the project, runs
the tests, and launches the app.

### macOS (Homebrew)

```sh
brew install cmake qt
cmake -S . -B build -DCMAKE_PREFIX_PATH="$(brew --prefix qt)"
cmake --build build
ctest --test-dir build --output-on-failure
./build/app
```

### Ubuntu / Linux

```sh
sudo apt-get update
sudo apt-get install -y build-essential cmake qt6-base-dev libqt6sql6-sqlite
cmake -S . -B build
cmake --build build
ctest --test-dir build --output-on-failure
./build/app
```

### Windows with the installed Qt MinGW kit

First install Qt 6 with the **MinGW 64-bit** kit, **MinGW** compiler, **CMake**,
and **Ninja** using the [Qt Online Installer](https://www.qt.io/download-qt-installer).
Then run:

```powershell
$env:PATH = "C:\Qt\Tools\mingw1310_64\bin;C:\Qt\6.12.0\mingw_64\bin;C:\Qt\Tools\Ninja;C:\Qt\Tools\CMake_64\bin;" + $env:PATH
cmake -S . -B build -G Ninja -DCMAKE_PREFIX_PATH=C:/Qt/6.12.0/mingw_64 -DCMAKE_CXX_COMPILER=C:/Qt/Tools/mingw1310_64/bin/g++.exe -DCMAKE_C_COMPILER=C:/Qt/Tools/mingw1310_64/bin/gcc.exe
cmake --build build
ctest --test-dir build --output-on-failure
./build/app.exe
```

Adjust the Qt and MinGW paths for other installations. Use the compiler bundled
with your Qt kit. If an existing `build` directory uses another generator or
compiler, choose a new build directory in all commands. The UI tests take a few
minutes because they hash passwords the same way the real app does.

## Use the app

The main window has six tabs: **Purchases**, **Budget**, **Plan**, **Charts**,
**Friends** and **Profile**. Each tab and most buttons have an Alt-key shortcut
(the underlined letter). Exact rules and messages are in
[SPECIFICATIONS.md](docs/SPECIFICATIONS.md).

### Sign in

Create an account with your email address, a display name (up to 32 characters), a
quarter dining plan and a password of at least 8 characters. The app emails you a
6-digit code; enter it to finish creating the account. Then sign in with your email
and password; upper and lower case in the email don't matter. Your balance starts at
the plan's points.

- **Resend code** sends a new code and cancels the old one. Codes expire after 15
  minutes, and 5 wrong tries cancel a code.
- Signing in before verifying sends a new code first.
- **Forgot password?** on the sign-in screen emails a code for setting a new password.
- If two-step sign-in is on (Profile tab), the app also asks for an emailed code after
  your password. Each code signs in once.

### Purchases tab

Log what you buy and review your history.

1. Choose a date (up to today) and a location. Opening hours for SCU locations are
   fetched from the SCU dining site when available.
2. For SCU locations, pick a menu item to fill in its name and price, choose a size or
   portion and any add-ons, then adjust the total if your receipt differs. Choose
   **Enter receipt manually** for anything else.
3. Click **Log purchase**. The points are deducted from your balance.

The **Purchase history** table lists purchases, refunds and balance corrections. Use
**Filter by date** and the location list to narrow it, and **Clear filters** to show
everything again. Select an entry to:

- **Edit selected**: change its date, location, item or points.
- **Refund selected purchase**: record a full or partial refund for it.
- **Remove selected purchase** or **Remove selected refund**: asks first, then returns
  or deducts the points.

**Log standalone refund** records a refund that isn't for a logged purchase.

### Budget tab (sandbox)

Try out "what if" numbers without changing anything real. The tab starts from your
real balance and days left every time you open it; nothing you do here is saved,
added to history or shown to friends.

1. Enter points in **Amount**, then click **Set balance**, **Add points** or
   **Spend points**. **Successfully Updated** or an error appears below the buttons.
2. Change **Days left (including today)** (0 to 90). The per-day and next-7-days
   recommendations update immediately.
3. Click **Use my real numbers** to start over from your saved balance and days.

To change your real balance or days left, use the Profile tab.

### Plan tab

Your real spending plan.

- **Your spending plan** shows how much you can spend today, over the next 7 days,
  per meal and per campus day, plus your points left, days left and the projected
  balance at the end of the quarter based on the last 7 days of spending.
- **Reserve goal**: points to keep at the end of the quarter. The plan leaves them out,
  and a warning appears if your recent spending would end below the reserve.
- **Dining habits**: how many meals you eat on campus each weekday (0 to 10). Changes
  save immediately. **Upload CSV...** loads them from a file with one `day,meals` line
  per day.
- **Alerts**: turn on an alert for spending more than today's budget and one for being
  on track to run out before the quarter ends. Active alerts appear as a red banner
  and pop up at most once a day.

### Charts tab

Choose a **From** and **Through** date and **Daily** or **Weekly**. The bar chart shows
your actual net spending for each period with your budget as a dashed line. Below it,
a table lists each period's actual spending, budget and how far over or under budget
you were, and another table shows net points spent at each location.

### Friends tab

Shows your friend ID; **Copy ID** copies it. Enter a friend's ID and click **Send
request**. Requests you sent stay listed until they're answered. Accept or decline
incoming requests. Once a request is accepted, each of you sees the other's display
name and balance (never email or history). **Remove friend** asks first, then ends the
friendship for both people.

### Profile tab

- **Account**: edit your display name and email, and see your friend ID and plan.
- **Points**: see your balance and when it was last updated. **Correct balance** sets,
  adds or subtracts points; each correction appears in history.
- **Days left**: see the current quarter and days left from the SCU calendar.
  **Correct days** overrides the count (it still goes down by one each day), and
  **Reset days** returns to the calendar.
- **Change password**, turn **Two-step sign-in** on or off, and **Sign out**.
- **Delete account**: type `DELETE ACCOUNT` to turn on the button, then click it to
  permanently delete your account, history, settings and friends. You return to the sign-in screen, and the
  email can be used for a new account.

## Email codes

The server sends sign-up, password reset and two-step sign-in codes through a Google
Apps Script web app, [apps-script/send-code.gs](apps-script/send-code.gs), running on a
Gmail account used only for this app. Email codes work on any computer with internet
access and no setup, including a grader's, because the app asks the server and the
server asks the script. Tests never send email; they use a fake sender.

The app holds no secret. The script's URL and its shared secret are set only in
Render's dashboard (`EMAIL_SENDER_URL` and `EMAIL_SENDER_SECRET`), never in the code or
on GitHub. The script also protects itself:

- It refuses any request without the secret (its `SENDER_SECRET` script property), so
  only the server can use it.
- It only ever sends one fixed message containing a 6-digit code.
- It sends one email per address per minute and at most 5 per address per hour.
- It sends at most 90 emails a day in total, below Gmail's limit of about 100.

If sending fails (no internet, or a limit was reached), the app shows "Couldn't send
the code. Wait a minute, then try again."

**Set up a new sender (only if replacing the team's):**

1. Create a new Gmail account for the app. Don't use an SCU or personal account; SCU
   accounts can't share web apps with *Anyone*.
2. Signed in as that account, open [script.google.com](https://script.google.com),
   choose **New project**, and replace the contents of `Code.gs` with
   `apps-script/send-code.gs`. Save.
3. Make a long random secret (for example, run
   `python -c "import secrets; print(secrets.token_urlsafe(32))"`). In **Project
   Settings > Script properties**, add `SENDER_SECRET` with that value.
4. Choose **Deploy > New deployment**, select type **Web app**, set **Execute as** to
   *Me* and **Who has access** to *Anyone*, then **Deploy**. Google asks you to
   authorize sending email as that account; allow it. Copy the **Web app URL**
   (it ends in `/exec`). *Anyone* is needed because the server doesn't sign in to
   Google; the secret is what keeps others out.
5. In Render, open the service's **Environment** and set `EMAIL_SENDER_URL` to the URL
   and `EMAIL_SENDER_SECRET` to the secret. For a local server, put them in
   `server/.env`. To send codes from the app without any server, put both in an
   `email-sender.ini` file (see [email-sender.example.ini](email-sender.example.ini)).
6. After editing the script later, use **Deploy > Manage deployments > Edit > New
   version** so the URL stays the same.

## Hosted server

Accounts, purchases and friends are stored on a hosted server
([server/](server/README.md)): a FastAPI web API on Render with a Postgres database on
Neon. The app signs in to the server and never connects to the database, so it holds
no database password. See [SECURITY.md](SECURITY.md) for how accounts are protected.

The server address is `ServerClient::DefaultUrl` in [UI/serverclient.h](UI/serverclient.h).
To use another one, set the `DINING_POINTS_SERVER_URL` environment variable, or put
`url=` under `[server]` in `server.ini` in the app's local data folder. With no
address set, the app uses a local SQLite file instead, as described below. The tests
always use the local file.

## Scope and limitations

- Without a server, accounts are stored in a SQLite database, `budget.sqlite`, in the
  app's local data folder (on Windows, `%LOCALAPPDATA%\DiningPointsBudget`). Accounts
  and friends then exist only on that computer.
- Passwords are stored as salted PBKDF2 hashes, and points are stored as whole cents.
- Only quarter dining plans are offered.
- Days left come from SCU's 2026–27 calendar (in `src/quarter.cpp`). After Spring 2027
  the calendar needs updating; until then the app uses the saved count.
- The app does not connect to SCU's dining card system, which has no public API, so
  purchases are logged in the app. Built-in menu prices are a dated reference (see
  [docs/dining-menu.md](docs/dining-menu.md)).

## Tests and continuous integration

### Desktop app

```sh
cmake --build build
ctest --test-dir build --output-on-failure
```

CMake builds two test programs with [doctest](tests/doctest.h):

- `test_build`: every `tests/*.cpp` file, testing the model classes in `src/`.
  `tests/test_main.cpp` supplies the entry point.
- `ui_tests`: every `tests/ui/*.cpp` file, testing the tabs, the sign-in dialog and the
  account store with a real `QApplication` (offscreen in CTest).
  `tests/ui/remaining_days_test.cpp` supplies its `main()`.

| Files | Cover |
| --- | --- |
| `tests/balance_happy_case.cpp`, `tests/balance_edge_case.cpp` | Setting, adding and spending points; rejected amounts; two-decimal rounding |
| `tests/budget_happy_case.cpp`, `tests/budget_edge_case.cpp` | Daily and weekly advice; 0 and 90 day limits; fewer than 7 days; rounding down |
| `tests/reserve_projection_*.cpp` | Reserve goal, recent spending rate, end-of-quarter projection, today's budget |
| `tests/dining_habits_*.cpp` | Campus days and meals left, per-meal and per-day suggestions |
| `tests/habits_csv_*.cpp` | Reading dining habits from a CSV file, and every way a file can be wrong |
| `tests/quarter_*.cpp` | SCU quarter dates, days left, breaks between quarters, manual corrections |
| `tests/ui/auth_dialog_test.cpp` | Sign-up, email codes, sign-in, forgotten password, two-step sign-in |
| `tests/ui/budget_page_test.cpp`, `tests/ui/balance_test.cpp`, `tests/ui/remaining_days_test.cpp` | Budget tab sandbox |
| `tests/ui/plan_page_test.cpp` | Plan tab: advice, reserve, habits, CSV upload, alerts |
| `tests/ui/purchase_history_test.cpp`, `tests/ui/purchase_menu_test.cpp` | Logging, editing, refunding, removing and filtering purchases; menu prices |
| `tests/ui/spending_history_*.cpp`, `tests/ui/charts_page_test.cpp` | Location totals, past daily budgets, over/under budget comparison |
| `tests/ui/friends_page_test.cpp` | Friend requests, sent requests, removing friends |
| `tests/ui/profile_page_test.cpp`, `tests/ui/profile_text_test.cpp` | Profile edits, balance and days corrections, password, two-step sign-in, sign out |
| `tests/ui/local_accounts_test.cpp` | Every SQLite storage function, with success and failure cases |
| `tests/ui/remote_accounts_test.cpp` | The app's requests to the hosted server and how it reads the replies |
| `tests/ui/scumenu_test.cpp` | SCU locations, menu catalog and opening-hours parsing |
| `tests/ui/app_style_*.cpp`, `tests/ui/shortcuts_test.cpp` | Number and date formats, colors, unique keyboard shortcuts |

Model tests whose name starts with a specification ID (for example `SP-03:`) check
that specification's test cases. Tests that touch saved accounts use
`TestAccountStore` from `tests/ui/test_account_store.h`, which points the app at a
temporary database and deletes it afterwards, so your real accounts are never
modified. Pass `Profile::accountId` (not the email) to storage functions. Add new
tests to the matching file and put your name in an `// Author:` comment above each
test you write.

### Server

```sh
cd server
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The server tests (`server/tests/`) cover accounts, email codes, purchases, refunds,
corrections, plan settings, friends and security (tokens, hashing, rate limits and
request limits). They use an in-memory SQLite database and a fake email sender.

### Continuous integration

[.github/workflows/ci.yml](.github/workflows/ci.yml) runs on every push and pull
request. One job builds the app on Ubuntu and runs CTest; the other runs the server
tests on SQLite and on a real PostgreSQL 16 database. Open the repository's
**Actions** tab to inspect each run.

## Database

[docs/er-diagram.png](docs/er-diagram.png) shows every table, column, key and
relationship (also as [docs/er-diagram.svg](docs/er-diagram.svg), which opens in a
browser). It matches `SCHEMA` in [server/app/db.py](server/app/db.py); the local SQLite
file in [UI/localaccounts.cpp](UI/localaccounts.cpp) has the same tables except
`sessions`.

## Project structure

**Models (`src/`)**: calculations and validation, with no Qt widgets.

- `balance.*`: store points and reject invalid balance changes.
- `budget.*`: daily, weekly, per-meal and per-campus-day advice from the balance, days
  left, reserve goal and dining habits; today's budget; the end-of-quarter projection.
- `quarter.*`: SCU's quarter calendar and days left.
- `habitscsv.*`: read dining habits from an uploaded CSV file.

**Desktop app (`UI/`)**

- `main.cpp`: show sign-in, then build the main window.
- `appwindow.*`: build every tab for the signed-in account, keep them showing the real
  balance, and handle Sign out.
- `mainui.*` and `mainui.ui`: the main window and the Budget tab sandbox (edit the
  layout in Qt Designer).
- `authdialog.*`: sign in (with an emailed code when two-step sign-in is on), create
  an account, verify its email, or reset a password.
- `purchasespage.*`: log, edit, refund and remove purchases; filter history; show
  opening hours.
- `planpage.*`: the Plan tab; real advice, reserve goal, dining habits and alerts.
- `chartspage.*`: the Charts tab; spending chart, budget comparison and location totals.
- `friendspage.*`: the Friends tab.
- `profilepage.*` and `profiletext.*`: the Profile tab and the text it shows.
- `scumenu.*` and `lunchcatalog.cpp`: SCU locations, menu prices and hours parsing.
- `historylocations.h`: give linked refunds their purchase's location.
- `appstyle.*` and `formwidgets.*`: shared formats, colors, theme and form widgets.
- `localaccounts.*`: all saved data (accounts, balances, purchases, refunds,
  corrections, plan settings, friends). Pages call only these functions and never
  open storage themselves. Each function uses the server when one is set, otherwise
  the local SQLite file.
- `remoteaccounts.*` and `serverclient.*`: the server versions of those functions,
  and the HTTPS requests they send.
- `emailsender.*`: send codes directly through the Apps Script web app when no
  server is used.

**Other folders**

- `server/`: the hosted FastAPI server and its tests ([server/README.md](server/README.md)).
- `apps-script/`: the Google Apps Script that emails codes.
- `tests/` and `tests/ui/`: the desktop app's tests (see above).
- `docs/`: the project documents listed at the top of this file.
- `render.yaml`: how Render deploys the server.
- `.github/workflows/ci.yml`: build and test in GitHub Actions.

`MainUI` owns `Balance` and `Budget`. `Budget` references the same `Balance`, so
purchases and refills affect the next recommendation. Declare `Balance` first so
it outlives `Budget`. Keep calculations and validation in the models; keep widget
interaction and number formatting in the UI.
