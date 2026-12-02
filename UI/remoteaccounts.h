#ifndef REMOTEACCOUNTS_H
#define REMOTEACCOUNTS_H

#include "localaccounts.h"

// The LocalAccounts functions, done by the hosted server instead of the SQLite file.
// LocalAccounts calls these when ServerClient::enabled(); pages never call them directly.
// Each one returns the same results as its LocalAccounts version, plus
// Result::TooManyAttempts when the server's rate limits refuse a request.
//
// Signing in (signIn, finishSignIn) gives a token that is kept in memory only, for as
// long as the app runs. Calls for an account need its token: without one, or after the
// server says it has expired, they fail with StorageError and the user signs in again.
namespace RemoteAccounts {
using LocalAccounts::CorrectionMode;
using LocalAccounts::Friends;
using LocalAccounts::HistoryEntry;
using LocalAccounts::PlanSettings;
using LocalAccounts::Profile;
using LocalAccounts::Purchase;
using LocalAccounts::Refund;
using LocalAccounts::Result;

Result create(const QString &email, const QString &password, const QString &displayName,
              const QString &diningPlanId, Profile &profile);
Result signIn(const QString &email, const QString &password, Profile &profile);
void signOut(const QString &account);
bool loadProfile(const QString &account, Profile &profile);
Result updateProfile(const QString &account, const QString &displayName, const QString &email);
Result changePassword(const QString &account, const QString &currentPassword,
                      const QString &newPassword);
// On success the account's token is forgotten too, since the server has ended it.
Result deleteAccount(const QString &account, const QString &password);

bool saveBalance(const QString &account, double previous, double next);
Result correctBalance(const QString &account, CorrectionMode mode, double amount,
                      double &newBalance);
bool saveRemainingDays(const QString &account, int days, const QDate &countedOn);
Result clearDaysCorrection(const QString &account);

Result recordPurchase(const QString &account, const Purchase &purchase, double &newBalance);
Result editPurchase(const QString &account, const Purchase &updated, double &newBalance);
Result removePurchase(const QString &account, const Purchase &purchase, double &newBalance);
bool loadPurchases(const QString &account, QList<Purchase> &purchases);
Result recordRefund(const QString &account, const Refund &refund, double &newBalance);
Result editRefund(const QString &account, const Refund &updated, double &newBalance);
Result removeRefund(const QString &account, const QString &refundId, double &newBalance);
bool loadHistory(const QString &account, QList<HistoryEntry> &history);
bool loadLastUpdated(const QString &account, QDateTime &lastUpdated);

bool loadPlanSettings(const QString &account, PlanSettings &settings);
Result savePlanSettings(const QString &account, const PlanSettings &settings);

bool loadFriends(const QString &account, Friends &friends);
Result sendRequest(const QString &account, const QString &friendId);
Result respondToRequest(const QString &account, const QString &friendId, bool accept);
Result removeFriend(const QString &account, const QString &friendId);

Result sendVerificationCode(const QString &email);
Result verifyEmail(const QString &email, const QString &code);
void cancelSignUp(const QString &email);
Result sendPasswordResetCode(const QString &email);
Result resetPassword(const QString &email, const QString &code, const QString &newPassword);

Result setTwoStepSignIn(const QString &account, bool enabled);
Result sendSignInCode(const QString &email, const QString &password);
Result finishSignIn(const QString &email, const QString &password, const QString &code,
                    Profile &profile);

// The result named in a server reply. Exposed for tests.
Result resultFrom(const QString &name);
// Forgets every sign-in token, for tests.
void forgetSessions();
}

#endif // REMOTEACCOUNTS_H
