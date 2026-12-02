#include "profiletext.h"

#include "appstyle.h"

#include <QCoreApplication>

using LocalAccounts::Result;

namespace ProfileText {
namespace {
QString tr(const char *text) {
    return QCoreApplication::translate("ProfilePage", text);
}
}

QString dayCount(int days) {
    return days == 1 ? tr("1 day") : tr("%1 days").arg(days);
}

QString daysLeft(int days, bool corrected) {
    return corrected ? tr("%1 (corrected)").arg(dayCount(days)) : dayCount(days);
}

QString quarter(const Quarter::Status &status) {
    const QString start = AppStyle::date(status.term.start);
    const QString range = tr("%1 to %2").arg(start, AppStyle::date(status.term.end));
    switch (status.phase) {
    case Quarter::Phase::InQuarter:
        return tr("%1: %2").arg(status.term.name, range);
    case Quarter::Phase::BeforeQuarter:
        return tr("Break. %1 starts %2 (%3, %4).")
            .arg(status.term.name, start, range, dayCount(status.term.length()));
    case Quarter::Phase::CalendarEnded:
        break;
    }
    return tr("The quarter calendar has ended and needs updating. "
              "Use Correct days to enter your days left.");
}

QString lastUpdated(const QDateTime &when) {
    return when.isValid() ? AppStyle::dateTime(when) : tr("Not yet");
}

QString diningPlanName(const QString &planId) {
    for (const auto &plan : LocalAccounts::diningPlans()) {
        if (plan.id == planId) {
            return plan.name;
        }
    }
    return planId;
}

QString profileError(Result result) {
    switch (result) {
    case Result::InvalidDisplayName:
        return tr("Enter a display name of 1 to %1 characters.")
            .arg(LocalAccounts::MaxDisplayNameLength);
    case Result::InvalidEmail:
        return tr("Enter a valid email address.");
    case Result::EmailTaken:
        return tr("Another account already uses that email.");
    default:
        return tr("Could not save your profile. Try again.");
    }
}

QString balanceError(Result result, double balance) {
    switch (result) {
    case Result::InsufficientPoints:
        return tr("You can't subtract more than your balance of %1.")
            .arg(AppStyle::points(balance));
    case Result::InvalidAmount:
        return tr("Enter an amount greater than 0.");
    default:
        return tr("Could not save the balance. Try again.");
    }
}

QString passwordError(Result result) {
    switch (result) {
    case Result::ShortPassword:
        return tr("The new password must be at least %1 characters.")
            .arg(LocalAccounts::MinPasswordLength);
    case Result::IncorrectCredentials:
        return tr("Your current password is incorrect.");
    default:
        return tr("Could not change your password. Try again.");
    }
}

QString deleteAccountError(Result result) {
    switch (result) {
    case Result::IncorrectCredentials:
        return tr("That password is incorrect. Your account was not deleted.");
    case Result::TooManyAttempts:
        return tr("Too many tries. Wait 15 minutes, then try again.");
    default:
        return tr("Could not delete your account. Try again.");
    }
}

} // namespace ProfileText
