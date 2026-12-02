// Tests for the app's side of the hosted server (ServerClient and RemoteAccounts), with
// a fake server in place of the network. The server itself is tested in server/tests.
// Author: Nathan Gu

#include "appwindow.h"
#include "authdialog.h"
#include "doctest.h"
#include "localaccounts.h"
#include "mainui.h"
#include "profilepage.h"
#include "remoteaccounts.h"
#include "serverclient.h"

#include <QJsonArray>
#include <QJsonObject>
#include <QCoreApplication>
#include <QLabel>
#include <QLineEdit>
#include <QList>
#include <QPointer>
#include <QPushButton>
#include <QSet>
#include <QThread>

#include <algorithm>

using LocalAccounts::Result;
using ServerClient::Reply;

namespace {
struct Request {
    QByteArray method;
    QString path;
    QJsonObject body;
    QString token;
};

// Answers every request with `next` and records what was sent.
struct FakeServer {
    QList<Request> requests;
    Reply next{true, 200, {{"result", "Success"}}};

    FakeServer() {
        RemoteAccounts::forgetSessions();
        ServerClient::setTransport([this](const QByteArray &method, const QString &path,
                                          const QJsonObject &body, const QString &token) {
            requests.append({method, path, body, token});
            return next;
        });
    }
    ~FakeServer() {
        ServerClient::setTransport({});
        RemoteAccounts::forgetSessions();
    }
    FakeServer(const FakeServer &) = delete;
    FakeServer &operator=(const FakeServer &) = delete;

    // The server's answer to signing in as account "acct-1", with token "tok-1".
    static Reply signInReply() {
        return {true, 200, {{"result", "Success"}, {"token", "tok-1"},
                            {"profile", QJsonObject{{"accountId", "acct-1"},
                                                    {"email", "a@scu.edu"},
                                                    {"displayName", "A"},
                                                    {"balance", 12.5},
                                                    {"remainingDays", 30},
                                                    {"daysCountedOn", QDate::currentDate()
                                                                          .addDays(-2)
                                                                          .toString(Qt::ISODate)}}}}};
    }

    // Signs in as account "acct-1" with token "tok-1".
    LocalAccounts::Profile signIn() {
        next = signInReply();
        LocalAccounts::Profile profile;
        REQUIRE(LocalAccounts::signIn("a@scu.edu", "password1", profile) == Result::Success);
        next = {true, 200, {{"result", "Success"}}};
        return profile;
    }
};
}

TEST_CASE("Signing in through the server keeps the token for later calls") {
    FakeServer server;
    const auto profile = server.signIn();
    CHECK(profile.accountId == "acct-1");
    CHECK(profile.balance == 12.5);
    CHECK(profile.remainingDays == 28); // Counted two days ago.
    CHECK(server.requests.last().path == "/sessions");
    CHECK(server.requests.last().token.isEmpty());

    double balance = 0.0;
    server.next = {true, 200, {{"result", "Success"}, {"newBalance", 2.5}}};
    REQUIRE(LocalAccounts::recordPurchase("acct-1", {QDate(2026, 1, 5), "Benson", "Lunch", 10.0},
                                          balance)
            == Result::Success);
    CHECK(balance == 2.5);
    const Request &sent = server.requests.last();
    CHECK(sent.method == "POST");
    CHECK(sent.path == "/me/purchases");
    CHECK(sent.token == "tok-1");
    CHECK(sent.body.value("date").toString() == "2026-01-05");
    // The account ID is never sent: the server takes it from the token.
    CHECK_FALSE(sent.body.contains("account"));
}

TEST_CASE("Calls for an account that isn't signed in send nothing") {
    FakeServer server;
    LocalAccounts::Profile profile;
    CHECK_FALSE(LocalAccounts::loadProfile("someone-else", profile));
    CHECK(server.requests.isEmpty());
}

TEST_CASE("An expired token is forgotten, so the user signs in again") {
    FakeServer server;
    server.signIn();
    server.next = {true, 401, {{"result", "StorageError"}}};
    LocalAccounts::Profile profile;
    CHECK_FALSE(LocalAccounts::loadProfile("acct-1", profile));
    const int sent = server.requests.size();
    CHECK_FALSE(LocalAccounts::loadProfile("acct-1", profile));
    CHECK(server.requests.size() == sent);
}

TEST_CASE("Signing out tells the server and forgets the token") {
    FakeServer server;
    server.signIn();
    LocalAccounts::signOut("acct-1");
    CHECK(server.requests.last().method == "DELETE");
    CHECK(server.requests.last().path == "/sessions/current");
    CHECK(server.requests.last().token == "tok-1");
    LocalAccounts::Profile profile;
    CHECK_FALSE(LocalAccounts::loadProfile("acct-1", profile));
}

// Author: Nathan Gu
TEST_CASE("Signing out from the main window ends the session on the server") {
    FakeServer server;
    AuthDialog auth;
    auth.findChild<QLineEdit *>("emailEdit")->setText("a@scu.edu");
    auth.findChild<QLineEdit *>("passwordEdit")->setText("password1");
    server.next = FakeServer::signInReply();
    auth.findChild<QPushButton *>("submitButton")->click();
    REQUIRE(auth.result() == QDialog::Accepted);
    server.next = {true, 200, {{"result", "Success"}}};

    const qsizetype beforeWindow = server.requests.size();
    QPointer<MainUI> window = openMainWindow(auth);
    // Each tab loads its own data, but nothing is fetched twice while the window opens.
    QSet<QString> paths;
    for (qsizetype i = beforeWindow; i < server.requests.size(); ++i) {
        CHECK(server.requests[i].method == "GET");
        CHECK_FALSE(paths.contains(server.requests[i].path));
        paths.insert(server.requests[i].path);
    }
    auto *profile = window->findChild<ProfilePage *>();
    REQUIRE(profile);
    emit profile->signOutRequested();
    const auto endsSession = [](const Request &sent) {
        return sent.method == "DELETE" && sent.path == "/sessions/current" && sent.token == "tok-1";
    };
    CHECK(std::any_of(server.requests.cbegin(), server.requests.cend(), endsSession));
    CHECK(auth.isVisible()); // Back to the sign-in window.

    // The token is gone, so nothing more is sent for that account.
    const qsizetype sent = server.requests.size();
    LocalAccounts::Profile loaded;
    CHECK_FALSE(LocalAccounts::loadProfile("acct-1", loaded));
    CHECK(server.requests.size() == sent);
    QCoreApplication::sendPostedEvents(nullptr, QEvent::DeferredDelete);
    delete window.data();
}

// Author: Nathan Gu
TEST_CASE("Deleting an account sends the password and forgets the token only on success") {
    FakeServer server;
    server.signIn();

    server.next = {true, 200, {{"result", "IncorrectCredentials"}}};
    CHECK(LocalAccounts::deleteAccount("acct-1", "wrong-password")
          == Result::IncorrectCredentials);
    const Request &sent = server.requests.last();
    CHECK(sent.method == "POST");
    CHECK(sent.path == "/me/delete");
    CHECK(sent.token == "tok-1");
    CHECK(sent.body.value("password").toString() == "wrong-password");
    CHECK_FALSE(sent.body.contains("account"));

    server.next = {true, 429, {{"result", "TooManyAttempts"}}};
    CHECK(LocalAccounts::deleteAccount("acct-1", "password1") == Result::TooManyAttempts);

    // Still signed in after a refusal, so the user can try again.
    server.next = {true, 200, {{"result", "Success"}}};
    REQUIRE(LocalAccounts::deleteAccount("acct-1", "password1") == Result::Success);
    // The token is gone, so nothing more is sent for that account.
    const qsizetype count = server.requests.size();
    LocalAccounts::Profile profile;
    CHECK_FALSE(LocalAccounts::loadProfile("acct-1", profile));
    CHECK(server.requests.size() == count);
}

// Author: Nathan Gu
TEST_CASE("After deleting the account the window returns to sign-in and says so") {
    FakeServer server;
    AuthDialog auth;
    auth.findChild<QLineEdit *>("emailEdit")->setText("a@scu.edu");
    auth.findChild<QLineEdit *>("passwordEdit")->setText("password1");
    server.next = FakeServer::signInReply();
    auth.findChild<QPushButton *>("submitButton")->click();
    REQUIRE(auth.result() == QDialog::Accepted);
    server.next = {true, 200, {{"result", "Success"}}};

    QPointer<MainUI> window = openMainWindow(auth);
    auto *profile = window->findChild<ProfilePage *>();
    REQUIRE(profile);
    emit profile->accountDeleted();
    CHECK(auth.isVisible());
    CHECK(auth.findChild<QLabel *>("authMessage")->text() == "Your account was deleted.");
    CHECK(auth.findChild<QLineEdit *>("emailEdit")->text().isEmpty());
    QCoreApplication::sendPostedEvents(nullptr, QEvent::DeferredDelete);
    delete window.data();
}

// Author: Nathan Gu
TEST_CASE("A read repeated right away reuses the answer instead of asking again") {
    FakeServer server;
    server.signIn();
    const qsizetype before = server.requests.size();
    LocalAccounts::Profile profile;
    CHECK(LocalAccounts::loadProfile("acct-1", profile));
    CHECK(LocalAccounts::loadProfile("acct-1", profile));
    CHECK(server.requests.size() == before + 1);
}

// Author: Nathan Gu
TEST_CASE("A change always makes the next read ask the server") {
    FakeServer server;
    server.signIn();
    LocalAccounts::Profile profile;
    CHECK(LocalAccounts::loadProfile("acct-1", profile));
    double balance = 0.0;
    server.next = {true, 200, {{"result", "Success"}, {"newBalance", 2.5}}};
    REQUIRE(LocalAccounts::recordPurchase("acct-1", {QDate(2026, 1, 5), "Benson", "Lunch", 10.0},
                                          balance)
            == Result::Success);
    server.next = {true, 200, {{"result", "Success"},
                               {"profile", QJsonObject{{"accountId", "acct-1"}, {"balance", 2.5}}}}};
    const qsizetype before = server.requests.size();
    CHECK(LocalAccounts::loadProfile("acct-1", profile));
    CHECK(server.requests.size() == before + 1);
    CHECK(server.requests.last().path == "/me");
    CHECK(profile.balance == 2.5); // The new balance, not the one read before the purchase.
}

// Author: Nathan Gu
TEST_CASE("Saved answers expire, and errors and other accounts are never reused") {
    FakeServer server;
    const auto read = [](const QString &path, const QString &token) {
        return ServerClient::call("GET", path, {}, token);
    };

    read("/me", "tok-a");
    read("/me", "tok-b"); // Another account's token: asks the server.
    CHECK(server.requests.size() == 2);
    read("/me/history", "tok-a"); // Another path: asks the server.
    CHECK(server.requests.size() == 3);

    server.next = {true, 500, {{"result", "StorageError"}}};
    read("/me/plan", "tok-a");
    server.next = {false, 0, {}}; // No answer at all.
    read("/me/plan", "tok-a");
    server.next = {true, 200, {{"result", "Success"}}};
    read("/me/plan", "tok-a");
    CHECK(server.requests.size() == 6); // Neither failure was kept.

    QThread::msleep(ServerClient::ReuseMs + 100);
    read("/me", "tok-a");
    CHECK(server.requests.size() == 7);
}

TEST_CASE("Server replies become the same results as before") {
    FakeServer server;
    server.next = {true, 200, {{"result", "IncorrectCredentials"}}};
    LocalAccounts::Profile profile;
    CHECK(LocalAccounts::signIn("a@scu.edu", "wrong-pass", profile)
          == Result::IncorrectCredentials);
    server.next = {true, 429, {{"result", "TooManyAttempts"}}};
    CHECK(LocalAccounts::signIn("a@scu.edu", "wrong-pass", profile) == Result::TooManyAttempts);
    server.next = {false, 0, {}};
    CHECK(LocalAccounts::sendVerificationCode("a@scu.edu") == Result::StorageError);
    server.next = {true, 200, {{"result", "SomethingNew"}}};
    CHECK(LocalAccounts::verifyEmail("a@scu.edu", "123456") == Result::StorageError);
    CHECK(RemoteAccounts::resultFrom("RefundBeforePurchase") == Result::RefundBeforePurchase);
}

TEST_CASE("IDs that could change the URL are refused before sending") {
    FakeServer server;
    server.signIn();
    const int sent = server.requests.size();
    double balance = 0.0;
    LocalAccounts::Purchase purchase{QDate(2026, 1, 5), "Benson", "Lunch", 1.0, "../accounts"};
    CHECK(LocalAccounts::removePurchase("acct-1", purchase, balance)
          == Result::PurchaseUnavailable);
    CHECK(LocalAccounts::removeRefund("acct-1", "a/b", balance) == Result::RefundUnavailable);
    CHECK(server.requests.size() == sent);
}

TEST_CASE("Only https servers are used, except one on this computer") {
    ServerClient::setUrlOverride(QUrl("http://example.com"));
    CHECK(ServerClient::url().isEmpty());
    CHECK_FALSE(ServerClient::enabled());
    ServerClient::setUrlOverride(QUrl("https://example.com"));
    CHECK(ServerClient::url() == QUrl("https://example.com"));
    ServerClient::setUrlOverride(QUrl("http://localhost:8000"));
    CHECK(ServerClient::enabled());
    ServerClient::setUrlOverride(QUrl());
    CHECK_FALSE(ServerClient::enabled());
}
