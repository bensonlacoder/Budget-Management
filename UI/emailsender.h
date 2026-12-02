#ifndef EMAILSENDER_H
#define EMAILSENDER_H

#include <QString>
#include <QUrl>

#include <functional>

// Sends sign-up verification, password reset and two-step sign-in codes by email.
//
// Only used without a server. With the hosted server (the default), the server sends
// the codes, and the sender's URL and secret stay on the server.
//
// The real sender posts to a Google Apps Script web app (apps-script/send-code.gs)
// that sends the email from the team's Gmail account. Nothing about it is built into
// the app: the script only sends for callers that know its secret, so both are kept out
// of the code and out of GitHub. To send codes without a server, put an INI file at
// `email-sender.ini` in the app's local data folder, or at the path in
// DINING_POINTS_EMAIL_CONFIG:
//
//   [sender]
//   url=https://script.google.com/macros/s/.../exec
//   secret=...
//
// With no file, or an empty `url=`, sending is off.
namespace EmailSender {
enum class Purpose { Verification, PasswordReset, SignIn };

// Returns true once the email has been handed to the sender.
using SendFunction = std::function<bool(const QString &email, const QString &code, Purpose)>;

// Sends one code. Uses the function from setSender() if one is installed, otherwise
// the Apps Script web app. Blocks for up to TimeoutMs while waiting for the reply.
bool send(const QString &email, const QString &code, Purpose purpose);

// Replaces the sender, for tests. Pass an empty function to restore the real one.
void setSender(SendFunction sender);

// Where the real sender looks for an optional settings file.
QString configPath();

// The web app the real sender posts to, from the settings file. Empty when there is
// no settings file or it turns sending off.
QUrl url();

// The secret the web app checks, from the settings file. Empty when there is none.
QString secret();

constexpr int TimeoutMs = 15000;
}

#endif // EMAILSENDER_H
