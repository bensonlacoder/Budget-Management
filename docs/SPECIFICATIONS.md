# Dining Points Budget Specifications

These specifications describe how the finished application behaves: its
calculations, validation rules and error messages. Each one lists the
requirements in [REQUIREMENTS.md](REQUIREMENTS.md) that it meets and the tests that
check it. Model tests whose name starts with a specification ID (for example
`SP-03:`) check that specification's numbered test cases directly.

Test locations:

- `tests/*.cpp`: model classes in `src/` (`Balance`, `Budget`, `Quarter`, `HabitsCsv`).
- `tests/ui/*.cpp`: the tabs, the sign-in dialog and the account store.
- `server/tests/*.py`: the hosted server's API and database rules.

See [Traceability](#traceability) at the end for every requirement and its
specification, and [Changed or removed requirements](#changed-or-removed-requirements)
for requirements that are no longer in scope.

## SP-01: Balance and starting points

**Requirements:** FR-01, FR-02

A new account starts with its dining plan's points for the quarter:

| Dining plan | Points |
| --- | --- |
| Basic Plan | 2,237 |
| Preferred Plan | 2,617 |
| Junior/Senior Plan | 1,536 |
| Apartment Plan | 336 |
| Graduate Plan | 336 |

The balance is shown on the Purchases, Plan, Profile and Budget tabs as
`700.00 points` (two decimal places, US number format). The `Balance` model class
itself starts at 0 until a value is set; the app always sets it from the saved
balance.

**Test cases:** a new `Balance` is 0. After `setBalance(700)`, `getBalance()` is 700.
A new account's balance equals its plan's points.

**Tests:** `tests/balance_happy_case.cpp`, `tests/ui/local_accounts_test.cpp`,
`server/tests/test_accounts.py` (`test_a_new_account_starts_with_its_plan_points`).

## SP-02: Add and spend points

**Requirements:** FR-03, FR-04, FR-09

**Add points** increases the balance by the entered amount. **Spend points**
decreases it by the entered amount. Spending the entire balance is allowed and
leaves 0. The user can make successive balance changes in the same session;
each change uses the latest balance. The balance is kept to two decimal places,
so any balance shown can be spent in full (for example, 0.70 + 0.10 shows 0.80
and spending 0.80 leaves 0). After each successful change the amount field clears
and `Successfully Updated` appears below the buttons.

**Test case:** start at 700, add 50 to get 750, spend 25 to get 725, then spend
725 to get 0.

**Tests:** `tests/balance_happy_case.cpp`, `tests/ui/balance_test.cpp`,
`tests/ui/budget_page_test.cpp`.

## SP-03: Prevent invalid balance changes

**Requirements:** FR-08

The balance can never go below 0. Spending more than the balance, or using a
negative amount, is rejected (`Balance` throws `std::invalid_argument`) and the
balance stays the same. The app shows `Not enough points. Enter an amount no
greater than your balance.` Amounts are accepted from 0 to 1,000,000 with two
decimal places; a blank amount shows an error and changes nothing.

**Test case:** start at 725. `subtract(726)` and `add(-5)` both throw, and the
balance is still 725.

**Additional invalid-input cases:** `subtract(-5)` throws and preserves the
balance. Constructing `Balance(-5)` throws. Setting an existing balance to a
negative amount throws and preserves its previous value. Check the unchanged
balance immediately after each rejected operation.

**UI test:** set 700 points, then try to spend 701. The app shows the
insufficient-points message and preserves the displayed balance and both
recommendations. Spending 70 afterward succeeds, showing 630 points, 8.18 per day,
and 57.27 for the next 7 days with 77 days remaining.

**Tests:** `tests/balance_edge_case.cpp`, `tests/ui/budget_page_test.cpp`.

## SP-04: Recommend daily and weekly spending

**Requirements:** FR-05, FR-06, FR-07, FR-08, FR-16

Remaining days counts today and must be a whole number from 0 to 90, inclusive.
Zero days means the budgeting period has ended.
The days remaining come from the quarter calendar (SP-05), or from a manual
correction on the Profile tab. The count goes down by one each day, including
while the app is open, and never below 0. On the Budget tab, which is a sandbox
(SP-06), typed day counts are validated when the
user presses Enter or leaves the field; arrow adjustments are validated immediately.
If the user enters more than 90 days, the app restores the previous day count,
keeps the existing recommendations, and displays `Remaining days must be between
0 and 90, including today. Your previous day count has been kept.`
Constructing a `Budget` or calling `setRemainingDays` with a value outside
this range throws `std::invalid_argument`. A rejected update leaves the previous
remaining-day count unchanged.

- With 0 days remaining, both recommendations equal the current balance; the balance is unchanged.
- With at least 1 day remaining, per day = current balance / remaining days, rounded down to the
  nearest hundredth so following the advice never spends more than the balance.
- Next 7 days = current balance x 7 / remaining days, rounded down the same way, or the whole
  balance if fewer than 7 days remain, including 0.
- Recommendations use the latest balance and update when the balance or days change.
- When a reserve goal is set (SP-07), "balance" in these rules means the spendable
  points: balance minus the reserve, never below 0.
- The Plan tab shows the real plan: points left, days left, spendable points, per-day
  and next-7-days advice, and the projected end-of-quarter balance (SP-07).

**Test case:** with 700 points and 70 days, per day is 10 and next 7 days is 70.
Change to 3 days: next 7 days becomes 700. Values of 0, 1, and 90 days are accepted.
Change to 0 days: both recommendations become 700 and the balance remains 700.
Setting -1 or 91 days throws and leaves the previous remaining-day count unchanged.
Use `doctest::Approx` for calculated values.

**Balance-update cases:** with 700 points and 70 days, setting the balance to
770 or adding 70 updates the recommendations to 11 per day and 77 per week.
Independently, spending 70 from 700 updates them to 9 per day and 63 per week.

**Constructor and upper-bound cases:** constructing a `Budget` with -1 or 91
days throws. Constructing with 90 days and updating from 30 to 90 days both
succeed and produce recommendations based on the new day count.

**UI regression test:** enter 91 or 366 days. The app shows the range message,
retains the previous day count and recommendations, and remains usable. Entering
90 afterward succeeds and clears the error.

**Tests:** `tests/budget_happy_case.cpp`, `tests/budget_edge_case.cpp`,
`tests/ui/remaining_days_test.cpp`, `tests/ui/plan_page_test.cpp`.

## SP-05: Quarter calendar and days remaining

**Requirements:** FR-05, FR-22, FR-39

Days remaining are calculated from SCU's 2026–27 undergraduate calendar, from
the first day of classes through the last day of finals, counting both:

| Quarter | Start | End | Length |
| --- | --- | --- | --- |
| Fall 2026 | 2026-09-21 | 2026-12-11 | 82 days |
| Winter 2027 | 2027-01-04 | 2027-03-19 | 75 days |
| Spring 2027 | 2027-03-30 | 2027-06-10 | 73 days |

Source: SCU Undergraduate Bulletin 2026–27. Spring's start differs by one day
between SCU sources; March 30 is used. The dates live in `src/quarter.cpp`.

- During a quarter, days remaining are the days from today through the last day
  of finals, counting today. On 2026-11-22 that is 20.
- Between quarters, days remaining are the next quarter's full length, and the
  Profile tab shows the date it starts. On 2026-12-20 that is Winter's 75.
- After the last listed quarter, the Profile tab says the calendar needs
  updating, and the app uses the saved day count until the user corrects it.
- A manual correction from the Profile tab (**Correct days**, 0 to 90) takes
  priority over the calendar and goes down by one each day. **Reset days** clears
  it and returns to the calendar value. Reset is unavailable when there is no
  correction or the calendar has ended.

**Test cases:** the first day of Winter gives 75 and its last day gives 1;
2026-12-12 and 2026-12-20 are breaks before Winter; 2027-06-11 reports that the
calendar has ended; a correction of 40 on 2026-11-22 gives 40 instead of 20.

**Tests:** `tests/quarter_happy_case.cpp`, `tests/quarter_edge_case.cpp`,
`tests/ui/profile_page_test.cpp`, `server/tests/test_money.py`
(`test_days_left_can_be_corrected_and_reset`).

## SP-06: Budget tab sandbox

**Requirements:** FR-36

The Budget tab starts from the real balance and days remaining each time it is
opened, and **Use my real numbers** reloads them. Set, Add, Spend and day
changes there update only that tab's recommendations; nothing is saved, added to
history, or shown to friends. The tab is labelled `Sandbox: changes here aren't
saved`, and it has no Reset days button. Real corrections are made on the
Profile tab (SP-14). If the real numbers can't be loaded, the tab shows
`Could not load your real numbers. Try again.`

**Test cases:** after Set, Add, Spend and a day change on the Budget tab, the
saved balance, days correction and history are unchanged. **Use my real
numbers** restores the real balance and days after sandbox changes.

**Tests:** `tests/ui/budget_page_test.cpp`.

## SP-07: Reserve goal, spending rate and projection

**Requirements:** FR-37, FR-39, FR-42, FR-43

The reserve goal is the number of points to keep at the end of the quarter. It
defaults to 0 and is kept to the nearest hundredth.

- A reserve that is negative, not a number, or more than the current balance is
  rejected (`std::invalid_argument`), and the previous reserve is kept.
- Spendable points = balance - reserve, never below 0. If the balance later falls
  below the reserve, spendable points and all advice are 0 until the reserve is lowered.
- Daily and weekly advice (SP-04) divide the spendable points instead of the balance.
- **Recent spending rate** = net points spent over the last 7 days, counting today,
  divided by 7. Net spending is purchases plus balance corrections that lowered the
  balance, minus refunds dated in the same 7 days. A rate below 0 counts as 0. It is
  worked out from the history, so it covers spending the user didn't log as a purchase.
- **Projected end balance** = balance - rate x days remaining, to the nearest
  hundredth. It can be negative, which means the points run out before the quarter ends.
- The reserve warning shows when the projected end balance is less than the reserve.
- The run-out condition (for the alert in FR-42) is a projected end balance below 0.

**Test cases:** with 700 points, 70 days and a 140-point reserve, per day is 8 and
next 7 days is 56. A reserve of -1 or 701 is rejected and the previous reserve
stays. Spending 600 of the 700 leaves 0 spendable points. With 700 points, 70 days,
a 140-point reserve and a rate of 9 per day, the projection is 70 and the warning
shows; at 8 per day the projection is 140 and it does not. At 11 per day the
projection is -70, so the points run out.

**Tests:** `tests/reserve_projection_happy_case.cpp`,
`tests/reserve_projection_edge_case.cpp`, `tests/ui/plan_page_test.cpp`,
`tests/ui/spending_history_*.cpp`.

## SP-08: Dining habits and per-meal suggestions

**Requirements:** FR-38, FR-39, FR-40

Dining habits are the number of meals eaten on campus on each weekday, Monday
through Sunday, each from 0 to 10. A day with 0 meals is not a campus day. A meal
count outside 0 to 10 is rejected and the previous habits are kept.

- The remaining campus days and meals count the days remaining (SP-05) starting
  today, using each day's weekday.
- Points per meal = spendable points / remaining campus meals, and points per campus
  day = spendable points / remaining campus days, each rounded down to the nearest
  hundredth.
- With no habits entered, or no campus days left, both suggestions are 0 and the
  Plan tab shows only the daily and weekly advice.
- Suggestions update when the balance, days remaining, reserve or habits change.
- On the Plan tab, each weekday has a meals box (0 to 10). A change is saved right away.

**Uploading habits (CSV):** **Upload CSV...** reads a text file with one day per line,
the day and its meals separated by a comma:

```csv
day,meals
Monday,2
Wednesday,3
Fri,1
```

- The `day,meals` header is optional. Blank lines and spaces around values are ignored.
- Days are full English names or three-letter abbreviations, in any case. Days not
  listed have 0 meals, and each day may be listed only once.
- Meals are whole numbers from 0 to 10. At least one day must be listed.
- Files over 10 KB are rejected. If any line is wrong, nothing changes and the message
  names the first bad line, for example `Line 3: "Funday" isn't a day of the week.`

**Test cases:** with 2 meals on Monday through Friday, 14 days starting on a Monday
have 10 campus days and 20 meals; with 400 spendable points that is 20 per meal and
40 per campus day. 3 days starting on a Saturday have 1 campus day. Habits of all 0,
or a meal count of 11, give no suggestions or are rejected.

**Tests:** `tests/dining_habits_happy_case.cpp`, `tests/dining_habits_edge_case.cpp`,
`tests/habits_csv_happy_case.cpp`, `tests/habits_csv_edge_case.cpp`,
`tests/ui/plan_page_test.cpp`.

## SP-09: Spending alerts

**Requirements:** FR-41, FR-42

The Plan tab has two alert choices, each off until turned on, saved separately:

- **Over today's budget:** applies when today's net spending (SP-07's rules,
  counting only today) is more than today's budget. Today's budget is the daily
  advice (SP-04) worked out from the balance before today's spending, so spending
  today doesn't lower its own limit: (balance + spent today - reserve) / days
  remaining, rounded down to the hundredth.
- **Run out before the quarter ends:** applies when the projected end balance
  (SP-07) is below 0.

Neither applies once the quarter has ended (0 days remaining). An alert that is
off never appears. While an alert that is on applies, the Plan tab shows it in a
red banner at the top, and the app pops it up once a day, at most, the first time
it applies after sign-in or after the balance, days, reserve, or alert choice
changes. The banner disappears when the alert stops applying.

**Test cases:** with 695 points left after spending 25 today, no reserve and 72
days, today's budget is (695 + 25) / 72 = 10 and the over-budget alert applies;
with 710 left after spending exactly 10, it does not. With 700 points, 70 days and
11 points a day of recent spending, the run-out alert applies; at 10 a day it does
not. With either alert off, nothing appears.

**Tests:** `tests/reserve_projection_*.cpp`, `tests/ui/plan_page_test.cpp`,
`server/tests/test_money.py` (`test_plan_settings_are_checked_and_saved`).

## SP-10: Purchases, refunds and history

**Requirements:** FR-10, FR-11, FR-31, FR-32, FR-33

**Logging a purchase.** The Purchases tab takes a date, a location and the points
spent. For SCU locations the user can pick a menu item, size or portion and add-ons,
and the app fills in the name and price; the total can then be adjusted to match the
receipt. **Enter receipt manually** is used for anything else. Location and item are
up to 100 characters, the location is required, and the points must be more than 0
and at most 1,000,000. A purchase that costs more than the saved balance is refused
with `This purchase costs more points than your saved balance.` Opening hours are
fetched from the SCU dining site when available; otherwise the tab shows
`Hours unavailable`.

**Refunds.** **Refund selected purchase** records a full or partial refund linked to
that purchase; **Log standalone refund** records one without a purchase. Refunds add
their points back to the balance.

**History.** The history table shows purchases, refunds and balance corrections,
newest first, with each entry's date, location, item and balance change.

- Date filters are inclusive. A linked refund follows the current location of its
  original purchase. Standalone refunds and balance corrections appear when the
  location filter is set to All locations. **Clear filters** shows everything again.
- During a quarter listed in the calendar, purchase date controls allow dates from the
  first day of classes through today. Outside a listed quarter they allow dates through
  today. Editing a purchase from an earlier quarter keeps its date allowed.
- **Edit selected** changes a purchase's date, location, item or points, or a
  refund's date, points or note. Balance corrections can't be edited or removed
  there; Edit and Remove are disabled while one is selected.
- A linked refund can't be dated before its purchase, and a purchase can't be moved to
  a date after one of its refunds. The refunds of a purchase can't add up to more than
  the purchase (`Refunded points cannot exceed the purchase total.`).
- Removing a purchase or refund asks for confirmation first. Removing a purchase also
  removes all its linked refunds, and the balance increases by the unrefunded part of
  the purchase. Removing a refund on its own deducts the points it returned.
- Any edit or removal that would make the balance negative is rejected with
  `This change would make your balance negative.` and nothing changes.

**Test cases:** filtering by a date range and a location shows only the matching
purchases and their refunds; an edit that the balance can't afford is refused; a
refund for more than the rest of its purchase is refused; a refund can't be dated
before its purchase; removing a purchase returns only its unrefunded points.

**Tests:** `tests/ui/purchase_history_test.cpp`, `tests/ui/purchase_menu_test.cpp`,
`tests/ui/scumenu_test.cpp`, `tests/ui/local_accounts_test.cpp`,
`server/tests/test_money.py`.

## SP-11: Spending charts and budget comparison

**Requirements:** FR-12, FR-13, FR-14

The Charts tab has a **From** and **Through** date and a **Daily** or **Weekly**
choice. It shows a bar chart of actual net spending per period with the budget as a
dashed line, a comparison table (Period, Actual, Budget, Difference) and a table of
net points per location.

- Location totals and the daily and weekly charts use transactions dated within the
  selected range. Purchases add to spending, refunds reduce spending on the refund date,
  and balance corrections that lower the balance count as **Unlogged**. Standalone
  refunds reduce spending under **Standalone refunds**. Corrections that increase the
  balance are excluded.
- Each day is compared with the daily budget it had at its start, so a day's budget
  doesn't change after the day is over. It is rebuilt from the history rather than
  stored: the day's starting balance is today's balance with every change dated on or
  after that day undone, and its days remaining are today's plus the days that have
  passed. The budget is then (starting balance - reserve) / days remaining, rounded
  down to the hundredth, as in SP-04 and SP-09. The current reserve goal is used for
  every day, since past reserve goals aren't saved.
- Weeks run Monday through Sunday. A week's budget is the sum of the daily budgets of
  its days inside the selected range, so a partial week at either end counts only
  those days. Date ranges end today at the latest.
- The Difference column reads `On budget`, `X over` or `X under`.
- A start date after the end date shows `Choose a start date on or before the end
  date.` A range with no transactions shows `No spending or refunds in this date range.`

**Test cases:** a day's budget is the one it had at its start, and spending more
today changes no past budget; refunds and lowering corrections count in net
spending; weeks are keyed by their Monday; both end dates are included; a reserve
above a day's balance gives that day a budget of 0; days over, under and on budget
are labelled correctly.

**Tests:** `tests/ui/spending_history_happy_case.cpp`,
`tests/ui/spending_history_edge_case.cpp`, `tests/ui/charts_page_test.cpp`.

## SP-12: Accounts, sign-in and email verification

**Requirements:** FR-17, FR-18, FR-19, FR-46

- **Create an account** takes an email address, a display name (1 to 32
  characters), a dining plan and a password of at least 8 characters, entered
  twice. Emails are compared without regard to case and must look like
  `name@domain.tld`.
- The app emails a 6-digit code. The account can't be used until the code is
  entered. **Resend code** sends a new code and cancels the old one. Codes expire
  after 15 minutes, and 5 wrong tries cancel a code.
- Signing in before verifying sends a new code first. If the code can't be emailed,
  the sign-up is undone and the app shows `Couldn't send the code. Wait a minute,
  then try again.`
- A wrong email and a wrong password give the same message, `Incorrect email or
  password.`, so the app doesn't reveal which emails have accounts.
- Repeated password guesses are rate limited; the app then shows `Too many tries.
  Wait 15 minutes, then try again.`
- **Sign out** on the Profile tab ends the session and returns to the sign-in screen.
  The signed-in account's email is shown on the Profile tab.

**Test cases:** creating an account sends a code, and the account works once the
code is entered; signing in before verifying sends a code first; a code is
cancelled after five wrong tries; a sign-up whose code can't be sent is undone; a
verified email can't be used for a second account; unknown email and wrong password
look the same.

**Tests:** `tests/ui/auth_dialog_test.cpp`, `tests/ui/local_accounts_test.cpp`,
`tests/ui/remote_accounts_test.cpp`, `server/tests/test_accounts.py`,
`server/tests/test_security.py`.

## SP-13: Passwords and two-step sign-in

**Requirements:** FR-21, FR-48

- **Change password** on the Profile tab needs the current password and the new
  one twice (at least 8 characters). Changing it signs out every other device.
- **Forgot password?** on the sign-in screen emails a 6-digit code (same rules as
  SP-12). Entering the code and a new password sets it and signs out every device.
- **Two-step sign-in** on the Profile tab is off by default. While it is on, signing
  in also needs a 6-digit code emailed after the password. The code can be resent,
  works once, and follows the same expiry and attempt limits. If the setting can't
  be saved, the check box goes back to its previous state.

**Test cases:** mismatched new passwords are refused; a reset signs out everywhere;
two-step sign-in asks for a code after the password; a sign-in code that can't be
sent keeps the user on the sign-in screen.

**Tests:** `tests/ui/auth_dialog_test.cpp`, `tests/ui/profile_page_test.cpp`,
`server/tests/test_accounts.py`, `server/tests/test_security.py`.

## SP-14: Profile, balance corrections and last updated

**Requirements:** FR-05, FR-15, FR-19, FR-20, FR-47

The Profile tab shows the account's display name, email, friend ID, dining plan,
points left and when the balance was last updated.

- **Save profile** changes the display name (1 to 32 characters) and email. An email
  already used by another account is refused.
- **Correct balance** sets the real balance to an amount, or adds or subtracts one
  (0 to 1,000,000). Each correction is saved as a history entry dated today and
  shown as `Balance correction`. A correction that lowers the balance counts as
  unlogged spending (SP-07, SP-11). A correction that would make the balance negative
  is refused. A correction that changes nothing adds no entry.
- **Correct days** and **Reset days** work as described in SP-05.
- **Last updated** shows the date and time of the most recent saved change to the
  balance (a purchase, refund, edit, removal or correction), or `Not yet` for a new
  account.

**Test cases:** Set, Add and Subtract each add a history entry and update the
balance; subtracting more than the balance is refused; an invalid display name or
email is refused and the profile keeps its old values.

**Tests:** `tests/ui/profile_page_test.cpp`, `tests/ui/profile_text_test.cpp`,
`server/tests/test_accounts.py`, `server/tests/test_money.py`.

## SP-15: Friends

**Requirements:** FR-24, FR-25, FR-26, FR-27, FR-28, FR-29, FR-30

- Each account has a 12-character friend ID, shown on the Friends and Profile tabs
  with a **Copy ID** button. IDs are matched without regard to case or surrounding
  spaces.
- **Send request** sends a request to an exact friend ID. Sent requests are listed
  as waiting until the other person accepts or declines.
- Incoming requests can be accepted or declined. Once accepted, both people see each
  other's display name, friend ID and balance, and nothing else: no email, history or
  sign-in details.
- **Remove friend** asks for confirmation, then ends the friendship for both people.
  Either person can send a new request afterwards.
- Errors: a blank ID (`Enter a friend ID.`), an unknown ID, the user's own ID
  (`Enter someone else's friend ID.`), an existing friend (`You are already
  friends.`), a request already sent (`Your friend request is already pending.`) and a
  request the other person already sent (`This person has already sent you a
  request.`).

**Test cases:** a friend's balance is visible only after the request is accepted;
requests to unknown or own IDs are refused; removing a friend ends it for both, and
either can send a new request.

**Tests:** `tests/ui/friends_page_test.cpp`, `tests/ui/local_accounts_test.cpp`,
`server/tests/test_friends.py`.

## SP-16: Data storage and persistence

**Requirements:** FR-23

- All data (accounts, balances, purchases, refunds, corrections, plan settings,
  alert choices and friends) is saved as soon as it changes and is still there after
  the app is closed and reopened.
- By default the app uses the hosted server: a FastAPI web API on Render with a
  PostgreSQL database on Neon. The app never connects to the database itself. Without
  a server address the app uses a local SQLite file instead, with the same tables
  except `sessions`. See [er-diagram.png](er-diagram.png).
- Points are stored as whole hundredths (cents) so totals are exact. The database
  refuses negative balances and purchases or refunds of 0 or less.
- Passwords, email codes and sign-in tokens are stored only as salted hashes.
- A change that is refused (for example, one that would make the balance negative)
  saves nothing: each change runs in one database transaction.
- Every server request for a user's data needs that user's sign-in token, and the
  account always comes from the token, never from the request.

**Test cases:** reopening the account store returns every saved value; a refused
change leaves the database unchanged; every `/me` route refuses a missing or made-up
token; the account comes from the token, not the request.

**Tests:** `tests/ui/local_accounts_test.cpp`, `tests/ui/remote_accounts_test.cpp`,
`server/tests/test_security.py`, `server/tests/test_money.py`.

## SP-17: Deleting an account

**Requirements:** FR-49

- The Profile tab's **Delete account** section takes the account's password. With
  the field empty, the app shows `Enter your password to delete your account.` and
  asks nothing.
- The app then asks `Delete the account for <email>? Your purchase history, plan
  settings and friends will be deleted too. This can't be undone.` Cancel is the
  default button, so pressing Enter deletes nothing. Choosing Cancel shows `Your
  account was not deleted.`
- A wrong password deletes nothing and shows `That password is incorrect. Your
  account was not deleted.` The password field is cleared after every attempt.
  Repeated wrong passwords are rate limited on the server, like sign-in (SP-12).
- When the password is right, the account and every row that belongs to it are
  deleted in one transaction: purchases, refunds, corrections, plan settings,
  friendships in both directions, friend requests sent or received, email codes and,
  on the server, every sign-in session. Friends stop seeing the account at once.
- The window closes and the sign-in screen shows `Your account was deleted.` The email
  address can then be used to create a new account, which starts fresh.

**Test cases:** a wrong or empty password deletes nothing; Cancel deletes nothing;
after deleting, the account can't sign in, no rows remain for it in any table, its
friend no longer sees it and a pending request to it is gone; the same email can
sign up again with the plan's starting points; the server refuses a missing token and
rate limits password guesses.

**Tests:** `tests/ui/local_accounts_test.cpp`, `tests/ui/profile_page_test.cpp`,
`tests/ui/profile_text_test.cpp`, `tests/ui/remote_accounts_test.cpp`,
`server/tests/test_accounts.py`.

## Traceability

| Requirement | Specification |
| --- | --- |
| FR-01, FR-02 | SP-01 |
| FR-03, FR-04, FR-09 | SP-02 |
| FR-05 | SP-04, SP-05, SP-14 |
| FR-06, FR-07, FR-16 | SP-04 |
| FR-08 | SP-03, SP-04 |
| FR-10, FR-11, FR-31, FR-32, FR-33 | SP-10 |
| FR-12, FR-13, FR-14 | SP-11 |
| FR-15, FR-20, FR-47 | SP-14 |
| FR-17, FR-18, FR-19, FR-46 | SP-12 |
| FR-49 | SP-17 |
| FR-21, FR-48 | SP-13 |
| FR-22 | SP-05 |
| FR-23 | SP-16 |
| FR-24 to FR-30 | SP-15 |
| FR-36 | SP-06 |
| FR-37, FR-43 | SP-07 |
| FR-38, FR-40 | SP-08 |
| FR-39 | SP-05, SP-07, SP-08 |
| FR-41, FR-42 | SP-09 |

## Changed or removed requirements

These requirements were in earlier versions of [REQUIREMENTS.md](REQUIREMENTS.md)
and are no longer in scope. Their IDs are not reused.

- **FR-34 and FR-35 (connect a dining card and import transactions automatically):**
  removed. SCU's card system has no public API, and we were not authorized to connect
  to it. Our usability tests confirmed that typing in every purchase was tedious, so
  we addressed that instead with the SCU menu picker on the Purchases tab (SP-10),
  which fills in the item, size, add-ons and price from the location's menu.
- **FR-44 and FR-45 (find meals at or below a point limit, and save menu sections):**
  built, then removed when the menu bar was replaced by tabs. Looking up items and
  their prices is now part of logging a purchase: the SCU menu picker on the
  Purchases tab (SP-10) lists each location's items, sizes, add-ons and prices.
