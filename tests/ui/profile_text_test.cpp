// Tests for the Profile tab's words (ProfileText), without building the page.

#include "doctest.h"
#include "appstyle.h"
#include "profiletext.h"

using LocalAccounts::Result;

// Author: Benson
TEST_CASE("Day counts use the singular for one day and mark corrections") {
    CHECK(ProfileText::dayCount(1) == "1 day");
    CHECK(ProfileText::dayCount(0) == "0 days");
    CHECK(ProfileText::dayCount(17) == "17 days");
    CHECK(ProfileText::daysLeft(30, false) == "30 days");
    CHECK(ProfileText::daysLeft(1, true) == "1 day (corrected)");
}

// Author: Benson
TEST_CASE("The quarter text covers a quarter, a break and the end of the calendar") {
    const auto fall = Quarter::statusOn(QDate(2026, 11, 22));
    CHECK(ProfileText::quarter(fall)
          == QString("Fall 2026: %1 to %2")
                 .arg(AppStyle::date(QDate(2026, 9, 21)), AppStyle::date(QDate(2026, 12, 11))));

    const QString winterBreak = ProfileText::quarter(Quarter::statusOn(QDate(2026, 12, 20)));
    CHECK(winterBreak.startsWith("Break. Winter 2027 starts "
                                 + AppStyle::date(QDate(2027, 1, 4))));
    CHECK(winterBreak.endsWith(", 75 days)."));

    CHECK(ProfileText::quarter(Quarter::statusOn(QDate(2027, 7, 1)))
              .startsWith("The quarter calendar has ended"));
}

// Author: Benson
TEST_CASE("Last updated and dining plan names have readable fallbacks") {
    CHECK(ProfileText::lastUpdated(QDateTime()) == "Not yet");
    const QDateTime when(QDate(2026, 11, 30), QTime(9, 15));
    CHECK(ProfileText::lastUpdated(when) == AppStyle::dateTime(when));
    CHECK(ProfileText::diningPlanName("basic") == "Basic Plan");
    CHECK(ProfileText::diningPlanName("no-such-plan") == "no-such-plan");
}

// Author: Benson
TEST_CASE("Each failed result has its own message") {
    CHECK(ProfileText::profileError(Result::InvalidEmail) == "Enter a valid email address.");
    CHECK(ProfileText::profileError(Result::EmailTaken)
          == "Another account already uses that email.");
    CHECK(ProfileText::profileError(Result::InvalidDisplayName)
          == "Enter a display name of 1 to 32 characters.");
    CHECK(ProfileText::profileError(Result::StorageError)
          == "Could not save your profile. Try again.");

    CHECK(ProfileText::balanceError(Result::InsufficientPoints, 100)
          == "You can't subtract more than your balance of " + AppStyle::points(100) + ".");
    CHECK(ProfileText::balanceError(Result::InvalidAmount, 100)
          == "Enter an amount greater than 0.");
    CHECK(ProfileText::balanceError(Result::StorageError, 100)
          == "Could not save the balance. Try again.");

    CHECK(ProfileText::passwordError(Result::ShortPassword)
          == "The new password must be at least 8 characters.");
    CHECK(ProfileText::passwordError(Result::IncorrectCredentials)
          == "Your current password is incorrect.");
    CHECK(ProfileText::passwordError(Result::StorageError)
          == "Could not change your password. Try again.");

}

// Author: Nathan Gu
TEST_CASE("Only DELETE ACCOUNT, in capitals, confirms deleting the account") {
    CHECK(ProfileText::DeletePhrase == "DELETE ACCOUNT");
    CHECK(ProfileText::confirmsDeletion("DELETE ACCOUNT"));
    CHECK(ProfileText::confirmsDeletion("  DELETE ACCOUNT\t"));
    CHECK_FALSE(ProfileText::confirmsDeletion(""));
    CHECK_FALSE(ProfileText::confirmsDeletion("delete account"));
    CHECK_FALSE(ProfileText::confirmsDeletion("DELETE  ACCOUNT"));
    CHECK_FALSE(ProfileText::confirmsDeletion("DELETE ACCOUNT NOW"));
}
