#ifndef PROFILETEXT_H
#define PROFILETEXT_H

#include "localaccounts.h"
#include "quarter.h"

#include <QString>

// The words the Profile tab shows, kept apart from its widgets so they can be tested
// on their own. Each *Error function returns the message for a failed Result.
namespace ProfileText {

// "1 day" or "N days".
QString dayCount(int days);

// Days left, marked "(corrected)" for a manual correction.
QString daysLeft(int days, bool corrected);

// The current quarter's dates, the next quarter during a break, or a request to
// correct days by hand once the calendar has ended.
QString quarter(const Quarter::Status &status);

// "Not yet" when nothing has changed since the account was created.
QString lastUpdated(const QDateTime &when);

// The dining plan's name, or its ID if the plan is unknown.
QString diningPlanName(const QString &planId);

QString profileError(LocalAccounts::Result result);
// `balance` is the balance before the correction, for the InsufficientPoints message.
QString balanceError(LocalAccounts::Result result, double balance);
QString passwordError(LocalAccounts::Result result);

// What the user types to confirm deleting the account.
inline const QString DeletePhrase = QStringLiteral("DELETE ACCOUNT");
// True if `typed` is exactly DeletePhrase, ignoring spaces before and after it.
bool confirmsDeletion(const QString &typed);

} // namespace ProfileText

#endif // PROFILETEXT_H
