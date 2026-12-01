"""Friend requests, answers and removal."""


def send(client, headers, friend_id):
    return client.post("/me/friends/requests", headers=headers,
                       json={"friendId": friend_id}).json()["result"]


# Author: Nathan Gu
def test_friends_see_each_others_balance_only_after_accepting(client, alice, bob):
    alice_headers, alice_profile = alice
    bob_headers, bob_profile = bob
    assert send(client, alice_headers, " " + bob_profile["friendId"].lower() + " ") == "Success"
    assert send(client, alice_headers, bob_profile["friendId"]) == "RequestAlreadySent"
    assert send(client, bob_headers, alice_profile["friendId"]) == "IncomingRequestExists"
    assert client.get("/me/friends", headers=alice_headers).json()["friends"]["accepted"] == []

    bobs = client.get("/me/friends", headers=bob_headers).json()["friends"]
    assert bobs["incoming"] == [{"displayName": "Alice", "friendId": alice_profile["friendId"]}]
    answer = client.post("/me/friends/answers", headers=bob_headers,
                         json={"friendId": alice_profile["friendId"], "accept": True})
    assert answer.json()["result"] == "Success"

    alices = client.get("/me/friends", headers=alice_headers).json()["friends"]
    assert alices["accepted"] == [{"displayName": "Bob", "balance": 336.0,
                                   "friendId": bob_profile["friendId"]}]
    assert send(client, alice_headers, bob_profile["friendId"]) == "AlreadyFriends"

    removed = client.post("/me/friends/remove", headers=bob_headers,
                          json={"friendId": alice_profile["friendId"]})
    assert removed.json()["result"] == "Success"
    assert client.get("/me/friends", headers=alice_headers).json()["friends"]["accepted"] == []


# Author: Nathan Gu
def test_requests_to_unknown_or_own_ids_are_refused(client, alice):
    headers, profile = alice
    assert send(client, headers, "ABCDEF123456") == "UnknownFriendId"
    assert send(client, headers, "short") == "UnknownFriendId"
    assert send(client, headers, profile["friendId"]) == "OwnFriendId"
    assert client.post("/me/friends/answers", headers=headers,
                       json={"friendId": "ABCDEF123456", "accept": True}).json()["result"] \
        == "RequestUnavailable"
