#include "serverclient.h"

#include <QDate>
#include <QDir>
#include <QEventLoop>
#include <QFileInfo>
#include <QJsonDocument>
#include <QNetworkAccessManager>
#include <QNetworkReply>
#include <QNetworkRequest>
#include <QSettings>
#include <QStandardPaths>
#include <QTimer>

#include <utility>

namespace {
std::optional<QUrl> &urlOverride() {
    static std::optional<QUrl> value;
    return value;
}

ServerClient::Transport &installedTransport() {
    static ServerClient::Transport transport;
    return transport;
}

// https only, so passwords and tokens are never sent unencrypted. Plain http is allowed
// just for a server running on this computer.
bool allowed(const QUrl &url) {
    if (!url.isValid() || url.host().isEmpty()) {
        return false;
    }
    if (url.scheme() == QLatin1String("https")) {
        return true;
    }
    return url.scheme() == QLatin1String("http")
        && (url.host() == QLatin1String("localhost") || url.host() == QLatin1String("127.0.0.1"));
}

ServerClient::Reply sendOverNetwork(const QByteArray &method, const QString &path,
                                    const QJsonObject &body, const QString &token) {
    ServerClient::Reply result;
    const QUrl base = ServerClient::url();
    if (base.isEmpty()) {
        return result;
    }
    // `path` holds only letters, digits, '-' and '/', checked by RemoteAccounts.
    QString basePath = base.path();
    while (basePath.endsWith('/')) {
        basePath.chop(1);
    }
    QUrl target = base;
    target.setPath(basePath + path);

    QNetworkRequest request(target);
    request.setHeader(QNetworkRequest::ContentTypeHeader, "application/json");
    request.setRawHeader("X-Local-Date", QDate::currentDate().toString(Qt::ISODate).toLatin1());
    if (!token.isEmpty()) {
        request.setRawHeader("Authorization", "Bearer " + token.toLatin1());
    }
    // Never follow a redirect to plain http.
    request.setAttribute(QNetworkRequest::RedirectPolicyAttribute,
                         QNetworkRequest::NoLessSafeRedirectPolicy);
    request.setTransferTimeout(ServerClient::TimeoutMs);

    const QByteArray payload = method == "GET" || method == "DELETE"
        ? QByteArray()
        : QJsonDocument(body).toJson(QJsonDocument::Compact);
    QNetworkAccessManager network;
    QNetworkReply *reply = network.sendCustomRequest(request, method, payload);
    QEventLoop loop;
    QObject::connect(reply, &QNetworkReply::finished, &loop, &QEventLoop::quit);
    QTimer::singleShot(ServerClient::TimeoutMs, &loop, &QEventLoop::quit);
    loop.exec();

    if (!reply->isFinished()) {
        reply->abort();
    }
    result.status = reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();
    const QJsonDocument document = QJsonDocument::fromJson(reply->readAll());
    result.reached = result.status != 0 && document.isObject();
    result.body = document.object();
    if (!result.reached) {
        qWarning("ServerClient: no answer from %s: %s", qPrintable(target.toString()),
                 qPrintable(reply->errorString()));
    }
    reply->deleteLater();
    return result;
}
}

namespace ServerClient {
QString configPath() {
    const QString directory =
        QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation);
    return QDir(directory).filePath(QStringLiteral("server.ini"));
}

QUrl url() {
    QString text;
    if (urlOverride()) {
        text = urlOverride()->toString();
    } else if (qEnvironmentVariableIsSet("DINING_POINTS_SERVER_URL")) {
        text = qEnvironmentVariable("DINING_POINTS_SERVER_URL");
    } else if (QFileInfo::exists(configPath())) {
        text = QSettings(configPath(), QSettings::IniFormat)
                   .value(QStringLiteral("server/url")).toString();
    } else {
        text = QString::fromLatin1(DefaultUrl);
    }
    const QUrl parsed(text.trimmed());
    if (text.trimmed().isEmpty()) {
        return {};
    }
    if (!allowed(parsed)) {
        qWarning("ServerClient: ignoring server url %s: it must start with https://",
                 qPrintable(text));
        return {};
    }
    return parsed;
}

bool enabled() {
    return installedTransport() ? true : !url().isEmpty();
}

Reply call(const QByteArray &method, const QString &path, const QJsonObject &body,
           const QString &token) {
    const Transport &transport = installedTransport();
    return transport ? transport(method, path, body, token)
                     : sendOverNetwork(method, path, body, token);
}

void setUrlOverride(std::optional<QUrl> url) {
    urlOverride() = std::move(url);
}

void setTransport(Transport transport) {
    installedTransport() = std::move(transport);
}
}
