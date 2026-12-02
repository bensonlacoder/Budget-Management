"""Who can do what: tokens, isolation between accounts, rate limits and request limits."""

import pytest

from app import config, db, emails
from conftest import PASSWORD, sign_up


# Author: Nathan Gu
def test_every_me_route_needs_a_token(client):
    for method, path in [("get", "/me"), ("get", "/me/purchases"), ("get", "/me/history"),
                         ("get", "/me/friends"), ("get", "/me/plan"),
                         ("post", "/me/purchases"), ("delete", "/me/days")]:
        response = getattr(client, method)(path)
        assert response.status_code == 401, path
        assert response.json() == {"result": "StorageError"}


# Author: Nathan Gu
def test_a_made_up_token_is_refused(client, alice):
    response = client.get("/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert response.status_code == 401


# Author: Nathan Gu
def test_the_account_comes_from_the_token_not_the_request(client, alice, bob):
    alice_headers, _ = alice
    bob_headers, bob_profile = bob
    # Alice can't reach Bob's purchase even when she knows its ID.
    bought = client.post("/me/purchases", headers=bob_headers,
                         json={"date": "2026-01-05", "location": "Benson", "item": "Lunch",
                               "points": 10}).json()
    assert bought["result"] == "Success"
    purchase_id = client.get("/me/purchases", headers=bob_headers).json()["purchases"][0]["id"]
    assert client.delete(f"/me/purchases/{purchase_id}",
                         headers=alice_headers).json()["result"] == "PurchaseUnavailable"
    assert client.get("/me/purchases", headers=alice_headers).json()["purchases"] == []
    # And /me is always the caller's own profile.
    assert client.get("/me", headers=alice_headers).json()["profile"]["email"] == "alice@scu.edu"
    assert bob_profile["email"] == "bob@scu.edu"


# Author: Nathan Gu
def test_signing_out_ends_the_token(client, alice):
    headers, _ = alice
    assert client.delete("/sessions/current", headers=headers).json()["result"] == "Success"
    assert client.get("/me", headers=headers).status_code == 401


# Author: Nathan Gu
def test_tokens_are_stored_only_as_hashes(client, alice):
    headers, _ = alice
    token = headers["Authorization"].split()[1]
    stored = db.reading(lambda conn: [r.token_hash for r in
                                      conn.execute(db.text("SELECT token_hash FROM sessions"))])
    assert token not in stored and len(stored) == 1


# Author: Nathan Gu
def test_passwords_are_stored_only_as_salted_hashes(client, alice):
    row = db.reading(lambda conn: db.one(conn, "SELECT salt, hash FROM accounts"))
    assert PASSWORD not in row.hash and len(bytes.fromhex(row.salt)) == 16


# Author: Nathan Gu
def test_changing_the_password_signs_out_other_devices(client, alice):
    headers, _ = alice
    other = client.post("/sessions", json={"email": "alice@scu.edu", "password": PASSWORD}).json()
    other_headers = {"Authorization": "Bearer " + other["token"]}
    changed = client.post("/me/password", headers=headers,
                          json={"currentPassword": PASSWORD, "newPassword": "new-password-1"})
    assert changed.json()["result"] == "Success"
    assert client.get("/me", headers=headers).status_code == 200
    assert client.get("/me", headers=other_headers).status_code == 401


# Author: Nathan Gu
def test_password_guessing_is_rate_limited(client, alice):
    # Signing up used 1 of the 10 password checks allowed per 15 minutes.
    results = [client.post("/sessions", json={"email": "alice@scu.edu", "password": "wrong-guess"})
               for _ in range(10)]
    assert [r.json()["result"] for r in results[:9]] == ["IncorrectCredentials"] * 9
    assert results[9].status_code == 429
    assert results[9].json()["result"] == "TooManyAttempts"
    # Even the right password is refused until the window passes.
    assert client.post("/sessions", json={"email": "alice@scu.edu", "password": PASSWORD}) \
        .status_code == 429


# Author: Nathan Gu
def test_unknown_email_and_wrong_password_look_the_same(client, alice):
    unknown = client.post("/sessions", json={"email": "nobody@scu.edu", "password": PASSWORD})
    wrong = client.post("/sessions", json={"email": "alice@scu.edu", "password": "wrong-pass"})
    assert unknown.json() == wrong.json() == {"result": "IncorrectCredentials"}


# Author: Nathan Gu
def test_huge_requests_are_refused(client):
    response = client.post("/accounts", content=b"x" * (70 * 1024),
                           headers={"Content-Type": "application/json"})
    assert response.status_code == 413


# Author: Nathan Gu
def test_malformed_requests_get_a_plain_error(client):
    response = client.post("/accounts", content=b"{not json",
                           headers={"Content-Type": "application/json"})
    assert response.status_code == 400
    assert response.json() == {"result": "StorageError"}


class _FakeReply:
    status_code = 200

    @staticmethod
    def json():
        return {"ok": True}


# Author: Nathan Gu
def test_the_email_sender_gets_the_secret(monkeypatch):
    sent = []
    monkeypatch.setattr(emails.httpx, "post", lambda url, json, **_: sent.append(json) or _FakeReply())
    monkeypatch.setattr(config, "EMAIL_SENDER_URL", "https://script.google.com/macros/s/x/exec")
    monkeypatch.setattr(config, "EMAIL_SENDER_SECRET", "team-secret")
    assert emails._send_with_apps_script("a@scu.edu", "123456", "verify")
    assert sent == [{"email": "a@scu.edu", "code": "123456", "purpose": "verify",
                     "secret": "team-secret"}]


# Author: Nathan Gu
def test_no_email_is_sent_without_an_https_sender(monkeypatch):
    monkeypatch.setattr(emails.httpx, "post", lambda *a, **k: pytest.fail("sent anyway"))
    for url in ["", "http://script.google.com/macros/s/x/exec"]:
        monkeypatch.setattr(config, "EMAIL_SENDER_URL", url)
        assert not emails._send_with_apps_script("a@scu.edu", "123456", "verify")
