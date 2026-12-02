"""Sign-up, verification, sign-in, two-step sign-in, password reset and deleting an
account."""

from app import db
from conftest import PASSWORD, sign_up


def create(client, email="new@scu.edu", password=PASSWORD, name="New", plan="basic"):
    return client.post("/accounts", json={"email": email, "password": password,
                                          "displayName": name, "diningPlanId": plan}).json()


# Author: Nathan Gu
def test_a_new_account_starts_with_its_plan_points(client):
    created = create(client, email="  New@SCU.edu ", plan="preferred")
    assert created["result"] == "Success"
    profile = created["profile"]
    assert profile["email"] == "new@scu.edu"
    assert profile["balance"] == 2617
    assert profile["remainingDays"] == 77
    assert len(profile["friendId"]) == 12


# Author: Nathan Gu
def test_sign_up_checks_each_field(client):
    assert create(client, email="not-an-email")["result"] == "InvalidEmail"
    assert create(client, name="   ")["result"] == "InvalidDisplayName"
    assert create(client, name="x" * 33)["result"] == "InvalidDisplayName"
    assert create(client, password="short")["result"] == "ShortPassword"
    assert create(client, plan="gold")["result"] == "InvalidDiningPlan"


# Author: Nathan Gu
def test_sign_in_needs_a_verified_email(client, mailbox):
    create(client)
    signed = client.post("/sessions", json={"email": "new@scu.edu", "password": PASSWORD}).json()
    assert signed == {"result": "EmailNotVerified"}


# Author: Nathan Gu
def test_a_verified_email_cant_be_taken_again(client, mailbox, alice):
    assert create(client, email="ALICE@scu.edu")["result"] == "EmailTaken"


# Author: Nathan Gu
def test_an_unverified_sign_up_can_be_replaced_or_cancelled(client, mailbox):
    first = create(client)["profile"]
    second = create(client, name="Again")["profile"]
    assert first["accountId"] != second["accountId"]
    assert client.post("/codes/verify/cancel", json={"email": "new@scu.edu"}).json()["result"] \
        == "Success"
    assert client.post("/codes/verify/send", json={"email": "new@scu.edu"}).json()["result"] \
        == "InvalidEmail"


# Author: Nathan Gu
def test_a_code_is_cancelled_after_five_wrong_tries(client, mailbox):
    create(client)
    client.post("/codes/verify/send", json={"email": "new@scu.edu"})
    right = mailbox.code("new@scu.edu")
    wrong = "000000" if right != "000000" else "111111"
    for _ in range(5):
        assert client.post("/codes/verify", json={"email": "new@scu.edu", "code": wrong}) \
            .json()["result"] == "InvalidCode"
    assert client.post("/codes/verify", json={"email": "new@scu.edu", "code": right}) \
        .json()["result"] == "InvalidCode"


# Author: Nathan Gu
def test_a_code_that_cant_be_emailed_is_reported(client, mailbox):
    create(client)
    mailbox.fail = True
    assert client.post("/codes/verify/send", json={"email": "new@scu.edu"}).json()["result"] \
        == "CodeNotSent"


# Author: Nathan Gu
def test_two_step_sign_in_needs_the_emailed_code(client, mailbox, alice):
    headers, _ = alice
    assert client.put("/me/two-step", headers=headers, json={"enabled": True}) \
        .json()["result"] == "Success"
    login = {"email": "alice@scu.edu", "password": PASSWORD}
    assert client.post("/sessions", json=login).json() == {"result": "CodeRequired"}
    assert client.post("/sessions/code", json={**login, "password": "wrong-pass"}) \
        .json()["result"] == "IncorrectCredentials"
    assert client.post("/sessions/code", json=login).json()["result"] == "Success"
    code = mailbox.code("alice@scu.edu", "signin")
    finished = client.post("/sessions/finish", json={**login, "code": code}).json()
    assert finished["result"] == "Success" and finished["token"]
    # The code works once.
    assert client.post("/sessions/finish", json={**login, "code": code}).json()["result"] \
        == "InvalidCode"


# Author: Nathan Gu
def test_a_password_reset_signs_out_everywhere(client, mailbox, alice):
    headers, _ = alice
    assert client.post("/codes/reset/send", json={"email": "alice@scu.edu"}).json()["result"] \
        == "Success"
    reset = client.post("/codes/reset", json={"email": "alice@scu.edu",
                                              "code": mailbox.code("alice@scu.edu", "reset"),
                                              "newPassword": "brand-new-pass"}).json()
    assert reset["result"] == "Success"
    assert client.get("/me", headers=headers).status_code == 401
    assert client.post("/sessions", json={"email": "alice@scu.edu",
                                          "password": "brand-new-pass"}).json()["result"] \
        == "Success"


# Author: Nathan Gu
def test_profile_changes_keep_emails_unique(client, mailbox, alice, bob):
    headers, _ = alice
    taken = client.put("/me", headers=headers, json={"displayName": "Al", "email": "bob@scu.edu"})
    assert taken.json()["result"] == "EmailTaken"
    saved = client.put("/me", headers=headers, json={"displayName": "Al", "email": "al@scu.edu"})
    assert saved.json()["result"] == "Success"
    assert client.get("/me", headers=headers).json()["profile"]["displayName"] == "Al"


# ---- Deleting an account ----

def delete(client, headers, password):
    return client.post("/me/delete", headers=headers, json={"password": password})


# Author: Nathan Gu
def test_deleting_an_account_removes_it_and_everything_saved_with_it(client, mailbox, alice, bob):
    headers, profile = alice
    bob_headers, _ = bob
    assert client.post("/me/purchases", headers=headers,
                       json={"date": "2026-11-20", "location": "Benson", "item": "Burrito",
                             "points": 12.5}).json()["result"] == "Success"
    assert client.post("/me/balance/corrections", headers=headers,
                       json={"mode": "Subtract", "amount": 5}).json()["result"] == "Success"
    assert client.post("/me/friends/requests", headers=bob_headers,
                       json={"friendId": profile["friendId"]}).json()["result"] == "Success"

    assert delete(client, headers, PASSWORD).json()["result"] == "Success"

    # Signed out everywhere, and the password no longer signs in.
    assert client.get("/me", headers=headers).status_code == 401
    assert client.post("/sessions", json={"email": "alice@scu.edu", "password": PASSWORD}) \
        .json()["result"] == "IncorrectCredentials"
    # Nothing is left behind, and Bob's pending request to Alice is gone.
    with db.engine().connect() as conn:
        for table in ("purchases", "corrections", "email_codes", "sessions"):
            left = conn.execute(db.text(f"SELECT COUNT(*) FROM {table} WHERE account_id = :a"),
                                {"a": profile["accountId"]}).scalar()
            assert left == 0, table
    assert client.get("/me/friends", headers=bob_headers).json()["friends"]["outgoing"] == []
    # The email can be used for a new account.
    sign_up(client, mailbox, "alice@scu.edu", "Alice again")


# Author: Nathan Gu
def test_deleting_an_account_ends_its_friendships(client, alice, bob):
    headers, profile = alice
    bob_headers, bob_profile = bob
    client.post("/me/friends/requests", headers=headers, json={"friendId": bob_profile["friendId"]})
    client.post("/me/friends/answers", headers=bob_headers,
                json={"friendId": profile["friendId"], "accept": True})
    assert len(client.get("/me/friends", headers=bob_headers).json()["friends"]["accepted"]) == 1

    assert delete(client, headers, PASSWORD).json()["result"] == "Success"
    assert client.get("/me/friends", headers=bob_headers).json()["friends"]["accepted"] == []


# Author: Nathan Gu
def test_deleting_an_account_needs_the_right_password(client, alice):
    headers, _ = alice
    assert delete(client, headers, "wrong-password").json()["result"] == "IncorrectCredentials"
    assert delete(client, headers, "").json()["result"] == "IncorrectCredentials"
    assert client.post("/me/delete", headers=headers, json={}).json()["result"] \
        == "IncorrectCredentials"
    # Nothing was deleted.
    assert client.get("/me", headers=headers).json()["result"] == "Success"


# Author: Nathan Gu
def test_deleting_an_account_needs_a_token(client, alice):
    assert client.post("/me/delete", json={"password": PASSWORD}).status_code == 401
    assert client.post("/me/delete", headers={"Authorization": "Bearer made-up"},
                       json={"password": PASSWORD}).status_code == 401


# Author: Nathan Gu
def test_password_guesses_to_delete_an_account_are_rate_limited(client, alice):
    headers, _ = alice
    for _ in range(10):
        assert delete(client, headers, "wrong-password").json()["result"] \
            == "IncorrectCredentials"
    refused = delete(client, headers, PASSWORD)
    assert refused.status_code == 429
    assert refused.json()["result"] == "TooManyAttempts"
    assert client.get("/me", headers=headers).json()["result"] == "Success"
