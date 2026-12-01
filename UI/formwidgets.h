#ifndef FORMWIDGETS_H
#define FORMWIDGETS_H

#include <QString>

class QHBoxLayout;
class QLabel;
class QLineEdit;
class QPushButton;
class QWidget;

// Small helpers for building form pages. Each widget gets an object name so tests
// can find it.
namespace FormWidgets {

// A word-wrapped label for feedback, hidden until showMessage() gives it text.
QLabel *messageLabel(const char *name, QWidget *parent);

QPushButton *button(const QString &text, const char *name, QWidget *parent);

// A line edit that hides what is typed.
QLineEdit *passwordEdit(const char *name, QWidget *parent);

// A row holding just `button`, at its normal width on the right.
QHBoxLayout *rightAligned(QPushButton *button);

// Shows `text` in a label from messageLabel(), in the error color when `error` is
// true. Empty text hides the label again.
void showMessage(QLabel *label, const QString &text, bool error);

} // namespace FormWidgets

#endif // FORMWIDGETS_H
