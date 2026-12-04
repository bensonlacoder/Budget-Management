#ifndef PROFILEPAGE_H
#define PROFILEPAGE_H

#include "localaccounts.h"

#include <QDate>
#include <QString>
#include <QWidget>

class QCheckBox;
class QComboBox;
class QDoubleSpinBox;
class QGroupBox;
class QLabel;
class QLineEdit;
class QPushButton;
class QSpinBox;

// Profile tab (T02): the signed-in account, corrections to the real balance and
// days left, the password, two-step sign-in, signing out and deleting the account.
// Everything here is saved; the Budget tab is only a sandbox.
class ProfilePage : public QWidget {
    Q_OBJECT

public:
    explicit ProfilePage(const QString &accountName, QWidget *parent = nullptr);

    // Reloads the saved profile, for example after a purchase on another tab.
    void refresh();

    // The real days left for a loaded profile: its manual correction if it has one,
    // otherwise the quarter calendar (T03).
    static int daysLeftFor(const LocalAccounts::Profile &profile,
                           const QDate &today = QDate::currentDate());

signals:
    // A balance correction was saved.
    void balanceUpdated(double newBalance);
    // A days correction was saved or cleared.
    void daysUpdated(int days);
    // Sign out was chosen; the window returns to the sign-in screen.
    void signOutRequested();
    // The account was deleted; the window returns to the sign-in screen.
    void accountDeleted();

private:
    // Each section of the page is built, and its buttons connected, by one function.
    QGroupBox *buildAccountSection(QWidget *parent);
    QGroupBox *buildPointsSection(QWidget *parent);
    QGroupBox *buildDaysSection(QWidget *parent);
    QGroupBox *buildPasswordSection(QWidget *parent);
    QGroupBox *buildSignInSection(QWidget *parent);
    QGroupBox *buildDeleteSection(QWidget *parent);
    void placeInScrollArea(QWidget *content);
    void startDateClock();

    // Parts of refresh(), one per section.
    void showAccount();
    void showPoints();
    void showDays();

    void loadEditors();
    void saveProfile();
    void copyFriendId();
    void correctBalance();
    void correctDays();
    void resetDays();
    void changePassword();
    void clearPasswords();
    void setTwoStepSignIn(bool on);
    // Asks for confirmation, then deletes the account if the password is right.
    void deleteAccount();

    const QString accountName;
    LocalAccounts::Profile profile;
    QDate shownDate;

    QLineEdit *displayName;
    QLineEdit *email;
    QLabel *profileMessage;
    QLabel *friendId;
    QLabel *diningPlan;
    QLabel *balance;
    QLabel *days;
    QLabel *quarter;
    QLabel *lastUpdated;

    QComboBox *correctionMode;
    QDoubleSpinBox *correctionAmount;
    QLabel *balanceMessage;

    QSpinBox *daysCorrection;
    QPushButton *resetDaysButton;
    QLabel *daysMessage;

    QLineEdit *currentPassword;
    QLineEdit *newPassword;
    QLineEdit *confirmPassword;
    QLabel *passwordMessage;

    QCheckBox *twoStepSignIn;
    QLabel *signInMessage;

    QLineEdit *deleteConfirmation;
    QPushButton *deleteButton;
    QLabel *deleteMessage;
};

#endif // PROFILEPAGE_H
