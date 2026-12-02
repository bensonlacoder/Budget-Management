#include "remoteaccounts.h"

#include "serverclient.h"

#include <QHash>
#include <QJsonArray>
#include <QJsonObject>
#include <QRegularExpression>

#include <algorithm>

namespace {
using LocalAccounts::Result;
using ServerClient::Reply;

// Sign-in tokens by account ID, in memory only.
QHash<QString, QString> &tokens() {
    static QHash<QString, QString> saved;
    return saved;
}

const QHash<QString, Result> &resultNames() {
    static const QHash<QString, Result> names{
        {"Success", Result::Success},
        {"InvalidEmail", Result::InvalidEmail},
        {"EmailTaken", Result::EmailTaken},
        {"InvalidDisplayName", Result::InvalidDisplayName},
        {"InvalidDiningPlan", Result::InvalidDiningPlan},
        {"ShortPassword", Result::ShortPassword},
        {"IncorrectCredentials", Result::IncorrectCredentials},
        {"UnknownFriendId", Result::UnknownFriendId},
        {"OwnFriendId", Result::OwnFriendId},
        {"AlreadyFriends", Result::AlreadyFriends},
        {"RequestAlreadySent", Result::RequestAlreadySent},
        {"IncomingRequestExists", Result::IncomingRequestExists},
        {"RequestUnavailable", Result::RequestUnavailable},
        {"InvalidPurchase", Result::InvalidPurchase},
        {"InsufficientPoints", Result::InsufficientPoints},
        {"PurchaseUnavailable", Result::PurchaseUnavailable},
        {"InvalidAmount", Result::InvalidAmount},
        {"InvalidSettings", Result::InvalidSettings},
        {"RefundTooLarge", Result::RefundTooLarge},
        {"RefundBeforePurchase", Result::RefundBeforePurchase},
        {"RefundUnavailable", Result::RefundUnavailable},
        {"FriendUnavailable", Result::FriendUnavailable},
        {"EmailNotVerified", Result::EmailNotVerified},
        {"InvalidCode", Result::InvalidCode},
        {"CodeExpired", Result::CodeExpired},
        {"CodeNotSent", Result::CodeNotSent},
        {"CodeRequired", Result::CodeRequired},
        {"TooManyAttempts", Result::TooManyAttempts},
        {"StorageError", Result::StorageError},
    };
    return names;
}

Result resultOf(const Reply &reply) {
    if (!reply.reached) {
        return Result::StorageError;
    }
    if (reply.status == 429) {
        return Result::TooManyAttempts;
    }
    return RemoteAccounts::resultFrom(reply.body.value("result").toString());
}

// A request that needs no sign-in.
Reply post(const QString &path, const QJsonObject &body) {
    return ServerClient::call("POST", path, body);
}

// A request for a signed-in account. Without a token nothing is sent. A token the server
// no longer accepts is forgotten.
Reply forAccount(const QString &account, const QByteArray &method, const QString &path,
                 const QJsonObject &body = {}) {
    const QString token = tokens().value(account);
    if (token.isEmpty()) {
        return {};
    }
    const Reply reply = ServerClient::call(method, path, body, token);
    if (reply.reached && reply.status == 401) {
        tokens().remove(account);
    }
    return reply;
}

// IDs go into URLs, so only the characters the server ever uses are allowed.
bool safeId(const QString &id) {
    static const QRegularExpression pattern(QStringLiteral("^[A-Za-z0-9-]{1,64}$"));
    return pattern.match(id).hasMatch();
}

QString isoDate(const QDate &date) {
    return date.toString(Qt::ISODate);
}

QDateTime timeFrom(const QJsonValue &value) {
    const QDateTime saved = QDateTime::fromString(value.toString(), Qt::ISODateWithMs);
    return saved.isValid() ? saved.toLocalTime() : QDateTime();
}

LocalAccounts::Profile profileFrom(const QJsonObject &json) {
    LocalAccounts::Profile profile;
    profile.accountId = json.value("accountId").toString();
    profile.email = json.value("email").toString();
    profile.displayName = json.value("displayName").toString();
    profile.friendId = json.value("friendId").toString();
    profile.diningPlanId = json.value("diningPlanId").toString();
    profile.balance = json.value("balance").toDouble();
    profile.remainingDays = LocalAccounts::remainingDaysOn(
        json.value("remainingDays").toInt(),
        QDate::fromString(json.value("daysCountedOn").toString(), Qt::ISODate),
        QDate::currentDate());
    profile.daysCorrected = json.value("daysCorrected").toBool();
    profile.lastUpdated = timeFrom(json.value("lastUpdated"));
    profile.twoStepSignIn = json.value("twoStepSignIn").toBool();
    return profile;
}

// Keeps the token from a successful sign-in and fills in the profile.
Result signedIn(const Reply &reply, LocalAccounts::Profile &profile) {
    const Result result = resultOf(reply);
    if (result != Result::Success) {
        return result;
    }
    const QString token = reply.body.value("token").toString();
    profile = profileFrom(reply.body.value("profile").toObject());
    if (token.isEmpty() || profile.accountId.isEmpty()) {
        profile = {};
        return Result::StorageError;
    }
    tokens().insert(profile.accountId, token);
    return Result::Success;
}

// For changes that return the new balance.
Result withBalance(const Reply &reply, double &newBalance) {
    const Result result = resultOf(reply);
    if (result == Result::Success) {
        newBalance = reply.body.value("newBalance").toDouble();
    }
    return result;
}

QJsonObject purchaseJson(const LocalAccounts::Purchase &purchase) {
    return {{"date", isoDate(purchase.date)},
            {"location", purchase.location},
            {"item", purchase.item},
            {"points", purchase.points}};
}

QJsonObject refundJson(const LocalAccounts::Refund &refund) {
    return {{"date", isoDate(refund.date)},
            {"points", refund.points},
            {"purchaseId", refund.purchaseId},
            {"note", refund.note}};
}

QString modeName(LocalAccounts::CorrectionMode mode) {
    switch (mode) {
    case LocalAccounts::CorrectionMode::Set:
        return QStringLiteral("Set");
    case LocalAccounts::CorrectionMode::Add:
        return QStringLiteral("Add");
    case LocalAccounts::CorrectionMode::Subtract:
        break;
    }
    return QStringLiteral("Subtract");
}

QList<LocalAccounts::FriendRequest> requestsFrom(const QJsonValue &value) {
    QList<LocalAccounts::FriendRequest> requests;
    for (const QJsonValue &entry : value.toArray()) {
        const QJsonObject json = entry.toObject();
        requests.append({json.value("displayName").toString(), json.value("friendId").toString()});
    }
    return requests;
}
}

namespace RemoteAccounts {
Result resultFrom(const QString &name) {
    return resultNames().value(name, Result::StorageError);
}

void forgetSessions() {
    tokens().clear();
    ServerClient::forgetSavedReplies();
}

// ---- Accounts ----

Result create(const QString &email, const QString &password, const QString &displayName,
              const QString &diningPlanId, Profile &profile) {
    const Reply reply = post("/accounts", {{"email", email},
                                           {"password", password},
                                           {"displayName", displayName},
                                           {"diningPlanId", diningPlanId}});
    const Result result = resultOf(reply);
    if (result == Result::Success) {
        profile = profileFrom(reply.body.value("profile").toObject());
    }
    return result;
}

Result signIn(const QString &email, const QString &password, Profile &profile) {
    return signedIn(post("/sessions", {{"email", email}, {"password", password}}), profile);
}

void signOut(const QString &account) {
    forAccount(account, "DELETE", "/sessions/current");
    tokens().remove(account);
}

bool loadProfile(const QString &account, Profile &profile) {
    profile = {};
    const Reply reply = forAccount(account, "GET", "/me");
    if (resultOf(reply) != Result::Success) {
        return false;
    }
    profile = profileFrom(reply.body.value("profile").toObject());
    return true;
}

Result updateProfile(const QString &account, const QString &displayName, const QString &email) {
    return resultOf(forAccount(account, "PUT", "/me",
                               {{"displayName", displayName}, {"email", email}}));
}

Result changePassword(const QString &account, const QString &currentPassword,
                      const QString &newPassword) {
    return resultOf(forAccount(account, "POST", "/me/password",
                               {{"currentPassword", currentPassword},
                                {"newPassword", newPassword}}));
}

Result deleteAccount(const QString &account, const QString &password) {
    // POST, because the app's DELETE requests carry no body.
    const Result result =
        resultOf(forAccount(account, "POST", "/me/delete", {{"password", password}}));
    if (result == Result::Success) {
        tokens().remove(account);
    }
    return result;
}

// ---- Balance and days left ----

bool saveBalance(const QString &account, double previous, double next) {
    return resultOf(forAccount(account, "POST", "/me/balance",
                               {{"previous", previous}, {"next", next}}))
        == Result::Success;
}

Result correctBalance(const QString &account, CorrectionMode mode, double amount,
                      double &newBalance) {
    return withBalance(forAccount(account, "POST", "/me/balance/corrections",
                                  {{"mode", modeName(mode)}, {"amount", amount}}),
                       newBalance);
}

bool saveRemainingDays(const QString &account, int days, const QDate &countedOn) {
    return resultOf(forAccount(account, "PUT", "/me/days",
                               {{"days", days}, {"countedOn", isoDate(countedOn)}}))
        == Result::Success;
}

Result clearDaysCorrection(const QString &account) {
    return resultOf(forAccount(account, "DELETE", "/me/days"));
}

// ---- Purchases, refunds and history ----

Result recordPurchase(const QString &account, const Purchase &purchase, double &newBalance) {
    return withBalance(forAccount(account, "POST", "/me/purchases", purchaseJson(purchase)),
                       newBalance);
}

Result editPurchase(const QString &account, const Purchase &updated, double &newBalance) {
    if (!safeId(updated.id)) {
        return Result::PurchaseUnavailable;
    }
    return withBalance(forAccount(account, "PUT", "/me/purchases/" + updated.id,
                                  purchaseJson(updated)),
                       newBalance);
}

Result removePurchase(const QString &account, const Purchase &purchase, double &newBalance) {
    if (!safeId(purchase.id)) {
        return Result::PurchaseUnavailable;
    }
    return withBalance(forAccount(account, "DELETE", "/me/purchases/" + purchase.id), newBalance);
}

bool loadPurchases(const QString &account, QList<Purchase> &purchases) {
    purchases.clear();
    const Reply reply = forAccount(account, "GET", "/me/purchases");
    if (resultOf(reply) != Result::Success) {
        return false;
    }
    for (const QJsonValue &entry : reply.body.value("purchases").toArray()) {
        const QJsonObject json = entry.toObject();
        purchases.append(Purchase{QDate::fromString(json.value("date").toString(), Qt::ISODate),
                                  json.value("location").toString(),
                                  json.value("item").toString(), json.value("points").toDouble(),
                                  json.value("id").toString()});
    }
    return true;
}

Result recordRefund(const QString &account, const Refund &refund, double &newBalance) {
    return withBalance(forAccount(account, "POST", "/me/refunds", refundJson(refund)), newBalance);
}

Result editRefund(const QString &account, const Refund &updated, double &newBalance) {
    if (!safeId(updated.id)) {
        return Result::RefundUnavailable;
    }
    return withBalance(forAccount(account, "PUT", "/me/refunds/" + updated.id, refundJson(updated)),
                       newBalance);
}

Result removeRefund(const QString &account, const QString &refundId, double &newBalance) {
    if (!safeId(refundId)) {
        return Result::RefundUnavailable;
    }
    return withBalance(forAccount(account, "DELETE", "/me/refunds/" + refundId), newBalance);
}

bool loadHistory(const QString &account, QList<HistoryEntry> &history) {
    history.clear();
    const Reply reply = forAccount(account, "GET", "/me/history");
    if (resultOf(reply) != Result::Success) {
        return false;
    }
    for (const QJsonValue &entry : reply.body.value("history").toArray()) {
        const QJsonObject json = entry.toObject();
        const QString kind = json.value("kind").toString();
        HistoryEntry row{kind == QLatin1String("Refund")       ? HistoryEntry::Kind::Refund
                         : kind == QLatin1String("Correction") ? HistoryEntry::Kind::Correction
                                                               : HistoryEntry::Kind::Purchase,
                         QDate::fromString(json.value("date").toString(), Qt::ISODate),
                         json.value("location").toString(),
                         json.value("item").toString(),
                         json.value("balanceChange").toDouble(),
                         json.value("id").toString(),
                         json.value("purchaseId").toString()};
        history.append(row);
    }
    return true;
}

bool loadLastUpdated(const QString &account, QDateTime &lastUpdated) {
    lastUpdated = {};
    const Reply reply = forAccount(account, "GET", "/me/last-updated");
    if (resultOf(reply) != Result::Success) {
        return false;
    }
    lastUpdated = timeFrom(reply.body.value("lastUpdated"));
    return true;
}

// ---- Plan tab ----

bool loadPlanSettings(const QString &account, PlanSettings &settings) {
    settings = {};
    const Reply reply = forAccount(account, "GET", "/me/plan");
    if (resultOf(reply) != Result::Success) {
        return false;
    }
    const QJsonObject json = reply.body.value("settings").toObject();
    settings.reserveGoal = json.value("reserveGoal").toDouble();
    const QJsonArray habits = json.value("habits").toArray();
    for (int day = 0; day < static_cast<int>(settings.habits.size()) && day < habits.size(); ++day) {
        settings.habits[static_cast<size_t>(day)] =
            std::clamp(habits.at(day).toInt(), 0, LocalAccounts::MaxMealsPerDay);
    }
    settings.alertOverDailyBudget = json.value("alertOverDailyBudget").toBool();
    settings.alertRunOutBeforeQuarterEnd = json.value("alertRunOutBeforeQuarterEnd").toBool();
    return true;
}

Result savePlanSettings(const QString &account, const PlanSettings &settings) {
    QJsonArray habits;
    for (int meals : settings.habits) {
        habits.append(meals);
    }
    return resultOf(forAccount(account, "PUT", "/me/plan",
                               {{"reserveGoal", settings.reserveGoal},
                                {"habits", habits},
                                {"alertOverDailyBudget", settings.alertOverDailyBudget},
                                {"alertRunOutBeforeQuarterEnd",
                                 settings.alertRunOutBeforeQuarterEnd}}));
}

// ---- Friends ----

bool loadFriends(const QString &account, Friends &friends) {
    friends = {};
    const Reply reply = forAccount(account, "GET", "/me/friends");
    if (resultOf(reply) != Result::Success) {
        return false;
    }
    const QJsonObject json = reply.body.value("friends").toObject();
    for (const QJsonValue &entry : json.value("accepted").toArray()) {
        const QJsonObject row = entry.toObject();
        friends.accepted.append({row.value("displayName").toString(),
                                 row.value("balance").toDouble(),
                                 row.value("friendId").toString()});
    }
    friends.incoming = requestsFrom(json.value("incoming"));
    friends.outgoing = requestsFrom(json.value("outgoing"));
    return true;
}

Result sendRequest(const QString &account, const QString &friendId) {
    return resultOf(forAccount(account, "POST", "/me/friends/requests", {{"friendId", friendId}}));
}

Result respondToRequest(const QString &account, const QString &friendId, bool accept) {
    return resultOf(forAccount(account, "POST", "/me/friends/answers",
                               {{"friendId", friendId}, {"accept", accept}}));
}

Result removeFriend(const QString &account, const QString &friendId) {
    return resultOf(forAccount(account, "POST", "/me/friends/remove", {{"friendId", friendId}}));
}

// ---- Email codes and two-step sign-in ----

Result sendVerificationCode(const QString &email) {
    return resultOf(post("/codes/verify/send", {{"email", email}}));
}

Result verifyEmail(const QString &email, const QString &code) {
    return resultOf(post("/codes/verify", {{"email", email}, {"code", code}}));
}

void cancelSignUp(const QString &email) {
    post("/codes/verify/cancel", {{"email", email}});
}

Result sendPasswordResetCode(const QString &email) {
    return resultOf(post("/codes/reset/send", {{"email", email}}));
}

Result resetPassword(const QString &email, const QString &code, const QString &newPassword) {
    return resultOf(post("/codes/reset", {{"email", email},
                                          {"code", code},
                                          {"newPassword", newPassword}}));
}

Result setTwoStepSignIn(const QString &account, bool enabled) {
    return resultOf(forAccount(account, "PUT", "/me/two-step", {{"enabled", enabled}}));
}

Result sendSignInCode(const QString &email, const QString &password) {
    return resultOf(post("/sessions/code", {{"email", email}, {"password", password}}));
}

Result finishSignIn(const QString &email, const QString &password, const QString &code,
                    Profile &profile) {
    return signedIn(post("/sessions/finish",
                         {{"email", email}, {"password", password}, {"code", code}}),
                    profile);
}
}
