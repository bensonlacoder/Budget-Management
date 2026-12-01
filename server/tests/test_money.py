"""Balance, days left, purchases, refunds, history and Plan tab settings."""


def buy(client, headers, points, date="2026-01-05", location="Benson", item="Lunch"):
    return client.post("/me/purchases", headers=headers,
                       json={"date": date, "location": location, "item": item,
                             "points": points}).json()


def refund(client, headers, points, purchase_id="", date="2026-01-06", note=""):
    return client.post("/me/refunds", headers=headers,
                       json={"date": date, "points": points, "purchaseId": purchase_id,
                             "note": note}).json()


def first_purchase(client, headers):
    return client.get("/me/purchases", headers=headers).json()["purchases"][0]["id"]


# Author: Nathan Gu
def test_purchases_and_refunds_change_the_balance(client, alice):
    headers, profile = alice
    assert profile["balance"] == 2237
    assert buy(client, headers, 12.345) == {"result": "Success", "newBalance": 2224.65}
    purchase = first_purchase(client, headers)
    assert refund(client, headers, 2.35, purchase)["newBalance"] == 2227.0
    assert refund(client, headers, 10.01, purchase)["result"] == "RefundTooLarge"
    assert refund(client, headers, 1, purchase, date="2026-01-04")["result"] \
        == "RefundBeforePurchase"
    # Removing the purchase returns only what wasn't refunded.
    removed = client.delete(f"/me/purchases/{purchase}", headers=headers).json()
    assert removed["newBalance"] == 2237.0
    assert client.get("/me/history", headers=headers).json()["history"] == []


# Author: Nathan Gu
def test_a_purchase_cant_spend_more_than_the_balance(client, alice):
    headers, _ = alice
    assert buy(client, headers, 2237.01)["result"] == "InsufficientPoints"
    assert client.get("/me", headers=headers).json()["profile"]["balance"] == 2237


# Author: Nathan Gu
def test_bad_purchases_are_refused(client, alice):
    headers, _ = alice
    assert buy(client, headers, 0)["result"] == "InvalidPurchase"
    assert buy(client, headers, -5)["result"] == "InvalidPurchase"
    assert buy(client, headers, None)["result"] == "InvalidPurchase"
    assert buy(client, headers, 5, location="")["result"] == "InvalidPurchase"
    assert buy(client, headers, 5, item="x" * 101)["result"] == "InvalidPurchase"
    assert buy(client, headers, 5, date="2999-01-01")["result"] == "InvalidPurchase"
    assert buy(client, headers, 5, date="yesterday")["result"] == "InvalidPurchase"


# Author: Nathan Gu
def test_editing_a_purchase_keeps_its_refunds_valid(client, alice):
    headers, _ = alice
    buy(client, headers, 20)
    purchase = first_purchase(client, headers)
    refund(client, headers, 8, purchase)
    edit = {"date": "2026-01-05", "location": "Benson", "item": "Lunch"}
    assert client.put(f"/me/purchases/{purchase}", headers=headers,
                      json={**edit, "points": 7}).json()["result"] == "RefundTooLarge"
    assert client.put(f"/me/purchases/{purchase}", headers=headers,
                      json={**edit, "date": "2026-01-07", "points": 20}).json()["result"] \
        == "RefundBeforePurchase"
    edited = client.put(f"/me/purchases/{purchase}", headers=headers,
                        json={**edit, "points": 15}).json()
    assert edited == {"result": "Success", "newBalance": 2237 - 15 + 8}


# Author: Nathan Gu
def test_corrections_appear_in_the_history_newest_first(client, alice):
    headers, _ = alice
    buy(client, headers, 5, date="2026-01-05")
    buy(client, headers, 6, date="2026-01-07")
    corrected = client.post("/me/balance/corrections", headers=headers,
                            json={"mode": "Set", "amount": 2000}).json()
    assert corrected["result"] == "Success" and corrected["newBalance"] == 2000
    assert client.post("/me/balance/corrections", headers=headers,
                       json={"mode": "Subtract", "amount": 5000}).json()["result"] \
        == "InsufficientPoints"
    history = client.get("/me/history", headers=headers).json()["history"]
    assert [entry["kind"] for entry in history] == ["Correction", "Purchase", "Purchase"]
    assert history[0]["balanceChange"] == 2000 - (2237 - 11)
    assert client.get("/me/last-updated", headers=headers).json()["lastUpdated"]


# Author: Nathan Gu
def test_save_balance_refuses_a_stale_previous_value(client, alice):
    headers, _ = alice
    stale = client.post("/me/balance", headers=headers, json={"previous": 1, "next": 50})
    assert stale.json()["result"] == "StorageError"
    saved = client.post("/me/balance", headers=headers, json={"previous": 2237, "next": 50})
    assert saved.json()["result"] == "Success"


# Author: Nathan Gu
def test_days_left_can_be_corrected_and_reset(client, alice):
    headers, _ = alice
    assert client.put("/me/days", headers=headers,
                      json={"days": 91, "countedOn": "2026-11-01"}).json()["result"] \
        == "StorageError"
    assert client.put("/me/days", headers=headers,
                      json={"days": 30, "countedOn": "2026-11-01"}).json()["result"] == "Success"
    profile = client.get("/me", headers=headers).json()["profile"]
    assert profile["daysCorrected"] and profile["remainingDays"] == 30
    assert profile["daysCountedOn"] == "2026-11-01"
    assert client.delete("/me/days", headers=headers).json()["result"] == "Success"
    assert not client.get("/me", headers=headers).json()["profile"]["daysCorrected"]


# Author: Nathan Gu
def test_plan_settings_are_checked_and_saved(client, alice):
    headers, _ = alice
    settings = {"reserveGoal": 100.5, "habits": [2, 2, 2, 2, 2, 0, 0],
                "alertOverDailyBudget": True, "alertRunOutBeforeQuarterEnd": False}
    assert client.put("/me/plan", headers=headers,
                      json={**settings, "habits": [11, 0, 0, 0, 0, 0, 0]}).json()["result"] \
        == "InvalidSettings"
    assert client.put("/me/plan", headers=headers, json=settings).json()["result"] == "Success"
    assert client.get("/me/plan", headers=headers).json()["settings"] == settings
