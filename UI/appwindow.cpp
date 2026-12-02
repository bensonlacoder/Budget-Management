#include "appwindow.h"

#include "authdialog.h"
#include "chartspage.h"
#include "friendspage.h"
#include "localaccounts.h"
#include "mainui.h"
#include "planpage.h"
#include "profilepage.h"
#include "purchasespage.h"

#include <QMessageBox>
#include <QScreen>

#include <algorithm>
#include <optional>

namespace {
struct Pages {
    PurchasesPage *purchases;
    PlanPage *plan;
    ChartsPage *charts;
    FriendsPage *friends;
    ProfilePage *profile;
};

// The Budget tab is a sandbox: it only reads the real numbers, never saves them.
MainUI::RealNumbersLoader realNumbers(const QString &account) {
    return [account]() -> std::optional<MainUI::RealNumbers> {
        LocalAccounts::Profile saved;
        if (!LocalAccounts::loadProfile(account, saved)) {
            return std::nullopt;
        }
        return MainUI::RealNumbers{saved.balance, ProfilePage::daysLeftFor(saved)};
    };
}

Pages addPages(MainUI *window, const QString &account, const LocalAccounts::Profile &profile) {
    Pages pages{new PurchasesPage(account, window), new PlanPage(account, window),
                new ChartsPage(account, window),
                new FriendsPage(account, profile.friendId, window),
                new ProfilePage(account, window)};
    pages.purchases->showBalance(profile.balance);
    window->setPurchasePage(pages.purchases);
    window->addPage(pages.plan, QObject::tr("P&lan"));
    window->addPage(pages.charts, QObject::tr("&Charts"));
    window->addPage(pages.friends, QObject::tr("&Friends"));
    window->addPage(pages.profile, QObject::tr("P&rofile"));
    return pages;
}

// Keeps every page showing the real balance after a change on another tab.
void connectRefreshes(const Pages &pages) {
    QObject::connect(pages.purchases, &PurchasesPage::balanceUpdated, pages.plan,
                     &PlanPage::refresh);
    QObject::connect(pages.purchases, &PurchasesPage::balanceUpdated, pages.charts,
                     &ChartsPage::refresh);
    QObject::connect(pages.purchases, &PurchasesPage::balanceUpdated, pages.profile,
                     &ProfilePage::refresh);
    QObject::connect(pages.profile, &ProfilePage::balanceUpdated, pages.purchases,
                     &PurchasesPage::showBalance);
    QObject::connect(pages.profile, &ProfilePage::balanceUpdated, pages.plan,
                     &PlanPage::refresh);
    QObject::connect(pages.profile, &ProfilePage::balanceUpdated, pages.charts,
                     &ChartsPage::refresh);
    QObject::connect(pages.profile, &ProfilePage::daysUpdated, pages.plan, &PlanPage::refresh);
}

// Spending alerts from the Plan tab pop up without blocking the window.
void showAlertsFrom(PlanPage *plan, MainUI *window) {
    QObject::connect(plan, &PlanPage::alertRaised, window, [window](const QString &message) {
        auto *box = new QMessageBox(QMessageBox::Warning, QObject::tr("Spending alert"), message,
                                    QMessageBox::Ok, window);
        box->setAttribute(Qt::WA_DeleteOnClose);
        box->setModal(false);
        box->show();
    });
}

// Closes the main window and shows the sign-in screen again, with `notice` if given.
void returnToSignIn(MainUI *window, AuthDialog &auth, const QString &notice = {}) {
    auth.reset(notice);
    auth.show();
    window->hide();
    window->deleteLater();
}

// Signing out ends the session on the server too, so the token can't be used again.
// Deleting the account has already ended every session, so it only closes the window.
void connectSignOut(ProfilePage *profile, MainUI *window, AuthDialog &auth,
                    const QString &account) {
    QObject::connect(profile, &ProfilePage::signOutRequested, window, [&auth, window, account] {
        LocalAccounts::signOut(account);
        returnToSignIn(window, auth);
    });
    QObject::connect(profile, &ProfilePage::accountDeleted, window, [&auth, window] {
        returnToSignIn(window, auth, QObject::tr("Your account was deleted."));
    });
}

// A comfortable size on a laptop, but never larger than the screen allows, for
// example at 125% or 150% display scaling.
void fitToScreen(MainUI *window) {
    const QRect screen = window->screen()->availableGeometry();
    window->resize(std::min(960, screen.width() * 9 / 10),
                   std::min(720, screen.height() * 9 / 10));
}
}

MainUI *openMainWindow(AuthDialog &auth) {
    const QString account = auth.accountName();
    auto *window = new MainUI(realNumbers(account));
    window->setAttribute(Qt::WA_DeleteOnClose);
    const Pages pages = addPages(window, account, auth.profile());
    connectRefreshes(pages);
    showAlertsFrom(pages.plan, window);
    connectSignOut(pages.profile, window, auth, account);
    fitToScreen(window);
    window->show();
    return window;
}
