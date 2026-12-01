#include "formwidgets.h"

#include "appstyle.h"

#include <QHBoxLayout>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>

namespace FormWidgets {

QLabel *messageLabel(const char *name, QWidget *parent) {
    auto *label = new QLabel(parent);
    label->setObjectName(QLatin1String(name));
    label->setWordWrap(true);
    label->hide(); // Takes space only once showMessage() gives it text.
    return label;
}

QPushButton *button(const QString &text, const char *name, QWidget *parent) {
    auto *result = new QPushButton(text, parent);
    result->setObjectName(QLatin1String(name));
    return result;
}

QLineEdit *passwordEdit(const char *name, QWidget *parent) {
    auto *edit = new QLineEdit(parent);
    edit->setObjectName(QLatin1String(name));
    edit->setEchoMode(QLineEdit::Password);
    return edit;
}

QHBoxLayout *rightAligned(QPushButton *button) {
    auto *row = new QHBoxLayout;
    row->addStretch();
    row->addWidget(button);
    return row;
}

void showMessage(QLabel *label, const QString &text, bool error) {
    label->setStyleSheet(error ? AppStyle::errorText(label) : QString());
    label->setText(text);
    label->setVisible(!text.isEmpty());
}

} // namespace FormWidgets
