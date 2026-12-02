#include "profilepage.h"

#include "appstyle.h"
#include "formwidgets.h"
#include "profiletext.h"
#include "quarter.h"

#include <QCheckBox>
#include <QClipboard>
#include <QComboBox>
#include <QDoubleSpinBox>
#include <QFormLayout>
#include <QGroupBox>
#include <QGuiApplication>
#include <QHBoxLayout>
#include <QLabel>
#include <QLineEdit>
#include <QMessageBox>
#include <QPushButton>
#include <QScrollArea>
#include <QSignalBlocker>
#include <QSpinBox>
#include <QTimer>
#include <QVBoxLayout>

using FormWidgets::button;
using FormWidgets::messageLabel;
using FormWidgets::showMessage;
using LocalAccounts::CorrectionMode;
using LocalAccounts::Result;

namespace {
constexpr int DATE_CHECK_INTERVAL_MS = 60 * 1000;

// A label named `name` with `role`'s text style, or the default style if empty.
QLabel *valueLabel(const char *name, QWidget *parent, const char *role = nullptr) {
    auto *label = new QLabel(parent);
    label->setObjectName(QLatin1String(name));
    if (role) {
        AppStyle::setTextRole(label, role);
    }
    return label;
}

// Adds a form row whose field is a layout. Such rows need their buddy set by hand
// (see planpage.cpp) for the label's shortcut to work.
void addRowWithBuddy(QFormLayout *form, const QString &text, QWidget *buddy, QLayout *field) {
    auto *label = new QLabel(text, form->parentWidget());
    label->setBuddy(buddy);
    form->addRow(label, field);
}
}

// ---- Building the page ----

ProfilePage::ProfilePage(const QString &accountName, QWidget *parent)
    : QWidget(parent), accountName(accountName), shownDate(QDate::currentDate()) {
    auto *content = new QWidget;
    auto *layout = new QVBoxLayout(content);
    layout->addWidget(buildAccountSection(content));
    layout->addWidget(buildPointsSection(content));
    layout->addWidget(buildDaysSection(content));
    layout->addWidget(buildPasswordSection(content));
    layout->addWidget(buildSignInSection(content));
    layout->addWidget(buildDeleteSection(content));
    layout->addStretch();
    placeInScrollArea(content);

    refresh();
    loadEditors();
    startDateClock();
}

QGroupBox *ProfilePage::buildAccountSection(QWidget *parent) {
    auto *box = new QGroupBox(tr("Account"), parent);
    auto *form = new QFormLayout(box);
    displayName = new QLineEdit(box);
    displayName->setObjectName("displayNameEdit");
    displayName->setMaxLength(LocalAccounts::MaxDisplayNameLength);
    email = new QLineEdit(box);
    email->setObjectName("emailEdit");
    email->setMaxLength(LocalAccounts::MaxEmailLength);
    auto *save = button(tr("Save profile"), "saveProfileButton", box);
    profileMessage = messageLabel("profileMessage", box);
    form->addRow(tr("Display &name:"), displayName);
    form->addRow(tr("&Email:"), email);
    form->addRow(QString(), FormWidgets::rightAligned(save));
    form->addRow(QString(), profileMessage);

    friendId = valueLabel("friendIdLabel", box);
    friendId->setTextInteractionFlags(Qt::TextSelectableByMouse);
    auto *copy = button(tr("Copy"), "copyFriendIdButton", box);
    auto *friendRow = new QHBoxLayout;
    friendRow->addWidget(friendId);
    friendRow->addWidget(copy);
    friendRow->addStretch();
    form->addRow(tr("Friend ID:"), friendRow);
    diningPlan = valueLabel("diningPlanLabel", box);
    form->addRow(tr("Dining plan:"), diningPlan);

    connect(save, &QPushButton::clicked, this, &ProfilePage::saveProfile);
    connect(copy, &QPushButton::clicked, this, &ProfilePage::copyFriendId);
    return box;
}

QGroupBox *ProfilePage::buildPointsSection(QWidget *parent) {
    auto *box = new QGroupBox(tr("Points"), parent);
    auto *form = new QFormLayout(box);
    balance = valueLabel("balanceLabel", box, "strong");
    lastUpdated = valueLabel("lastUpdatedLabel", box);
    form->addRow(tr("Points left:"), balance);
    form->addRow(tr("Last updated:"), lastUpdated);

    correctionMode = new QComboBox(box);
    correctionMode->setObjectName("correctionModeBox");
    correctionMode->addItem(tr("Set to"), static_cast<int>(CorrectionMode::Set));
    correctionMode->addItem(tr("Add"), static_cast<int>(CorrectionMode::Add));
    correctionMode->addItem(tr("Subtract"), static_cast<int>(CorrectionMode::Subtract));
    correctionAmount = new QDoubleSpinBox(box);
    correctionAmount->setObjectName("correctionAmountSpinBox");
    correctionAmount->setDecimals(2);
    correctionAmount->setRange(0.0, LocalAccounts::MaxPurchasePoints);
    auto *correct = button(tr("Correct balance"), "correctBalanceButton", box);
    auto *row = new QHBoxLayout;
    row->addWidget(correctionMode);
    row->addWidget(correctionAmount, 1);
    row->addWidget(correct);
    addRowWithBuddy(form, tr("Correc&t balance:"), correctionMode, row);
    balanceMessage = messageLabel("balanceMessage", box);
    form->addRow(QString(), balanceMessage);

    connect(correct, &QPushButton::clicked, this, &ProfilePage::correctBalance);
    return box;
}

QGroupBox *ProfilePage::buildDaysSection(QWidget *parent) {
    auto *box = new QGroupBox(tr("Days left"), parent);
    auto *form = new QFormLayout(box);
    days = valueLabel("daysLabel", box, "strong");
    quarter = valueLabel("quarterLabel", box);
    quarter->setWordWrap(true);
    form->addRow(tr("Days left (including today):"), days);
    form->addRow(tr("Quarter:"), quarter);

    daysCorrection = new QSpinBox(box);
    daysCorrection->setObjectName("daysCorrectionSpinBox");
    daysCorrection->setRange(0, LocalAccounts::MaxRemainingDays);
    daysCorrection->setToolTip(tr("Enter 0 to %1 days, including today. A corrected count "
                                  "goes down by one each day.")
                                   .arg(LocalAccounts::MaxRemainingDays));
    auto *correct = button(tr("Correct days"), "correctDaysButton", box);
    resetDaysButton = button(tr("Reset days"), "resetDaysButton", box);
    resetDaysButton->setToolTip(tr("Use the days left from the quarter calendar again."));
    auto *row = new QHBoxLayout;
    row->addWidget(daysCorrection, 1);
    row->addWidget(correct);
    row->addWidget(resetDaysButton);
    addRowWithBuddy(form, tr("Correct &days:"), daysCorrection, row);
    daysMessage = messageLabel("daysMessage", box);
    form->addRow(QString(), daysMessage);

    connect(correct, &QPushButton::clicked, this, &ProfilePage::correctDays);
    connect(resetDaysButton, &QPushButton::clicked, this, &ProfilePage::resetDays);
    return box;
}

QGroupBox *ProfilePage::buildPasswordSection(QWidget *parent) {
    auto *box = new QGroupBox(tr("Change password"), parent);
    auto *form = new QFormLayout(box);
    currentPassword = FormWidgets::passwordEdit("currentPasswordEdit", box);
    newPassword = FormWidgets::passwordEdit("newPasswordEdit", box);
    confirmPassword = FormWidgets::passwordEdit("confirmPasswordEdit", box);
    auto *change = button(tr("Change password"), "changePasswordButton", box);
    passwordMessage = messageLabel("passwordMessage", box);
    form->addRow(tr("C&urrent password:"), currentPassword);
    form->addRow(tr("Ne&w password:"), newPassword);
    form->addRow(tr("Confir&m new password:"), confirmPassword);
    form->addRow(QString(), FormWidgets::rightAligned(change));
    form->addRow(QString(), passwordMessage);

    connect(change, &QPushButton::clicked, this, &ProfilePage::changePassword);
    return box;
}

QGroupBox *ProfilePage::buildSignInSection(QWidget *parent) {
    auto *box = new QGroupBox(tr("Sign-in"), parent);
    auto *layout = new QVBoxLayout(box);
    twoStepSignIn = new QCheckBox(
        tr("Two-step sign-&in: also ask for a code sent to my email each time I sign in"), box);
    twoStepSignIn->setObjectName("twoStepSignInCheckBox");
    signInMessage = messageLabel("signInMessage", box);
    auto *signOut = button(tr("Sign &out"), "signOutButton", box);
    layout->addWidget(twoStepSignIn);
    layout->addWidget(signInMessage);
    layout->addLayout(FormWidgets::rightAligned(signOut));

    connect(twoStepSignIn, &QCheckBox::toggled, this, &ProfilePage::setTwoStepSignIn);
    connect(signOut, &QPushButton::clicked, this, &ProfilePage::signOutRequested);
    return box;
}

QGroupBox *ProfilePage::buildDeleteSection(QWidget *parent) {
    auto *box = new QGroupBox(tr("Delete account"), parent);
    auto *form = new QFormLayout(box);
    auto *explanation = new QLabel(
        tr("Permanently deletes your account, purchase history, plan settings and "
           "friends. This can't be undone."),
        box);
    explanation->setWordWrap(true);
    deletePassword = FormWidgets::passwordEdit("deletePasswordEdit", box);
    auto *remove = button(tr("Delete &account"), "deleteAccountButton", box);
    deleteMessage = messageLabel("deleteMessage", box);
    form->addRow(explanation);
    form->addRow(tr("&Your password:"), deletePassword);
    form->addRow(QString(), FormWidgets::rightAligned(remove));
    form->addRow(QString(), deleteMessage);

    connect(remove, &QPushButton::clicked, this, &ProfilePage::deleteAccount);
    return box;
}

void ProfilePage::placeInScrollArea(QWidget *content) {
    auto *scroll = new QScrollArea(this);
    scroll->setWidgetResizable(true);
    scroll->setFrameShape(QFrame::NoFrame);
    scroll->setWidget(content);
    auto *outer = new QVBoxLayout(this);
    outer->setContentsMargins(0, 0, 0, 0);
    outer->addWidget(scroll);
}

void ProfilePage::startDateClock() {
    // Days left drop at midnight while the app is open.
    auto *clock = new QTimer(this);
    connect(clock, &QTimer::timeout, this, [this] {
        if (QDate::currentDate() != shownDate) {
            refresh();
        }
    });
    clock->start(DATE_CHECK_INTERVAL_MS);
}

// ---- Showing the saved profile ----

int ProfilePage::daysLeftFor(const LocalAccounts::Profile &profile, const QDate &today) {
    return Quarter::daysLeft(today, profile.daysCorrected, profile.remainingDays);
}

void ProfilePage::refresh() {
    shownDate = QDate::currentDate();
    LocalAccounts::Profile loaded;
    if (!LocalAccounts::loadProfile(accountName, loaded)) {
        showMessage(profileMessage, tr("Could not load your profile. Try signing in again."),
                    true);
        return;
    }
    profile = loaded;
    showAccount();
    showPoints();
    showDays();
}

void ProfilePage::showAccount() {
    friendId->setText(profile.friendId);
    diningPlan->setText(ProfileText::diningPlanName(profile.diningPlanId));
    const QSignalBlocker quiet(twoStepSignIn); // Showing the saved choice saves nothing.
    twoStepSignIn->setChecked(profile.twoStepSignIn);
}

void ProfilePage::showPoints() {
    balance->setText(AppStyle::points(profile.balance));
    lastUpdated->setText(ProfileText::lastUpdated(profile.lastUpdated));
}

void ProfilePage::showDays() {
    const int left = daysLeftFor(profile, shownDate);
    const Quarter::Status status = Quarter::statusOn(shownDate);
    days->setText(ProfileText::daysLeft(left, profile.daysCorrected));
    quarter->setText(ProfileText::quarter(status));
    daysCorrection->setValue(left);
    // Reset needs a calendar value to return to.
    resetDaysButton->setEnabled(profile.daysCorrected
                                && status.phase != Quarter::Phase::CalendarEnded);
}

void ProfilePage::loadEditors() {
    displayName->setText(profile.displayName);
    email->setText(profile.email);
}

// ---- Actions ----

void ProfilePage::saveProfile() {
    const Result result =
        LocalAccounts::updateProfile(accountName, displayName->text(), email->text());
    if (result != Result::Success) {
        showMessage(profileMessage, ProfileText::profileError(result), true);
        return;
    }
    refresh();
    loadEditors();
    showMessage(profileMessage, tr("Profile saved."), false);
}

void ProfilePage::copyFriendId() {
    QGuiApplication::clipboard()->setText(profile.friendId);
    showMessage(profileMessage, tr("Friend ID copied."), false);
}

void ProfilePage::correctBalance() {
    const auto mode = static_cast<CorrectionMode>(correctionMode->currentData().toInt());
    double updated = 0.0;
    const Result result =
        LocalAccounts::correctBalance(accountName, mode, correctionAmount->value(), updated);
    if (result != Result::Success) {
        showMessage(balanceMessage, ProfileText::balanceError(result, profile.balance), true);
        return;
    }
    refresh();
    correctionAmount->setValue(0.0);
    showMessage(balanceMessage, tr("Balance is now %1.").arg(AppStyle::points(updated)), false);
    emit balanceUpdated(updated);
}

void ProfilePage::correctDays() {
    const int value = daysCorrection->value();
    if (!LocalAccounts::saveRemainingDays(accountName, value)) {
        showMessage(daysMessage, tr("Could not save the days left. Try again."), true);
        return;
    }
    refresh();
    showMessage(daysMessage,
                tr("Days left set to %1. The count goes down by one each day.").arg(value),
                false);
    emit daysUpdated(value);
}

void ProfilePage::resetDays() {
    if (LocalAccounts::clearDaysCorrection(accountName) != Result::Success) {
        showMessage(daysMessage, tr("Could not reset the days left. Try again."), true);
        return;
    }
    refresh();
    const int left = daysLeftFor(profile, shownDate);
    showMessage(daysMessage, tr("Days left reset to the quarter calendar: %1.").arg(left),
                false);
    emit daysUpdated(left);
}

void ProfilePage::changePassword() {
    if (newPassword->text() != confirmPassword->text()) {
        showMessage(passwordMessage, tr("The new passwords don't match."), true);
        return;
    }
    const Result result = LocalAccounts::changePassword(accountName, currentPassword->text(),
                                                        newPassword->text());
    if (result != Result::Success) {
        showMessage(passwordMessage, ProfileText::passwordError(result), true);
        return;
    }
    clearPasswords();
    showMessage(passwordMessage, tr("Password changed."), false);
}

void ProfilePage::clearPasswords() {
    currentPassword->clear();
    newPassword->clear();
    confirmPassword->clear();
}

void ProfilePage::setTwoStepSignIn(bool on) {
    if (LocalAccounts::setTwoStepSignIn(accountName, on) != Result::Success) {
        const QSignalBlocker quiet(twoStepSignIn); // Undo the check without saving again.
        twoStepSignIn->setChecked(!on);
        showMessage(signInMessage, tr("Couldn't change two-step sign-in. Try again."), true);
        return;
    }
    profile.twoStepSignIn = on;
    showMessage(signInMessage,
                on ? tr("Two-step sign-in is on. Each time you sign in, also enter the code "
                        "we email you.")
                   : tr("Two-step sign-in is off. You'll sign in with just your password."),
                false);
}

void ProfilePage::deleteAccount() {
    if (deletePassword->text().isEmpty()) {
        showMessage(deleteMessage, tr("Enter your password to delete your account."), true);
        deletePassword->setFocus();
        return;
    }
    QMessageBox confirm(QMessageBox::Warning, tr("Delete account?"),
                        tr("Delete the account for %1? Your purchase history, plan settings "
                           "and friends will be deleted too. This can't be undone.")
                            .arg(profile.email),
                        QMessageBox::Cancel, this);
    confirm.setObjectName("confirmDeleteAccount");
    QPushButton *deleteChoice =
        confirm.addButton(tr("Delete account"), QMessageBox::DestructiveRole);
    confirm.setDefaultButton(QMessageBox::Cancel); // Enter alone deletes nothing.
    confirm.exec();
    if (confirm.clickedButton() != deleteChoice) {
        showMessage(deleteMessage, tr("Your account was not deleted."), false);
        return;
    }

    const Result result = LocalAccounts::deleteAccount(accountName, deletePassword->text());
    deletePassword->clear();
    if (result != Result::Success) {
        showMessage(deleteMessage, ProfileText::deleteAccountError(result), true);
        return;
    }
    emit accountDeleted();
}
