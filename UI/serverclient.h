#ifndef SERVERCLIENT_H
#define SERVERCLIENT_H

#include <QByteArray>
#include <QJsonObject>
#include <QString>
#include <QUrl>

#include <functional>
#include <optional>

// Sends requests to the hosted server (server/ in this repository). When no server is
// set, LocalAccounts keeps using the SQLite file on this computer instead.
//
// The server is chosen by, in order:
//   1. the DINING_POINTS_SERVER_URL environment variable;
//   2. `url=` under [server] in `server.ini` in the app's local data folder;
//   3. DefaultUrl below.
// An empty value means no server. Only https:// is accepted, except http://localhost
// and http://127.0.0.1 for running the server on this computer.
//
// The app holds no secret for the server: each user signs in with their own password
// and gets a token that only works for their own account.
namespace ServerClient {
struct Reply {
    bool reached = false; // False if the server couldn't be reached or didn't answer.
    int status = 0;       // HTTP status.
    QJsonObject body;
};

// The function that sends one request. Tests replace it with a fake.
using Transport = std::function<Reply(const QByteArray &method, const QString &path,
                                      const QJsonObject &body, const QString &token)>;

// True when a server is set, so LocalAccounts should use it.
bool enabled();

// The server's base URL, or an empty QUrl when none is set or it isn't allowed.
QUrl url();

QString configPath();

// Sends one request and waits for the reply, for up to TimeoutMs. `token` is sent as
// "Authorization: Bearer <token>" when not empty. The user's local date is sent too,
// so "today" means the same on the server as on this computer.
//
// Each tab loads its own data, so opening the main window asks for the same things
// several times. To save those round trips, a successful GET is reused when the same
// account asks for the same path again within ReuseMs. Any other request (a change)
// forgets every saved reply, so a change is always followed by fresh data.
Reply call(const QByteArray &method, const QString &path, const QJsonObject &body = {},
           const QString &token = {});

// Forgets every saved GET reply, so the next read asks the server.
void forgetSavedReplies();

// For tests: forces a server URL (an empty QUrl forces the local SQLite file), or
// std::nullopt to read the settings again.
void setUrlOverride(std::optional<QUrl> url);
// For tests: replaces how requests are sent. An empty function restores the real one.
void setTransport(Transport transport);

// The team's server on Render. Not a secret: every request still needs a user's token.
constexpr char DefaultUrl[] = "https://dining-points-server.onrender.com";
// Render's free plan can take up to a minute to wake a sleeping server.
constexpr int TimeoutMs = 60000;
// How long a GET reply may be reused: long enough to cover the burst of reads when a
// window opens, short enough that nothing is shown out of date.
constexpr int ReuseMs = 2000;
}

#endif // SERVERCLIENT_H
