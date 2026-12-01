#include "appstyle.h"
#include "appwindow.h"
#include "authdialog.h"

#include <QApplication>

int main(int argc, char *argv[]) {
    QApplication app(argc, argv);
    app.setApplicationName("DiningPointsBudget");
    app.setApplicationDisplayName(QObject::tr("Dining Points Budget"));
    // Numbers, dates and number fields read the same on every computer (AppStyle).
    QLocale::setDefault(AppStyle::locale());
    AppStyle::applyTheme(app);

    AuthDialog auth;
    auth.setAttribute(Qt::WA_QuitOnClose, false);
    QObject::connect(&auth, &QDialog::rejected, &app, &QApplication::quit);
    QObject::connect(&auth, &QDialog::accepted, &app, [&auth] { openMainWindow(auth); });
    auth.show();

    return app.exec();
}
